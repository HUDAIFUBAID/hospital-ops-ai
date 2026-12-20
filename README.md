# Hospital & Clinic Operations Intelligence Platform (with AI Agent)

UAE hospitals and clinics lose significant revenue and capacity to appointment no-shows,
avoidable readmissions, unplanned patient surges and rejected insurance claims. The data
to prevent these exists, but it is scattered and slow to analyze. This platform uses
machine learning to flag risks before they happen, and an AI agent that lets managers ask
questions in plain English and get answers in seconds.

> **All data is synthetic.** The hospital group (5 branches in Dubai) and "Insurer A-E" are fictional.
> No real patient data is used, in line with UAE health-data privacy rules.

## Progress
- [x] Step 1 - Synthetic data + DuckDB database + data tests
- [x] Step 2 - Data exploration: 8 business questions in SQL, 7 charts, findings
- [x] Step 2B - Power BI 4-page dashboard, star schema, 20+ DAX measures, dashboard guide, recommendations worth AED 65M/year
- [x] Step 3 - ML: no-show, readmission, claim-rejection models + SHAP explanations
- [x] Step 4 - Forecast: ED visits and bed occupancy, Jan-Mar 2026, with 80% ranges
- [x] Step 5 - AI agent: plain-English questions answered with SQL, forecast and ML tools (Gemini + failover)
- [x] Step 6 - Streamlit web app: dashboard, forecast, risk checker, AI chat

## Data (2024-2025, 5 Dubai branches)
| Table | Rows | What it holds |
|---|---|---|
| branches | 5 | Deira, Bur Dubai, Al Barsha, Dubai Marina, Al Qusais |
| doctors | 120 | specialty, branch, experience |
| patients | 40,000 | age, nationality group, insurer, plan, chronic conditions |
| appointments | 260,000 | booking, lead time, SMS reminder, Attended / No-Show / Cancelled |
| admissions | ~53,000 | department, diagnosis group, length of stay, follow-up booked |
| ed_visits | ~172,000 | arrival time, triage level, wait minutes |
| claims | ~250,000 | pre-approval, documents, coding, Approved / Rejected |

Built-in UAE patterns: Ramadan (later hours, more no-shows), summer slowdown,
flu-season ED surge, Sat-Sun weekend.

## Run it
```bash
python -m venv .venv
.venv\Scripts\activate          # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python generate_data.py         # creates data/raw/*.csv
python load_to_duckdb.py        # creates data/hospital.duckdb
python test_step1.py            # 30 data-quality checks
python explore.py               # Step 2: runs sql/*.sql, saves outputs/
python test_step2.py            # 21 checks: SQL re-checked with pandas
python export_for_powerbi.py    # Step 2B: star schema CSVs for Power BI
python recommendations.py       # Step 2B: actions with AED value
python test_step2b.py           # 33 checks + the KPI values Power BI must show
python train_models.py          # Step 3: trains 3 models, saves models/ and outputs/ml/
python test_step3.py            # 37 checks: leakage, accuracy, common sense
python forecast.py              # Step 4: 90-day ED + bed forecast, saves outputs/forecast/
python test_step4.py            # 31 checks: matches SQL, no leakage, beats baseline
python ask.py "Which branch lost the most to no-shows?"   # Step 5: AI agent (needs .env)
python test_step5.py            # 33 offline checks + 4 live questions
streamlit run streamlit_app.py  # Step 6: the web app on http://localhost:8501
python test_step6.py            # 22 checks: every page loads, numbers match Power BI
```

## Step 2 - Key findings (synthetic data)
![Money at risk](outputs/charts/01_money_at_risk.png)

- **AED 360.8M at risk** over 2 years: readmissions AED 204.1M, rejected claims AED 143.8M, no-shows AED 12.8M
- **No-shows:** 24.7% without an SMS reminder vs 15.7% with one; 36.3% when booked 31+ days ahead
- **Readmissions:** booking a follow-up at discharge cuts 30-day readmissions from 21.3% to 14.6%
- **Claims:** missing prior authorization is the #1 cause of rejected value (AED 74.7M)
- **Capacity:** beds run at 71-75% on average, but individual branches went over capacity on 45 days in winter

![No-show drivers](outputs/charts/03_noshow_drivers.png)
![Bed occupancy](outputs/charts/05_bed_occupancy_trend.png)

See `outputs/findings.md` for all numbers and `sql/` for the queries.

## Step 2B - Power BI dashboard and recommendations
- **Star schema:** 4 dimensions (date with Ramadan/season flags, branch, patient, doctor) + 5 facts
- **DAX measures** in `powerbi/measures.dax`; build steps in `powerbi/POWERBI_GUIDE.md`
- **Recommendations** (`outputs/recommendations.md`), estimated at **AED 65.1M per year**:

| # | Action | Value / year |
|---|---|---|
| 1 | SMS reminder for every appointment | AED 1.0M |
| 2 | Confirmation call for bookings 31+ days ahead | AED 92K |
| 3 | Book a follow-up before every discharge | AED 19.3M |
| 4 | Pre-submission claims checklist | AED 44.8M |
| 5 | Winter surge beds and ED staff | Patient safety |

Estimates compare groups; a pilot or A/B test should confirm them before rollout.

