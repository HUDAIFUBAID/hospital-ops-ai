# Recommendations - 5-branch Dubai hospital group (synthetic data)

**Estimated value of recommendations 1-4: AED 65.1M per year.**

| # | Recommendation | Value per year | Owner | Effort |
|---|---|---|---|---|
| 1 | Send an SMS reminder for every appointment | AED 998K | Front desk / IT | Low (automated SMS) |
| 2 | Call patients 3 days before appointments booked 31+ days ahead | AED 92K | Call centre | Medium |
| 3 | Book a follow-up appointment before every patient leaves the hospital | AED 19.3M | Discharge nurses | Low |
| 4 | Add a pre-submission checklist for claims (prior auth, documents, coding, 30-day deadline) | AED 44.8M | Billing team | Medium |
| 5 | Open surge beds and add ED staff from December to February | Patient safety | Operations director | High |

## 1. Send an SMS reminder for every appointment
- **Finding:** 38,590 appointments a year get no SMS. Their no-show rate is 24.7% vs 15.7% with an SMS.
- **Value:** AED 998K per year
- **How calculated:** 38,590 appts x (24.7% - 15.7%) = 3,492 extra visits x avg fee AED 286

## 2. Call patients 3 days before appointments booked 31+ days ahead
- **Finding:** Bookings made 31+ days ahead have a 36.3% no-show rate vs 19.2% for 8-14 days.
- **Value:** AED 92K per year
- **How calculated:** 3,792 appts/year x gap 17.0% x 50% closed (assumption) = 323 visits x AED 286

## 3. Book a follow-up appointment before every patient leaves the hospital
- **Finding:** Patients discharged without a follow-up are readmitted within 30 days 21.3% of the time vs 14.6% with one.
- **Value:** AED 19.3M per year
- **How calculated:** 877 readmissions avoided per year x avg readmission cost AED 21,997 (cost saved for the health system / insurers)

## 4. Add a pre-submission checklist for claims (prior auth, documents, coding, 30-day deadline)
- **Finding:** 89% of rejected claim value (AED 63.9M a year) is from avoidable admin errors, led by missing prior authorization.
- **Value:** AED 44.8M per year
- **How calculated:** AED 63.9M avoidable rejections per year x 70% caught by checklist (assumption)

## 5. Open surge beds and add ED staff from December to February
- **Finding:** Branches were over bed capacity on 45 branch-days, all in winter. ED visits rise to 281/day in Dec-Feb vs 219/day the rest of the year (+28%).
- **Value:** Not measured in AED
- **How calculated:** Patient safety and waiting times; the Step 4 forecast will size the extra beds and staff

## Caveats (say these in interviews)
- These are **estimates**, based on comparing groups. In real data, a difference between groups is not always caused by the factor (other things can differ). Before rolling out, run a **pilot or A/B test** in one branch.
- Recommendation 3 mostly saves money for insurers and the health system, and improves patient outcomes; for the hospital it also reduces insurer penalties and frees beds.
- Assumptions (50% gap closed, 70% of errors caught) are deliberately conservative and should be agreed with the teams involved.