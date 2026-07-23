"""Assistant — AI extraction & radar summarisation. Drafts only, never auto-saved."""

from __future__ import annotations

import json

import streamlit as st

from data import db
from engine.ai_assistant import AIUnavailable, extract_listing, summarise_radar


def render(conn) -> None:
    st.header("Assistant")
    st.caption("The AI layer extracts and summarises only. It never decides, and "
               "nothing it produces is saved without your confirmation.")

    tab_extract, tab_summary = st.tabs(["Listing extraction", "Radar summary"])

    with tab_extract:
        listing = st.text_area("Paste listing text", height=200)
        if st.button("Extract (draft)"):
            if not listing.strip():
                st.warning("Paste a listing first.")
            else:
                try:
                    draft = extract_listing(listing)
                except AIUnavailable as exc:
                    st.error(str(exc))
                else:
                    st.success("Draft extracted — review before using. Nothing was saved.")
                    st.json(draft.fields)
                    if draft.risks:
                        st.subheader("Flagged risks")
                        for risk in draft.risks:
                            st.warning(risk)
                    if draft.notes:
                        st.caption(draft.notes)

    with tab_summary:
        st.caption("Summarise the latest market snapshots vs previous quarters.")
        if st.button("Summarise radar"):
            markets = db.list_markets(conn)
            current, previous = [], []
            for m in markets:
                snaps = db.snapshots_for_market(conn, m["id"])
                if not snaps:
                    continue
                label = f"{m['municipality']} ({m['country_code']})"
                current.append({"market": label, "quarter": snaps[-1]["quarter"],
                                "score": snaps[-1]["weighted_total"]})
                if len(snaps) >= 2:
                    previous.append({"market": label, "quarter": snaps[-2]["quarter"],
                                     "score": snaps[-2]["weighted_total"]})
            if not current:
                st.info("No snapshots to summarise yet.")
            else:
                try:
                    text = summarise_radar(current, previous or None)
                except AIUnavailable as exc:
                    st.error(str(exc))
                else:
                    st.write(text)
