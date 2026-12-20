import plotly.graph_objects as go
import streamlit as st

from app import data as d
from ml.predict import load_bundle, predict

st.title("Risk checker")
st.caption("Step 3 models, tested on Jul-Dec 2025 (months they never saw). "
           "Type in a case - get the risk and the top 3 reasons (SHAP).")

LABELS = {
    "lead_time_days": "Days between booking and appointment", "sms_reminder_sent": "SMS reminder sent",
    "prev_noshows": "Past no-shows", "prev_appointments": "Past appointments", "age": "Age",
    "insurance_plan": "Insurance plan", "specialty": "Specialty", "visit_type": "Visit type",
    "appt_hour": "Appointment hour", "is_ramadan": "During Ramadan", "is_weekend": "Weekend",
    "appt_dow": "Day of week", "appt_month": "Month", "consultation_fee_aed": "Consultation fee",
    "chronic_count": "Number of chronic conditions", "nationality_group": "Nationality group",
    "gender": "Gender", "branch_id": "Branch",
    "department": "Department", "diagnosis_group": "Diagnosis", "admission_type": "Admission type",
    "length_of_stay_days": "Length of stay (days)", "followup_booked": "Follow-up booked at discharge",
    "discharge_disposition": "Discharged to", "is_readmission": "This stay was itself a readmission",
    "prev_admissions": "Past admissions", "has_diabetes": "Diabetes", "has_hypertension": "High blood pressure",
    "has_heart_disease": "Heart disease",
    "encounter_type": "Outpatient / inpatient", "insurer": "Insurer", "claim_amount_aed": "Claim amount (AED)",
    "days_to_submit": "Days taken to submit", "preauth_required": "Pre-approval required",
    "preauth_obtained": "Pre-approval obtained", "missing_preauth": "Missing pre-approval",
    "documents_complete": "Documents complete", "coding_mismatch_flag": "Coding mismatch",
}
ACTIONS = {
    "no_show": {"High": "Call the patient the day before and offer to rebook; consider double-booking this slot.",
                "Medium": "Make sure an SMS reminder goes out 2 days before.",
                "Low": "No action needed."},
    "readmission": {"High": "Book a follow-up visit before discharge and call the patient within 72 hours.",
                    "Medium": "Book a follow-up visit before discharge.",
                    "Low": "Standard discharge."},
    "claim_rejection": {"High": "Stop - fix this claim before sending (pre-approval, documents, coding).",
                        "Medium": "Quick check of documents and coding before sending.",
                        "Low": "OK to send."},
}
BASE = {"no_show": 0.185, "readmission": 0.18, "claim_rejection": 0.08}


def yn(label, default, key):
    return 1 if st.radio(label, ["Yes", "No"], index=0 if default else 1, horizontal=True, key=key) == "Yes" else 0


def show(model, case):
    out = predict(model, [case])[0]
    risk, band = out["risk"], out["risk_band"]
    color = {"High": d.RED, "Medium": "#f2a600", "Low": d.GREEN}[band]
    a, b = st.columns([1, 2])
    with a:
        fig = go.Figure(go.Indicator(mode="gauge+number", value=round(risk * 100, 1), number={"suffix": "%"},
                                     gauge={"axis": {"range": [0, 100]}, "bar": {"color": color},
                                            "threshold": {"line": {"color": "#222", "width": 3},
                                                          "value": BASE[model] * 100}}))
        fig.update_layout(height=230, margin=dict(l=20, r=20, t=30, b=10))
        st.plotly_chart(fig, width="stretch")
        st.markdown(f"**{band} risk** - average is {BASE[model]:.0%} (black line)")
    with b:
        st.markdown("**Why (top 3 reasons):**")
        for r in out["reasons"]:
            arrow = "raises" if r["effect"] > 0 else "lowers"
            val = r["value"]
            if r["feature"] in ("sms_reminder_sent", "followup_booked", "preauth_required", "preauth_obtained",
                                "missing_preauth", "documents_complete", "coding_mismatch_flag", "is_ramadan",
                                "has_diabetes", "has_hypertension", "has_heart_disease", "is_readmission"):
                val = "Yes" if val == 1 else "No"
            icon = "🔺" if r["effect"] > 0 else "🔻"
            st.markdown(f"{icon} **{LABELS.get(r['feature'], r['feature'])}: {val}** - {arrow} the risk")
        st.success(f"**Suggested action:** {ACTIONS[model][band]}")
    m = load_bundle(model)["metrics"]
    best = m[load_bundle(model)["kind"]]
    st.caption(f"Model: {load_bundle(model)['kind'].replace('_', ' ')} | ROC AUC {best['roc_auc']:.2f} | "
               f"acting on the riskiest 20% reaches {best['top20_capture']:.0%} of real cases (random = 20%)")


