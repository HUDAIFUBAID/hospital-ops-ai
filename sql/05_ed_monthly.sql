-- Q5. How does emergency department demand change through the year?
WITH daily AS (
    SELECT arrival_datetime::DATE AS d,
           COUNT(*)               AS visits,
           AVG(wait_minutes)      AS avg_wait
    FROM ed_visits
    GROUP BY arrival_datetime::DATE
)
SELECT
    STRFTIME(d, '%Y-%m')        AS month,
    ROUND(AVG(visits), 0)       AS avg_visits_per_day,
    ROUND(AVG(avg_wait), 1)     AS avg_wait_minutes
FROM daily
GROUP BY STRFTIME(d, '%Y-%m')
ORDER BY month;
