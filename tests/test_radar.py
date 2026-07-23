"""Market radar scoring, ranking, and quarter-over-quarter change."""

from __future__ import annotations

from engine.market_radar import (
    quarter_change,
    rank_markets,
    score_snapshot,
)
from engine.models import MarketSnapshot


def _snap(quarter: str, cagr: float, yield_: float, friction: float) -> MarketSnapshot:
    return MarketSnapshot(
        country="PT", region="Setúbal Peninsula", municipality="Setúbal",
        quarter=quarter, price_income_ratio=5.0, price_cagr_3y=cagr,
        gross_yield=yield_, friction_index=friction, fit_index=80.0, reach_index=70.0,
    )


def test_scores_in_range():
    s = score_snapshot(_snap("2026-Q3", 0.08, 0.06, 20))
    assert 0 <= s.weighted_total <= 100
    for v in s.dimension_scores.values():
        assert 0 <= v <= 100


def test_friction_is_inverted():
    low_friction = score_snapshot(_snap("2026-Q3", 0.08, 0.06, 10))
    high_friction = score_snapshot(_snap("2026-Q3", 0.08, 0.06, 90))
    assert (low_friction.dimension_scores["regulatory_friction"]
            > high_friction.dimension_scores["regulatory_friction"])


def test_ranking_orders_by_total():
    strong = score_snapshot(_snap("2026-Q3", 0.10, 0.07, 10))
    weak = score_snapshot(_snap("2026-Q3", -0.02, 0.02, 90))
    ranked = rank_markets([weak, strong])
    assert ranked[0].weighted_total >= ranked[1].weighted_total
    assert ranked[0] is strong


def test_quarter_change():
    prev = score_snapshot(_snap("2026-Q2", 0.05, 0.05, 30))
    curr = score_snapshot(_snap("2026-Q3", 0.09, 0.06, 20))
    assert quarter_change(curr, prev) is not None
    assert quarter_change(curr, None) is None
