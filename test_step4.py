"""
Step 4 test: is the forecast built on the right numbers, honest (no future
data), better than a simple baseline, and sensible?

Run after:  python forecast.py
Then:       python test_step4.py
"""
import json
import os

import duckdb
import numpy as np
import pandas as pd

import forecast as fc

OUT = "outputs/forecast"
passed, failed = 0, 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}  {detail}")


print("\n[1] Files saved")
for f in ["forecast_daily_by_branch.csv", "forecast_weekly_network.csv", "history_daily_by_branch.csv",
          "backtest_results.json", "forecast_report.md", "01_backtest_ed.png", "02_ed_forecast.png",
          "03_bed_occupancy_forecast.png"]:
    check(f"{OUT}/{f} exists", os.path.exists(f"{OUT}/{f}"))
fut = pd.read_csv(f"{OUT}/forecast_daily_by_branch.csv", parse_dates=["date"])
hist = pd.read_csv(f"{OUT}/history_daily_by_branch.csv", parse_dates=["date"])
res = json.load(open(f"{OUT}/backtest_results.json"))

print("\n[2] History matches the database and the Step 2 SQL")
con = duckdb.connect("data/hospital.duckdb", read_only=True)
ed_db = con.execute("""SELECT COUNT(*) FROM ed_visits
                       WHERE arrival_datetime::DATE BETWEEN DATE '2024-01-15' AND DATE '2025-12-31'""").fetchone()[0]
occ_sql = con.execute(open("sql/04b_daily_occupancy.sql").read()).df()
con.close()
check("ED visits in history = ED visits in database", int(hist.ed_visits.sum()) == ed_db,
      f"{int(hist.ed_visits.sum())} vs {ed_db}")
net = hist.groupby("date").beds_occupied.sum().reset_index()
occ_sql["date"] = pd.to_datetime(occ_sql["date"])
m = net.merge(occ_sql, on="date")
check("patients in beds = sql/04b_daily_occupancy.sql for every day",
      len(m) == len(net) and (m.beds_occupied == m.patients_in_beds).all())
check("5 branches x every day from 15 Jan 2024 to 31 Dec 2025",
      len(hist) == 5 * len(pd.date_range("2024-01-15", "2025-12-31")))

print("\n[3] No peeking into the future (backtest uses only data before 1 Oct 2025)")
h, _ = fc.load_history()
h = fc.add_calendar(h)
_, bt_real = fc.backtest(h, "ed_visits")
h_fake = h.copy()
h_fake.loc[h_fake.date >= fc.BACKTEST_START, "ed_visits"] = 9999   # scramble the answers
_, bt_fake = fc.backtest(h_fake, "ed_visits")
check("forecast for Oct-Dec 2025 is identical even if Oct-Dec actuals are scrambled",
      np.allclose(bt_real.forecast.to_numpy(), bt_fake.forecast.to_numpy()))

print("\n[4] Better than the simple baseline ('same weekday last year')")
for t in ["ed_visits", "beds_occupied"]:
    r = res[t]
    check(f"{t}: model beats baseline, whole network per day",
          r["mape_network_day_model"] < r["mape_network_day_naive"],
          f"{r['mape_network_day_model']} vs {r['mape_network_day_naive']}")
    check(f"{t}: model beats baseline, each branch per day",
          r["mape_branch_day_model"] < r["mape_branch_day_naive"])
    check(f"{t}: network error under 8%", r["mape_network_day_model"] < 0.08, f"got {r['mape_network_day_model']}")
    check(f"{t}: the '80% range' really covers 70-90% of days", 0.70 <= r["interval_coverage_80"] <= 0.90,
          f"got {r['interval_coverage_80']}")

print("\n[5] Forecast table is complete and consistent")
check("450 rows = 5 branches x 90 days (1 Jan - 31 Mar 2026)",
      len(fut) == 450 and fut.date.min() == pd.Timestamp("2026-01-01") and fut.date.max() == pd.Timestamp("2026-03-31"))
check("no missing values", not fut.drop(columns=[]).isna().any().any())
check("low <= forecast <= high for ED and beds",
      ((fut.ed_visits_low <= fut.ed_visits_forecast) & (fut.ed_visits_forecast <= fut.ed_visits_high)
       & (fut.beds_occupied_low <= fut.beds_occupied_forecast)
       & (fut.beds_occupied_forecast <= fut.beds_occupied_high)).all())
check("occupancy % = beds forecast / total beds",
      np.allclose(fut.occupancy_pct_forecast, 100 * fut.beds_occupied_forecast / fut.total_beds, atol=0.15))
check("chance of over capacity is between 0 and 1", fut.prob_over_capacity.between(0, 1).all())
check("Ramadan 2026 flagged for 30 days (18 Feb - 19 Mar)", fut[fut.branch_id == "B01"].is_ramadan.sum() == 30)

print("\n[6] Common sense")
jan = fut[fut.date.dt.month == 1].ed_visits_forecast.sum() / 31
mar = fut[fut.date.dt.month == 3].ed_visits_forecast.sum() / 31
check("January (flu season) busier than March", jan > 1.15 * mar, f"{jan:.0f} vs {mar:.0f}")
jan25 = hist[(hist.date >= "2025-01-01") & (hist.date <= "2025-01-31")].ed_visits.sum() / 31
check("Jan 2026 ED forecast is 0-15% above Jan 2025 actual (growth)", 1.0 <= jan / jan25 <= 1.15,
      f"{jan:.0f} vs {jan25:.0f}")
dow = fut.groupby(fut.date.dt.dayofweek).ed_visits_forecast.mean()
check("Fridays and Saturdays busiest in the ED", dow[[4, 5]].min() > dow[[0, 1, 2, 3, 6]].max())
check("bigger branches get more ED visits (Al Barsha 150 beds > Dubai Marina 80)",
      fut[fut.branch_id == "B03"].ed_visits_forecast.sum() > fut[fut.branch_id == "B04"].ed_visits_forecast.sum())
check("over-capacity risk lower in March than in January (flu season over)",
      fut[fut.date.dt.month == 3].prob_over_capacity.mean() < fut[fut.date.dt.month == 1].prob_over_capacity.mean())

print(f"\nRESULT: {passed}/{passed + failed} checks passed" + (" - done" if failed == 0 else " - FIX NEEDED"))
