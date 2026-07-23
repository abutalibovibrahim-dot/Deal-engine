"""European market radar (SPEC section 5).

Scores each market 0–100 across six configurable-weight dimensions, from raw
inputs stored one snapshot per market per quarter. Portugal is the incumbent
benchmark; the radar's job is to keep testing whether it still deserves that.

Pure functions. Normalisation anchors and weights come from ``radar.yaml``.
"""

from __future__ import annotations

from .config import load_radar_config
from .models import MarketScore, MarketSnapshot

# Dimension -> the MarketSnapshot attribute holding its raw metric.
_METRIC_ATTR = {
    "entry_efficiency": "price_income_ratio",
    "momentum": "price_cagr_3y",
    "yield_exit_depth": "gross_yield",
    "regulatory_friction": "friction_index",
    "tax_structure_fit": "fit_index",
    "operational_reach": "reach_index",
}


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def _normalise(raw: float, best: float, worst: float) -> float:
    """Map a raw metric onto 0–100. ``best`` scores 100, ``worst`` scores 0.

    Works for inverted dimensions too: if ``best < worst`` (e.g. friction, where
    a low index is good), the linear map handles the inversion automatically.
    """
    if best == worst:
        return 50.0
    return _clamp((raw - worst) / (best - worst) * 100.0)


def score_snapshot(snapshot: MarketSnapshot) -> MarketScore:
    """Score one market snapshot into per-dimension and weighted 0–100 scores."""
    cfg = load_radar_config()
    weights = cfg["weights"]
    scales = cfg["scales"]

    dimension_scores: dict[str, float] = {}
    for dim, attr in _METRIC_ATTR.items():
        scale = scales[dim]
        raw = float(getattr(snapshot, attr))
        dimension_scores[dim] = round(
            _normalise(raw, float(scale["best"]), float(scale["worst"])), 1
        )

    weighted_total = round(
        sum(dimension_scores[d] * float(weights[d]) for d in weights), 1
    )

    return MarketScore(
        country=snapshot.country,
        region=snapshot.region,
        municipality=snapshot.municipality,
        quarter=snapshot.quarter,
        dimension_scores=dimension_scores,
        weighted_total=weighted_total,
    )


def rank_markets(scores: list[MarketScore]) -> list[MarketScore]:
    """Return scores sorted best-first by weighted total."""
    return sorted(scores, key=lambda s: s.weighted_total, reverse=True)


def quarter_change(
    current: MarketScore, previous: MarketScore | None
) -> float | None:
    """Change in weighted total vs the previous quarter (None if no history)."""
    if previous is None:
        return None
    return round(current.weighted_total - previous.weighted_total, 1)


def score_history(snapshots: list[MarketSnapshot]) -> list[MarketScore]:
    """Score a market's snapshots in chronological (quarter) order."""
    ordered = sorted(snapshots, key=lambda s: s.quarter)
    return [score_snapshot(s) for s in ordered]
