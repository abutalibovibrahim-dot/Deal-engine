"""Deal Archive — all saved deals, sortable/filterable by score, market, status."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from data import db
from engine.models import DealStatus


def render(conn) -> None:
    st.header("Deal Archive")
    deals = db.list_deals(conn)
    if not deals:
        st.info("No deals saved yet. Underwrite one on the New Deal page.")
        return

    markets = sorted({d["market_code"] for d in deals})
    c1, c2, c3 = st.columns(3)
    market_filter = c1.multiselect("Market", markets, default=markets)
    status_filter = c2.multiselect(
        "Status", [s.value for s in DealStatus], default=[s.value for s in DealStatus]
    )
    min_score = c3.slider("Min score", 0, 100, 0)

    rows = []
    for d in deals:
        if d["market_code"] not in market_filter:
            continue
        if d["status"] not in status_filter:
            continue
        if (d["deal_score"] or 0) < min_score:
            continue
        rows.append({
            "ID": d["id"], "Market": d["market_code"], "Address": d["address"],
            "Archetype": d["archetype"], "Status": d["status"],
            "Score": d["deal_score"],
            "Annualised": f"{(d['annualised_return'] or 0):.1%}",
            "Passes": "✅" if d["passes_hurdle"] else "❌",
            "Assumptions": d["assumptions_version"],
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

    st.subheader("Manage a deal")
    ids = [d["id"] for d in deals]
    sel = st.selectbox("Deal ID", ids)
    deal = db.get_deal(conn, sel)
    if deal:
        c1, c2 = st.columns(2)
        new_status = c1.selectbox(
            "Set status", [s.value for s in DealStatus],
            index=[s.value for s in DealStatus].index(deal["status"]),
        )
        if c1.button("Update status"):
            db.update_deal_status(conn, sel, new_status)
            st.success(f"Deal #{sel} → {new_status}")
        if c2.button("Promote to project (Portfolio)"):
            result = json.loads(deal["result_json"])
            db.create_project(conn, sel, planned_cycle_months=result.get("cycle_months", 0))
            db.update_deal_status(conn, sel, DealStatus.ACQUIRED.value)
            st.success(f"Deal #{sel} promoted to a live project.")
        with st.expander("Full stored result (reproducible under its assumptions version)"):
            st.json(json.loads(deal["result_json"]))
