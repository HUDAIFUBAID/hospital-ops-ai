"""
Step 5 - The tools the AI agent can use.

The language model never sees the database directly. It can only call these
5 functions, and each one is safe:

  get_database_schema   -> table and column names (so it can write correct SQL)
  run_sql               -> runs ONE read-only SELECT query (max 200 rows back)
  get_forecast          -> reads the Step 4 forecast (ED visits, beds, Jan-Mar 2026)
  predict_risk          -> uses the Step 3 models: risk score + top 3 reasons
  get_recommendations   -> the Step 2B findings and recommendations (AED values)
"""
import json
import os
import re

import duckdb
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "hospital.duckdb")
FORECAST_CSV = os.path.join(ROOT, "outputs", "forecast", "forecast_daily_by_branch.csv")
MAX_ROWS = 200

SCHEMA_NOTES = """
Notes (synthetic data for a fictional hospital group, 5 branches in Dubai, 1 Jan 2024 - 31 Dec 2025):
- branches: B01 Deira (120 beds), B02 Bur Dubai (90), B03 Al Barsha (150), B04 Dubai Marina (80), B05 Al Qusais (100).
  Join branch_id to branches to show branch_name.
- appointments.status is 'Attended', 'No-Show' or 'Cancelled'. No-show rate = No-Show / (Attended + No-Show)
  (cancelled appointments are left out). Revenue lost to a no-show = consultation_fee_aed.
- A 30-day readmission = the same patient's NEXT admission starts within 30 days of discharge_datetime
  (use LEAD(admit_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id)).
- claims.claim_status is 'Approved', 'Partially Approved' or 'Rejected'. Rejected value = claim_amount_aed
  where claim_status = 'Rejected'. Rejection rate = rejected claims / all claims. Use service_date for the period.
- ed_visits: one row per emergency arrival; triage_level 1 = most urgent, 5 = least; wait_minutes = time to doctor.
- Bed occupancy for a day = admissions with admit_datetime::DATE <= day AND discharge_datetime::DATE > day,
  divided by branches.total_beds.
- Ramadan: 2024-03-11..2024-04-09 and 2025-03-01..2025-03-29. UAE weekend = Saturday-Sunday.
- SQL dialect is DuckDB (DATE_TRUNC('month', d), YEAR(d), MONTH(d), STRFTIME, INTERVAL 30 DAY all work).
"""

_BLOCKED = re.compile(
    r"\b(insert|update|delete|drop|alter|create|truncate|attach|detach|copy|export|import|"
    r"install|load|pragma|set|call|checkpoint|vacuum|grant|revoke)\b", re.IGNORECASE)


def _connect():
    return duckdb.connect(DB_PATH, read_only=True)


def _clean(v):
    if isinstance(v, float):
        return round(v, 4)
    if hasattr(v, "isoformat"):
        return v.isoformat()
    if hasattr(v, "item"):
        return v.item()
    return v


# ------------------------------------------------------------------ tools
def get_database_schema() -> dict:
    con = _connect()
    tables = {}
    for (t,) in con.execute("SELECT table_name FROM information_schema.tables ORDER BY table_name").fetchall():
        cols = con.execute(f"DESCRIBE {t}").fetchall()
        n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        tables[t] = {"rows": n, "columns": {c[0]: c[1] for c in cols}}
    con.close()
    return {"tables": tables, "notes": SCHEMA_NOTES.strip()}


def check_sql(query: str):
    """Return an error message if the query is not a single read-only SELECT, else None."""
    q = query.strip().rstrip(";").strip()
    if not q:
        return "Empty query."
    if ";" in q:
        return "Only one SQL statement is allowed."
    if not re.match(r"^(select|with)\b", q, re.IGNORECASE):
        return "Only SELECT (or WITH ... SELECT) queries are allowed."
    # look for blocked words outside of string literals
    if _BLOCKED.search(re.sub(r"'[^']*'", "''", q)):
        return "This query contains a command that is not allowed (read-only access)."
    return None