### Power BI dashboard (4 pages, calendar years 2024-2025)
Slicers on every page: Year, Branch, Season (flu season / summer / rest of year).

**1. Overview - Where are we losing money?**
![Overview](powerbi/screenshots/1_overview.png)

**2. No-shows - Who misses appointments and why?**
![No-shows](powerbi/screenshots/2_no_shows.png)

**3. Beds & Emergency - Can we cope with demand?**
![Beds and Emergency](powerbi/screenshots/3_beds_emergency.png)

**4. Claims - Why are insurers not paying us?**
![Claims](powerbi/screenshots/4_claims.png)

## Step 3 - Machine learning (predict problems before they happen)
Three models, each trained on **Jan 2024 - Jun 2025** and tested on **Jul - Dec 2025**
(months the model never saw). Logistic Regression (baseline) vs LightGBM, best one kept.

| Model | Used when | Winner | ROC AUC | Top-20% capture* |
|---|---|---|---|---|
| No-show | day before the appointment | LightGBM | 0.67 | 37% of no-shows |
| 30-day readmission | at discharge | Logistic Regression | 0.66 | 37% of readmissions |
| Claim rejection | before sending to insurer | LightGBM | 0.86 | 81% of rejections |

\*If staff act only on the 20% highest-risk cases, this is the share of all real problems they reach (random = 20%).

- **Claims:** checking just 1 in 5 claims before sending catches 4 in 5 rejections.
- **No-shows:** the riskiest 20% of appointments miss 34% of the time vs 8% for the safest 20%.
- **Why the model flags a case (SHAP):** past no-shows, long booking lead time and no SMS for no-shows;
  age, no follow-up booked and diabetes/heart disease for readmissions; missing pre-approval,
  incomplete documents and coding mismatch for claims.
- No data leakage: patient history uses only earlier visits, and discharges from Dec 2025 are left out (no time to return yet).
- `ml/predict.py` returns a risk score plus the top 3 reasons for any case; the AI agent (Step 5) will use it.

![No-show drivers](outputs/ml/shap_no_show.png)

Full results: `outputs/ml/model_report.md`. Run `python train_models.py` then `python test_step3.py` (37 checks).

## Step 4 - Forecast: ED visits and bed occupancy (next 90 days)
Poisson regression per branch per day (growth trend, month, weekday, Ramadan), compared with a
"same weekday last year" baseline. **Backtest:** trained up to 30 Sep 2025, forecast Oct-Dec 2025.

| Forecast | Model error (network, per day) | Baseline error | 80% range covered |
|---|---|---|---|
| ED visits | **5.5%** | 9.3% | 83% |
| Beds occupied | **4.9%** | 7.2% | 78% |

**Jan-Mar 2026 outlook:** about 300 ED visits a day in Jan-Feb (vs 283-286 last year) and bed
occupancy of 92% in January (88% last year). Expect about **50 branch-days over capacity** in Jan-Mar
(27 last winter), most at Deira and Al Qusais. Plan surge beds and Friday/Saturday ED shifts before January.

![Backtest](outputs/forecast/01_backtest_ed.png)
![Bed occupancy forecast](outputs/forecast/03_bed_occupancy_forecast.png)

Every branch and day, with low/high range and chance of over capacity: `outputs/forecast/forecast_daily_by_branch.csv`.
Full results: `outputs/forecast/forecast_report.md`.

## Step 5 - AI agent: ask the data in plain English
A manager types a question; the agent decides which tool to use, gets the real numbers, and answers.

| Tool | Used for | Example question |
|---|---|---|
| `run_sql` (read-only) | history 2024-2025 | "Which branch lost the most money to no-shows in 2025?" |
| `get_forecast` | Jan-Mar 2026 | "Will Deira run out of beds in January?" |
| `predict_risk` | Step 3 models + SHAP reasons | "How risky is a claim sent without pre-approval? Why?" |
| `get_recommendations` | Step 2B savings plan | "What should we fix first and how much will it save?" |

- **Never guesses numbers:** every number comes from a tool, and the SQL it ran is shown under the answer.
- **Safe:** the database is opened read-only, and anything other than one SELECT query is blocked (tested).
- **Free and reliable:** Gemini (free tier) is the main model. Each Gemini model has its own free quota, so the agent chains newest Flash -> Flash-Lite -> older Flash, then Groq or a
  local Ollama model. The newest Gemini Flash model is picked automatically.
- Setup: copy `.env.example` to `.env`, paste your free Gemini key (aistudio.google.com/apikey),
  run `python ask.py --check`, then `python ask.py`.

## Step 6 - Web app (Streamlit)
One app with 5 pages: **Overview** (KPIs, money at risk, filters by year and branch), **Forecast 2026**
(ED visits and bed occupancy with 80% ranges, highest-risk days), **Risk checker** (type in an appointment,
discharge or claim -> risk %, top 3 reasons and a suggested action), **Ask the AI** (chat with the Step 5
agent; the SQL behind every answer is shown) and **About**.

- Same numbers as the Power BI dashboard (tested): 18.6% no-show, 17.9% readmission, 73.4% occupancy, 8.0% rejection.
- On Streamlit Cloud the database is rebuilt on first start from `generate_data.py` (fixed seed = identical data).
- The Gemini key is stored in Streamlit **Secrets**, never in the code.

