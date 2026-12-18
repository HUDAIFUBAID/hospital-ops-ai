-- Q4. How full are our hospitals, and how often are we over capacity?
-- Daily census = patients in a bed that night (admitted on/before the day, discharged after it).
WITH days AS (
    SELECT range::DATE AS d
    FROM range(DATE '2024-01-15', DATE '2026-01-01', INTERVAL 1 DAY)  -- skip 2-week warm-up: data starts with empty beds
),
census AS (
    SELECT a.branch_id, days.d, COUNT(*) AS patients_in_beds
    FROM days
    JOIN admissions a
      ON a.admit_datetime::DATE <= days.d
     AND a.discharge_datetime::DATE > days.d
    GROUP BY a.branch_id, days.d
)
SELECT
    b.branch_name,
    b.total_beds,
    ROUND(100.0 * AVG(c.patients_in_beds) / b.total_beds, 1)  AS avg_occupancy_pct,
    ROUND(100.0 * MAX(c.patients_in_beds) / b.total_beds, 1)  AS peak_occupancy_pct,
    SUM(CASE WHEN c.patients_in_beds >= 0.90 * b.total_beds THEN 1 ELSE 0 END) AS days_above_90pct,
    SUM(CASE WHEN c.patients_in_beds >  b.total_beds THEN 1 ELSE 0 END)        AS days_over_capacity
FROM census c
JOIN branches b ON c.branch_id = b.branch_id
GROUP BY b.branch_name, b.total_beds
ORDER BY days_over_capacity DESC;
