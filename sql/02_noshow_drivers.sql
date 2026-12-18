-- Q2. What makes patients miss appointments?
-- One row per (factor, level) so we can compare no-show rates side by side.
WITH base AS (
    SELECT
        a.*,
        p.age,
        p.insurance_plan,
        HOUR(a.appointment_datetime) AS appt_hour,
        (a.appointment_datetime::DATE BETWEEN DATE '2024-03-11' AND DATE '2024-04-09'
         OR a.appointment_datetime::DATE BETWEEN DATE '2025-03-01' AND DATE '2025-03-29') AS is_ramadan,
        CASE WHEN a.status = 'No-Show' THEN 1 ELSE 0 END AS no_show
    FROM appointments a
    JOIN patients p ON a.patient_id = p.patient_id
    WHERE a.status <> 'Cancelled'
),
levels AS (
    SELECT 'Booking lead time' AS factor,
           CASE WHEN lead_time_days <= 2  THEN '1) 0-2 days'
                WHEN lead_time_days <= 7  THEN '2) 3-7 days'
                WHEN lead_time_days <= 14 THEN '3) 8-14 days'
                WHEN lead_time_days <= 30 THEN '4) 15-30 days'
                ELSE '5) 31+ days' END AS level, no_show FROM base
    UNION ALL
    SELECT 'SMS reminder', CASE WHEN sms_reminder_sent THEN 'Sent' ELSE 'Not sent' END, no_show FROM base
    UNION ALL
    SELECT 'Patient age', CASE WHEN age < 18 THEN '1) 0-17' WHEN age <= 30 THEN '2) 18-30'
                               WHEN age <= 59 THEN '3) 31-59' ELSE '4) 60+' END, no_show FROM base
    UNION ALL
    SELECT 'Ramadan', CASE WHEN is_ramadan THEN 'Ramadan' ELSE 'Rest of year' END, no_show FROM base
    UNION ALL
    SELECT 'Time of day', CASE WHEN appt_hour < 9 OR appt_hour >= 19 THEN 'Early/late (before 9, after 19)'
                               ELSE 'Core hours (9-19)' END, no_show FROM base
    UNION ALL
    SELECT 'Insurance plan', insurance_plan, no_show FROM base
)
SELECT factor, level,
       COUNT(*) AS appointments,
       ROUND(100.0 * AVG(no_show), 1) AS no_show_rate_pct
FROM levels
GROUP BY factor, level
ORDER BY factor, level;
