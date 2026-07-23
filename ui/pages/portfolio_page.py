"""Portfolio — live projects, budget vs actual, and assumption feedback.

On completion the app OFFERS to update default assumptions from actuals — a
prompted suggestion requiring confirmation, never automatic (SPEC section 7).
"""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from data import db
from engine.portfolio import budget_variance, suggest_reno_cost_per_m2


def render(conn) -> None:
    st.header("Portfolio")
    projects = db.list_projects(conn)
    if not projects:
        st.info("No live projects. Promote an acquired deal from the Deal Archive.")
        return

    labels = {p["id"]: f"Project #{p['id']} (deal #{p['deal_id']})" for p in projects}
    pid = st.selectbox("Project", list(labels), format_func=lambda i: labels[i])
    project = next(p for p in projects if p["id"] == pid)
    deal = db.get_deal(conn, project["deal_id"])
    result = json.loads(deal["result_json"]) if deal else {}

    # Planned cost lines from the underwriting result.
    planned = {l["label"]: l["amount"] for l in (
        result.get("acquisition_lines", []) + result.get("renovation_lines", [])
        + result.get("holding_lines", []) + result.get("exit_lines", [])
    )}

    st.subheader("Record an actual")
    with st.form("actual"):
        line = st.selectbox("Cost line", list(planned) or ["(no planned lines)"])
        actual_amount = st.number_input("Actual amount (€)", min_value=0.0, value=0.0)
        milestone = st.text_input("Milestone (e.g. deed, works_complete, sold)", "")
        actual_date = st.text_input("Date (YYYY-MM-DD)", "")
        note = st.text_input("Note", "")
        if st.form_submit_button("Add actual"):
            db.add_actual(conn, pid, line, planned.get(line), actual_amount,
                          milestone or None, actual_date or None, note or None)
            st.success("Actual recorded.")

    actuals = db.actuals_for_project(conn, pid)
    actual_map = {a["cost_line"]: a["actual_amount"] for a in actuals}

    st.subheader("Budget vs actual")
    variances = budget_variance(planned, actual_map)
    st.dataframe(pd.DataFrame([{
        "Cost line": v.cost_line, "Planned (€)": round(v.planned, 0),
        "Actual (€)": round(v.actual, 0), "Δ (€)": round(v.delta, 0),
        "Δ %": f"{v.pct:.0%}",
    } for v in variances]), use_container_width=True, hide_index=True)

    st.subheader("Milestones")
    ms = [{"Milestone": a["milestone"], "Date": a["actual_date"], "Note": a["note"]}
          for a in actuals if a["milestone"]]
    if ms:
        st.dataframe(pd.DataFrame(ms), use_container_width=True, hide_index=True)
    st.caption(f"Planned cycle: {project['planned_cycle_months']} months.")

    # Assumption feedback — prompted, never automatic.
    st.subheader("Update assumptions from actuals (requires confirmation)")
    st.caption("This is how three completed projects become a track record.")
    works_actual = actual_map.get("Works cost")
    if works_actual:
        inputs = json.loads(deal["inputs_json"])
        area = inputs["property"]["area_m2"]
        current = db.current_assumption(conn, "PT", "renovation.works_per_m2")
        suggestion = suggest_reno_cost_per_m2(
            area_m2=area, actual_works_cost=works_actual,
            current_default=current["value"] if current else None,
            project_ref=str(pid), completed_on="2026-07-23",
        )
        st.info(suggestion.rationale)
        if st.button("✅ Confirm & record this assumption update"):
            db.record_assumption(conn, suggestion.scope, suggestion.key,
                                 suggestion.new_value, "portfolio-actuals", suggestion.source)
            st.success(f"Recorded {suggestion.key} = {suggestion.new_value} (prior kept in history).")
    else:
        st.caption("Record an actual against 'Works cost' to see an assumption suggestion.")
