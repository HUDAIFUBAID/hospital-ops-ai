"""
STEP 1A - Generate synthetic hospital data
==========================================
Creates fake (but realistic) data for a fictional Dubai healthcare group,
a fictional hospital group (5 branches), for 2 years: 2024-01-01 to 2025-12-31.

ALL DATA IS SYNTHETIC. No real patients, doctors or insurers.

Tables created (CSV files in data/raw/):
  branches      - 5 hospital branches in Dubai
  doctors       - doctors with specialty and branch
  patients      - patient demographics, insurance plan, chronic conditions
  appointments  - outpatient bookings: attended / no-show / cancelled
  admissions    - inpatient stays (includes 30-day readmissions)
  ed_visits     - emergency department arrivals and wait times
  claims        - insurance claims: approved / rejected / partial

Real-world patterns are built in on purpose, so our ML models
in later steps have something real to learn:
  - Ramadan: fewer daytime visits, more evening visits, more no-shows
  - Summer (Jul-Aug): lower volume, residents travel
  - Flu season (Dec-Feb): busier emergency department
  - Long booking lead time / no SMS reminder -> more no-shows
  - Older, diabetic, heart patients, no follow-up booked -> more readmissions
  - Missing pre-approval, coding errors, late submission -> claim rejected

Run:  python generate_data.py
"""

from pathlib import Path

import numpy as np
import pandas as pd

SEED = 42                      # same seed = same data every time
rng = np.random.default_rng(SEED)

OUT = Path("data/raw")
OUT.mkdir(parents=True, exist_ok=True)

START = pd.Timestamp("2024-01-01")
END = pd.Timestamp("2025-12-31")
DAYS = pd.date_range(START, END, freq="D")

N_PATIENTS = 40_000
N_DOCTORS = 120
N_APPOINTMENTS = 260_000
N_ADMISSIONS = 47_000

RAMADAN = [("2024-03-11", "2024-04-09"), ("2025-03-01", "2025-03-29")]


def sigmoid(x):
    return 1 / (1 + np.exp(-x))


def ramadan_flag(dates: pd.Series) -> np.ndarray:
    d = pd.to_datetime(dates)
    flag = np.zeros(len(d), dtype=bool)
    for s, e in RAMADAN:
        flag |= ((d >= s) & (d <= e)).to_numpy()
    return flag


def day_weights(weekday_factor, ramadan=1.0, summer=1.0, winter=1.0, growth=0.0):
    """Weight for every day in the 2-year period (used to sample dates)."""
    w = np.array([weekday_factor[d.dayofweek] for d in DAYS], dtype=float)
    w[ramadan_flag(pd.Series(DAYS))] *= ramadan
    w[np.isin(DAYS.month, [7, 8])] *= summer
    w[np.isin(DAYS.month, [12, 1, 2])] *= winter
    years = (DAYS - START).days / 365
    w *= (1 + growth) ** years
    return w / w.sum()


# ---------------------------------------------------------------- branches
branches = pd.DataFrame({
    "branch_id": ["B01", "B02", "B03", "B04", "B05"],
    "branch_name": ["Deira", "Bur Dubai", "Al Barsha", "Dubai Marina", "Al Qusais"],
    "total_beds": [120, 90, 150, 80, 100],
    "opened_year": [2008, 2011, 2015, 2019, 2013],
})
branch_size = branches["total_beds"].to_numpy() / branches["total_beds"].sum()

# ---------------------------------------------------------------- doctors
SPECIALTIES = {
    # specialty: (share of doctors, consultation fee AED)
    "General Practice": (0.20, 150),
    "Internal Medicine": (0.12, 300),
    "Pediatrics": (0.12, 250),
    "Obstetrics & Gynecology": (0.10, 350),
    "Orthopedics": (0.09, 400),
    "Cardiology": (0.08, 450),
    "Endocrinology": (0.07, 400),
    "Dermatology": (0.08, 350),
    "ENT": (0.07, 300),
    "Ophthalmology": (0.07, 300),
}
spec_names = list(SPECIALTIES)
spec_share = np.array([v[0] for v in SPECIALTIES.values()])
spec_share /= spec_share.sum()

