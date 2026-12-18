"""
Step 3 test: are the 3 models trained correctly, honest (no future data),
better than guessing, and do they behave like common sense says?

Run after:  python train_models.py
Then:       python test_step3.py
"""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ml.features import load  # noqa: E402
from ml.predict import load_bundle, predict  # noqa: E402

NAMES = ["no_show", "readmission", "claim_rejection"]
passed, failed = 0, 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}  {detail}")


print("\n[1] Files saved")
for n in NAMES:
    check(f"models/{n}.joblib exists", os.path.exists(f"models/{n}.joblib"))
    check(f"outputs/ml/shap_{n}.png exists", os.path.exists(f"outputs/ml/shap_{n}.png"))
check("outputs/ml/model_report.md exists", os.path.exists("outputs/ml/model_report.md"))
results = {r["name"]: r for r in json.load(open("outputs/ml/results.json"))}

print("\n[2] Labels match the SQL / dashboard numbers")
data = {n: load(n) for n in NAMES}
check("no-show rate ~18.6% (cancelled excluded)", abs(data["no_show"].target.mean() - 0.186) < 0.003,
      f"got {data['no_show'].target.mean():.4f}")
check("readmission rate ~18%", abs(data["readmission"].target.mean() - 0.18) < 0.01,
      f"got {data['readmission'].target.mean():.4f}")
check("claim rejection rate ~8.0%", abs(data["claim_rejection"].target.mean() - 0.08) < 0.003,
      f"got {data['claim_rejection'].target.mean():.4f}")
check("readmission: no discharges after 1 Dec 2025 (no time to come back yet)",
      data["readmission"].event_date.max() < pd.Timestamp("2025-12-01"))

print("\n[3] No peeking into the future (leakage checks)")
ns = data["no_show"]
check("prev_noshows never more than prev_appointments", (ns.prev_noshows <= ns.prev_appointments).all())
# recompute patient history in pandas for 300 random patients and compare
import duckdb  # noqa: E402
con = duckdb.connect("data/hospital.duckdb", read_only=True)
appts = con.execute("""SELECT appointment_id AS id, patient_id, appointment_datetime, status
                       FROM appointments WHERE status <> 'Cancelled'""").df()
con.close()
pts = appts.patient_id.drop_duplicates().sample(300, random_state=1)
sub = appts[appts.patient_id.isin(pts)].sort_values(["patient_id", "appointment_datetime", "id"])
sub["ns"] = (sub.status == "No-Show").astype(int)
sub["prev_ns_pd"] = sub.groupby("patient_id")["ns"].cumsum() - sub["ns"]
sub["prev_ap_pd"] = sub.groupby("patient_id").cumcount()
m = sub.merge(ns[["id", "prev_noshows", "prev_appointments"]], on="id")
check("patient history uses only EARLIER appointments (pandas cross-check, 300 patients)",
      (m.prev_ns_pd == m.prev_noshows).all() and (m.prev_ap_pd == m.prev_appointments).all())
for n in NAMES:
    b = load_bundle(n)
    check(f"{n}: trained only on data before {b['split_date']}",
          results[n]["train_rows"] == (data[n].event_date < pd.Timestamp(b["split_date"])).sum())
    check(f"{n}: target is not used as a feature", "target" not in b["categorical"] + b["numeric"])

print("\n[4] Better than guessing (test months Jul-Dec 2025)")
for n in NAMES:
    r = results[n]
    g = r["best_metrics"]
    check(f"{n}: ROC AUC > 0.62 (random = 0.50)", g["roc_auc"] > 0.62, f"got {g['roc_auc']}")
    check(f"{n}: PR AUC at least 1.5x base rate", g["pr_auc"] > 1.5 * r["base_rate"],
          f"got {g['pr_auc']} vs base {r['base_rate']}")
    check(f"{n}: top-20% catches > 30% of cases (random = 20%)", g["top20_capture"] > 0.30,
          f"got {g['top20_capture']}")
    hi, lo = r["risk_groups"][-1]["actual_rate"], r["risk_groups"][0]["actual_rate"]
    check(f"{n}: highest-risk group has >= 2.5x the rate of the lowest", hi >= 2.5 * lo, f"{hi} vs {lo}")

print("\n[5] Common-sense behaviour of the saved models")
low, high = predict("no_show", [{"lead_time_days": 1, "sms_reminder_sent": 1, "prev_noshows": 0},
                                {"lead_time_days": 45, "sms_reminder_sent": 0, "prev_noshows": 3}])
check("no-show: long wait + no SMS + past no-shows -> higher risk", high["risk"] > 2 * low["risk"],
      f"{low['risk']} vs {high['risk']}")
a, b = predict("no_show", [{"sms_reminder_sent": 0}, {"sms_reminder_sent": 1}])
check("no-show: sending an SMS lowers the risk", b["risk"] < a["risk"])
a, b = predict("readmission", [{"followup_booked": 0, "age": 75, "has_heart_disease": 1},
                               {"followup_booked": 1, "age": 75, "has_heart_disease": 1}])
check("readmission: booking a follow-up lowers the risk", b["risk"] < a["risk"])
a, b = predict("claim_rejection", [{"preauth_required": 1, "preauth_obtained": 0, "documents_complete": 0},
                                   {"preauth_required": 1, "preauth_obtained": 1, "documents_complete": 1}])
check("claim: missing pre-approval + missing documents -> much higher risk", a["risk"] > 5 * b["risk"],
      f"{a['risk']} vs {b['risk']}")
check("claim: top reason for the risky claim is a checklist item",
      a["reasons"][0]["feature"] in {"missing_preauth", "documents_complete", "preauth_obtained"})
check("every prediction has a risk between 0 and 1 and 3 reasons",
      all(0 <= x["risk"] <= 1 and len(x["reasons"]) == 3 for x in [low, high, a, b]))

print(f"\nRESULT: {passed}/{passed + failed} checks passed" + (" - done" if failed == 0 else " - FIX NEEDED"))
