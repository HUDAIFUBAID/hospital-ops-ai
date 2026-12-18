-- Q1. Which branch loses the most money to no-shows?
-- Revenue lost = consultation fee of every appointment where the patient did not come.
SELECT
    b.branch_name,
    COUNT(*)                                                    AS appointments,
    SUM(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END)       AS no_shows,
    ROUND(100.0 * AVG(CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END), 1) AS no_show_rate_pct,
    SUM(CASE WHEN a.status = 'No-Show' THEN a.consultation_fee_aed ELSE 0 END) AS revenue_lost_aed
FROM appointments a
JOIN branches b ON a.branch_id = b.branch_id
WHERE a.status <> 'Cancelled'            -- cancelled slots can be re-booked, so exclude them
GROUP BY b.branch_name
ORDER BY revenue_lost_aed DESC;
