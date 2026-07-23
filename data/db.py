"""SQLite storage for Deal Engine.

Single-file database. This module owns all persistence; the financial engine
never touches it (architectural rule #1). Deals store their full input and
result payloads as JSON plus the assumptions version in force, so a historical
deal is always reproducible under the assumptions it was underwritten with
(rule #6).

All functions take an explicit ``sqlite3.Connection`` so tests can run against
an in-memory database. Use :func:`connect` for a file-backed connection.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "deal_engine.db"


# ---------------------------------------------------------------------------
# Connection & schema
# ---------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS countries (
    code            TEXT PRIMARY KEY,          -- 'PT', 'CH', 'ES'
    name            TEXT NOT NULL,
    currency        TEXT NOT NULL,
    profile_path    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS markets (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    country_code    TEXT NOT NULL REFERENCES countries(code),
    region          TEXT NOT NULL,
    municipality    TEXT NOT NULL,
    role            TEXT,                       -- primary/secondary/strategic/watchlist/wildcard
    UNIQUE(country_code, region, municipality)
);

CREATE TABLE IF NOT EXISTS market_snapshots (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    market_id       INTEGER NOT NULL REFERENCES markets(id),
    quarter         TEXT NOT NULL,              -- '2026-Q3'
    inputs_json     TEXT NOT NULL,              -- raw dimension inputs
    sources_json    TEXT NOT NULL,              -- per-figure source
    weighted_total  REAL,                       -- cached score at snapshot time
    scores_json     TEXT,                       -- cached per-dimension scores
    created_at      TEXT NOT NULL,
    UNIQUE(market_id, quarter)
);

CREATE TABLE IF NOT EXISTS deals (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    market_code         TEXT NOT NULL,
    address             TEXT,
    archetype           TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'pipeline',
    inputs_json         TEXT NOT NULL,          -- full DealInput
    result_json         TEXT NOT NULL,          -- full UnderwritingResult breakdown
    assumptions_version TEXT NOT NULL,          -- reproducibility (rule #6)
    deal_score          REAL,
    annualised_return   REAL,
    passes_hurdle       INTEGER,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id         INTEGER REFERENCES deals(id) ON DELETE CASCADE,
    comp_json       TEXT NOT NULL,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS projects (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    deal_id         INTEGER NOT NULL REFERENCES deals(id),
    started_at      TEXT,
    planned_cycle_months INTEGER,
    status          TEXT NOT NULL DEFAULT 'active',
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS project_actuals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id      INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    cost_line       TEXT NOT NULL,              -- which stack line this actual maps to
    planned_amount  REAL,
    actual_amount   REAL,
    milestone       TEXT,                       -- e.g. 'deed', 'works_complete', 'sold'
    actual_date     TEXT,
    note            TEXT,
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assumptions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    scope           TEXT NOT NULL,              -- country code or 'business'
    key             TEXT NOT NULL,              -- dotted path, e.g. 'renovation.works_per_m2'
    value           REAL NOT NULL,
    version         TEXT NOT NULL,
    source          TEXT,                       -- date + source project
    superseded      INTEGER NOT NULL DEFAULT 0,
    created_at      TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(
    db_path: str | Path = DEFAULT_DB_PATH, *, check_same_thread: bool = True
) -> sqlite3.Connection:
    """Open a file-backed connection with sane defaults.

    Args:
        db_path: Path to the SQLite file (or ``:memory:``).
        check_same_thread: Pass ``False`` when the connection is shared across
            Streamlit reruns/threads via ``st.cache_resource``.
    """
    conn = sqlite3.connect(str(db_path), check_same_thread=check_same_thread)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    """Create all tables if they do not exist."""
    conn.executescript(SCHEMA)
    conn.commit()


# ---------------------------------------------------------------------------
# Countries & markets
# ---------------------------------------------------------------------------
def upsert_country(
    conn: sqlite3.Connection, code: str, name: str, currency: str, profile_path: str
) -> None:
    conn.execute(
        """INSERT INTO countries(code, name, currency, profile_path)
           VALUES(?,?,?,?)
           ON CONFLICT(code) DO UPDATE SET
             name=excluded.name, currency=excluded.currency,
             profile_path=excluded.profile_path""",
        (code, name, currency, profile_path),
    )
    conn.commit()


def upsert_market(
    conn: sqlite3.Connection,
    country_code: str,
    region: str,
    municipality: str,
    role: str = "",
) -> int:
    """Insert a market (or return the existing one's id)."""
    conn.execute(
        """INSERT INTO markets(country_code, region, municipality, role)
           VALUES(?,?,?,?)
           ON CONFLICT(country_code, region, municipality)
           DO UPDATE SET role=excluded.role""",
        (country_code, region, municipality, role),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM markets WHERE country_code=? AND region=? AND municipality=?",
        (country_code, region, municipality),
    ).fetchone()
    return int(row["id"])


def list_markets(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM markets ORDER BY country_code, region").fetchall()


# ---------------------------------------------------------------------------
# Market snapshots
# ---------------------------------------------------------------------------
def save_snapshot(
    conn: sqlite3.Connection,
    market_id: int,
    quarter: str,
    inputs: dict[str, Any],
    sources: dict[str, str],
    weighted_total: float | None = None,
    scores: dict[str, float] | None = None,
) -> int:
    conn.execute(
        """INSERT INTO market_snapshots
             (market_id, quarter, inputs_json, sources_json,
              weighted_total, scores_json, created_at)
           VALUES(?,?,?,?,?,?,?)
           ON CONFLICT(market_id, quarter) DO UPDATE SET
             inputs_json=excluded.inputs_json,
             sources_json=excluded.sources_json,
             weighted_total=excluded.weighted_total,
             scores_json=excluded.scores_json""",
        (
            market_id,
            quarter,
            json.dumps(inputs),
            json.dumps(sources),
            weighted_total,
            json.dumps(scores) if scores is not None else None,
            _now(),
        ),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id FROM market_snapshots WHERE market_id=? AND quarter=?",
        (market_id, quarter),
    ).fetchone()
    return int(row["id"])


def snapshots_for_market(conn: sqlite3.Connection, market_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM market_snapshots WHERE market_id=? ORDER BY quarter",
        (market_id,),
    ).fetchall()


# ---------------------------------------------------------------------------
# Deals
# ---------------------------------------------------------------------------
def save_deal(
    conn: sqlite3.Connection,
    market_code: str,
    address: str,
    archetype: str,
    inputs: dict[str, Any],
    result: dict[str, Any],
    assumptions_version: str,
    deal_score: float,
    annualised_return: float,
    passes_hurdle: bool,
    status: str = "pipeline",
) -> int:
    now = _now()
    cur = conn.execute(
        """INSERT INTO deals
             (market_code, address, archetype, status, inputs_json, result_json,
              assumptions_version, deal_score, annualised_return, passes_hurdle,
              created_at, updated_at)
           VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            market_code,
            address,
            archetype,
            status,
            json.dumps(inputs),
            json.dumps(result),
            assumptions_version,
            deal_score,
            annualised_return,
            int(passes_hurdle),
            now,
            now,
        ),
    )
    conn.commit()
    return int(cur.lastrowid)


def update_deal_status(conn: sqlite3.Connection, deal_id: int, status: str) -> None:
    conn.execute(
        "UPDATE deals SET status=?, updated_at=? WHERE id=?",
        (status, _now(), deal_id),
    )
    conn.commit()


def get_deal(conn: sqlite3.Connection, deal_id: int) -> sqlite3.Row | None:
    return conn.execute("SELECT * FROM deals WHERE id=?", (deal_id,)).fetchone()


def list_deals(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM deals ORDER BY deal_score DESC, created_at DESC"
    ).fetchall()


def delete_deal(conn: sqlite3.Connection, deal_id: int) -> None:
    conn.execute("DELETE FROM deals WHERE id=?", (deal_id,))
    conn.commit()


# ---------------------------------------------------------------------------
# Comps
# ---------------------------------------------------------------------------
def save_comp(conn: sqlite3.Connection, deal_id: int | None, comp: dict[str, Any]) -> int:
    cur = conn.execute(
        "INSERT INTO comps(deal_id, comp_json, created_at) VALUES(?,?,?)",
        (deal_id, json.dumps(comp), _now()),
    )
    conn.commit()
    return int(cur.lastrowid)


def comps_for_deal(conn: sqlite3.Connection, deal_id: int) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM comps WHERE deal_id=?", (deal_id,)).fetchall()


# ---------------------------------------------------------------------------
# Projects & actuals
# ---------------------------------------------------------------------------
def create_project(
    conn: sqlite3.Connection,
    deal_id: int,
    planned_cycle_months: int,
    started_at: str | None = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO projects(deal_id, started_at, planned_cycle_months, status, created_at)
           VALUES(?,?,?,?,?)""",
        (deal_id, started_at, planned_cycle_months, "active", _now()),
    )
    conn.commit()
    return int(cur.lastrowid)


def list_projects(conn: sqlite3.Connection) -> list[sqlite3.Row]:
    return conn.execute("SELECT * FROM projects ORDER BY created_at DESC").fetchall()


def add_actual(
    conn: sqlite3.Connection,
    project_id: int,
    cost_line: str,
    planned_amount: float | None,
    actual_amount: float | None,
    milestone: str | None = None,
    actual_date: str | None = None,
    note: str | None = None,
) -> int:
    cur = conn.execute(
        """INSERT INTO project_actuals
             (project_id, cost_line, planned_amount, actual_amount,
              milestone, actual_date, note, created_at)
           VALUES(?,?,?,?,?,?,?,?)""",
        (project_id, cost_line, planned_amount, actual_amount,
         milestone, actual_date, note, _now()),
    )
    conn.commit()
    return int(cur.lastrowid)


def actuals_for_project(conn: sqlite3.Connection, project_id: int) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM project_actuals WHERE project_id=? ORDER BY created_at",
        (project_id,),
    ).fetchall()


# ---------------------------------------------------------------------------
# Assumptions (versioned — rule #6)
# ---------------------------------------------------------------------------
def record_assumption(
    conn: sqlite3.Connection,
    scope: str,
    key: str,
    value: float,
    version: str,
    source: str,
) -> int:
    """Record a new assumption value, superseding any prior live value.

    Prior rows for the same (scope, key) are marked superseded rather than
    deleted, preserving history so historical deals stay reproducible.
    """
    conn.execute(
        "UPDATE assumptions SET superseded=1 WHERE scope=? AND key=? AND superseded=0",
        (scope, key),
    )
    cur = conn.execute(
        """INSERT INTO assumptions(scope, key, value, version, source, superseded, created_at)
           VALUES(?,?,?,?,?,0,?)""",
        (scope, key, value, version, source, _now()),
    )
    conn.commit()
    return int(cur.lastrowid)


def current_assumption(
    conn: sqlite3.Connection, scope: str, key: str
) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM assumptions WHERE scope=? AND key=? AND superseded=0",
        (scope, key),
    ).fetchone()


def assumption_history(conn: sqlite3.Connection, scope: str, key: str) -> list[sqlite3.Row]:
    return conn.execute(
        "SELECT * FROM assumptions WHERE scope=? AND key=? ORDER BY created_at DESC",
        (scope, key),
    ).fetchall()
