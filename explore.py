"""
STEP 2 - Explore the data: answer business questions with SQL + Python
=====================================================================
1. Runs every .sql file in the sql/ folder against data/hospital.duckdb
2. Prints the answer and saves it as CSV in outputs/tables/
3. Draws charts into outputs/charts/
4. Writes the key numbers to outputs/findings.md

Run:  python explore.py
"""

from pathlib import Path

import duckdb
import matplotlib
import matplotlib.pyplot as plt
import pandas as pd

matplotlib.use("Agg")  # save charts to files, no pop-up windows

SQL_DIR = Path("sql")
TABLES = Path("outputs/tables")
CHARTS = Path("outputs/charts")
TABLES.mkdir(parents=True, exist_ok=True)
CHARTS.mkdir(parents=True, exist_ok=True)

# Chart style: one blue for data, gray text, light grid (easy to read, colorblind-safe)
BLUE, INK, INK2, GRID, RED = "#257de0", "#191919", "#666666", "#e6e6e6", "#dc3c3d"
plt.rcParams.update({
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK2, "axes.edgecolor": GRID,
    "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "figure.dpi": 120, "savefig.bbox": "tight",
})

con = duckdb.connect("data/hospital.duckdb", read_only=True)
results = {}
for f in sorted(SQL_DIR.glob("*.sql")):
    df = con.execute(f.read_text()).df()
    results[f.stem] = df
    df.to_csv(TABLES / f"{f.stem}.csv", index=False)
    if f.stem != "04b_daily_occupancy":            # too long to print
        print(f"\n=== {f.stem} ===")
        print(df.to_string(index=False))
con.close()


def aed(x):
    return f"AED {x / 1e6:.1f}M" if x >= 1e6 else f"AED {x / 1e3:,.0f}K"


def hbar(ax, labels, values, fmt):
    """Horizontal bars, biggest on top, value written at the end of each bar."""
    ax.barh(labels, values, color=BLUE, height=0.6)
    ax.invert_yaxis()
    ax.grid(axis="y", visible=False)
    for y, v in enumerate(values):
        ax.text(v, y, "  " + fmt(v), va="center", fontsize=9, color=INK)
    ax.set_xlim(0, max(values) * 1.25)


# ---- Chart 1: money at risk (the headline)
d = results["08_money_at_risk"]
fig, ax = plt.subplots(figsize=(8, 2.6))
hbar(ax, d["problem"], d["aed"], aed)
ax.set_xticks([])
ax.set_title("Money at risk, 2024-2025 (5 branches)", loc="left", fontweight="bold")
fig.savefig(CHARTS / "01_money_at_risk.png"); plt.close(fig)

# ---- Chart 2: no-show revenue lost by branch
d = results["01_noshow_by_branch"]
fig, ax = plt.subplots(figsize=(8, 3))
hbar(ax, d["branch_name"], d["revenue_lost_aed"], aed)
ax.set_xticks([])
ax.set_title("Revenue lost to no-shows, by branch", loc="left", fontweight="bold")
fig.savefig(CHARTS / "02_noshow_revenue_by_branch.png"); plt.close(fig)

# ---- Chart 3: what drives no-shows (one small chart per factor, same scale)
d = results["02_noshow_drivers"]
factors = ["Booking lead time", "SMS reminder", "Ramadan", "Patient age", "Time of day", "Insurance plan"]
fig, axes = plt.subplots(3, 2, figsize=(10, 8.5))
top = d["no_show_rate_pct"].max() * 1.3
for ax, fac in zip(axes.flat, factors):
    sub = d[d["factor"] == fac]
    labels = sub["level"].str.replace(r"^\d\) ", "", regex=True)
    ax.barh(labels, sub["no_show_rate_pct"], color=BLUE, height=0.6)
    ax.invert_yaxis(); ax.grid(axis="y", visible=False); ax.set_xlim(0, top); ax.set_xticks([])
    for y, v in enumerate(sub["no_show_rate_pct"]):
        ax.text(v, y, f"  {v:.1f}%", va="center", fontsize=9)
    ax.set_title(fac, loc="left", fontsize=10, fontweight="bold")
fig.suptitle("No-show rate by factor", x=0.02, ha="left", fontweight="bold", fontsize=12)
fig.tight_layout(); fig.savefig(CHARTS / "03_noshow_drivers.png"); plt.close(fig)

# ---- Chart 4: readmission rate by department
d = results["03_readmissions"]
dep = d[d["factor"] == "Department"]
fig, ax = plt.subplots(figsize=(8, 3.2))
hbar(ax, dep["level"], dep["readmission_rate_pct"], lambda v: f"{v:.1f}%")
ax.set_xticks([])
ax.set_title("30-day readmission rate, by department", loc="left", fontweight="bold")
fig.savefig(CHARTS / "04_readmission_by_department.png"); plt.close(fig)

