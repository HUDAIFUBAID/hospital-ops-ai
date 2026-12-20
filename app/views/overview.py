import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from app import data as d
from app.data import chart_style


st.title("Where are we losing money?")
st.caption("Hospital Ops AI - a 5-branch hospital group in Dubai - synthetic data, Jan 2024 - Dec 2025")

c1, c2 = st.columns([1, 3])
years = c1.multiselect("Year", [2024, 2025], default=[2024, 2025])
names = c2.multiselect("Branch (empty = all 5)", d.branches().branch_name.tolist())
if not years:
    st.info("Pick at least one year.")
    st.stop()
years, names = tuple(sorted(years)), tuple(names)
k = d.kpis(years, names)

m = st.columns(5)
m[0].metric("No-show rate", f"{k['noshow_rate']:.1f}%")
m[1].metric("30-day readmissions", f"{k['readmit_rate']:.1f}%")
m[2].metric("Bed occupancy", f"{k['occupancy']:.1f}%", f"{k['over_capacity_days']} days over capacity",
            delta_color="inverse")
m[3].metric("Claim rejection rate", f"{k['reject_rate']:.1f}%")
total = k["noshow_lost"] + k["readmit_cost"] + k["rejected_aed"]
m[4].metric("Total money at risk", d.aed(total))

left, right = st.columns(2)
with left:
    risk = {"Cost of 30-day readmissions": k["readmit_cost"], "Claims rejected by insurers": k["rejected_aed"],
            "Revenue lost to no-shows": k["noshow_lost"]}
    fig = go.Figure(go.Bar(x=list(risk.values()), y=list(risk.keys()), orientation="h",
                           marker_color=[d.BLUE, d.ORANGE, d.GREEN],
                           text=[d.aed(v) for v in risk.values()], textposition="auto"))
    fig.update_layout(title="Money at risk by problem", xaxis_title="AED", yaxis=dict(autorange="reversed"))
    st.plotly_chart(chart_style(fig), width="stretch")
with right:
    occ = d.occupancy_daily(years, names)
    net = occ.groupby("date")[["patients", "beds"]].sum().reset_index()
    net["occupancy"] = 100 * net.patients / net.beds
    net["7-day average"] = net.occupancy.rolling(7, min_periods=1).mean()
    fig = px.line(net, x="date", y="7-day average", title="Bed occupancy % (7-day average)")
    fig.update_traces(line_color=d.BLUE)
    fig.add_hline(y=100, line_dash="dash", line_color=d.RED, annotation_text="Full")
    st.plotly_chart(chart_style(fig), width="stretch")

left, right = st.columns(2)
with left:
    nb = d.noshow_by_branch(years, names)
    fig = px.bar(nb, x="branch_name", y="revenue_lost", title="Revenue lost to no-shows by branch",
                 text=nb.revenue_lost.map(d.aed), labels={"branch_name": "", "revenue_lost": "AED"})
    fig.update_traces(marker_color=d.BLUE)
    st.plotly_chart(chart_style(fig), width="stretch")
with right:
    rr = d.rejection_reasons(years, names)
    fig = px.bar(rr, x="aed", y="reason", orientation="h", title="Why insurers reject claims",
                 text=rr.aed.map(d.aed), labels={"aed": "AED rejected", "reason": ""})
    fig.update_traces(marker_color=d.ORANGE)
    fig.update_layout(yaxis=dict(autorange="reversed"))
    st.plotly_chart(chart_style(fig), width="stretch")

st.subheader("What to do about it")
st.markdown("""
| # | Action | Value per year |
|---|---|---|
| 1 | Pre-submission checklist for claims (prior approval, documents, coding, 30-day deadline) | **AED 44.8M** |
| 2 | Book a follow-up appointment before every patient leaves hospital | **AED 19.3M** |
| 3 | Send an SMS reminder for every appointment | AED 998K |
| 4 | Call patients 3 days before appointments booked 31+ days ahead | AED 92K |
| 5 | Open surge beds and add ED staff from December to February | Patient safety |

Estimates from comparing groups in the data - test them with a pilot in one branch before rolling out.
""")
