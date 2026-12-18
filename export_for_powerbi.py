"""
STEP 2B (part 1) - Export a Power BI-ready "star schema"
=======================================================
Power BI works best with a STAR SCHEMA:
  - DIMENSION tables (dim_*) describe things: dates, branches, patients, doctors
  - FACT tables (fact_*) record events: appointments, admissions, claims...
  - Facts link to dimensions by ID columns (one-to-many relationships)

This script builds those tables with SQL in DuckDB and saves them as CSV
in powerbi/data/. In Power BI: Get Data -> Folder (or Text/CSV) -> load them.

Run:  python export_for_powerbi.py
"""

from pathlib import Path

import duckdb

OUT = Path("powerbi/data")
OUT.mkdir(parents=True, exist_ok=True)

RAMADAN_SQL = """(d BETWEEN DATE '2024-03-11' AND DATE '2024-04-09'
                  OR d BETWEEN DATE '2025-03-01' AND DATE '2025-03-29')"""

QUERIES = {
    # ------------------------------------------------------------ dimensions
    "dim_date": f"""
        -- calendar runs from 1 Jan 2024 to the LAST date used anywhere (claims can be submitted in 2026)
        WITH last AS (SELECT GREATEST((SELECT MAX(submission_date) FROM claims),
                                      (SELECT MAX(discharge_datetime) FROM admissions))::DATE AS last_day),
        days AS (SELECT range::DATE AS d FROM range(DATE '2024-01-01', (SELECT last_day FROM last) + 1, INTERVAL 1 DAY))
        SELECT d                                   AS date,
               YEAR(d)                             AS year,
               MONTH(d)                            AS month_number,
               STRFTIME(d, '%b')                   AS month_name,
               STRFTIME(d, '%Y-%m')                AS year_month,
               DATE_TRUNC('month', d)::DATE        AS month_start,
               ISODOW(d)                           AS weekday_number,   -- 1 = Monday ... 7 = Sunday
               STRFTIME(d, '%a')                   AS weekday_name,
               ISODOW(d) IN (6, 7)                 AS is_weekend,       -- UAE weekend: Sat-Sun
               {RAMADAN_SQL}                       AS is_ramadan,
               CASE WHEN MONTH(d) IN (12, 1, 2) THEN 'Flu season (Dec-Feb)'
                    WHEN MONTH(d) IN (7, 8)     THEN 'Summer (Jul-Aug)'
                    ELSE 'Rest of year' END        AS season
        FROM days ORDER BY d""",

    "dim_branch": "SELECT branch_id, branch_name, total_beds, opened_year FROM branches ORDER BY branch_id",

    "dim_doctor": "SELECT doctor_id, specialty, years_experience FROM doctors ORDER BY doctor_id",

    "dim_patient": """
        SELECT patient_id, gender, age,
               CASE WHEN age < 18 THEN '0-17' WHEN age <= 30 THEN '18-30'
                    WHEN age <= 59 THEN '31-59' ELSE '60+' END AS age_group,
               nationality_group, insurer, insurance_plan,
               has_diabetes, has_hypertension, has_heart_disease,
               has_diabetes::INT + has_hypertension::INT + has_heart_disease::INT AS chronic_conditions
        FROM patients ORDER BY patient_id""",

    # ------------------------------------------------------------ facts
    "fact_appointments": """
        SELECT appointment_id, patient_id, doctor_id, branch_id, specialty,
               appointment_datetime::DATE AS appointment_date,
               HOUR(appointment_datetime) AS appointment_hour,
               lead_time_days,
               CASE WHEN lead_time_days <= 2  THEN '1) 0-2 days'
                    WHEN lead_time_days <= 7  THEN '2) 3-7 days'
                    WHEN lead_time_days <= 14 THEN '3) 8-14 days'
                    WHEN lead_time_days <= 30 THEN '4) 15-30 days'
                    ELSE '5) 31+ days' END AS lead_time_band,
               sms_reminder_sent, visit_type, consultation_fee_aed, status,
               (status = 'No-Show')::INT   AS is_no_show,
               (status = 'Cancelled')::INT AS is_cancelled,
               CASE WHEN status = 'No-Show' THEN consultation_fee_aed ELSE 0 END AS revenue_lost_aed
        FROM appointments ORDER BY appointment_datetime""",

    "fact_admissions": """
        WITH o AS (
            SELECT *,
                   LEAD(admit_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS next_admit,
                   LAG(discharge_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS prev_discharge
            FROM admissions)
        SELECT admission_id, patient_id, branch_id, department, diagnosis_group, admission_type,
               admit_datetime::DATE AS admit_date, discharge_datetime::DATE AS discharge_date,
               length_of_stay_days, followup_booked_at_discharge, discharge_disposition,
               -- readmitted_30d: did THIS stay lead to a return within 30 days?
               -- left empty (null) for discharges after 1 Dec 2025: not enough follow-up time yet
               CASE WHEN discharge_datetime >= TIMESTAMP '2025-12-01' THEN NULL
                    WHEN next_admit IS NOT NULL AND next_admit <= discharge_datetime + INTERVAL 30 DAY THEN 1
                    ELSE 0 END AS readmitted_30d,
               -- is_readmission: was THIS stay itself a return within 30 days of a previous one?
               (prev_discharge IS NOT NULL AND admit_datetime <= prev_discharge + INTERVAL 30 DAY)::INT AS is_readmission
        FROM o ORDER BY admit_datetime""",

    "fact_bed_census_daily": """
        WITH days AS (SELECT range::DATE AS d FROM range(DATE '2024-01-15', DATE '2026-01-01', INTERVAL 1 DAY)),
        grid AS (SELECT days.d, b.branch_id, b.total_beds FROM days CROSS JOIN branches b),
        census AS (
            SELECT g.d, g.branch_id, g.total_beds, COUNT(a.admission_id) AS patients_in_beds
            FROM grid g
            LEFT JOIN admissions a
              ON a.branch_id = g.branch_id
             AND a.admit_datetime::DATE <= g.d AND a.discharge_datetime::DATE > g.d
            GROUP BY g.d, g.branch_id, g.total_beds)
        SELECT d AS date, branch_id, patients_in_beds, total_beds,
               ROUND(patients_in_beds * 1.0 / total_beds, 4) AS occupancy_rate,
               (patients_in_beds > total_beds)::INT AS over_capacity
        FROM census ORDER BY d, branch_id""",

    "fact_ed_daily": """
        SELECT arrival_datetime::DATE AS date, branch_id,
               COUNT(*)                                   AS ed_visits,
               ROUND(AVG(wait_minutes), 1)                AS avg_wait_minutes,
               SUM(wait_minutes)                          AS total_wait_minutes,
               SUM(admitted::INT)                         AS admitted_from_ed,
               SUM((triage_level <= 2)::INT)              AS critical_visits
        FROM ed_visits
        GROUP BY arrival_datetime::DATE, branch_id
        ORDER BY date, branch_id""",

    "fact_claims": """
        SELECT claim_id, encounter_type, encounter_id, patient_id, branch_id,
               service_date::DATE AS service_date, submission_date::DATE AS submission_date,
               insurer, insurance_plan, days_to_submit,
               preauth_required, preauth_obtained, documents_complete, coding_mismatch_flag,
               claim_status, COALESCE(rejection_reason, '(not rejected)') AS rejection_reason,
               claim_amount_aed, approved_amount_aed,
               CASE WHEN claim_status = 'Rejected' THEN claim_amount_aed ELSE 0 END AS rejected_amount_aed,
               (claim_status = 'Rejected')::INT AS is_rejected
        FROM claims ORDER BY submission_date""",
}

con = duckdb.connect("data/hospital.duckdb", read_only=True)
for name, sql in QUERIES.items():
    df = con.execute(sql).df()
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"  {name:<24} {len(df):>9,} rows")
con.close()
print(f"Power BI files ready in {OUT}/")
