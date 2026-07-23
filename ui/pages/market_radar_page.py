"""Market Radar — scorecard, rankings, quarterly change and history."""

from __future__ import annotations

import json

import pandas as pd
import streamlit as st

from data import db
from engine.market_radar import quarter_change, rank_markets, score_snapshot
from engine.models import MarketSnapshot

_DIMENSION_INPUTS = [
    ("price_income_ratio", "Price/income ratio", 5.0),
    ("price_cagr_3y", "3y price CAGR (fraction)", 0.06),
    ("gross_yield", "Gross rental yield (fraction)", 0.05),
    ("friction_index", "Regulatory friction (0 low – 100 high)", 30.0),
    ("fit_index", "Tax/structure fit (0–100)", 80.0),
    ("reach_index", "Operational reach from Geneva (0–100)", 70.0),
]


def render(conn) -> None:
    st.header("Market Radar")
    st.caption("Portugal is the incumbent benchmark; the radar keeps testing it.")
    markets = db.list_markets(conn)

    tab_score, tab_rank = st.tabs(["Enter snapshot", "Rankings & history"])

    with tab_score:
        labels = [f"{m['municipality']} ({m['country']}) — {m['region']}" for m in markets]
        idx = st.selectbox("Market", range(len(markets)), format_func=lambda i: labels[i])
        market = markets[idx]
        quarter = st.text_input("Quarter", "2026-Q3")
        st.markdown("**Dimension inputs** (record the source of each figure)")
        inputs, sources = {}, {}
        for key, label, default in _DIMENSION_INPUTS:
            c1, c2 = st.columns([1, 2])
            inputs[key] = c1.number_input(label, value=float(default), key=f"in_{key}")
            sources[key] = c2.text_input(f"Source — {label}", "", key=f"src_{key}")

        if st.button("Score & save snapshot"):
            snap = MarketSnapshot(
                country=market["country_code"], region=market["region"],
                municipality=market["municipality"], quarter=quarter, sources=sources,
                **inputs,
            )
            score = score_snapshot(snap)
            db.save_snapshot(
                conn, market["id"], quarter, inputs, sources,
                weighted_total=score.weighted_total, scores=score.dimension_scores,
            )
            st.success(f"Saved {market['municipality']} {quarter}: score {score.weighted_total}/100")
            st.json(score.dimension_scores)

    with tab_rank:
        latest_scores = []
        for m in markets:
            snaps = db.snapshots_for_market(conn, m["id"])
            if not snaps:
                continue
            latest = snaps[-1]
            latest_scores.append({
                "Market": f"{m['municipality']} ({m['country_code']})",
                "Role": m["role"], "Quarter": latest["quarter"],
                "Score": latest["weighted_total"],
            })
        if not latest_scores:
            st.info("No snapshots yet. Enter one in the other tab.")
            return
        df = pd.DataFrame(latest_scores).sort_values("Score", ascending=False)
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.subheader("Score history")
        for m in markets:
            snaps = db.snapshots_for_market(conn, m["id"])
            if len(snaps) < 1:
                continue
            hist = pd.DataFrame([
                {"Quarter": s["quarter"], "Score": s["weighted_total"]} for s in snaps
            ]).set_index("Quarter")
            if not hist.empty:
                st.caption(f"{m['municipality']} ({m['country_code']})")
                st.line_chart(hist)
