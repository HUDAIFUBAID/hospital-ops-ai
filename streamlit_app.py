"""
Step 6 - The web app. Run locally:   streamlit run streamlit_app.py
"""
import os
import sys

import streamlit as st

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.chdir(ROOT)

st.set_page_config(page_title="Hospital Operations Intelligence", page_icon="🏥", layout="wide")

from app.data import ensure_database  # noqa: E402

ensure_database()

pages = [
    st.Page("app/views/overview.py", title="Overview", icon="📊", default=True),
    st.Page("app/views/forecast.py", title="Forecast 2026", icon="📈"),
    st.Page("app/views/risk.py", title="Risk checker", icon="🩺"),
    st.Page("app/views/ask.py", title="Ask the AI", icon="💬"),
    st.Page("app/views/about.py", title="About", icon="ℹ️"),
]
nav = st.navigation(pages)
with st.sidebar:
    st.markdown("### 🏥 Hospital Ops AI")
    st.caption("Operations intelligence - synthetic data for a portfolio project")
nav.run()
