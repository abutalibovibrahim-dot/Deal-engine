"""Comps — paste/enter comparables, get a valuation range + confidence."""

from __future__ import annotations

from datetime import date

import pandas as pd
import streamlit as st

from engine.comps import value_comps
from engine.config import available_country_codes
from engine.models import Comp, Condition, PropertyInput
from ui.state import eur

_TEMPLATE = pd.DataFrame([
    {"price": 350000, "area_m2": 100, "condition": "good", "floor": 2,
     "has_lift": True, "has_outdoor": True, "distance_km": 0.5,
     "is_sold": True, "observed": "2026-04-01"},
    {"price": 380000, "area_m2": 100, "condition": "renovated", "floor": 3,
     "has_lift": True, "has_outdoor": False, "distance_km": 1.0,
     "is_sold": False, "observed": "2026-03-01"},
])


def render(conn) -> None:
    st.header("Comps")
    st.caption("Enter 10–30 comparables. Small or dispersed samples are flagged loudly.")

    c1, c2, c3 = st.columns(3)
    market = c1.selectbox("Market", available_country_codes())
    subj_area = c2.number_input("Subject area (m²)", min_value=1.0, value=100.0)
    subj_condition = c3.selectbox("Subject condition", [c.value for c in Condition], index=2)
    c4, c5, c6 = st.columns(3)
    subj_floor = c4.number_input("Subject floor", min_value=0, value=2)
    subj_lift = c5.checkbox("Subject lift", value=True)
    subj_outdoor = c6.checkbox("Subject outdoor", value=True)

    st.markdown("**Comparables** (edit the table; add rows as needed)")
    edited = st.data_editor(_TEMPLATE, num_rows="dynamic", use_container_width=True)

    if not st.button("Value from comps"):
        return

    comps: list[Comp] = []
    for _, row in edited.iterrows():
        try:
            observed = date.fromisoformat(str(row["observed"])) if row.get("observed") else None
        except ValueError:
            observed = None
        comps.append(Comp(
            price=float(row["price"]), area_m2=float(row["area_m2"]),
            condition=Condition(str(row["condition"])), floor=int(row["floor"]),
            has_lift=bool(row["has_lift"]), has_outdoor=bool(row["has_outdoor"]),
            distance_km=float(row.get("distance_km", 0) or 0),
            is_sold=bool(row["is_sold"]), observed=observed,
        ))

    subject = PropertyInput(
        market_code=market, area_m2=subj_area, asking_price=0.0,
        condition=Condition(subj_condition), floor=subj_floor,
        has_lift=subj_lift, has_outdoor=subj_outdoor,
    )
    v = value_comps(subject, comps)

    st.subheader(f"Valuation €/m² — confidence: {v.confidence.upper()}")
    m1, m2, m3 = st.columns(3)
    m1.metric("Low", eur(v.low))
    m2.metric("Central", eur(v.central))
    m3.metric("High", eur(v.high))
    st.write(f"Implied subject value (central × area): **{eur(v.central * subj_area)}**")

    for reason in v.confidence_reasons:
        st.caption(reason)
    for w in v.warnings:
        st.warning(w)

    st.subheader("Adjusted comps")
    rows = [{
        "€/m² raw": round(a.source.raw_price_per_m2, 0),
        "€/m² adjusted": round(a.adjusted_price_per_m2, 0),
        "sold": a.source.is_sold, "outlier": "⚠️" if a.is_outlier else "",
    } for a in v.adjusted_comps]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
