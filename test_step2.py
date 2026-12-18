"""
STEP 2 - Test the analysis
==========================
Good analysts double-check their numbers. Here we answer the same questions
a SECOND way (pandas instead of SQL) and confirm both give the same result.

Run:  python test_step2.py      (after: python explore.py)
"""

from pathlib import Path

import pandas as pd

results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}  {detail}")


raw = Path("data/raw")
out = Path("outputs/tables")
appts = pd.read_csv(raw / "appointments.csv")
branches = pd.read_csv(raw / "branches.csv")
claims = pd.read_csv(raw / "claims.csv")
adm = pd.read_csv(raw / "admissions.csv", parse_dates=["admit_datetime", "discharge_datetime"])

print("\n1) All outputs were created")
for name in ["01_noshow_by_branch", "02_noshow_drivers", "03_readmissions", "04_bed_occupancy",
             "04b_daily_occupancy", "05_ed_monthly", "06_claims_by_insurer", "07_rejection_reasons",
             "08_money_at_risk"]:
    check(f"table {name}.csv", (out / f"{name}.csv").exists())
check("7 charts saved", len(list(Path("outputs/charts").glob("*.png"))) == 7)
check("findings.md written", Path("outputs/findings.md").exists())

print("\n2) SQL answers match a pandas re-calculation")
# Q1 no-show revenue by branch
sql = pd.read_csv(out / "01_noshow_by_branch.csv").set_index("branch_name")["revenue_lost_aed"]
a = appts[appts["status"] != "Cancelled"].merge(branches, on="branch_id")
pdq = a[a["status"] == "No-Show"].groupby("branch_name")["consultation_fee_aed"].sum()
check("Q1 no-show revenue lost per branch", (sql.sort_index() == pdq.sort_index()).all())

# Q6 rejection rate per insurer
sql = pd.read_csv(out / "06_claims_by_insurer.csv").set_index("insurer")["rejection_rate_pct"]
pdq = (claims.assign(r=claims["claim_status"].eq("Rejected")).groupby("insurer")["r"].mean() * 100).round(1)
check("Q6 rejection rate per insurer", (sql.sort_index() - pdq.sort_index()).abs().max() < 0.05)

# Q7 rejected claim counts add up to all rejected claims
sql = pd.read_csv(out / "07_rejection_reasons.csv")
check("Q7 reasons cover every rejected claim",
      sql["rejected_claims"].sum() == (claims["claim_status"] == "Rejected").sum())
check("Q7 shares add up to 100%", abs(sql["share_of_rejections_pct"].sum() - 100) < 0.5)

# Q3 readmission rate with follow-up = yes, recomputed with pandas shift()
adm = adm.sort_values(["patient_id", "admit_datetime"])
adm["next_admit"] = adm.groupby("patient_id")["admit_datetime"].shift(-1)
adm = adm[adm["discharge_datetime"] < "2025-12-01"]
adm["r30"] = adm["next_admit"].notna() & (adm["next_admit"] <= adm["discharge_datetime"] + pd.Timedelta(days=30))
pd_yes = round(100 * adm[adm["followup_booked_at_discharge"]]["r30"].mean(), 1)
sql = pd.read_csv(out / "03_readmissions.csv").set_index(["factor", "level"])["readmission_rate_pct"]
check("Q3 readmission rate (follow-up booked)", abs(sql[("Follow-up booked at discharge", "Yes")] - pd_yes) < 0.05,
      f"(SQL {sql[('Follow-up booked at discharge', 'Yes')]} vs pandas {pd_yes})")

# Q8 rejected money equals Q6 total
q8 = pd.read_csv(out / "08_money_at_risk.csv").set_index("problem")["aed"]
q6 = pd.read_csv(out / "06_claims_by_insurer.csv")["rejected_aed"].sum()
check("Q8 rejected AED = sum of Q6 by insurer", abs(q8["Claims rejected by insurers"] - q6) < 10)

print("\n3) Results make business sense")
occ = pd.read_csv(out / "04_bed_occupancy.csv")
check("average occupancy 60-90% (normal for hospitals)",
      occ["avg_occupancy_pct"].between(60, 90).all(), f"({occ['avg_occupancy_pct'].min()}-{occ['avg_occupancy_pct'].max()}%)")
daily = pd.read_csv(out / "04b_daily_occupancy.csv")
check("one occupancy row per day (15 Jan 2024 - 31 Dec 2025)", len(daily) == 717, f"({len(daily)} days)")
drv = pd.read_csv(out / "02_noshow_drivers.csv").set_index(["factor", "level"])["no_show_rate_pct"]
check("no-shows rise with booking lead time",
      drv[("Booking lead time", "5) 31+ days")] > drv[("Booking lead time", "1) 0-2 days")])
check("follow-up at discharge lowers readmissions",
      sql[("Follow-up booked at discharge", "Yes")] < sql[("Follow-up booked at discharge", "No")])

print(f"\nRESULT: {sum(results)}/{len(results)} checks passed")