doctors = pd.DataFrame({
    "doctor_id": [f"D{i:03d}" for i in range(1, N_DOCTORS + 1)],
    "specialty": rng.choice(spec_names, N_DOCTORS, p=spec_share),
    "branch_id": rng.choice(branches["branch_id"], N_DOCTORS, p=branch_size),
    "years_experience": rng.integers(2, 30, N_DOCTORS),
})

# ---------------------------------------------------------------- patients
age = np.concatenate([
    rng.integers(0, 18, int(N_PATIENTS * 0.20)),
    rng.normal(36, 9, int(N_PATIENTS * 0.65)).clip(18, 64).astype(int),
    rng.integers(65, 90, N_PATIENTS - int(N_PATIENTS * 0.20) - int(N_PATIENTS * 0.65)),
])
rng.shuffle(age)

nationality = rng.choice(
    ["Indian", "Emirati", "Pakistani", "Filipino", "Egyptian", "Bangladeshi",
     "Other Arab", "Western", "Other"],
    N_PATIENTS, p=[0.27, 0.12, 0.10, 0.10, 0.07, 0.06, 0.11, 0.07, 0.10])

plan = rng.choice(["Basic", "Enhanced", "Premium"], N_PATIENTS, p=[0.45, 0.35, 0.20])
plan = np.where((nationality == "Emirati") & (plan == "Basic"), "Enhanced", plan)

age_factor = np.clip((age - 25) / 40, 0, 1.2)
has_diabetes = rng.random(N_PATIENTS) < 0.03 + 0.25 * age_factor
has_hypertension = rng.random(N_PATIENTS) < 0.04 + 0.30 * age_factor
has_heart_disease = rng.random(N_PATIENTS) < 0.01 + 0.10 * age_factor

patients = pd.DataFrame({
    "patient_id": [f"P{i:05d}" for i in range(1, N_PATIENTS + 1)],
    "gender": rng.choice(["M", "F"], N_PATIENTS, p=[0.56, 0.44]),
    "age": age,
    "nationality_group": nationality,
    "home_branch_id": rng.choice(branches["branch_id"], N_PATIENTS, p=branch_size),
    "insurer": rng.choice(["Insurer A", "Insurer B", "Insurer C", "Insurer D", "Insurer E"],
                          N_PATIENTS, p=[0.30, 0.25, 0.20, 0.15, 0.10]),
    "insurance_plan": plan,
    "has_diabetes": has_diabetes,
    "has_hypertension": has_hypertension,
    "has_heart_disease": has_heart_disease,
    "registered_date": (START - pd.to_timedelta(rng.integers(0, 3650, N_PATIENTS), unit="D")).date,
})
# hidden "reliability" of each patient (not saved) - some people miss appointments more
patient_noshow_tendency = rng.normal(0, 0.8, N_PATIENTS)
chronic_count = has_diabetes.astype(int) + has_hypertension + has_heart_disease

# ---------------------------------------------------------------- appointments
# UAE weekend is Sat-Sun; Friday is a short day.  Mon=0 ... Sun=6
appt_w = day_weights({0: 1, 1: 1, 2: 1, 3: 1, 4: 0.8, 5: 0.55, 6: 0.5},
                     ramadan=0.85, summer=0.80, winter=1.05, growth=0.06)
appt_day = DAYS[rng.choice(len(DAYS), N_APPOINTMENTS, p=appt_w)]
is_ram = ramadan_flag(pd.Series(appt_day))

# patients with chronic conditions visit more often
p_weight = 1 + 1.5 * chronic_count
p_idx = rng.choice(N_PATIENTS, N_APPOINTMENTS, p=p_weight / p_weight.sum())
p_age = age[p_idx]

