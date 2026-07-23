"""Comparables valuation, adjustments, outliers, and confidence."""

from __future__ import annotations

from datetime import date

from engine.comps import value_comps
from engine.models import Comp, Condition, PropertyInput


def _subject() -> PropertyInput:
    return PropertyInput(
        market_code="PT", area_m2=100, asking_price=200_000,
        condition=Condition.FAIR, floor=2, has_lift=True, has_outdoor=True,
    )


def test_valuation_range_ordered(sample_comps):
    v = value_comps(_subject(), sample_comps, as_of=date(2026, 7, 1))
    assert v.low <= v.central <= v.high
    assert v.sample_size == len(sample_comps)


def test_listed_comp_is_discounted():
    subject = _subject()
    sold = Comp(price=350_000, area_m2=100, condition=Condition.FAIR,
                floor=2, has_lift=True, has_outdoor=True, is_sold=True)
    listed = Comp(price=350_000, area_m2=100, condition=Condition.FAIR,
                  floor=2, has_lift=True, has_outdoor=True, is_sold=False)
    v = value_comps(subject, [sold, listed], as_of=date(2026, 7, 1))
    adj = {id(a.source): a.adjusted_price_per_m2 for a in v.adjusted_comps}
    # The listed comp should be adjusted below the otherwise-identical sold comp.
    assert adj[id(listed)] < adj[id(sold)]


def test_small_sample_warns():
    subject = _subject()
    comps = [Comp(price=350_000, area_m2=100, is_sold=True)]
    v = value_comps(subject, comps, as_of=date(2026, 7, 1))
    assert any("comps" in w.lower() for w in v.warnings)
    assert v.confidence == "low"


def test_outlier_is_flagged_not_dropped():
    subject = _subject()
    comps = [
        Comp(price=350_000, area_m2=100, is_sold=True),
        Comp(price=360_000, area_m2=100, is_sold=True),
        Comp(price=355_000, area_m2=100, is_sold=True),
        Comp(price=352_000, area_m2=100, is_sold=True),
        Comp(price=2_000_000, area_m2=100, is_sold=True),   # wild outlier
    ]
    v = value_comps(subject, comps, as_of=date(2026, 7, 1))
    assert len(v.outliers) >= 1
    # Outlier still present in the full adjusted list (not silently dropped).
    assert len(v.adjusted_comps) == len(comps)


def test_empty_comps_is_safe():
    v = value_comps(_subject(), [], as_of=date(2026, 7, 1))
    assert v.central == 0.0
    assert v.confidence == "low"
