-- Q3. Which patients come back within 30 days of discharge?
-- LEAD() looks at the SAME patient's NEXT admission (a window function).
WITH ordered AS (
    SELECT
        a.*,
        LEAD(admit_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS next_admit
    FROM admissions a
),
flagged AS (
    SELECT *,
           CASE WHEN next_admit IS NOT NULL
                 AND next_admit <= discharge_datetime + INTERVAL 30 DAY THEN 1 ELSE 0 END AS readmitted_30d
    FROM ordered
    WHERE discharge_datetime < TIMESTAMP '2025-12-01'   -- need 30 days of follow-up to know the answer
)
SELECT 'Department' AS factor, department AS level,
       COUNT(*) AS discharges, ROUND(100.0 * AVG(readmitted_30d), 1) AS readmission_rate_pct
FROM flagged GROUP BY department
UNION ALL
SELECT 'Follow-up booked at discharge',
       CASE WHEN followup_booked_at_discharge THEN 'Yes' ELSE 'No' END,
       COUNT(*), ROUND(100.0 * AVG(readmitted_30d), 1)
FROM flagged GROUP BY followup_booked_at_discharge
UNION ALL
SELECT 'Admission type', admission_type, COUNT(*), ROUND(100.0 * AVG(readmitted_30d), 1)
FROM flagged GROUP BY admission_type
ORDER BY factor, readmission_rate_pct DESC;