# choose doctor: children mostly see pediatrics; most patients use home branch
doc_by_branch_spec = doctors.groupby(["branch_id", "specialty"]).groups
doc_ids = doctors["doctor_id"].to_numpy()
home = patients["home_branch_id"].to_numpy()[p_idx]
use_home = rng.random(N_APPOINTMENTS) < 0.8
branch_choice = np.where(use_home, home, rng.choice(branches["branch_id"], N_APPOINTMENTS))
spec_choice = rng.choice(spec_names, N_APPOINTMENTS, p=spec_share)
spec_choice = np.where((p_age < 15) & (rng.random(N_APPOINTMENTS) < 0.75), "Pediatrics", spec_choice)
spec_choice = np.where((p_age >= 15) & (spec_choice == "Pediatrics"), "General Practice", spec_choice)

doctor_choice = np.empty(N_APPOINTMENTS, dtype=object)
for i, (b, s) in enumerate(zip(branch_choice, spec_choice)):
    pool = doc_by_branch_spec.get((b, s))
    if pool is None:  # no such specialist in that branch -> any doctor of that specialty
        pool = doctors.index[doctors["specialty"] == s]
    doctor_choice[i] = doc_ids[rng.choice(pool)]
doc_lookup = doctors.set_index("doctor_id")
appt_branch = doc_lookup.loc[doctor_choice, "branch_id"].to_numpy()
appt_spec = doc_lookup.loc[doctor_choice, "specialty"].to_numpy()

# appointment time: normal hours 08-20; Ramadan shifts to later hours
hour = np.where(is_ram, rng.choice(np.arange(10, 23), N_APPOINTMENTS),
                rng.choice(np.arange(8, 21), N_APPOINTMENTS))
minute = rng.choice([0, 15, 30, 45], N_APPOINTMENTS)
appt_dt = appt_day + pd.to_timedelta(hour, unit="h") + pd.to_timedelta(minute, unit="m")

lead_days = np.clip(rng.exponential(9, N_APPOINTMENTS).astype(int), 0, 90)
# booking happens lead_days before the appointment, plus 1-10 hours earlier on that day
booking_dt = (appt_dt - pd.to_timedelta(lead_days, unit="D")
              - pd.to_timedelta(rng.integers(1, 11, N_APPOINTMENTS), unit="h"))
sms = rng.random(N_APPOINTMENTS) < 0.68
plan_basic = plan[p_idx] == "Basic"
weekend = np.isin(pd.DatetimeIndex(appt_day).dayofweek, [5, 6])
summer = np.isin(pd.DatetimeIndex(appt_day).month, [7, 8])

logit = (-1.85 + 0.035 * np.minimum(lead_days, 60) - 0.65 * sms
         + 0.45 * ((p_age >= 18) & (p_age <= 30)) - 0.35 * (p_age >= 60)
         + 0.40 * is_ram + 0.30 * ((hour < 9) | (hour >= 19)) + 0.20 * weekend
         + 0.30 * plan_basic + 0.20 * summer + patient_noshow_tendency[p_idx])
p_noshow = sigmoid(logit)
r = rng.random(N_APPOINTMENTS)
cancelled = rng.random(N_APPOINTMENTS) < 0.07
status = np.where(cancelled, "Cancelled", np.where(r < p_noshow, "No-Show", "Attended"))

fee = np.array([SPECIALTIES[s][1] for s in appt_spec])
appointments = pd.DataFrame({
    "appointment_id": [f"A{i:06d}" for i in range(1, N_APPOINTMENTS + 1)],
    "patient_id": patients["patient_id"].to_numpy()[p_idx],
    "doctor_id": doctor_choice,
    "branch_id": appt_branch,
    "specialty": appt_spec,
    "booking_datetime": booking_dt,
    "appointment_datetime": appt_dt,
    "lead_time_days": lead_days,
    "sms_reminder_sent": sms,
    "visit_type": rng.choice(["New", "Follow-up"], N_APPOINTMENTS, p=[0.35, 0.65]),
    "consultation_fee_aed": fee,
    "status": status,
}).sort_values("appointment_datetime").reset_index(drop=True)

