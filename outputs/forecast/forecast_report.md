# Step 4 - Forecast: ED visits and bed occupancy (Jan-Mar 2026)

## How good is the forecast? (backtest)
Model trained only on data up to 30 Sep 2025, then asked to forecast Oct-Dec 2025.

| What | Model error | 'Same weekday last year' error | 80% range really covered |
|---|---|---|---|
| ED visits, whole network per day | **5.5%** | 9.3% | 83% (branch-days) |
| ED visits, one branch per day | 11.8% | 17.1% | |
| Beds occupied, whole network per day | **4.9%** | 7.2% | 78% (branch-days) |
| Beds occupied, one branch per day | 9.6% | 13.1% | |

Error = average % difference between forecast and what really happened (lower is better).

## Forecast, Jan-Mar 2026 (all 5 branches)

| Month | ED visits / day | Bed occupancy | Expected over-capacity branch-days | Same month last year (actual) |
|---|---|---|---|---|
| Jan 2026 | 300 | 92.2% | 27 | 283 / day, 88.3%, 23 over-capacity days |
| Feb 2026 | 299 | 90.4% | 20 | 286 / day, 86.6%, 4 over-capacity days |
| Mar 2026 | 235 | 77.9% | 3 | 225 / day, 73.0%, 0 over-capacity days |

Same months last year (Jan-Mar 2025, actual): 264 ED visits/day, 82.5% occupancy.

**Expected over-capacity days, Jan-Mar 2026, by branch:** Deira 13, Al Qusais 12, Al Barsha 9, Bur Dubai 9, Dubai Marina 7

(For each branch and day, the chance of going over 100% comes from how far reality was from the forecast in the backtest. 'Expected days' adds those chances up.)

## What managers should do
- **January - February (flu season):** roster extra ED staff on Fridays and Saturdays, and agree surge beds with the branches listed above before 1 January.
- **From March:** demand eases after flu season; move surge staff back to normal shifts.
- **Ramadan 2026 (expected 18 Feb - 19 Mar):** ED totals stay similar but arrivals shift to the evening (after iftar) - move ED staff to evening/night shifts.
- Update this forecast every month with the newest data.

Files: `forecast_daily_by_branch.csv` (every branch, every day, with 80% range and risk level), `forecast_weekly_network.csv`, charts `01_backtest_ed.png`, `02_ed_forecast.png`, `03_bed_occupancy_forecast.png`.