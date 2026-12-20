# Power BI Dashboard - Build Guide (Step 2B)

Build a 4-page dashboard for hospital managers. Time: about 3-5 hours.

---

## Part 1 - Load the data (15 min)

1. Run `python export_for_powerbi.py` -> creates 9 CSV files in `powerbi/data/`
2. Power BI Desktop -> **Get data -> Text/CSV** -> load each file
   (or **Get data -> Folder** -> pick `powerbi/data` -> Combine is NOT needed, use Transform to load each)
3. In **Power Query**, check column types:
   - All `date`, `*_date` columns -> **Date**
   - `is_*`, `has_*`, `sms_reminder_sent`, `preauth_*`, `documents_complete`, `coding_mismatch_flag`, `followup_booked_at_discharge` -> **True/False** or **Whole number** (as exported)
   - `*_aed`, `occupancy_rate` -> **Decimal number**
4. **Close & Apply**

## Part 2 - Model view: relationships (15 min)

Star schema: dimensions on top, facts below. Create these (all **one-to-many, single direction**):

| From (one side) | To (many side) |
|---|---|
| dim_date[date] | fact_appointments[appointment_date] |
| dim_date[date] | fact_admissions[admit_date] |
| dim_date[date] | fact_bed_census_daily[date] |
| dim_date[date] | fact_ed_daily[date] |
| dim_date[date] | fact_claims[service_date] (treatment date; some claims are submitted in Jan 2026, after the calendar ends) |
| dim_branch[branch_id] | all 5 fact tables [branch_id] |
| dim_patient[patient_id] | fact_appointments, fact_admissions, fact_claims [patient_id] |
| dim_doctor[doctor_id] | fact_appointments[doctor_id] |

Then:
- The calendar runs to April 2026 because some claims are submitted in 2026. In the Year slicer, filter out 2026 (Filters pane -> year is not 2026) for a clean view
- Mark `dim_date` as **date table** (Table tools -> Mark as date table -> `date`)
- Sort `dim_date[month_name]` by `month_number`, and `weekday_name` by `weekday_number`
- Hide ID columns in fact tables (right-click -> Hide in report view) so users filter with dimensions

## Part 3 - Measures (20 min)

1. Home -> **Enter data** -> name the table `_Measures` -> Load
2. Copy each measure from `measures.dax` (Modeling -> New measure)
3. Format: rates as **Percentage (1 decimal)**, AED as **Whole number** with thousands separator
4. **TEST:** put each measure on a card - values must match the `// expected:` comments

## Part 4 - Theme (2 min)

View -> Themes -> **Browse for themes** -> `hospital_ops_theme.json`

## Part 5 - Build the 4 pages

Every page: **slicers in one row at the top** - Year (`dim_date[year]`), Branch (`dim_branch[branch_name]`), Season (`dim_date[season]`).
Use **Sync slicers** (View -> Sync slicers) so filters follow you across pages.

### Page 1 - Overview ("Where are we losing money?")
| Visual | Fields |
|---|---|
| 4 KPI cards | Total Money at Risk (AED), No-Show Rate %, Readmission Rate %, Claim Rejection Rate % |
| Bar chart | Money at risk by problem: 3 measures (Readmission Cost, Rejected Amount, Revenue Lost to No-Shows) |
| Line chart | `dim_date[month_start]` x Bed Occupancy % |
| Table | Branch: Expected Appointments, No-Show Rate %, Readmission Rate %, Bed Occupancy %, Rejected Amount (AED) |

### Page 2 - No-shows ("Who misses appointments and why?")
| Visual | Fields |
|---|---|
| Cards | No-Show Rate %, No-Shows, Revenue Lost to No-Shows (AED) |
| Bar chart | `lead_time_band` x No-Show Rate % |
| Bar chart | `sms_reminder_sent` x No-Show Rate % |
| Bar chart | `dim_patient[age_group]` x No-Show Rate % |
| Bar chart | `specialty` x Revenue Lost to No-Shows (sorted desc) |
| Line chart | `dim_date[month_start]` x No-Show Rate %  (Ramadan months stand out) |

### Page 3 - Beds & Emergency ("Can we cope with demand?")
| Visual | Fields |
|---|---|
| Cards | Bed Occupancy %, Days Over Capacity, ED Visits per Day, Avg ED Wait (min) |
| Line chart | `dim_date[date]` x Bed Occupancy %, constant line at 100% (Analytics pane) |
| Column chart | `dim_date[month_name]` x ED Visits per Day |
| Matrix (heat map) | Rows `weekday_name`, Columns `month_name`, Values ED Visits per Day, conditional formatting background |
| Bar chart | `department` x Avg Length of Stay |
| Bar chart | `followup_booked_at_discharge` x Readmission Rate % |

### Page 4 - Claims ("Why are insurers not paying us?")
| Visual | Fields |
|---|---|
| Cards | Claims, Claim Rejection Rate %, Rejected Amount (AED), Collection Rate % |
| Bar chart | `rejection_reason` x Rejected Amount (AED)  - filter out "(not rejected)" |
| Bar chart | `insurer` x Claim Rejection Rate % |
| Column chart | `encounter_type` x Rejected Amount (AED) |
| Line chart | `dim_date[month_start]` x Rejected Amount (AED) |

## Part 6 - Polish (30 min)
- Page title text box on each page with the question it answers (e.g. "Why are insurers not paying us?")
- One color for data (blue); keep red only for alerts (over capacity, rejections)
- Tooltips: add the matching rate measure to every bar chart tooltip
- Add a small text: "Synthetic data - fictional hospital group"
- Save as `powerbi/Hospital_Operations_Dashboard.pbix`

## Part 7 - Test (testing phase)
Clear all slicers and check:
- [ ] No-Show Rate % = **18.6%**
- [ ] Readmission Rate % = **17.9%**
- [ ] Bed Occupancy % = **73.4%**, Days Over Capacity = **45**
- [ ] Claim Rejection Rate % = **8.0%**, Rejected Amount = **AED 143.8M**
- [ ] Total Money at Risk = **AED 360.8M**
- [ ] Select Branch = Al Barsha -> Revenue Lost to No-Shows changes to about **AED 3.7M**
- [ ] Select Season = Flu season -> ED Visits per Day goes UP (about 281)

If a number does not match: check the relationship and the column type (Part 1-2).

## Part 8 - Portfolio
- Export screenshots of each page into `powerbi/screenshots/` and add them to README
- Optional: Publish to Power BI Service -> **Publish to web** to embed on your portfolio website