# ---------------------------------------------------------------- admissions
DEPTS = {
    # department: (share, mean length of stay in days, diagnosis groups)
    "General Medicine": (0.30, 4.0, ["Pneumonia", "Diabetes complication", "Kidney infection", "Gastroenteritis"]),
    "General Surgery": (0.18, 3.5, ["Appendicitis", "Gallbladder", "Hernia"]),
    "Obstetrics": (0.15, 2.5, ["Normal delivery", "C-section"]),
    "Pediatrics": (0.12, 2.5, ["Bronchiolitis", "Dehydration", "Asthma attack"]),
    "Cardiology": (0.13, 5.0, ["Heart failure", "Chest pain", "Heart attack"]),
    "Orthopedics": (0.12, 4.5, ["Fracture", "Joint replacement"]),
}
dept_names = list(DEPTS)
dept_share = np.array([v[0] for v in DEPTS.values()])
adm_w = day_weights({i: 1 for i in range(7)}, ramadan=0.95, summer=0.85, winter=1.20, growth=0.05)

risk_weight = 1 + 0.03 * age + 1.2 * chronic_count
adm_p = rng.choice(N_PATIENTS, N_ADMISSIONS, p=risk_weight / risk_weight.sum())
adm_day = DAYS[rng.choice(len(DAYS), N_ADMISSIONS, p=adm_w)]


def build_admissions(p_idx_arr, admit_days, readmit_of=None):
    n = len(p_idx_arr)
    a = age[p_idx_arr]
    dept = rng.choice(dept_names, n, p=dept_share)
    dept = np.where(a < 15, "Pediatrics", np.where(dept == "Pediatrics", "General Medicine", dept))
    dept = np.where((dept == "Obstetrics") & ((patients["gender"].to_numpy()[p_idx_arr] == "M") | (a < 18) | (a > 50)),
                    "General Medicine", dept)
    mean_los = np.array([DEPTS[d][1] for d in dept]) * (1 + 0.01 * np.maximum(a - 40, 0)) * (1 + 0.15 * chronic_count[p_idx_arr])
    los = np.maximum(1, np.round(rng.lognormal(np.log(mean_los), 0.5))).astype(int)
    diag = np.array([rng.choice(DEPTS[d][2]) for d in dept])
    emergency = rng.random(n) < np.where(dept == "Obstetrics", 0.3, 0.6)
    if readmit_of is not None:
        emergency = rng.random(n) < 0.85
    admit_dt = pd.DatetimeIndex(admit_days) + pd.to_timedelta(rng.integers(0, 24, n), unit="h")
    discharge_dt = admit_dt + pd.to_timedelta(los, unit="D")
    followup = rng.random(n) < 0.50
    branch = np.where(rng.random(n) < 0.85, patients["home_branch_id"].to_numpy()[p_idx_arr],
                      rng.choice(branches["branch_id"], n, p=branch_size))
    return pd.DataFrame({
        "patient_idx": p_idx_arr,
        "patient_id": patients["patient_id"].to_numpy()[p_idx_arr],
        "branch_id": branch,
        "department": dept,
        "diagnosis_group": diag,
        "admission_type": np.where(emergency, "Emergency", "Planned"),
        "admit_datetime": admit_dt,
        "discharge_datetime": discharge_dt,
        "length_of_stay_days": los,
        "followup_booked_at_discharge": followup,
        "discharge_disposition": rng.choice(["Home", "Home with home-care", "Transferred"], n, p=[0.85, 0.11, 0.04]),
    })


adm = build_admissions(adm_p, adm_day)

# 30-day readmissions (only one level deep, which is realistic enough)
a_age = age[adm["patient_idx"]]
rlogit = (-2.9 + 0.025 * np.maximum(a_age - 40, 0) + 0.45 * has_diabetes[adm["patient_idx"]]
          + 0.65 * has_heart_disease[adm["patient_idx"]] + 0.06 * adm["length_of_stay_days"]
          + 0.35 * (adm["admission_type"] == "Emergency") - 0.75 * adm["followup_booked_at_discharge"]
          + 0.40 * adm["department"].isin(["Cardiology", "General Medicine"]))
