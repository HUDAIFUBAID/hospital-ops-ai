import streamlit as st

st.title("About this project")
st.markdown("""
**Hospital & Clinic Operations Intelligence Platform** - an end-to-end data analytics project by
**Hudaif Ubaid** (Data Analyst, Dubai).

Hospitals lose money and patients suffer from four problems: patients who **miss appointments**,
patients who **come back within 30 days**, **overcrowded beds and emergency departments**, and
**insurance claims that get rejected**. This project finds them, measures them in AED, predicts them,
and lets a manager ask questions in plain English.

| Step | What | Tools | Tested |
|---|---|---|---|
| 1 | Synthetic data: 5 Dubai hospitals, 40K patients, 260K appointments, 250K claims (2024-2025) | Python, NumPy, pandas, DuckDB | 30 checks |
| 2 | 8 business questions in SQL, 7 charts | SQL (CTEs, window functions) | 21 checks |
| 2B | 4-page Power BI dashboard + 5 recommendations worth AED 65M/year | Power BI, DAX, star schema | 33 checks |
| 3 | No-show, readmission and claim-rejection models with reasons | scikit-learn, LightGBM, SHAP | 37 checks |
| 4 | 90-day forecast of ED visits and bed occupancy | Poisson regression, backtest | 31 checks |
| 5 | AI agent that answers with SQL, forecast and models as tools | Gemini (free), failover to Groq/Ollama | 33 + 4 live |
| 6 | This web app | Streamlit, Plotly | |

**Key results**
- AED 359M at risk over 2 years (2024-2025); recommendations worth **AED 65.1M a year**
- Checking just 1 in 5 claims before sending catches **81%** of rejections
- ED forecast within **5.5%** per day (vs 9.3% for "same day last year")
- Expect ~50 branch-days over bed capacity in Jan-Mar 2026 (27 last winter)

*All data is synthetic (no real patients). Numbers are realistic but invented.*

[GitHub repository](https://github.com/HUDAIFUBAID/hospital-ops-ai) -
[Portfolio](https://hudaifubaid.github.io/)
""")
