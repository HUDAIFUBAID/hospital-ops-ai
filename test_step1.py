"""
STEP 1C - Test the data
=======================
Checks that the database is correct before we build anything on top of it.
Each check prints PASS or FAIL.

Run:  python test_step1.py
"""

import duckdb

con = duckdb.connect("data/hospital.duckdb", read_only=True)
results = []


def q(sql):
    return con.execute(sql).fetchone()[0]


def check(name, ok, detail=""):
    results.append(ok)
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}  {detail}")


print("\n1) Every table has data")
for t, minimum in [("branches", 5), ("doctors", 100), ("patients", 30000), ("appointments", 200000),
                   ("admissions", 40000), ("ed_visits", 100000), ("claims", 150000)]:
    n = q(f"SELECT COUNT(*) FROM {t}")
    check(f"{t} has at least {minimum:,} rows", n >= minimum, f"({n:,})")

print("\n2) IDs are unique (no duplicates)")
for t, col in [("patients", "patient_id"), ("doctors", "doctor_id"), ("appointments", "appointment_id"),
               ("admissions", "admission_id"), ("ed_visits", "ed_visit_id"), ("claims", "claim_id")]:
    dup = q(f"SELECT COUNT(*) - COUNT(DISTINCT {col}) FROM {t}")
    check(f"{t}.{col} unique", dup == 0, f"({dup} duplicates)")

print("\n3) Links between tables are valid (no orphan rows)")
for child, col, parent in [("appointments", "patient_id", "patients"), ("appointments", "doctor_id", "doctors"),
                           ("admissions", "patient_id", "patients"), ("claims", "patient_id", "patients"),
                           ("appointments", "branch_id", "branches"), ("ed_visits", "branch_id", "branches")]:
    orphans = q(f"SELECT COUNT(*) FROM {child} c LEFT JOIN {parent} p USING ({col}) WHERE p.{col} IS NULL")
    check(f"{child}.{col} -> {parent}", orphans == 0, f"({orphans} orphans)")

print("\n4) Dates make sense")
check("discharge is after admission",
      q("SELECT COUNT(*) FROM admissions WHERE discharge_datetime < admit_datetime") == 0)
check("booking is before appointment",
      q("SELECT COUNT(*) FROM appointments WHERE booking_datetime > appointment_datetime") == 0)
check("claims submitted after service",
      q("SELECT COUNT(*) FROM claims WHERE submission_date < service_date") == 0)
check("appointments are in 2024-2025",
      q("SELECT MIN(appointment_datetime) >= '2024-01-01' AND MAX(appointment_datetime) < '2026-01-01' FROM appointments"))

print("\n5) Business rates are realistic")
noshow = q("SELECT AVG((status = 'No-Show')::INT) FROM appointments WHERE status <> 'Cancelled'")
check("no-show rate between 12% and 30%", 0.12 <= noshow <= 0.30, f"({noshow:.1%})")

readmit = q("""
    WITH a AS (
      SELECT patient_id, admit_datetime, discharge_datetime,
             LEAD(admit_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS next_admit
      FROM admissions)
    SELECT AVG((next_admit IS NOT NULL AND next_admit <= discharge_datetime + INTERVAL 30 DAY)::INT) FROM a
""")
check("30-day readmission rate between 8% and 22%", 0.08 <= readmit <= 0.22, f"({readmit:.1%})")

reject = q("SELECT AVG((claim_status = 'Rejected')::INT) FROM claims")
check("claim rejection rate between 6% and 20%", 0.06 <= reject <= 0.20, f"({reject:.1%})")

print("\n6) Built-in patterns are visible (our ML models will learn these)")
sms_yes, sms_no = con.execute("""
    SELECT AVG(CASE WHEN sms_reminder_sent THEN (status='No-Show')::INT END),
           AVG(CASE WHEN NOT sms_reminder_sent THEN (status='No-Show')::INT END)
    FROM appointments WHERE status <> 'Cancelled'""").fetchone()
check("SMS reminder lowers no-shows", sms_yes < sms_no, f"(with SMS {sms_yes:.1%} vs without {sms_no:.1%})")

ram, normal = con.execute("""
    SELECT AVG(CASE WHEN r THEN ns END), AVG(CASE WHEN NOT r THEN ns END) FROM (
      SELECT (status='No-Show')::INT AS ns,
             (appointment_datetime::DATE BETWEEN '2024-03-11' AND '2024-04-09'
              OR appointment_datetime::DATE BETWEEN '2025-03-01' AND '2025-03-29') AS r
      FROM appointments WHERE status <> 'Cancelled')""").fetchone()
check("Ramadan has more no-shows", ram > normal, f"(Ramadan {ram:.1%} vs normal {normal:.1%})")

flu, other = con.execute("""
    SELECT AVG(CASE WHEN f THEN n END), AVG(CASE WHEN NOT f THEN n END) FROM (
      SELECT arrival_datetime::DATE d, MONTH(arrival_datetime) IN (12,1,2) f, COUNT(*) n
      FROM ed_visits GROUP BY 1, 2)""").fetchone()
check("Flu season ED is busier", flu > other, f"({flu:.0f} vs {other:.0f} visits/day)")

pa_no, pa_ok = con.execute("""
    SELECT AVG(CASE WHEN preauth_required AND NOT preauth_obtained THEN (claim_status='Rejected')::INT END),
           AVG(CASE WHEN preauth_obtained THEN (claim_status='Rejected')::INT END) FROM claims""").fetchone()
check("Missing pre-approval -> more rejections", pa_no > pa_ok, f"({pa_no:.1%} vs {pa_ok:.1%})")

print(f"\nRESULT: {sum(results)}/{len(results)} checks passed")
con.close()