readmit = rng.random(len(adm)) < sigmoid(rlogit)
gap = np.clip(rng.exponential(10, readmit.sum()).astype(int) + 1, 1, 30)
re_days = (adm.loc[readmit, "discharge_datetime"].dt.normalize() + pd.to_timedelta(gap, unit="D"))
re = build_admissions(adm.loc[readmit, "patient_idx"].to_numpy(), re_days, readmit_of=True)
re["branch_id"] = adm.loc[readmit, "branch_id"].to_numpy()  # come back to same hospital

admissions = pd.concat([adm, re], ignore_index=True)
admissions = admissions[admissions["admit_datetime"] <= END + pd.Timedelta(hours=23)]
admissions = admissions.sort_values("admit_datetime").reset_index(drop=True)
admissions.insert(0, "admission_id", [f"H{i:06d}" for i in range(1, len(admissions) + 1)])
admissions = admissions.drop(columns="patient_idx")

# ---------------------------------------------------------------- ED visits
ed_rows = []
HOUR_P_NORMAL = np.r_[np.full(7, 0.02), np.full(10, 0.055), np.full(7, 0.04)]
HOUR_P_NORMAL /= HOUR_P_NORMAL.sum()
HOUR_P_RAMADAN = np.r_[np.full(6, 0.05), np.full(12, 0.02), np.full(6, 0.07)]
HOUR_P_RAMADAN /= HOUR_P_RAMADAN.sum()
flu = np.isin(DAYS.month, [12, 1, 2])
ram_days = ramadan_flag(pd.Series(DAYS))
for _, b in branches.iterrows():
    base = b["total_beds"] * 0.38           # ~ 30-57 visits a day depending on size
    years = (DAYS - START).days / 365
    mean = (base * (1.07 ** years)
            * np.where(flu, 1.25, 1.0) * np.where(np.isin(DAYS.month, [7, 8]), 0.85, 1.0)
            * np.where(np.isin(DAYS.dayofweek, [4, 5]), 1.12, 1.0))   # Fri/Sat nights busy
    counts = rng.poisson(mean)
    for day, c, ram in zip(DAYS, counts, ram_days):
        # Ramadan: arrivals peak after iftar (evening/night); normal days peak in daytime
        hrs = rng.choice(24, c, p=HOUR_P_RAMADAN if ram else HOUR_P_NORMAL)
        triage = rng.choice([1, 2, 3, 4, 5], c, p=[0.02, 0.10, 0.38, 0.35, 0.15])
        load = c / base                         # busier day -> longer waits
        wait = rng.gamma(2, 12 * load ** 1.5, c) * np.array([0.05, 0.3, 1.0, 1.3, 1.5])[triage - 1]
        admitted = rng.random(c) < np.array([0.75, 0.45, 0.15, 0.04, 0.01])[triage - 1]
        ed_rows.append(pd.DataFrame({
            "branch_id": b["branch_id"],
            "arrival_datetime": day + pd.to_timedelta(hrs, unit="h") + pd.to_timedelta(rng.integers(0, 60, c), unit="m"),
            "triage_level": triage,
            "wait_minutes": np.round(wait).astype(int),
            "admitted": admitted,
        }))
ed_visits = pd.concat(ed_rows, ignore_index=True).sort_values("arrival_datetime").reset_index(drop=True)
ed_visits.insert(0, "ed_visit_id", [f"E{i:06d}" for i in range(1, len(ed_visits) + 1)])
ed_visits.insert(1, "patient_id", rng.choice(patients["patient_id"], len(ed_visits)))