def run_sql(query: str) -> dict:
    err = check_sql(query)
    if err:
        return {"error": err}
    con = _connect()
    try:
        cur = con.execute(query.strip().rstrip(";"))
        cols = [d[0] for d in cur.description]
        rows = cur.fetchmany(MAX_ROWS + 1)
    except Exception as e:  # duckdb error -> give it back so the model can fix its SQL
        return {"error": f"SQL error: {str(e).splitlines()[0][:300]}"}
    finally:
        con.close()
    truncated = len(rows) > MAX_ROWS
    rows = [[_clean(v) for v in r] for r in rows[:MAX_ROWS]]
    return {"columns": cols, "rows": rows, "row_count": len(rows), "truncated": truncated}


def get_forecast(branch: str = "all", start_date: str = "2026-01-01", end_date: str = "2026-03-31") -> dict:
    f = pd.read_csv(FORECAST_CSV, parse_dates=["date"])
    f = f[(f.date >= start_date) & (f.date <= end_date)]
    if branch and branch.lower() not in ("all", "network", "all branches"):
        key = branch.lower().strip()
        f = f[(f.branch_name.str.lower() == key) | (f.branch_id.str.lower() == key)]
        if f.empty:
            return {"error": f"Unknown branch '{branch}'. Use one of: Deira, Bur Dubai, Al Barsha, "
                             f"Dubai Marina, Al Qusais, or 'all'."}
    if f.empty:
        return {"error": "No forecast for these dates. The forecast covers 2026-01-01 to 2026-03-31."}
    days = f.date.nunique()
    by_branch = (f.groupby("branch_name")
                 .agg(ed_visits_per_day=("ed_visits_forecast", "mean"),
                      avg_occupancy_pct=("occupancy_pct_forecast", "mean"),
                      peak_occupancy_pct=("occupancy_pct_forecast", "max"),
                      expected_over_capacity_days=("prob_over_capacity", "sum"),
                      days_over_capacity_possible=("risk_level", lambda s: int(s.str.startswith("Over").sum())))
                 .round(1).reset_index())
    top = f.sort_values("prob_over_capacity", ascending=False).head(5)
    scope = "all 5 branches" if f.branch_id.nunique() == 5 else ", ".join(sorted(f.branch_name.unique()))
    return {
        "scope": scope,
        "period": f"{f.date.min().date()} to {f.date.max().date()} ({days} days)",
        "ed_visits_per_day": round(f.ed_visits_forecast.sum() / days, 1),
        "ed_visits_per_day_80pct_range": [round(f.ed_visits_low.sum() / days, 1),
                                          round(f.ed_visits_high.sum() / days, 1)],
        "avg_occupancy_pct": round(100 * f.beds_occupied_forecast.sum() / f.total_beds.sum(), 1),
        "expected_over_capacity_branch_days": round(float(f.prob_over_capacity.sum()), 1),
        "by_branch": by_branch.to_dict("records"),
        "highest_risk_days": [{"date": str(r.date.date()), "branch": r.branch_name,
                               "occupancy_pct": r.occupancy_pct_forecast,
                               "chance_over_capacity": r.prob_over_capacity} for r in top.itertuples()],
        "how_made": "Poisson regression (trend, month, weekday, Ramadan). Backtest Oct-Dec 2025: "
                    "5.5% error for ED visits/day, 4.9% for beds occupied (network level).",
    }


def predict_risk(model: str, case: dict | None = None) -> dict:
    from ml.predict import DEFAULTS, predict
    model = (model or "").strip().lower().replace("-", "_").replace(" ", "_")
    alias = {"noshow": "no_show", "no_shows": "no_show", "readmit": "readmission", "readmissions": "readmission",
             "claim": "claim_rejection", "claims": "claim_rejection", "claim_rejections": "claim_rejection"}
    model = alias.get(model, model)
    if model not in DEFAULTS:
        return {"error": "model must be 'no_show', 'readmission' or 'claim_rejection'"}
    case = case or {}
    unknown = [k for k in case if k not in DEFAULTS[model]]
    case = {k: v for k, v in case.items() if k in DEFAULTS[model]}
    out = predict(model, [case])[0]
    out["fields_used"] = case
    out["fields_filled_with_typical_values"] = [k for k in DEFAULTS[model] if k not in case]
    if unknown:
        out["ignored_unknown_fields"] = unknown
    out["valid_fields"] = list(DEFAULTS[model])
    return out


