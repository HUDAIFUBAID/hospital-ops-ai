"""
STEP 2B (part 2) - Business recommendations with AED impact
===========================================================
An analyst's job is not just charts - it is "what should we DO, and what is it worth?"
Each recommendation below is a simple what-if:
   "If group A performed like group B, how much would we save per year?"

Assumptions are written next to every number so a manager can challenge them.
Data covers 2 years, so totals are divided by 2 to get PER YEAR.

Run:  python recommendations.py   ->  outputs/recommendations.md
"""

from pathlib import Path

import duckdb

con = duckdb.connect("data/hospital.duckdb", read_only=True)
q = lambda sql: con.execute(sql).fetchone()  # noqa: E731
YEARS = 2


def aed(x):
    return f"AED {x / 1e6:,.1f}M" if abs(x) >= 1e6 else f"AED {x / 1e3:,.0f}K"


recs = []

# ---- 1. SMS reminders for every appointment
n_no_sms, rate_no_sms, rate_sms, avg_fee = q("""
    SELECT SUM((NOT sms_reminder_sent)::INT),
           AVG(CASE WHEN NOT sms_reminder_sent THEN (status='No-Show')::INT END),
           AVG(CASE WHEN sms_reminder_sent THEN (status='No-Show')::INT END),
           AVG(consultation_fee_aed)
    FROM appointments WHERE status <> 'Cancelled'""")
saved_visits = n_no_sms * (rate_no_sms - rate_sms) / YEARS
recs.append({
    "title": "Send an SMS reminder for every appointment",
    "finding": f"{n_no_sms / YEARS:,.0f} appointments a year get no SMS. Their no-show rate is "
               f"{rate_no_sms:.1%} vs {rate_sms:.1%} with an SMS.",
    "impact": saved_visits * avg_fee,
    "math": f"{n_no_sms / YEARS:,.0f} appts x ({rate_no_sms:.1%} - {rate_sms:.1%}) = {saved_visits:,.0f} extra visits x "
            f"avg fee AED {avg_fee:,.0f}",
    "owner": "Front desk / IT", "effort": "Low (automated SMS)",
})

# ---- 2. Confirmation call for long-lead bookings (31+ days)
n_long, rate_long, rate_mid = q("""
    SELECT SUM((lead_time_days > 30)::INT),
           AVG(CASE WHEN lead_time_days > 30 THEN (status='No-Show')::INT END),
           AVG(CASE WHEN lead_time_days BETWEEN 8 AND 14 THEN (status='No-Show')::INT END)
    FROM appointments WHERE status <> 'Cancelled'""")
# assumption: a call 3 days before closes HALF the gap to the 8-14 day group, and freed slots are re-booked
saved_long = n_long * (rate_long - rate_mid) * 0.5 / YEARS
recs.append({
    "title": "Call patients 3 days before appointments booked 31+ days ahead",
    "finding": f"Bookings made 31+ days ahead have a {rate_long:.1%} no-show rate vs {rate_mid:.1%} for 8-14 days.",
    "impact": saved_long * avg_fee,
    "math": f"{n_long / YEARS:,.0f} appts/year x gap {rate_long - rate_mid:.1%} x 50% closed (assumption) = "
            f"{saved_long:,.0f} visits x AED {avg_fee:,.0f}",
    "owner": "Call centre", "effort": "Medium",
})

# ---- 3. Book a follow-up for every discharge
n_nofu, r_nofu, r_fu, readmit_cost = q("""
    WITH o AS (
      SELECT a.*, LEAD(admit_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS nxt,
                  LAG(discharge_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS prv
      FROM admissions a),
    f AS (SELECT *, (nxt IS NOT NULL AND nxt <= discharge_datetime + INTERVAL 30 DAY)::INT AS r30,
                    (prv IS NOT NULL AND admit_datetime <= prv + INTERVAL 30 DAY) AS is_re FROM o)
    SELECT SUM((NOT followup_booked_at_discharge AND discharge_datetime < TIMESTAMP '2025-12-01')::INT),
           AVG(CASE WHEN NOT followup_booked_at_discharge AND discharge_datetime < TIMESTAMP '2025-12-01' THEN r30 END),
           AVG(CASE WHEN followup_booked_at_discharge AND discharge_datetime < TIMESTAMP '2025-12-01' THEN r30 END),
           (SELECT AVG(c.claim_amount_aed) FROM f JOIN claims c ON c.encounter_id = f.admission_id WHERE f.is_re)
    FROM f""")
