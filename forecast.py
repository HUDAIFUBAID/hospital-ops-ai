"""
Step 4 - Forecast emergency (ED) visits and bed occupancy for the next 90 days.

Why: if managers know a surge is coming 4-8 weeks ahead, they can add ED
shifts and open surge beds in time (Step 2 found 45 over-capacity days, all Dec-Feb).

How:
  - one row per branch per day: ED visits, and patients in beds at midnight
  - model: Poisson regression (counts on a log scale) with
      trend (growth), month (flu season / summer), weekday, Ramadan, branch
    It can extend growth into the future (tree models like LightGBM cannot).
  - baseline to beat: "same weekday last year" (seasonal naive)
  - honest test (backtest): train up to 30 Sep 2025, forecast Oct-Dec 2025,
    compare with what really happened
  - final: retrain on all data, forecast 1 Jan - 31 Mar 2026 with an 80% range

Run:  python forecast.py
"""
import json
import os

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import PoissonRegressor
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

DB_PATH = "data/hospital.duckdb"
OUT = "outputs/forecast"
os.makedirs(OUT, exist_ok=True)

HISTORY_START = pd.Timestamp("2024-01-15")   # skip 2-week warm-up (beds start empty in the data)
BACKTEST_START = pd.Timestamp("2025-10-01")
HISTORY_END = pd.Timestamp("2025-12-31")
FORECAST_END = pd.Timestamp("2026-03-31")
RAMADAN = [("2024-03-11", "2024-04-09"), ("2025-03-01", "2025-03-29"),
           ("2026-02-18", "2026-03-19")]      # 2026 dates are the expected (moon-sighting) dates
ORIGIN = pd.Timestamp("2024-01-01")
CATS = ["branch_id", "month", "dow"]
NUMS = ["trend_years", "is_ramadan"]


# ------------------------------------------------------------------ data
def load_history():
    con = duckdb.connect(DB_PATH, read_only=True)
    branches = con.execute("SELECT branch_id, branch_name, total_beds FROM branches").df()
    ed = con.execute("""
        SELECT arrival_datetime::DATE AS date, branch_id, COUNT(*) AS ed_visits
        FROM ed_visits GROUP BY ALL""").df()
    beds = con.execute(f"""
        WITH days AS (SELECT range::DATE AS d
                      FROM range(DATE '{HISTORY_START.date()}', DATE '{(HISTORY_END + pd.Timedelta(days=1)).date()}',
                                 INTERVAL 1 DAY))
        SELECT days.d AS date, b.branch_id, COUNT(a.admission_id) AS beds_occupied
        FROM days CROSS JOIN branches b
        LEFT JOIN admissions a
          ON a.branch_id = b.branch_id
         AND a.admit_datetime::DATE <= days.d AND a.discharge_datetime::DATE > days.d
        GROUP BY ALL""").df()
    con.close()
    df = beds.merge(ed, on=["date", "branch_id"], how="left").fillna({"ed_visits": 0})
    df["date"] = pd.to_datetime(df["date"])
    df = df.merge(branches, on="branch_id").sort_values(["date", "branch_id"]).reset_index(drop=True)
    return df, branches


def add_calendar(df):
    df = df.copy()
    d = df["date"]
    df["trend_years"] = (d - ORIGIN).dt.days / 365.25
    df["month"] = d.dt.month.astype(str)
    df["dow"] = d.dt.dayofweek.astype(str)            # 0 = Monday ... 4 = Fri, 5 = Sat
    ram = np.zeros(len(df), dtype=int)
    for s, e in RAMADAN:
        ram |= ((d >= s) & (d <= e)).to_numpy().astype(int)
    df["is_ramadan"] = ram
    return df


# ------------------------------------------------------------------ models
def fit_poisson(train, target):
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CATS),
                             ("num", "passthrough", NUMS)])
    model = Pipeline([("pre", pre), ("glm", PoissonRegressor(alpha=1e-4, max_iter=1000))])
    model.fit(train[CATS + NUMS], train[target])
    return model


def seasonal_naive(history, future_dates, target):
    """Same branch, same weekday, 52 weeks earlier (364 days)."""
    past = history.set_index(["date", "branch_id"])[target]
    rows = []
    for d in future_dates:
        for b in history["branch_id"].unique():
            key = (d - pd.Timedelta(days=364), b)
            rows.append({"date": d, "branch_id": b, "naive": past.get(key, np.nan)})
    return pd.DataFrame(rows)


def ratio_band(actual, pred, lo=0.10, hi=0.90):
    """80% range taken from how far real values were from the forecast in the backtest."""
    r = (actual / pred).replace([np.inf, -np.inf], np.nan).dropna()
    return float(r.quantile(lo)), float(r.quantile(hi))


