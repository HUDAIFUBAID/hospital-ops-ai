"""
Step 3 - Feature building for the 3 machine-learning models.

Every feature is something the hospital KNOWS AT THE MOMENT it would use the
prediction (no peeking into the future = no "data leakage"):

  no-show model     -> known when the appointment is booked / the day before
  readmission model -> known on the day the patient is discharged
  claim model       -> known just before the claim is sent to the insurer

Each function returns one pandas DataFrame with feature columns + 'target'
+ 'event_date' (used to split train/test by time).
"""
import duckdb
import pandas as pd

DB_PATH = "data/hospital.duckdb"

RAMADAN_SQL = """(
    (h.appointment_datetime::DATE BETWEEN DATE '2024-03-11' AND DATE '2024-04-09') OR
    (h.appointment_datetime::DATE BETWEEN DATE '2025-03-01' AND DATE '2025-03-29'))"""


def _con():
    return duckdb.connect(DB_PATH, read_only=True)


# --------------------------------------------------------------- 1. no-shows
NOSHOW_SQL = f"""
WITH a AS (                         -- cancelled appointments are not no-shows: drop them
    SELECT * FROM appointments WHERE status <> 'Cancelled'
),
hist AS (                           -- patient's history BEFORE this appointment only
    SELECT a.*,
           COUNT(*)  OVER w                                   AS prev_appointments,
           SUM(CASE WHEN status = 'No-Show' THEN 1 ELSE 0 END) OVER w AS prev_noshows
    FROM a
    WINDOW w AS (PARTITION BY patient_id ORDER BY appointment_datetime, appointment_id
                 ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
)
SELECT h.appointment_id                                        AS id,
       h.appointment_datetime::DATE                            AS event_date,
       h.lead_time_days,
       h.sms_reminder_sent::INT                                AS sms_reminder_sent,
       h.visit_type, h.specialty, h.branch_id,
       h.consultation_fee_aed,
       HOUR(h.appointment_datetime)                            AS appt_hour,
       DAYOFWEEK(h.appointment_datetime)                       AS appt_dow,      -- 0 = Sunday
       (DAYOFWEEK(h.appointment_datetime) IN (0, 6))::INT      AS is_weekend,   -- UAE Sat-Sun
       MONTH(h.appointment_datetime)                           AS appt_month,
       {RAMADAN_SQL}::INT AS is_ramadan,
       p.age, p.gender, p.nationality_group, p.insurance_plan,
       (p.has_diabetes::INT + p.has_hypertension::INT + p.has_heart_disease::INT) AS chronic_count,
       COALESCE(h.prev_appointments, 0)                        AS prev_appointments,
       COALESCE(h.prev_noshows, 0)                             AS prev_noshows,
       (h.status = 'No-Show')::INT                             AS target
FROM hist h JOIN patients p USING (patient_id)
ORDER BY h.appointment_datetime, h.appointment_id
"""


# ----------------------------------------------------------- 2. readmissions
READMIT_SQL = """
WITH o AS (
    SELECT a.*,
           LEAD(admit_datetime)    OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS next_admit,
           LAG(discharge_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS prev_discharge,
           COUNT(*) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id
                          ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)                            AS prev_admissions
    FROM admissions a
)
SELECT o.admission_id                                           AS id,
       o.discharge_datetime::DATE                               AS event_date,
       o.department, o.diagnosis_group, o.admission_type, o.branch_id,
       o.length_of_stay_days,
       o.followup_booked_at_discharge::INT                      AS followup_booked,
       o.discharge_disposition,
       (o.prev_discharge IS NOT NULL
        AND o.admit_datetime <= o.prev_discharge + INTERVAL 30 DAY)::INT AS is_readmission,
       COALESCE(o.prev_admissions, 0)                           AS prev_admissions,
       p.age, p.gender, p.insurance_plan,
       p.has_diabetes::INT AS has_diabetes, p.has_hypertension::INT AS has_hypertension,
       p.has_heart_disease::INT AS has_heart_disease,
       (o.next_admit IS NOT NULL
        AND o.next_admit <= o.discharge_datetime + INTERVAL 30 DAY)::INT AS target
FROM o JOIN patients p USING (patient_id)
-- discharges in the last 30 days have not had time to come back yet -> no label
WHERE o.discharge_datetime < TIMESTAMP '2025-12-01'
ORDER BY o.discharge_datetime, o.admission_id
"""


# ------------------------------------------------------------- 3. claims
CLAIMS_SQL = """
SELECT c.claim_id                                   AS id,
       c.submission_date::DATE                      AS event_date,
       c.encounter_type, c.insurer, c.insurance_plan, c.branch_id,
       c.claim_amount_aed,
       c.days_to_submit,
       c.preauth_required::INT                      AS preauth_required,
       c.preauth_obtained::INT                      AS preauth_obtained,
       (c.preauth_required AND NOT c.preauth_obtained)::INT AS missing_preauth,
       c.documents_complete::INT                    AS documents_complete,
       c.coding_mismatch_flag::INT                  AS coding_mismatch_flag,
       p.age,
       (c.claim_status = 'Rejected')::INT           AS target
FROM claims c JOIN patients p USING (patient_id)
WHERE c.service_date <= DATE '2025-12-31'
ORDER BY c.submission_date, c.claim_id
"""


def load(name: str) -> pd.DataFrame:
    sql = {"no_show": NOSHOW_SQL, "readmission": READMIT_SQL, "claim_rejection": CLAIMS_SQL}[name]
    con = _con()
    df = con.execute(sql).df()
    con.close()
    df["event_date"] = pd.to_datetime(df["event_date"])
    return df


# which columns are categories (text) vs numbers, per model
CATEGORICAL = {
    "no_show": ["visit_type", "specialty", "branch_id", "gender", "nationality_group", "insurance_plan"],
    "readmission": ["department", "diagnosis_group", "admission_type", "branch_id",
                    "discharge_disposition", "gender", "insurance_plan"],
    "claim_rejection": ["encounter_type", "insurer", "insurance_plan", "branch_id"],
}


def feature_columns(df: pd.DataFrame, name: str):
    cats = CATEGORICAL[name]
    nums = [c for c in df.columns if c not in cats + ["id", "event_date", "target"]]
    return cats, nums
