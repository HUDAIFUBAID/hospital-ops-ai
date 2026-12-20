import json
import os

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app import data as d
from app.data import chart_style

st.title("Can we cope with demand? Forecast Jan - Mar 2026")
st.caption("Poisson regression per branch per day (growth, month, weekday, Ramadan). "
           "Tested on Oct-Dec 2025 before use.")

bt = json.load(open(os.path.join(d.FORECAST, "backtest_results.json")))
c = st.columns(3)
c[0].metric("ED forecast error (backtest)", f"{bt['ed_visits']['mape_network_day_model']:.1%}",
            f"baseline {bt['ed_visits']['mape_network_day_naive']:.1%}", delta_color="off", delta_arrow="off")
c[1].metric("Beds forecast error (backtest)", f"{bt['beds_occupied']['mape_network_day_model']:.1%}",
            f"baseline {bt['beds_occupied']['mape_network_day_naive']:.1%}", delta_color="off", delta_arrow="off")
c[2].metric("80% range really covered", f"{bt['ed_visits']['interval_coverage_80']:.0%}")

f, h = d.forecast_daily(), d.history_daily()
choice = st.selectbox("Branch", ["All branches"] + d.branches().branch_name.tolist())
if choice != "All branches":
    f, h = f[f.branch_name == choice], h[h.branch_name == choice]

fd = f.groupby("date").agg(ed=("ed_visits_forecast", "sum"), lo=("ed_visits_low", "sum"),
                           hi=("ed_visits_high", "sum"), occ=("beds_occupied_forecast", "sum"),
                           occ_hi=("beds_occupied_high", "sum"), occ_lo=("beds_occupied_low", "sum"),
                           beds=("total_beds", "sum"), p=("prob_over_capacity", "sum")).reset_index()
hd = h[h.date >= "2025-07-01"].groupby("date").agg(ed=("ed_visits", "sum"), occ=("beds_occupied", "sum"),
                                                   beds=("total_beds", "sum")).reset_index()

k = st.columns(4)
k[0].metric("ED visits / day (forecast)", f"{fd.ed.mean():.0f}")
k[1].metric("Peak month occupancy", f"{(100 * fd.groupby(fd.date.dt.month).occ.sum() / fd.groupby(fd.date.dt.month).beds.sum()).max():.1f}%")
k[2].metric("Expected over-capacity branch-days", f"{f.prob_over_capacity.sum():.0f}")
jan25 = d.history_daily()
jan25 = jan25[(jan25.date >= "2025-01-01") & (jan25.date <= "2025-03-31")]
if choice != "All branches":
    jan25 = jan25[jan25.branch_name == choice]
k[3].metric("Same period last year (actual)", f"{int((jan25.beds_occupied > jan25.total_beds).sum())} days over")


def band_chart(title, hist_x, hist_y, x, y, lo, hi, yaxis, ref=None):
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=list(x) + list(x)[::-1], y=list(hi) + list(lo)[::-1], fill="toself",
                             fillcolor="rgba(31,95,208,0.15)", line=dict(width=0), name="80% range",
                             hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=hist_x, y=hist_y, name="Actual (7-day avg)", line=dict(color="#222", width=1.5)))
    fig.add_trace(go.Scatter(x=x, y=y, name="Forecast (7-day avg)", line=dict(color=d.BLUE, width=2.5)))
    if ref:
        fig.add_hline(y=ref, line_dash="dash", line_color=d.RED, annotation_text="100% = full")
    fig.update_layout(title=title, yaxis_title=yaxis)
    return chart_style(fig, 380)


r = lambda s: s.rolling(7, min_periods=1).mean()  # noqa: E731
st.plotly_chart(band_chart("Emergency department visits per day", hd.date, r(hd.ed), fd.date, r(fd.ed),
                           r(fd.lo), r(fd.hi), "visits / day"), width="stretch")
st.plotly_chart(band_chart("Bed occupancy %", hd.date, r(100 * hd.occ / hd.beds), fd.date,
                           r(100 * fd.occ / fd.beds), r(100 * fd.occ_lo / fd.beds), r(100 * fd.occ_hi / fd.beds),
                           "% of beds", ref=100), width="stretch")

st.subheader("Highest-risk days")
top = f.sort_values("prob_over_capacity", ascending=False).head(10)
st.dataframe(pd.DataFrame({
    "Date": top.date.dt.strftime("%a %d %b %Y"), "Branch": top.branch_name,
    "Forecast occupancy": top.occupancy_pct_forecast.map("{:.1f}%".format),
    "Chance of going over 100%": top.prob_over_capacity.map("{:.0%}".format),
    "ED visits expected": top.ed_visits_forecast.round(0).astype(int)}), hide_index=True,
    width="stretch")
st.info("**Plan:** agree surge beds and extra Friday/Saturday ED shifts before January. During Ramadan "
        "(expected 18 Feb - 19 Mar) move ED staff to evening shifts - arrivals peak after iftar.")