def mape(a, f):
    a, f = np.asarray(a, float), np.asarray(f, float)
    m = a > 0
    return float(np.mean(np.abs(a[m] - f[m]) / a[m]))


def backtest(df, target):
    train = df[df.date < BACKTEST_START]
    test = df[df.date >= BACKTEST_START].copy()
    model = fit_poisson(train, target)
    test["forecast"] = model.predict(test[CATS + NUMS])
    test = test.merge(seasonal_naive(df[df.date < BACKTEST_START], sorted(test.date.unique()), target),
                      on=["date", "branch_id"])
    # band from TRAINING residuals only -> then check if it really covers ~80% of the test days
    train_pred = model.predict(train[CATS + NUMS])
    lo, hi = ratio_band(train[target].reset_index(drop=True), pd.Series(train_pred))
    test["low"], test["high"] = test.forecast * lo, test.forecast * hi
    net = test.groupby("date")[[target, "forecast", "naive"]].sum()
    res = {
        "target": target,
        "test_days": int(test.date.nunique()),
        "mape_branch_day_model": round(mape(test[target], test.forecast), 4),
        "mape_branch_day_naive": round(mape(test[target], test.naive), 4),
        "mape_network_day_model": round(mape(net[target], net.forecast), 4),
        "mape_network_day_naive": round(mape(net[target], net.naive), 4),
        "interval_coverage_80": round(float(((test[target] >= test.low) & (test[target] <= test.high)).mean()), 4),
        "band_ratio": [round(lo, 4), round(hi, 4)],
    }
    return res, test


def future_frame(branches):
    dates = pd.date_range(HISTORY_END + pd.Timedelta(days=1), FORECAST_END, freq="D")
    f = pd.MultiIndex.from_product([dates, branches.branch_id], names=["date", "branch_id"]).to_frame(index=False)
    return add_calendar(f.merge(branches, on="branch_id"))


# ------------------------------------------------------------------ main
def main():
    hist, branches = load_history()
    hist = add_calendar(hist)
    results, backtests = {}, {}
    for target in ["ed_visits", "beds_occupied"]:
        results[target], backtests[target] = backtest(hist, target)
        r = results[target]
        print(f"[backtest Oct-Dec 2025] {target:14s} network-day error: model {r['mape_network_day_model']:.1%} "
              f"vs naive {r['mape_network_day_naive']:.1%} | branch-day: model {r['mape_branch_day_model']:.1%} "
              f"vs naive {r['mape_branch_day_naive']:.1%} | 80% range covered {r['interval_coverage_80']:.0%}")

    # ---- final forecast: train on ALL history, band from backtest (out-of-sample) errors
    fut = future_frame(branches)
    for target in ["ed_visits", "beds_occupied"]:
        model = fit_poisson(hist, target)
        bt = backtests[target]
        lo, hi = ratio_band(bt[target].reset_index(drop=True), bt.forecast.reset_index(drop=True))
        fut[f"{target}_forecast"] = model.predict(fut[CATS + NUMS])
        fut[f"{target}_low"] = fut[f"{target}_forecast"] * lo
        fut[f"{target}_high"] = fut[f"{target}_forecast"] * hi
        results[target]["final_band_ratio"] = [round(lo, 4), round(hi, 4)]
    fut["occupancy_pct_forecast"] = 100 * fut.beds_occupied_forecast / fut.total_beds
    fut["occupancy_pct_high"] = 100 * fut.beds_occupied_high / fut.total_beds
    # chance of going over capacity: how often, in the backtest, reality was this much above the forecast
    bt = backtests["beds_occupied"]
    ratios = (bt.beds_occupied / bt.forecast).to_numpy()
    need = (fut.total_beds / fut.beds_occupied_forecast).to_numpy()
    fut["prob_over_capacity"] = (ratios[None, :] > need[:, None]).mean(axis=1).round(3)
    fut["risk_level"] = np.select(
        [fut.prob_over_capacity >= 0.5, fut.prob_over_capacity >= 0.2, fut.occupancy_pct_forecast >= 85],
        ["Over capacity likely", "Over capacity possible", "Busy"], "Normal")

    cols = ["date", "branch_id", "branch_name", "total_beds", "is_ramadan",
            "ed_visits_forecast", "ed_visits_low", "ed_visits_high",
            "beds_occupied_forecast", "beds_occupied_low", "beds_occupied_high",
            "occupancy_pct_forecast", "occupancy_pct_high", "prob_over_capacity", "risk_level"]
    out = fut[cols].copy()
    for c in out.columns:
        if c.endswith(("_forecast", "_low", "_high")):
            out[c] = out[c].round(1)
    out["date"] = out.date.dt.date
    out.to_csv(f"{OUT}/forecast_daily_by_branch.csv", index=False)

    # history file (actuals) so the app/agent can plot past + future together
    h = hist[["date", "branch_id", "branch_name", "total_beds", "ed_visits", "beds_occupied"]].copy()
    h["occupancy_pct"] = (100 * h.beds_occupied / h.total_beds).round(1)
    h["date"] = h.date.dt.date
    h.to_csv(f"{OUT}/history_daily_by_branch.csv", index=False)

    # ---- weekly network summary (what a manager reads)
    fut["week_start"] = fut.date - pd.to_timedelta(fut.date.dt.dayofweek, unit="D")
    wk = fut.groupby("week_start").agg(
        ed_visits_per_day=("ed_visits_forecast", lambda s: s.sum() / fut.loc[s.index, "date"].nunique()),
        network_occupancy_pct=("beds_occupied_forecast", lambda s: 100 * s.sum() / branches.total_beds.sum()
                               / fut.loc[s.index, "date"].nunique()),
        expected_over_capacity_branch_days=("prob_over_capacity", "sum"),
        branch_days_over_capacity_possible=("risk_level", lambda s: int(s.str.startswith("Over").sum())),
    ).round(1).reset_index()
    wk["week_start"] = wk.week_start.dt.date
    wk.to_csv(f"{OUT}/forecast_weekly_network.csv", index=False)

    json.dump(results, open(f"{OUT}/backtest_results.json", "w"), indent=2)
    charts(hist, fut, backtests, branches)
    report(results, out, wk, hist)
    print(f"\nSaved: {OUT}/forecast_daily_by_branch.csv, forecast_weekly_network.csv, "
          f"history_daily_by_branch.csv, backtest_results.json, forecast_report.md, 3 charts")


