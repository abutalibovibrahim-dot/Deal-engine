"""New Deal page — input form, live results, sensitivity table, save.

Thin shell: gathers inputs, calls the engine, renders the full breakdown. No
financial logic here.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from data import db
from engine.config import available_country_codes
from engine.models import (
    Archetype,
    Condition,
    DealInput,
    ExitInput,
    PermitStatus,
    ProjectInput,
    PropertyInput,
    RenovationScope,
)
from engine.reporting import export_deal_xlsx
from engine.serialize import deal_input_to_dict, to_dict
from engine.underwriting import underwrite
from ui.state import eur, pct

_PERMIT_ICON = {
    PermitStatus.NOT_REQUIRED: "🟢",
    PermitStatus.REQUIRED: "🟠",
    PermitStatus.UNCERTAIN: "🔴",
}


def render(conn) -> None:
    st.header("New Deal")
    st.caption(
        "All figures below are provisional until every TO VERIFY value is "
        "confirmed with counsel/fiduciary. Warnings list what is unverified."
    )

    with st.form("new_deal"):
        c1, c2, c3 = st.columns(3)
        with c1:
            st.subheader("Property")
            market = st.selectbox("Market", available_country_codes())
            address = st.text_input("Address", "")
            area = st.number_input("Area (m²)", min_value=1.0, value=100.0, step=1.0)
            asking = st.number_input("Asking price (€)", min_value=0.0,
                                     value=200_000.0, step=5_000.0)
            condition = st.selectbox("Condition", [c.value for c in Condition], index=1)
            floor = st.number_input("Floor", min_value=0, value=1, step=1)
            has_lift = st.checkbox("Lift", value=False)
            has_outdoor = st.checkbox("Outdoor space", value=False)
            has_parking = st.checkbox("Parking", value=False)
        with c2:
            st.subheader("Project")
            archetype = st.selectbox("Archetype", [a.value for a in Archetype])
            scope = st.selectbox("Renovation scope", [s.value for s in RenovationScope])
            cycle = st.number_input("Planned cycle (months)", min_value=1, value=13, step=1)
            reno_mode = st.radio("Renovation cost as", ["Total (€)", "Per m² (€/m²)"])
            reno_total = st.number_input("Renovation total (€)", min_value=0.0,
                                         value=60_000.0, step=1_000.0)
            reno_per_m2 = st.number_input("Renovation €/m²", min_value=0.0,
                                          value=600.0, step=50.0)
            contingency_override = st.number_input(
                "Contingency override (fraction, 0 = use config)",
                min_value=0.0, max_value=1.0, value=0.0, step=0.01)
            is_pilot = st.checkbox("Pilot override (allow cycle below floor)", value=False)
        with c3:
            st.subheader("Exit")
            exit_pm2 = st.number_input("Exit price €/m²", min_value=0.0,
                                       value=3_800.0, step=50.0)
        submitted = st.form_submit_button("Underwrite")

    if not submitted:
        return

    deal = DealInput(
        property=PropertyInput(
            market_code=market, area_m2=area, asking_price=asking,
            condition=Condition(condition), address=address, floor=floor,
            has_lift=has_lift, has_outdoor=has_outdoor, has_parking=has_parking,
        ),
        project=ProjectInput(
            archetype=Archetype(archetype),
            renovation_scope=RenovationScope(scope),
            cycle_months=int(cycle),
            reno_cost_total=reno_total if reno_mode.startswith("Total") else None,
            reno_cost_per_m2=reno_per_m2 if reno_mode.startswith("Per") else None,
            is_pilot_override=is_pilot,
            contingency_rate=contingency_override or None,
        ),
        exit=ExitInput(exit_price_per_m2=exit_pm2),
    )

    st.session_state["last_deal"] = {
        "deal": deal,
        "result": underwrite(deal),
        "address": address,
    }

    # Render from session_state so Save/Export reruns don't lose the result.
    data = st.session_state.get("last_deal")
    if data:
        _render_result(conn, data["deal"], data["result"], data["address"])


def _render_result(conn, deal: DealInput, r, address: str) -> None:
    # Headline
    verdict = "PASSES hurdle" if r.passes_hurdle else "FAILS hurdle"
    st.subheader(f"{'✅' if r.passes_hurdle else '❌'} {verdict} — score {r.deal_score}/100")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Annualised return", pct(r.annualised_return),
              delta=pct(r.annualised_return - r.hurdle_annualised))
    m2.metric("Profit on cost", pct(r.profit_on_cost))
    m3.metric("Gross profit", eur(r.gross_profit))
    m4.metric("Total investment", eur(r.total_investment))

    # Warnings first — they matter most.
    if r.warnings:
        with st.expander(f"⚠️ {len(r.warnings)} warning(s) — read before trusting output",
                         expanded=True):
            for w in r.warnings:
                st.warning(w)

    # Permit
    st.markdown(
        f"**Permit:** {_PERMIT_ICON[r.permit.status]} `{r.permit.status.value}` — "
        f"{r.permit.reason}"
    )

    # Cost stack
    st.subheader("Cost stack")
    rows = [
        {"Section": l.section, "Line": l.label, "Amount (€)": round(l.amount, 2),
         "Verified": "yes" if l.verified else "TO VERIFY", "Source": l.source}
        for l in r.all_cost_lines()
    ]
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    s1, s2, s3, s4 = st.columns(4)
    s1.metric("Acquisition", eur(r.acquisition_total))
    s2.metric("Renovation", eur(r.renovation_total))
    s3.metric("Holding", eur(r.holding_total))
    s4.metric("Net sale proceeds", eur(r.net_sale_proceeds))

    # After-tax to Geneva (separate)
    with st.expander("After-tax to the Geneva Sàrl (reported separately)"):
        st.write(f"Dividend withholding: {eur(r.dividend_withholding)}")
        st.write(f"Net landing in Geneva (participation exemption): {eur(r.net_to_geneva)}")

    # Sensitivity
    st.subheader("Sensitivity")
    st.caption("The combined downside case is the number that matters.")
    sens_rows = [
        {"Scenario": s.label, "Annualised": pct(s.annualised_return),
         "Profit on cost": pct(s.profit_on_cost), "Gross profit": round(s.gross_profit, 0),
         "Passes": "✅" if s.passes_hurdle else "❌"}
        for s in r.sensitivity
    ]
    cd = r.combined_downside
    sens_rows.append({
        "Scenario": f"➡️ {cd.label}", "Annualised": pct(cd.annualised_return),
        "Profit on cost": pct(cd.profit_on_cost), "Gross profit": round(cd.gross_profit, 0),
        "Passes": "✅" if cd.passes_hurdle else "❌",
    })
    st.dataframe(pd.DataFrame(sens_rows), use_container_width=True, hide_index=True)
    b1, b2 = st.columns(2)
    b1.metric("Break-even exit €/m²", eur(r.breakeven_exit_price_per_m2))
    b2.metric("Exit erosion absorbed before < hurdle", pct(r.exit_erosion_headroom))

    # Save + export
    st.subheader("Save / export")
    col_save, col_dl = st.columns(2)
    with col_save:
        if st.button("💾 Save deal to archive"):
            deal_id = db.save_deal(
                conn, market_code=deal.property.market_code, address=address,
                archetype=deal.project.archetype.value,
                inputs=deal_input_to_dict(deal), result=to_dict(r),
                assumptions_version=r.assumptions_version, deal_score=r.deal_score,
                annualised_return=r.annualised_return, passes_hurdle=r.passes_hurdle,
            )
            st.success(f"Saved as deal #{deal_id}.")
    with col_dl:
        st.download_button(
            "⬇️ Export to Excel", data=export_deal_xlsx(r, address),
            file_name="deal.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
