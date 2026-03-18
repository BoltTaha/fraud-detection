#!/usr/bin/env python3
"""
Cafeteria Fraud Dashboard – decoupled from the scanner.

Reads from the same SQLite database (data/fraud_state.db) that run_camera.py
writes to. Run side-by-side with the camera:

  Tab 1: python run_camera.py
  Tab 2: streamlit run run_dashboard.py

Uses Streamlit so the dashboard stays responsive; the camera stays in OpenCV.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pandas as pd
import streamlit as st

# DB path next to this script (run from project root)
BASE = Path(__file__).resolve().parent
DB_PATH = BASE / "data" / "fraud_state.db"

st.set_page_config(page_title="Cafeteria Fraud Dashboard", layout="wide")
st.title("Cafeteria Fraud Dashboard")
st.caption("Live view of transactions written by the scanner. Same database as run_camera.py.")

if not DB_PATH.exists():
    st.error(f"Database not found: {DB_PATH}. Run the scanner first to create it.")
    st.stop()

with closing(sqlite3.connect(DB_PATH, check_same_thread=False)) as conn:
    # Recent audit log
    st.subheader("Recent transactions")
    df = pd.read_sql_query(
        "SELECT id, tx_hash, decision, risk_score, breakdown_json, created_at FROM audit_log ORDER BY created_at DESC LIMIT 50",
        conn,
    )
    if df.empty:
        st.info("No transactions yet. Scan a receipt with run_camera.py to see data here.")
    else:
        # Show table; optionally parse breakdown for a friendlier view
        display_df = df[["id", "tx_hash", "decision", "risk_score", "created_at"]].copy()
        display_df.columns = ["ID", "Transaction", "Decision", "Risk score", "Time"]
        st.dataframe(display_df, width="stretch")

        # Expandable breakdown for the latest row
        with st.expander("Latest breakdown (JSON)"):
            try:
                latest = json.loads(df.iloc[0]["breakdown_json"])
                st.json(latest)
            except Exception:
                st.code(df.iloc[0]["breakdown_json"])

    # Seen transaction count (optional)
    st.subheader("Seen transaction IDs")
    count_df = pd.read_sql_query("SELECT COUNT(*) AS total FROM seen_transactions", conn)
    st.metric("Total unique transactions seen", int(count_df.iloc[0]["total"]))