# ------------------------------------------------------------------ outputs
def charts(hist, fut, backtests, branches):
    # 1. backtest: did the model see the December surge coming?
    bt = backtests["ed_visits"].groupby("date")[["ed_visits", "forecast", "naive", "low", "high"]].sum()
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.fill_between(bt.index, bt.low, bt.high, color="#1f5fd0", alpha=0.15, label="80% range")
    ax.plot(bt.index, bt.ed_visits, color="#222", lw=1.2, label="Actual")
    ax.plot(bt.index, bt.forecast, color="#1f5fd0", lw=2, label="Model forecast")
    ax.plot(bt.index, bt.naive, color="#e8833a", lw=1, ls="--", label="Same weekday last year")
    ax.set_title("Backtest: ED visits per day, Oct-Dec 2025 (model trained only up to 30 Sep)")
    ax.legend(frameon=False, ncol=4, fontsize=8); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(f"{OUT}/01_backtest_ed.png", dpi=130); plt.close(fig)

    # 2. history + 90-day forecast, network ED visits
    h = hist.groupby("date").ed_visits.sum().rolling(7).mean()
    f = fut.groupby("date")[["ed_visits_forecast", "ed_visits_low", "ed_visits_high"]].sum()
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot(h.index, h, color="#222", lw=1.2, label="Actual (7-day average)")
    ax.fill_between(f.index, f.ed_visits_low.rolling(7, min_periods=1).mean(),
                    f.ed_visits_high.rolling(7, min_periods=1).mean(), color="#1f5fd0", alpha=0.15,
                    label="80% range (7-day average)")
    ax.plot(f.index, f.ed_visits_forecast.rolling(7, min_periods=1).mean(), color="#1f5fd0", lw=2,
            label="Forecast (7-day average)")
    ax.set_title("ED visits per day - all 5 branches: history and forecast to 31 Mar 2026")
    ax.legend(frameon=False, fontsize=8); ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(f"{OUT}/02_ed_forecast.png", dpi=130); plt.close(fig)

    # 3. bed occupancy forecast by branch
    fig, ax = plt.subplots(figsize=(10, 4.5))
    colors = ["#1f5fd0", "#e8833a", "#2a9d8f", "#9b5de5", "#e63946"]
    ends = []
    for (bid, g), c in zip(fut.groupby("branch_id"), colors):
        sm = g.occupancy_pct_forecast.rolling(7, min_periods=1).mean()
        ax.plot(g.date, sm, color=c, lw=2)
        ends.append([sm.iloc[-1], g.branch_name.iloc[0], c, g.date.iloc[-1]])
    ends.sort()                                   # spread labels so they never overlap
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + 1.0)
    for y, name, c, d in ends:
        ax.annotate(name, (d, y), xytext=(4, 0), textcoords="offset points", fontsize=8, color=c, va="center")
    ax.axhline(100, color="#999", ls="--", lw=1); ax.text(fut.date.min(), 100.5, "100% = full", fontsize=8, color="#666")
    ax.set_ylabel("Forecast bed occupancy % (7-day avg)")
    ax.set_title("Bed occupancy forecast by branch, Jan-Mar 2026")
    ax.set_xlim(fut.date.min(), fut.date.max() + pd.Timedelta(days=14))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout(); fig.savefig(f"{OUT}/03_bed_occupancy_forecast.png", dpi=130); plt.close(fig)


