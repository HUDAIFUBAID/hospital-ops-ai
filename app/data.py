"""
Step 6 - Data for the Streamlit app.

On Streamlit Cloud the database is not in GitHub (too big), so the first time
the app starts it rebuilds it from generate_data.py (fixed seed = the same
numbers every time, ~15 seconds). Every query result is cached.
"""
import os
import subprocess
import sys

import duckdb
import pandas as pd
import streamlit as st

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(ROOT, "data", "hospital.duckdb")
FORECAST = os.path.join(ROOT, "outputs", "forecast")

BLUE, ORANGE, GREEN, RED, GREY = "#1f5fd0", "#f47230", "#00a37a", "#dc3c3d", "#8a94a6"
BRANCH_COLORS = {"Deira": "#1f5fd0", "Bur Dubai": "#f47230", "Al Barsha": "#00a37a",
                 "Dubai Marina": "#7b5be2", "Al Qusais": "#dc3c3d"}


@st.cache_resource(show_spinner="First start: building the hospital database (about 15 seconds)...")
def ensure_database() -> str:
    if not os.path.exists(DB_PATH):
        for script in ["generate_data.py", "load_to_duckdb.py"]:
            subprocess.run([sys.executable, script], cwd=ROOT, check=True, capture_output=True)
    return DB_PATH


def query(sql: str, params=None) -> pd.DataFrame:
    ensure_database()
    con = duckdb.connect(DB_PATH, read_only=True)
    try:
        return con.execute(sql, params or []).df()
    finally:
        con.close()


def _where(years, branches, date_col, alias=""):
    a = f"{alias}." if alias else ""
    parts = [f"YEAR({a}{date_col}) IN ({','.join(str(int(y)) for y in years)})"]
    if branches:
        names = ",".join("'" + b.replace("'", "''") + "'" for b in branches)
        parts.append(f"{a}branch_id IN (SELECT branch_id FROM branches WHERE branch_name IN ({names}))")
    return " AND ".join(parts)


@st.cache_data(show_spinner=False)
def branches() -> pd.DataFrame:
    return query("SELECT branch_id, branch_name, total_beds FROM branches ORDER BY branch_id")


@st.cache_data(show_spinner=False)
def kpis(years: tuple, branch_names: tuple) -> dict:
    w_appt = _where(years, branch_names, "appointment_datetime")
    w_clm = _where(years, branch_names, "service_date")
    w_adm = _where(years, branch_names, "discharge_datetime", "o")
    noshow = query(f"""
        SELECT 100.0 * AVG(CASE WHEN status = 'No-Show' THEN 1 ELSE 0 END) AS rate,
               SUM(CASE WHEN status = 'No-Show' THEN consultation_fee_aed ELSE 0 END) AS lost
        FROM appointments WHERE status <> 'Cancelled' AND {w_appt}""").iloc[0]
    readmit = query(f"""
        WITH o AS (SELECT *, LEAD(admit_datetime) OVER (PARTITION BY patient_id
                          ORDER BY admit_datetime, admission_id) AS next_admit FROM admissions)
        SELECT 100.0 * AVG(CASE WHEN next_admit IS NOT NULL
                                 AND next_admit <= discharge_datetime + INTERVAL 30 DAY THEN 1 ELSE 0 END) AS rate
        FROM o WHERE discharge_datetime < TIMESTAMP '2025-12-01' AND {w_adm}""").iloc[0]
    claims = query(f"""
        SELECT 100.0 * AVG(CASE WHEN claim_status = 'Rejected' THEN 1 ELSE 0 END) AS rate,
               SUM(CASE WHEN claim_status = 'Rejected' THEN claim_amount_aed ELSE 0 END) AS rejected
        FROM claims WHERE {w_clm}""").iloc[0]
    readmit_cost = query(f"""
        WITH a AS (SELECT admission_id, admit_datetime, branch_id,
                          LAG(discharge_datetime) OVER (PARTITION BY patient_id
                              ORDER BY admit_datetime, admission_id) AS prev_discharge FROM admissions)
        SELECT COALESCE(SUM(c.claim_amount_aed), 0) AS aed
        FROM a JOIN claims c ON c.encounter_id = a.admission_id
        WHERE a.prev_discharge IS NOT NULL AND a.admit_datetime <= a.prev_discharge + INTERVAL 30 DAY
          AND {_where(years, branch_names, "admit_datetime", "a")}""").iloc[0]
    occ = occupancy_daily(years, branch_names)
    return {
        "noshow_rate": float(noshow.rate), "noshow_lost": float(noshow.lost),
        "readmit_rate": float(readmit.rate), "readmit_cost": float(readmit_cost.aed),
        "reject_rate": float(claims.rate), "rejected_aed": float(claims.rejected),
        "occupancy": float(100 * occ.patients.sum() / occ.beds.sum()) if len(occ) else 0.0,
        "over_capacity_days": int((occ.patients > occ.beds).sum()) if len(occ) else 0,
    }


