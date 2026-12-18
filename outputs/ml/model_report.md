# Step 3 - Machine learning results

Train: Jan 2024 - Jun 2025 | Test: Jul - Dec 2025 (months the model never saw).

| Model | Test rows | Base rate | LogReg PR AUC | LightGBM PR AUC | Winner | Winner ROC AUC | Top-20% capture |
|---|---|---|---|---|---|---|---|
| No-show | 62,104 | 18.5% | 0.318 | 0.323 | LightGBM | 0.670 | 37% |
| 30-day readmission | 10,701 | 18.1% | 0.317 | 0.302 | Logistic Regression | 0.663 | 37% |
| Claim rejection | 66,956 | 7.9% | 0.493 | 0.501 | LightGBM | 0.863 | 81% |

**PR AUC** = how well the model ranks risky cases above safe ones when the problem is rare (a random guess scores the base rate). **Top-20% capture** = share of all real cases found if staff act only on the 20% highest-risk ones (random = 20%).

## No-show
- If the front desk calls the 20% riskiest appointments the day before, they reach **37%** of all no-shows (vs 20% by picking at random).
- Highest-risk group: **33.9%** actual rate vs **8.3%** in the lowest group (4.1x).
- Winner: **LightGBM**.
- Biggest drivers (SHAP, from LightGBM): `prev_noshows`, `prev_appointments`, `sms_reminder_sent`, `lead_time_days`, `insurance_plan`.
- Chart: `outputs/ml/shap_no_show.png`

## 30-day readmission
- If the care team gives the 20% riskiest discharges a follow-up call/visit, they reach **37%** of all 30-day readmissions (vs 20% by picking at random).
- Highest-risk group: **33.1%** actual rate vs **7.7%** in the lowest group (4.3x).
- Winner: **Logistic Regression** (the simple model was as good or better - fewer rows, mostly straight-line effects).
- Biggest drivers (SHAP, from LightGBM): `age`, `followup_booked`, `has_diabetes`, `diagnosis_group`, `length_of_stay_days`.
- Chart: `outputs/ml/shap_readmission.png`

## Claim rejection
- If the billing team double-checks the 20% riskiest claims before sending, they reach **81%** of all claim rejections (vs 20% by picking at random).
- Highest-risk group: **32.1%** actual rate vs **1.6%** in the lowest group (20.0x).
- Winner: **LightGBM**.
- Biggest drivers (SHAP, from LightGBM): `documents_complete`, `coding_mismatch_flag`, `missing_preauth`, `insurer`, `days_to_submit`.
- Chart: `outputs/ml/shap_claim_rejection.png`
