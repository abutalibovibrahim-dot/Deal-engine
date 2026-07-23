"""Assumptions — view config defaults, TO VERIFY flags, and change history."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import db
from engine.config import available_country_codes, load_country_profile


def _flatten(node, prefix=""):
    """Yield (path, value, verified, source) for every rate node in a profile."""
    if isinstance(node, dict):
        if any(k in node for k in ("rate", "amount", "value")) or "verified" in node:
            num = node.get("rate", node.get("amount", node.get("value")))
            if num is not None:
                yield prefix, num, node.get("verified", True), node.get("source", "")
        for k, v in node.items():
            if k in ("rate", "amount", "value", "type", "base", "verified", "source"):
                continue
            yield from _flatten(v, f"{prefix}.{k}" if prefix else k)


def render(conn) -> None:
    st.header("Assumptions")
    st.caption("Every TO VERIFY value must be confirmed with counsel/fiduciary "
               "before outputs are trusted. Changes are versioned with date + source.")

    code = st.selectbox("Country profile", available_country_codes())
    profile = load_country_profile(code)

    rows = []
    for path, value, verified, source in _flatten(profile):
        rows.append({
            "Assumption": path, "Value": value,
            "Status": "✅ verified" if verified else "🔴 TO VERIFY",
            "Source / note": source,
        })
    df = pd.DataFrame(rows)
    to_verify = df[df["Status"].str.contains("TO VERIFY")]
    st.metric("Unverified assumptions", f"{len(to_verify)} / {len(df)}")
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.subheader("Recorded assumption changes (from portfolio actuals)")
    st.caption("Config edits happen in the YAML files; measured updates are recorded here.")
    key = st.text_input("Assumption key to inspect", "renovation.works_per_m2")
    history = db.assumption_history(conn, code, key)
    if history:
        st.dataframe(pd.DataFrame([{
            "Value": h["value"], "Version": h["version"], "Source": h["source"],
            "Live": "✅" if not h["superseded"] else "", "Recorded": h["created_at"],
        } for h in history]), use_container_width=True, hide_index=True)
    else:
        st.info("No recorded changes for this key yet.")
