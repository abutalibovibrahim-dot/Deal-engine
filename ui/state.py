"""Shared UI helpers: cached DB connection, seeding, and formatting.

The only place the UI is allowed to touch persistence is via the db module.
"""

from __future__ import annotations

import streamlit as st

from data import db
from engine.config import load_country_profile, load_radar_config


@st.cache_resource
def get_conn():
    """One shared SQLite connection for the app session."""
    conn = db.connect(check_same_thread=False)
    db.init_db(conn)
    _seed(conn)
    return conn


def _seed(conn) -> None:
    """Seed reference data (countries + radar market universe) once."""
    for code in ("PT", "CH", "ES"):
        profile = load_country_profile(code)
        db.upsert_country(
            conn, code, profile["country"], profile["currency"], f"config/countries/{code}.yaml"
        )
    for m in load_radar_config()["universe"]:
        db.upsert_market(conn, m["country"], m["region"], m["municipality"], m.get("role", ""))


def eur(x: float) -> str:
    """Format a number as euros."""
    return f"€{x:,.0f}"


def pct(x: float) -> str:
    """Format a fraction as a percentage."""
    return f"{x:.1%}"
