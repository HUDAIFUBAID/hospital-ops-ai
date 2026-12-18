-- Q8. The headline: how much money is at risk from the 4 problems (2024-2025)?
WITH noshow AS (
    SELECT SUM(consultation_fee_aed) AS aed FROM appointments WHERE status = 'No-Show'
),
rejected AS (
    SELECT SUM(claim_amount_aed) AS aed FROM claims WHERE claim_status = 'Rejected'
),
readmit AS (   -- cost of admissions that happened within 30 days of a previous discharge
    SELECT SUM(c.claim_amount_aed) AS aed
    FROM (
        SELECT admission_id, admit_datetime,
               LAG(discharge_datetime) OVER (PARTITION BY patient_id ORDER BY admit_datetime, admission_id) AS prev_discharge
        FROM admissions
    ) a
    JOIN claims c ON c.encounter_id = a.admission_id
    WHERE a.prev_discharge IS NOT NULL
      AND a.admit_datetime <= a.prev_discharge + INTERVAL 30 DAY
)
SELECT 'Revenue lost to no-shows'          AS problem, ROUND(aed) AS aed FROM noshow
UNION ALL SELECT 'Claims rejected by insurers', ROUND(aed) FROM rejected
UNION ALL SELECT 'Cost of 30-day readmissions', ROUND(aed) FROM readmit
ORDER BY aed DESC;
