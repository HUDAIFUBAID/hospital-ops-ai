"""
STEP 1B - Load the CSV files into a DuckDB database
===================================================
DuckDB is a free database that lives in ONE file (hospital.duckdb).
No server to install - like SQLite, but built for analytics.

Run:  python load_to_duckdb.py
"""

from pathlib import Path

import duckdb

RAW = Path("data/raw")
DB = Path("data/hospital.duckdb")

TABLES = ["branches", "doctors", "patients", "appointments",
          "admissions", "ed_visits", "claims"]

con = duckdb.connect(str(DB))
for t in TABLES:
    # read_csv_auto detects column types (dates, numbers, true/false) automatically
    con.execute(f"CREATE OR REPLACE TABLE {t} AS SELECT * FROM read_csv_auto('{RAW / t}.csv')")
    n = con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    print(f"  loaded {t:<13} {n:>9,} rows")
con.close()
print(f"Database ready: {DB}")