avoided = n_nofu * (r_nofu - r_fu) / (23 / 12)   # discharges counted over ~23 months
recs.append({
    "title": "Book a follow-up appointment before every patient leaves the hospital",
    "finding": f"Patients discharged without a follow-up are readmitted within 30 days {r_nofu:.1%} of the time "
               f"vs {r_fu:.1%} with one.",
    "impact": avoided * readmit_cost,
    "math": f"{avoided:,.0f} readmissions avoided per year x avg readmission cost AED {readmit_cost:,.0f} "
            f"(cost saved for the health system / insurers)",
    "owner": "Discharge nurses", "effort": "Low",
})

# ---- 4. Pre-submission claim check (prior auth, documents, coding)
fixable_aed, fixable_n = q("""
    SELECT SUM(claim_amount_aed), COUNT(*) FROM claims
    WHERE claim_status = 'Rejected'
      AND rejection_reason IN ('No prior authorization', 'Missing documentation',
                               'Diagnosis/procedure coding mismatch', 'Late submission')""")
total_rej = q("SELECT SUM(claim_amount_aed) FROM claims WHERE claim_status = 'Rejected'")[0]
recover = 0.70   # assumption: a checklist catches 70% of avoidable admin errors
recs.append({
    "title": "Add a pre-submission checklist for claims (prior auth, documents, coding, 30-day deadline)",
    "finding": f"{fixable_aed / total_rej:.0%} of rejected claim value ({aed(fixable_aed / YEARS)} a year) is from "
               f"avoidable admin errors, led by missing prior authorization.",
    "impact": fixable_aed * recover / YEARS,
    "math": f"{aed(fixable_aed / YEARS)} avoidable rejections per year x 70% caught by checklist (assumption)",
    "owner": "Billing team", "effort": "Medium",
})

# ---- 5. Winter capacity plan (no AED: it is about patient safety)
over_days, flu_ed, rest_ed = q("""
    WITH days AS (SELECT range::DATE AS d FROM range(DATE '2024-01-15', DATE '2026-01-01', INTERVAL 1 DAY)),
    c AS (SELECT a.branch_id, days.d, COUNT(*) n FROM days JOIN admissions a
          ON a.admit_datetime::DATE <= days.d AND a.discharge_datetime::DATE > days.d GROUP BY a.branch_id, days.d)
    SELECT (SELECT COUNT(*) FROM c JOIN branches b USING (branch_id) WHERE c.n > b.total_beds),
           (SELECT COUNT(*) FROM ed_visits WHERE MONTH(arrival_datetime) IN (12,1,2))
             / (SELECT COUNT(DISTINCT arrival_datetime::DATE) FROM ed_visits WHERE MONTH(arrival_datetime) IN (12,1,2)),
           (SELECT COUNT(*) FROM ed_visits WHERE MONTH(arrival_datetime) NOT IN (12,1,2))
             / (SELECT COUNT(DISTINCT arrival_datetime::DATE) FROM ed_visits WHERE MONTH(arrival_datetime) NOT IN (12,1,2))""")
recs.append({
    "title": "Open surge beds and add ED staff from December to February",
    "finding": f"Branches were over bed capacity on {over_days} branch-days, all in winter. ED visits rise to "
               f"{flu_ed:.0f}/day in Dec-Feb vs {rest_ed:.0f}/day the rest of the year ({flu_ed / rest_ed - 1:+.0%}).",
    "impact": None,
    "math": "Patient safety and waiting times; the Step 4 forecast will size the extra beds and staff",
    "owner": "Operations director", "effort": "High",
})
con.close()

# ---- write report
total = sum(r["impact"] for r in recs if r["impact"])
lines = ["# Recommendations - 5-branch Dubai hospital group (synthetic data)", "",
         f"**Estimated value of recommendations 1-4: {aed(total)} per year.**", "",
         "| # | Recommendation | Value per year | Owner | Effort |", "|---|---|---|---|---|"]
for i, r in enumerate(recs, 1):
    lines.append(f"| {i} | {r['title']} | {aed(r['impact']) if r['impact'] else 'Patient safety'} | "
                 f"{r['owner']} | {r['effort']} |")
lines.append("")
for i, r in enumerate(recs, 1):
    lines += [f"## {i}. {r['title']}", f"- **Finding:** {r['finding']}",
              f"- **Value:** {aed(r['impact']) + ' per year' if r['impact'] else 'Not measured in AED'}",
              f"- **How calculated:** {r['math']}", ""]
lines += ["## Caveats (say these in interviews)",
          "- These are **estimates**, based on comparing groups. In real data, a difference between groups is not "
          "always caused by the factor (other things can differ). Before rolling out, run a **pilot or A/B test** "
          "in one branch.",
          "- Recommendation 3 mostly saves money for insurers and the health system, and improves patient outcomes; "
          "for the hospital it also reduces insurer penalties and frees beds.",
          "- Assumptions (50% gap closed, 70% of errors caught) are deliberately conservative and should be "
          "agreed with the teams involved."]
Path("outputs").mkdir(exist_ok=True)
Path("outputs/recommendations.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
