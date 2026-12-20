"""
Step 6 test: does every page of the web app load, show the right numbers,
and can the online version rebuild the database by itself?

Run:  python test_step6.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import warnings

import duckdb

warnings.filterwarnings("ignore")
import logging  # noqa: E402
logging.getLogger("streamlit").setLevel(logging.ERROR)
from streamlit.testing.v1 import AppTest  # noqa: E402

passed, failed = 0, 0


def check(label, ok, detail=""):
    global passed, failed
    if ok:
        passed += 1
        print(f"  PASS  {label}")
    else:
        failed += 1
        print(f"  FAIL  {label}  {detail}")


def run(page):
    at = AppTest.from_file(page, default_timeout=180)
    at.run()
    return at


print("\n[1] Every page loads without errors")
pages = {p: run(p) for p in ["streamlit_app.py", "app/views/overview.py", "app/views/forecast.py",
                             "app/views/risk.py", "app/views/ask.py", "app/views/about.py"]}
for p, at in pages.items():
    check(f"{p} loads", not at.exception, at.exception[0].value if at.exception else "")

print("\n[2] Overview shows the same numbers as Power BI / SQL")
m = {x.label: x.value for x in pages["app/views/overview.py"].metric}
for label, want in [("No-show rate", "18.6%"), ("30-day readmissions", "17.9%"), ("Bed occupancy", "73.4%"),
                    ("Claim rejection rate", "8.0%")]:
    check(f"{label} = {want}", m.get(label) == want, m.get(label))
at = AppTest.from_file("app/views/overview.py", default_timeout=180)
at.run()
at.multiselect[1].set_value(["Deira"]).run()
m2 = {x.label: x.value for x in at.metric}
check("branch filter works (Deira only -> different money at risk)",
      m2.get("Total money at risk") != m.get("Total money at risk"), m2.get("Total money at risk"))

print("\n[3] Forecast page")
f = {x.label: x.value for x in pages["app/views/forecast.py"].metric}
check("backtest errors shown (5.5% ED, 4.9% beds)",
      f.get("ED forecast error (backtest)") == "5.5%" and f.get("Beds forecast error (backtest)") == "4.9%")
check("Jan-Mar 2026 ED visits about 278/day", f.get("ED visits / day (forecast)") == "278")
check("table of highest-risk days shown", len(pages["app/views/forecast.py"].dataframe) == 1)

print("\n[4] Risk checker")
r = pages["app/views/risk.py"]
check("3 risk models shown with a suggested action each", len(r.success) == 3)
reasons = [x.value for x in r.markdown if x.value.startswith(("🔺", "🔻"))]
check("each model gives 3 reasons (9 in total)", len(reasons) == 9, len(reasons))
at = AppTest.from_file("app/views/risk.py", default_timeout=180)
at.run()
before = [x.value for x in at.markdown if "average is" in x.value][2]
at.radio(key="c6").set_value("Yes").run()            # pre-approval obtained -> claim should become low risk
after = [x.value for x in at.markdown if "average is" in x.value][2]
check("claim: getting the pre-approval lowers the risk band", before.startswith("**High") and
      after.startswith("**Low"), f"{before[:12]} -> {after[:12]}")

print("\n[5] Ask the AI page")
a = pages["app/views/ask.py"]
has_key = bool(os.getenv("GEMINI_API_KEY")) or os.path.exists(".env")
check("page loads; shows the chat box when a key is set, or a clear setup message when not",
      (len(a.chat_input) == 1) if has_key else (len(a.warning) == 1))

print("\n[6] Online version can rebuild the database by itself (as on Streamlit Cloud)")
tmp = tempfile.mkdtemp()
for f_ in ["generate_data.py", "load_to_duckdb.py"]:
    shutil.copy(f_, tmp)
subprocess.run([sys.executable, "generate_data.py"], cwd=tmp, check=True, capture_output=True)
subprocess.run([sys.executable, "load_to_duckdb.py"], cwd=tmp, check=True, capture_output=True)
q = "SELECT (SELECT COUNT(*) FROM appointments), (SELECT ROUND(SUM(claim_amount_aed)) FROM claims)"
new = duckdb.connect(os.path.join(tmp, "data", "hospital.duckdb"), read_only=True).execute(q).fetchone()
old = duckdb.connect("data/hospital.duckdb", read_only=True).execute(q).fetchone()
check("rebuilt database is identical (same rows, same AED totals)", new == old, f"{new} vs {old}")
shutil.rmtree(tmp, ignore_errors=True)

print("\n[7] Ready for Streamlit Cloud")
req = open("requirements.txt").read()
check("requirements.txt lists streamlit and plotly", "streamlit" in req and "plotly" in req)
gi = open(".gitignore").read()
check(".env and secrets.toml are never uploaded", ".env" in gi and "secrets.toml" in gi)
check("saved models and forecast files are present (needed online)",
      all(os.path.exists(p) for p in ["models/no_show.joblib", "models/readmission.joblib",
                                      "models/claim_rejection.joblib",
                                      "outputs/forecast/forecast_daily_by_branch.csv"]))

print(f"\nRESULT: {passed}/{passed + failed} checks passed" + (" - done" if failed == 0 else " - FIX NEEDED"))