def get_recommendations() -> dict:
    def read(p):
        p = os.path.join(ROOT, p)
        return open(p, encoding="utf-8").read() if os.path.exists(p) else ""
    return {"findings": read("outputs/findings.md"),
            "recommendations": read("outputs/recommendations.md")[:6000],
            "ml_results": read("outputs/ml/model_report.md")[:3000]}


# ------------------------------------------------------------------ for the LLM
TOOLS = {
    "get_database_schema": get_database_schema,
    "run_sql": run_sql,
    "get_forecast": get_forecast,
    "predict_risk": predict_risk,
    "get_recommendations": get_recommendations,
}

TOOL_SPECS = [
    {"type": "function", "function": {
        "name": "get_database_schema",
        "description": "List all tables, their columns and row counts, plus notes on how to calculate "
                       "no-show rate, readmissions, rejections and bed occupancy. Call this before writing SQL.",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "run_sql",
        "description": "Run ONE read-only DuckDB SELECT query on the hospital database (2024-2025 history). "
                       f"Returns at most {MAX_ROWS} rows - aggregate with GROUP BY instead of listing raw rows.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "A single SELECT or WITH ... SELECT query."}},
            "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "get_forecast",
        "description": "Forecast for 1 Jan - 31 Mar 2026: ED visits per day, bed occupancy %, chance of going "
                       "over bed capacity, by branch. Use for any question about the future.",
        "parameters": {"type": "object", "properties": {
            "branch": {"type": "string", "description": "Deira, Bur Dubai, Al Barsha, Dubai Marina, Al Qusais, or 'all'."},
            "start_date": {"type": "string", "description": "YYYY-MM-DD, from 2026-01-01"},
            "end_date": {"type": "string", "description": "YYYY-MM-DD, up to 2026-03-31"}}}}},
    {"type": "function", "function": {
        "name": "predict_risk",
        "description": "Risk score (0-1) and the top 3 reasons (SHAP) for one case. model = 'no_show' "
                       "(appointment), 'readmission' (patient at discharge) or 'claim_rejection' (claim before "
                       "sending). Pass only the fields you know; others get typical values. "
                       "no_show fields: lead_time_days, sms_reminder_sent (0/1), prev_noshows, prev_appointments, "
                       "age, insurance_plan (Basic/Enhanced/Premium), specialty, visit_type, appt_hour, is_ramadan. "
                       "readmission fields: age, department, diagnosis_group, admission_type, length_of_stay_days, "
                       "followup_booked (0/1), has_diabetes, has_hypertension, has_heart_disease, prev_admissions. "
                       "claim_rejection fields: insurer (Insurer A-E), preauth_required, preauth_obtained, "
                       "documents_complete, coding_mismatch_flag (all 0/1), days_to_submit, claim_amount_aed, "
                       "encounter_type (Outpatient/Inpatient).",
        "parameters": {"type": "object", "properties": {
            "model": {"type": "string", "enum": ["no_show", "readmission", "claim_rejection"]},
            "case": {"type": "object", "description": "Field name -> value for the case."}},
            "required": ["model"]}}},
    {"type": "function", "function": {
        "name": "get_recommendations",
        "description": "Key findings, the 5 recommendations with AED value per year, and ML model results. "
                       "Use for 'what should we do', 'how much can we save', 'summary' questions.",
        "parameters": {"type": "object", "properties": {}}}},
]


def call_tool(name: str, arguments) -> str:
    """Run a tool by name; always returns a JSON string (errors included, never raises)."""
    if name not in TOOLS:
        return json.dumps({"error": f"Unknown tool '{name}'."})
    try:
        args = json.loads(arguments) if isinstance(arguments, str) else (arguments or {})
        if not isinstance(args, dict):
            args = {}
        result = TOOLS[name](**args)
    except TypeError as e:
        result = {"error": f"Wrong arguments for {name}: {e}"}
    except Exception as e:
        result = {"error": f"{type(e).__name__}: {e}"}
    return json.dumps(result, default=str)[:20000]
