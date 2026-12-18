"""
Step 3 - Use a saved model on new cases: risk score + the top reasons (SHAP).

    from ml.predict import predict
    predict("no_show", [{"lead_time_days": 35, "sms_reminder_sent": 0, ...}])

Missing fields are filled with typical values, so the AI agent can ask
"what if" questions with only a few fields.  Returns a list of dicts:
    {"risk": 0.41, "risk_band": "High", "reasons": [("prev_noshows", +0.62), ...]}
"""
import os
from functools import lru_cache

import warnings

import joblib
import numpy as np
import pandas as pd
import shap

warnings.filterwarnings("ignore", category=UserWarning)
MODELS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "models")

# typical values used when a field is not given
DEFAULTS = {
    "no_show": {"lead_time_days": 7, "sms_reminder_sent": 1, "visit_type": "Follow-up",
                "specialty": "General Practice", "branch_id": "B01", "consultation_fee_aed": 250,
                "appt_hour": 11, "appt_dow": 2, "is_weekend": 0, "appt_month": 5, "is_ramadan": 0,
                "age": 35, "gender": "M", "nationality_group": "Indian", "insurance_plan": "Enhanced",
                "chronic_count": 0, "prev_appointments": 3, "prev_noshows": 0},
    "readmission": {"department": "General Medicine", "diagnosis_group": "Pneumonia",
                    "admission_type": "Emergency", "branch_id": "B01", "length_of_stay_days": 4,
                    "followup_booked": 1, "discharge_disposition": "Home", "is_readmission": 0,
                    "prev_admissions": 0, "age": 50, "gender": "M", "insurance_plan": "Enhanced",
                    "has_diabetes": 0, "has_hypertension": 0, "has_heart_disease": 0},
    "claim_rejection": {"encounter_type": "Outpatient", "insurer": "Insurer A", "insurance_plan": "Enhanced",
                        "branch_id": "B01", "claim_amount_aed": 500, "days_to_submit": 5,
                        "preauth_required": 0, "preauth_obtained": 0, "missing_preauth": 0,
                        "documents_complete": 1, "coding_mismatch_flag": 0, "age": 40},
}


@lru_cache(maxsize=None)
def load_bundle(name):
    return joblib.load(os.path.join(MODELS_DIR, f"{name}.joblib"))


def _frame(bundle, records):
    name = bundle["name"]
    rows = [{**DEFAULTS[name], **r} for r in records]
    df = pd.DataFrame(rows)
    if "missing_preauth" in bundle["numeric"]:  # keep the derived flag consistent
        df["missing_preauth"] = ((df["preauth_required"] == 1) & (df["preauth_obtained"] == 0)).astype(int)
    return df[bundle["categorical"] + bundle["numeric"]]


def _lgbm_frame(bundle, df):
    X = df.copy()
    for c in bundle["categorical"]:
        X[c] = pd.Categorical(X[c], categories=bundle["categories"][c])
    return X


def band(p, name):
    # bands are relative to how common the problem is
    base = {"no_show": 0.185, "readmission": 0.18, "claim_rejection": 0.08}[name]
    return "High" if p >= 1.5 * base else ("Medium" if p >= 0.8 * base else "Low")


def predict(name, records, top_n=3):
    bundle = load_bundle(name)
    df = _frame(bundle, records)
    if bundle["kind"] == "lightgbm":
        risk = bundle["model"].predict_proba(_lgbm_frame(bundle, df))[:, 1]
    else:
        risk = bundle["model"].predict_proba(df)[:, 1]
    # reasons always from the LightGBM model (exact tree SHAP)
    X = _lgbm_frame(bundle, df)
    sv = shap.TreeExplainer(bundle["lightgbm"]).shap_values(X)
    sv = sv[1] if isinstance(sv, list) else sv
    out = []
    for i in range(len(df)):
        order = np.argsort(-np.abs(sv[i]))[:top_n]
        reasons = [(X.columns[j], round(float(sv[i][j]), 3), df.iloc[i, j]) for j in order]
        out.append({"risk": round(float(risk[i]), 4), "risk_band": band(float(risk[i]), name),
                    "reasons": [{"feature": f, "effect": e, "value": (v.item() if hasattr(v, "item") else v)}
                                for f, e, v in reasons]})
    return out


if __name__ == "__main__":
    print(predict("no_show", [{"lead_time_days": 40, "sms_reminder_sent": 0, "prev_noshows": 3,
                               "age": 24, "insurance_plan": "Basic"}]))
    print(predict("readmission", [{"age": 78, "has_heart_disease": 1, "followup_booked": 0,
                                   "department": "Cardiology", "diagnosis_group": "Heart failure"}]))
    print(predict("claim_rejection", [{"preauth_required": 1, "preauth_obtained": 0,
                                       "documents_complete": 0}]))
