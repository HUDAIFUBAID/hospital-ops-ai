"""
STEP 2B - Test the Power BI data and recommendations
====================================================
1. The star schema is correct (unique keys, every fact links to a dimension)
2. Prints the KPI values your Power BI cards MUST show (use them to test the dashboard)

Run:  python test_step2b.py     (after: python export_for_powerbi.py and python recommendations.py)
"""

from pathlib import Path

import pandas as pd

D = Path("powerbi/data")
results = []


def check(name, ok, detail=""):
    results.append(bool(ok))
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}  {detail}")


t = {f.stem: pd.read_csv(f) for f in D.glob("*.csv")}

print("\n1) All 9 tables exported")
for name in ["dim_date", "dim_branch", "dim_doctor", "dim_patient", "fact_appointments", "fact_admissions",
             "fact_bed_census_daily", "fact_ed_daily", "fact_claims"]:
    check(name, name in t and len(t[name]) > 0, f"({len(t.get(name, [])):,} rows)")

print("\n2) Dimension keys are unique (needed for one-to-many relationships)")
for dim, key in [("dim_date", "date"), ("dim_branch", "branch_id"), ("dim_doctor", "doctor_id"),
                 ("dim_patient", "patient_id")]:
    check(f"{dim}[{key}] unique", t[dim][key].is_unique)
d = pd.to_datetime(t["dim_date"]["date"])
check("dim_date has every day, no gaps", (d.diff().dropna() == pd.Timedelta(days=1)).all(), f"({d.min().date()} to {d.max().date()})")

print("\n3) Every fact row finds its dimension (no blanks in Power BI)")
dates = set(t["dim_date"]["date"])
for fact, col in [("fact_appointments", "appointment_date"), ("fact_admissions", "admit_date"),
                  ("fact_bed_census_daily", "date"), ("fact_ed_daily", "date"), ("fact_claims", "service_date"), ("fact_claims", "submission_date")]:
    missing = (~t[fact][col].isin(dates)).sum()
    check(f"{fact}[{col}] -> dim_date", missing == 0, f"({missing} missing)")
for fact in ["fact_appointments", "fact_admissions", "fact_bed_census_daily", "fact_ed_daily", "fact_claims"]:
    check(f"{fact}[branch_id] -> dim_branch", t[fact]["branch_id"].isin(t["dim_branch"]["branch_id"]).all())
for fact in ["fact_appointments", "fact_admissions", "fact_claims"]:
    check(f"{fact}[patient_id] -> dim_patient", t[fact]["patient_id"].isin(t["dim_patient"]["patient_id"]).all())

print("\n4) Facts are consistent")
b = t["fact_bed_census_daily"]
check("bed census: 5 branches x every day from 15 Jan 2024", len(b) == 5 * 717, f"({len(b)})")
check("ED daily visits add up to all ED visits", t["fact_ed_daily"]["ed_visits"].sum() ==
      len(pd.read_csv("data/raw/ed_visits.csv", usecols=["ed_visit_id"])))
a = t["fact_appointments"]
check("revenue_lost only on no-shows", (a.loc[a["is_no_show"] == 0, "revenue_lost_aed"] == 0).all())
check("readmitted_30d blank only for Dec 2025 discharges",
      (t["fact_admissions"].loc[t["fact_admissions"]["readmitted_30d"].isna(), "discharge_date"] >= "2025-12-01").all())
check("recommendations report written", Path("outputs/recommendations.md").exists())

# ---- expected KPI values for the Power BI test
e = a[a["is_cancelled"] == 0]
adm, c, ed = t["fact_admissions"], t["fact_claims"], t["fact_ed_daily"]
readmit_ids = set(adm.loc[adm["is_readmission"] == 1, "admission_id"])
readmit_cost = c.loc[c["encounter_id"].isin(readmit_ids), "claim_amount_aed"].sum()
total = a["revenue_lost_aed"].sum() + c["rejected_amount_aed"].sum() + readmit_cost
print("\n5) Your Power BI cards must show these values (no slicers selected):")
for k, v in [("No-Show Rate %", f"{e['is_no_show'].mean():.1%}"),
             ("Revenue Lost to No-Shows", f"AED {a['revenue_lost_aed'].sum() / 1e6:.1f}M"),
             ("Readmission Rate %", f"{adm['readmitted_30d'].mean():.1%}"),
             ("Avg Length of Stay", f"{adm['length_of_stay_days'].mean():.1f} days"),
             ("Bed Occupancy %", f"{b['patients_in_beds'].sum() / b['total_beds'].sum():.1%}"),
             ("Days Over Capacity", f"{b['over_capacity'].sum()}"),
             ("ED Visits per Day", f"{ed['ed_visits'].sum() / ed['date'].nunique():.0f}"),
             ("Claim Rejection Rate %", f"{c['is_rejected'].mean():.1%}"),
             ("Rejected Amount", f"AED {c['rejected_amount_aed'].sum() / 1e6:.1f}M"),
             ("Total Money at Risk", f"AED {total / 1e6:.1f}M")]:
    print(f"     {k:<26} {v}")

print(f"\nRESULT: {sum(results)}/{len(results)} checks passed")
