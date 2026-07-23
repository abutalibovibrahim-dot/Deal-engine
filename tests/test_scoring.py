"""Hurdle tests and deterministic deal scoring."""

from __future__ import annotations

from engine.models import Archetype
from engine.scoring import compute_deal_score, hurdle_for, passes_hurdle


def test_hurdles_match_business_rules():
    assert hurdle_for(Archetype.SUBSTANTIAL) == 0.18
    assert hurdle_for(Archetype.LIGHT) == 0.12


def test_passes_hurdle_boundary():
    assert passes_hurdle(0.18, Archetype.SUBSTANTIAL) is True
    assert passes_hurdle(0.179, Archetype.SUBSTANTIAL) is False


def test_deal_score_bounds_and_monotonicity():
    low = compute_deal_score(0.05, Archetype.SUBSTANTIAL, -0.02, 0.02)
    high = compute_deal_score(0.30, Archetype.SUBSTANTIAL, 0.22, 0.30)
    assert 0.0 <= low <= 100.0
    assert 0.0 <= high <= 100.0
    assert high > low


def test_failing_deal_scores_zero():
    assert compute_deal_score(-0.10, Archetype.SUBSTANTIAL, -0.20, -0.05) == 0.0