# ---- Chart 5: daily bed occupancy with the 100% capacity line
d = results["04b_daily_occupancy"]
d["date"] = pd.to_datetime(d["date"])
d["rolling_7d"] = d["occupancy_pct"].rolling(7, center=True).mean()
fig, ax = plt.subplots(figsize=(10, 3.5))
ax.plot(d["date"], d["rolling_7d"], color=BLUE, linewidth=2)
ax.axhline(100, color=RED, linewidth=1, linestyle="--")
ax.text(d["date"].iloc[5], 101.5, "100% = every bed full", color=INK2, fontsize=9)
ax.set_ylabel("Beds occupied (%)")
ax.set_title("Network bed occupancy (7-day average)", loc="left", fontweight="bold")
fig.savefig(CHARTS / "05_bed_occupancy_trend.png"); plt.close(fig)

# ---- Chart 6: ED visits per day, by month
d = results["05_ed_monthly"]
fig, ax = plt.subplots(figsize=(10, 3.3))
ax.plot(pd.to_datetime(d["month"]), d["avg_visits_per_day"], color=BLUE, linewidth=2, marker="o", markersize=5)
ax.set_ylabel("Visits per day")
ax.set_title("Emergency department visits per day (all branches)", loc="left", fontweight="bold")
fig.savefig(CHARTS / "06_ed_visits_monthly.png"); plt.close(fig)

# ---- Chart 7: rejected claim value by reason
d = results["07_rejection_reasons"]
fig, ax = plt.subplots(figsize=(8, 3))
hbar(ax, d["rejection_reason"], d["rejected_aed"], aed)
ax.set_xticks([])
ax.set_title("Rejected claim value, by reason", loc="left", fontweight="bold")
fig.savefig(CHARTS / "07_rejection_reasons.png"); plt.close(fig)

# ---- Findings (numbers come straight from the query results)
m = results["08_money_at_risk"]
b = results["01_noshow_by_branch"]
drv = results["02_noshow_drivers"].set_index(["factor", "level"])["no_show_rate_pct"]
rd = results["03_readmissions"].set_index(["factor", "level"])["readmission_rate_pct"]
occ = results["04_bed_occupancy"]
rr = results["07_rejection_reasons"]
ed = results["05_ed_monthly"]
ed["m"] = pd.to_datetime(ed["month"]).dt.month

lines = [
    "# Step 2 findings (synthetic data, 2024-2025)",
    "",
    f"**Total money at risk: {aed(m['aed'].sum())}**",
    *[f"- {r.problem}: {aed(r.aed)}" for r in m.itertuples()],
    "",
    "## No-shows",
    f"- Overall no-show rate: {100 * b['no_shows'].sum() / b['appointments'].sum():.1f}%",
    f"- Biggest loss: {b.iloc[0]['branch_name']} ({aed(b.iloc[0]['revenue_lost_aed'])})",
    f"- SMS reminder: {drv[('SMS reminder', 'Sent')]}% with vs {drv[('SMS reminder', 'Not sent')]}% without",
    f"- Booked 31+ days ahead: {drv[('Booking lead time', '5) 31+ days')]}% vs 0-2 days: {drv[('Booking lead time', '1) 0-2 days')]}%",
    f"- Ramadan: {drv[('Ramadan', 'Ramadan')]}% vs rest of year {drv[('Ramadan', 'Rest of year')]}%",
    "",
    "## Readmissions",
    f"- Follow-up booked at discharge: {rd[('Follow-up booked at discharge', 'Yes')]}% readmitted "
    f"vs {rd[('Follow-up booked at discharge', 'No')]}% without",
    "",
    "## Beds and emergency department",
    f"- Average occupancy {occ['avg_occupancy_pct'].min()}-{occ['avg_occupancy_pct'].max()}% across branches",
    f"- Days over capacity (all branches combined): {int(occ['days_over_capacity'].sum())}",
    f"- ED visits/day: {ed[ed['m'].isin([12, 1, 2])]['avg_visits_per_day'].mean():.0f} in Dec-Feb "
    f"vs {ed[ed['m'].isin([7, 8])]['avg_visits_per_day'].mean():.0f} in Jul-Aug",
    "",
    "## Claims",
    f"- Top rejection reason: {rr.iloc[0]['rejection_reason']} ({aed(rr.iloc[0]['rejected_aed'])}, "
    f"{rr.iloc[0]['share_of_rejections_pct']}% of rejections)",
]
Path("outputs/findings.md").write_text("\n".join(lines), encoding="utf-8")
print("\n" + "\n".join(lines))
print(f"\nSaved {len(results)} tables to {TABLES}/ and 7 charts to {CHARTS}/")