@st.cache_data(show_spinner=False)
def occupancy_daily(years: tuple, branch_names: tuple) -> pd.DataFrame:
    h = pd.read_csv(os.path.join(FORECAST, "history_daily_by_branch.csv"), parse_dates=["date"])
    h = h[h.date.dt.year.isin(years)]
    if branch_names:
        h = h[h.branch_name.isin(branch_names)]
    return h.rename(columns={"beds_occupied": "patients", "total_beds": "beds"})


@st.cache_data(show_spinner=False)
def monthly_trends(years: tuple, branch_names: tuple) -> pd.DataFrame:
    return query(f"""
        SELECT DATE_TRUNC('month', appointment_datetime)::DATE AS month,
               100.0 * AVG(CASE WHEN status = 'No-Show' THEN 1 ELSE 0 END) AS no_show_rate
        FROM appointments WHERE status <> 'Cancelled' AND {_where(years, branch_names, 'appointment_datetime')}
        GROUP BY 1 ORDER BY 1""")


@st.cache_data(show_spinner=False)
def noshow_by_branch(years: tuple, branch_names: tuple) -> pd.DataFrame:
    return query(f"""
        SELECT b.branch_name,
               100.0 * AVG(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END) AS no_show_rate,
               SUM(CASE WHEN a.status = 'No-Show' THEN a.consultation_fee_aed ELSE 0 END) AS revenue_lost
        FROM appointments a JOIN branches b USING (branch_id)
        WHERE a.status <> 'Cancelled' AND {_where(years, branch_names, 'appointment_datetime', 'a')}
        GROUP BY 1 ORDER BY revenue_lost DESC""")


@st.cache_data(show_spinner=False)
def rejection_reasons(years: tuple, branch_names: tuple) -> pd.DataFrame:
    return query(f"""
        SELECT rejection_reason AS reason, COUNT(*) AS claims, SUM(claim_amount_aed) AS aed
        FROM claims WHERE claim_status = 'Rejected' AND {_where(years, branch_names, 'service_date')}
        GROUP BY 1 ORDER BY aed DESC""")


@st.cache_data(show_spinner=False)
def forecast_daily() -> pd.DataFrame:
    return pd.read_csv(os.path.join(FORECAST, "forecast_daily_by_branch.csv"), parse_dates=["date"])


@st.cache_data(show_spinner=False)
def history_daily() -> pd.DataFrame:
    return pd.read_csv(os.path.join(FORECAST, "history_daily_by_branch.csv"), parse_dates=["date"])


def aed(x: float) -> str:
    x = float(x)
    if abs(x) >= 1e6:
        return f"AED {x / 1e6:,.1f}M"
    if abs(x) >= 1e3:
        return f"AED {x / 1e3:,.0f}K"
    return f"AED {x:,.0f}"


def chart_style(fig, h=340):
    fig.update_layout(height=h, margin=dict(l=10, r=10, t=40, b=10), plot_bgcolor="white",
                      paper_bgcolor="white", font=dict(size=12), title_font=dict(size=15),
                      legend=dict(orientation="h", y=-0.2))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#eef1f6")
    return fig