def report(results, out, wk, hist):
    e, b = results["ed_visits"], results["beds_occupied"]
    out = out.copy(); out["date"] = pd.to_datetime(out.date)
    by_month = out.groupby(out.date.dt.strftime("%b %Y")).agg(
        ed=("ed_visits_forecast", "sum"), occ=("beds_occupied_forecast", "sum"), beds=("total_beds", "sum"),
        risk=("prob_over_capacity", "sum"))
    by_month = by_month.reindex(["Jan 2026", "Feb 2026", "Mar 2026"])
    days = out.groupby(out.date.dt.strftime("%b %Y")).date.nunique().reindex(by_month.index)
    last = hist[(hist.date >= "2025-01-01") & (hist.date <= "2025-03-31")]
    risk = out.groupby("branch_name").prob_over_capacity.sum().round(0).astype(int).sort_values(ascending=False)
    lines = ["# Step 4 - Forecast: ED visits and bed occupancy (Jan-Mar 2026)", "",
             "## How good is the forecast? (backtest)",
             "Model trained only on data up to 30 Sep 2025, then asked to forecast Oct-Dec 2025.", "",
             "| What | Model error | 'Same weekday last year' error | 80% range really covered |",
             "|---|---|---|---|",
             f"| ED visits, whole network per day | **{e['mape_network_day_model']:.1%}** | "
             f"{e['mape_network_day_naive']:.1%} | {e['interval_coverage_80']:.0%} (branch-days) |",
             f"| ED visits, one branch per day | {e['mape_branch_day_model']:.1%} | {e['mape_branch_day_naive']:.1%} | |",
             f"| Beds occupied, whole network per day | **{b['mape_network_day_model']:.1%}** | "
             f"{b['mape_network_day_naive']:.1%} | {b['interval_coverage_80']:.0%} (branch-days) |",
             f"| Beds occupied, one branch per day | {b['mape_branch_day_model']:.1%} | {b['mape_branch_day_naive']:.1%} | |",
             "", "Error = average % difference between forecast and what really happened (lower is better).", "",
             "## Forecast, Jan-Mar 2026 (all 5 branches)", "",
             "| Month | ED visits / day | Bed occupancy | Expected over-capacity branch-days | Same month last year (actual) |",
             "|---|---|---|---|---|"]
    for m, r in by_month.iterrows():
        prev = hist[hist.date.dt.strftime("%b %Y") == m.replace("2026", "2025")]
        prev_txt = (f"{prev.ed_visits.sum() / prev.date.nunique():.0f} / day, "
                    f"{100 * prev.beds_occupied.sum() / prev.total_beds.sum():.1f}%, "
                    f"{int((prev.beds_occupied > prev.total_beds).sum())} over-capacity days")
        lines.append(f"| {m} | {r.ed / days[m]:.0f} | {100 * r.occ / r.beds:.1f}% | {r.risk:.0f} | {prev_txt} |")
    lines += ["", f"Same months last year (Jan-Mar 2025, actual): {last.ed_visits.sum() / last.date.nunique():.0f} "
              f"ED visits/day, {100 * last.beds_occupied.sum() / last.total_beds.sum():.1f}% occupancy.", "",
              "**Expected over-capacity days, Jan-Mar 2026, by branch:** " +
              ", ".join(f"{k} {v}" for k, v in risk.items()), "",
              "(For each branch and day, the chance of going over 100% comes from how far reality was from the "
              "forecast in the backtest. 'Expected days' adds those chances up.)", "",
              "## What managers should do",
              "- **January - February (flu season):** roster extra ED staff on Fridays and Saturdays, "
              "and agree surge beds with the branches listed above before 1 January.",
              "- **From March:** demand eases after flu season; move surge staff back to normal shifts.",
              "- **Ramadan 2026 (expected 18 Feb - 19 Mar):** ED totals stay similar but arrivals shift to the evening "
              "(after iftar) - move ED staff to evening/night shifts.",
              "- Update this forecast every month with the newest data.", "",
              "Files: `forecast_daily_by_branch.csv` (every branch, every day, with 80% range and risk level), "
              "`forecast_weekly_network.csv`, charts `01_backtest_ed.png`, `02_ed_forecast.png`, "
              "`03_bed_occupancy_forecast.png`."]
    open(f"{OUT}/forecast_report.md", "w", encoding="utf-8").write("\n".join(lines))


if __name__ == "__main__":
    main()
