-- Q6. Which insurers reject the most claims, and how much money is stuck?
SELECT
    insurer,
    COUNT(*) AS claims,
    ROUND(100.0 * AVG(CASE WHEN claim_status = 'Rejected' THEN 1 ELSE 0 END), 1) AS rejection_rate_pct,
    ROUND(SUM(CASE WHEN claim_status = 'Rejected' THEN claim_amount_aed ELSE 0 END)) AS rejected_aed
FROM claims
GROUP BY insurer
ORDER BY rejection_rate_pct DESC;