tab1, tab2, tab3 = st.tabs(["Will the patient miss the appointment?", "Will the patient come back in 30 days?",
                            "Will the insurer reject the claim?"])
with tab1:
    c = st.columns(3)
    case = {"lead_time_days": c[0].slider("Days between booking and appointment", 0, 60, 30, key="n1"),
            "prev_noshows": c[1].number_input("Past no-shows", 0, 10, 2, key="n2"),
            "prev_appointments": c[2].number_input("Past appointments", 0, 40, 5, key="n3"),
            "age": c[0].slider("Age", 1, 90, 26, key="n4"),
            "insurance_plan": c[1].selectbox("Insurance plan", ["Basic", "Enhanced", "Premium"], key="n5"),
            "specialty": c[2].selectbox("Specialty", ["General Practice", "Dermatology", "Cardiology",
                                                      "Orthopedics", "Pediatrics", "ENT", "Endocrinology",
                                                      "Internal Medicine", "Obstetrics & Gynecology",
                                                      "Ophthalmology"], key="n6")}
    with c[0]:
        case["sms_reminder_sent"] = yn("SMS reminder sent?", False, "n7")
    with c[1]:
        case["is_ramadan"] = yn("During Ramadan?", False, "n8")
    st.divider()
    show("no_show", case)
with tab2:
    c = st.columns(3)
    case = {"age": c[0].slider("Age", 1, 95, 74, key="r1"),
            "department": c[1].selectbox("Department", ["Cardiology", "General Medicine", "General Surgery",
                                                        "Orthopedics", "Obstetrics", "Pediatrics"], key="r2"),
            "admission_type": c[2].selectbox("Admission type", ["Emergency", "Planned"], key="r3"),
            "length_of_stay_days": c[0].slider("Length of stay (days)", 1, 30, 6, key="r4"),
            "diagnosis_group": None,
            "prev_admissions": c[1].number_input("Past admissions", 0, 10, 1, key="r5")}
    dx = d.query("SELECT diagnosis_group, COUNT(*) n FROM admissions WHERE department = ? GROUP BY 1 ORDER BY n DESC",
                 [case["department"]]).diagnosis_group.tolist()
    case["diagnosis_group"] = c[2].selectbox("Diagnosis", dx, key="r10")
    with c[2]:
        case["followup_booked"] = yn("Follow-up booked at discharge?", False, "r6")
    with c[0]:
        case["has_diabetes"] = yn("Diabetes?", True, "r7")
    with c[1]:
        case["has_heart_disease"] = yn("Heart disease?", True, "r8")
    with c[2]:
        case["has_hypertension"] = yn("High blood pressure?", False, "r9")
    st.divider()
    show("readmission", case)
with tab3:
    c = st.columns(3)
    case = {"insurer": c[0].selectbox("Insurer", [f"Insurer {x}" for x in "ABCDE"], key="c1"),
            "encounter_type": c[1].selectbox("Type", ["Outpatient", "Inpatient"], key="c2"),
            "claim_amount_aed": c[2].number_input("Claim amount (AED)", 50, 200000, 1200, step=100, key="c3"),
            "days_to_submit": c[0].slider("Days taken to submit", 0, 60, 12, key="c4")}
    with c[1]:
        case["preauth_required"] = yn("Pre-approval required?", True, "c5")
    with c[2]:
        case["preauth_obtained"] = yn("Pre-approval obtained?", False, "c6")
    with c[0]:
        case["documents_complete"] = yn("Documents complete?", True, "c7")
    with c[1]:
        case["coding_mismatch_flag"] = yn("Coding mismatch found?", False, "c8")
    st.divider()
    show("claim_rejection", case)
