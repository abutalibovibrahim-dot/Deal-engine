"""Deal Engine — Streamlit entry point.

Run with:  streamlit run app.py

This file is a thin router. All financial logic lives in the `engine` package;
all persistence in `data.db`. The UI only gathers inputs, calls those, and
renders results (architectural rule #1).
"""

from __future__ import annotations

import streamlit as st

from ui.pages import (
    assistant_page,
    assumptions_page,
    comps_page,
    deal_archive,
    market_radar_page,
    new_deal,
    portfolio_page,
)
from ui.state import get_conn

st.set_page_config(page_title="Deal Engine", page_icon="🏗️", layout="wide")

PAGES = {
    "New Deal": new_deal.render,
    "Deal Archive": deal_archive.render,
    "Comps": comps_page.render,
    "Market Radar": market_radar_page.render,
    "Portfolio": portfolio_page.render,
    "Assumptions": assumptions_page.render,
    "Assistant": assistant_page.render,
}


def main() -> None:
    conn = get_conn()
    st.sidebar.title("🏗️ Deal Engine")
    st.sidebar.caption("Internal underwriting & market intelligence")
    choice = st.sidebar.radio("Go to", list(PAGES))
    st.sidebar.divider()
    st.sidebar.warning(
        "Outputs are provisional until every TO VERIFY rate is confirmed with "
        "counsel/fiduciary. See the Assumptions page."
    )
    PAGES[choice](conn)


if __name__ == "__main__":
    main()
