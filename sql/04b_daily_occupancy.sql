-- Q4b. Network-wide occupancy for every day (used for the trend chart).
WITH days AS (
    SELECT range::DATE AS d FROM range(DATE '2024-01-15', DATE '2026-01-01', INTERVAL 1 DAY)  -- skip 2-week warm-up: data starts with empty beds
),
census AS (
    SELECT days.d, COUNT(a.admission_id) AS patients_in_beds
    FROM days
    LEFT JOIN admissions a
      ON a.admit_datetime::DATE <= days.d AND a.discharge_datetime::DATE > days.d
    GROUP BY days.d
)
SELECT d AS date,
       patients_in_beds,
       ROUND(100.0 * patients_in_beds / (SELECT SUM(total_beds) FROM branches), 1) AS occupancy_pct
FROM census
ORDER BY d;
