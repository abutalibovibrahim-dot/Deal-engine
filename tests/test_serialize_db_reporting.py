"""Serialisation round-trip, DB persistence & versioning, and Excel export."""

from __future__ import annotations

import sqlite3

from data import db
from engine.reporting import export_deal_xlsx
from engine.serialize import deal_input_from_dict, deal_input_to_dict, to_dict
from engine.underwriting import underwrite


# --- Serialisation ----------------------------------------------------------
def test_deal_input_round_trip(sample_deal):
    d = deal_input_to_dict(sample_deal)
    back = deal_input_from_dict(d)
    assert back.property.market_code == sample_deal.property.market_code
    assert back.project.archetype == sample_deal.project.archetype
    assert back.exit.exit_price_per_m2 == sample_deal.exit.exit_price_per_m2


def test_result_serialises_to_primitives(sample_deal):
    r = underwrite(sample_deal)
    d = to_dict(r)
    # archetype enum -> value; nested cost lines -> dicts.
    assert d["archetype"] == "substantial"
    assert isinstance(d["acquisition_lines"], list)
    assert "amount" in d["acquisition_lines"][0]


# --- Database ---------------------------------------------------------------
def _mem_conn() -> sqlite3.Connection:
    conn = db.connect(":memory:")
    db.init_db(conn)
    return conn


def test_init_creates_all_tables():
    conn = _mem_conn()
    names = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    )}
    for t in ("countries", "markets", "market_snapshots", "deals", "comps",
              "projects", "project_actuals", "assumptions"):
        assert t in names


def test_save_and_read_deal(sample_deal):
    conn = _mem_conn()
    r = underwrite(sample_deal)
    deal_id = db.save_deal(
        conn, market_code="PT", address="Synthetic 1", archetype="substantial",
        inputs=deal_input_to_dict(sample_deal), result=to_dict(r),
        assumptions_version=r.assumptions_version, deal_score=r.deal_score,
        annualised_return=r.annualised_return, passes_hurdle=r.passes_hurdle,
    )
    row = db.get_deal(conn, deal_id)
    assert row is not None
    assert row["market_code"] == "PT"
    assert len(db.list_deals(conn)) == 1


def test_assumption_versioning_supersedes():
    conn = _mem_conn()
    db.record_assumption(conn, "PT", "renovation.works_per_m2", 600, "2026.1", "seed")
    db.record_assumption(conn, "PT", "renovation.works_per_m2", 650, "2026.2", "proj-1")
    current = db.current_assumption(conn, "PT", "renovation.works_per_m2")
    assert current["value"] == 650
    history = db.assumption_history(conn, "PT", "renovation.works_per_m2")
    assert len(history) == 2          # old value retained, not deleted


# --- Reporting --------------------------------------------------------------
def test_export_xlsx_returns_bytes(sample_deal):
    r = underwrite(sample_deal)
    data = export_deal_xlsx(r, address="Synthetic 1")
    assert isinstance(data, bytes) and len(data) > 0
    assert data[:2] == b"PK"          # xlsx is a zip archive