# ---------------------------------------------------------------- claims
pt = patients.set_index("patient_id")
att = appointments[appointments["status"] == "Attended"]
op = pd.DataFrame({
    "encounter_type": "Outpatient",
    "encounter_id": att["appointment_id"].to_numpy(),
    "patient_id": att["patient_id"].to_numpy(),
    "branch_id": att["branch_id"].to_numpy(),
    "service_date": att["appointment_datetime"].dt.normalize().to_numpy(),
    "claim_amount_aed": (att["consultation_fee_aed"].to_numpy()
                         + np.round(rng.gamma(1.5, 250, len(att)) * (rng.random(len(att)) < 0.6))),
})
ip = pd.DataFrame({
    "encounter_type": "Inpatient",
    "encounter_id": admissions["admission_id"].to_numpy(),
    "patient_id": admissions["patient_id"].to_numpy(),
    "branch_id": admissions["branch_id"].to_numpy(),
    "service_date": admissions["discharge_datetime"].dt.normalize().to_numpy(),
    "claim_amount_aed": np.round(admissions["length_of_stay_days"].to_numpy() * rng.uniform(1800, 3500, len(admissions))
                                 + rng.gamma(2, 3000, len(admissions))),
})
claims = pd.concat([op, ip], ignore_index=True)
n = len(claims)
claims["insurer"] = pt.loc[claims["patient_id"], "insurer"].to_numpy()
claims["insurance_plan"] = pt.loc[claims["patient_id"], "insurance_plan"].to_numpy()
claims["days_to_submit"] = np.clip(rng.exponential(8, n).astype(int) + 1, 1, 90)
claims["submission_date"] = pd.to_datetime(claims["service_date"]) + pd.to_timedelta(claims["days_to_submit"], unit="D")
claims["preauth_required"] = (claims["encounter_type"] == "Inpatient") | (claims["claim_amount_aed"] > 1200)
claims["preauth_obtained"] = claims["preauth_required"] & (rng.random(n) < 0.88)
claims["documents_complete"] = rng.random(n) < 0.91
claims["coding_mismatch_flag"] = rng.random(n) < 0.06

strict = claims["insurer"].map({"Insurer A": 0.0, "Insurer B": 0.25, "Insurer C": 0.1,
                                "Insurer D": 0.45, "Insurer E": 0.2}).to_numpy()
no_pa = (claims["preauth_required"] & ~claims["preauth_obtained"]).to_numpy()
late = (claims["days_to_submit"] > 30).to_numpy()
clogit = (-4.2 + 3.8 * no_pa + 3.2 * claims["coding_mismatch_flag"].to_numpy()
          + 2.8 * ~claims["documents_complete"].to_numpy() + 2.4 * late + strict
          + 0.25 * (claims["insurance_plan"] == "Basic").to_numpy())
rejected = rng.random(n) < sigmoid(clogit)
partial = ~rejected & (rng.random(n) < 0.06)

reason = np.full(n, None, dtype=object)
reason[rejected & late] = "Late submission"
reason[rejected & ~claims["documents_complete"].to_numpy()] = "Missing documentation"
reason[rejected & claims["coding_mismatch_flag"].to_numpy()] = "Diagnosis/procedure coding mismatch"
reason[rejected & no_pa] = "No prior authorization"
other = rejected & (reason == None)  # noqa: E711
reason[other] = rng.choice(["Not medically necessary", "Service not covered by plan"], other.sum())

claims["claim_status"] = np.where(rejected, "Rejected", np.where(partial, "Partially Approved", "Approved"))
claims["rejection_reason"] = reason
claims["approved_amount_aed"] = np.where(rejected, 0, np.where(
    partial, np.round(claims["claim_amount_aed"] * rng.uniform(0.5, 0.9, n)), claims["claim_amount_aed"]))
claims = claims.sort_values("submission_date").reset_index(drop=True)
claims.insert(0, "claim_id", [f"C{i:06d}" for i in range(1, n + 1)])

# ---------------------------------------------------------------- save
tables = {"branches": branches, "doctors": doctors, "patients": patients,
          "appointments": appointments, "admissions": admissions,
          "ed_visits": ed_visits, "claims": claims}
for name, df in tables.items():
    df.to_csv(OUT / f"{name}.csv", index=False)
    print(f"  {name:<13} {len(df):>9,} rows  ->  {OUT / (name + '.csv')}")
print("Done. All data is synthetic.")
