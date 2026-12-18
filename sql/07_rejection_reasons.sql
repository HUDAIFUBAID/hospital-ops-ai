-- Q7. WHY are claims rejected?  (this tells the billing team what to fix first)
SELECT
    rejection_reason,
    COUNT(*)                         AS rejected_claims,
    ROUND(SUM(claim_amount_aed))     AS rejected_aed,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_of_rejections_pct
FROM claims
WHERE claim_status = 'Rejected'
GROUP BY rejection_reason
ORDER BY rejected_aed DESC;
