"""Hurdle tests and deterministic deal scoring.

Ranking and hurdle tests use the annualised return, because it makes projects
of different durations comparable (CLAUDE.md). The deal score is deterministic
and auditable — the AI layer never sets it (rule #5).
"""

from __future__ import annotations

from typing import Any

from .config import load_business_config
from .models import Archetype


def _clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def archetype_config(archetype: Archetype) -> dict[str, Any]:
    """Return the config block for an archetype (hurdle, cycle floors, share)."""
    cfg = load_business_config()
    block = cfg["archetypes"].get(archetype.value)
    if block is None:
        raise KeyError(f"Unknown archetype '{archetype.value}' in business.yaml")
    return block


def hurdle_for(archetype: Archetype) -> float:
    """Target annualised unleveraged hurdle rate for an archetype."""
    return float(archetype_config(archetype)["hurdle_annualised"])


def min_cycle_months(archetype: Archetype) -> int:
    """Hard floor for cycle length. Never model below this except pilot override."""
    return int(archetype_config(archetype)["min_cycle_months"])


def passes_hurdle(annualised_return: float, archetype: Archetype) -> bool:
    """True when the annualised return meets or beats the archetype hurdle."""
    return annualised_return >= hurdle_for(archetype)


def compute_deal_score(
    annualised_return: float,
    archetype: Archetype,
    downside_annualised: float,
    profit_on_cost: float,
) -> float:
    """Compute the 0–100 deal score.

    Blends (a) how far the base case clears its hurdle, (b) how resilient the
    combined downside case is relative to the hurdle, and (c) absolute profit on
    cost. Weights and anchors come from ``business.yaml``.

    Args:
        annualised_return: Base-case annualised unleveraged return.
        archetype: The deal's archetype (sets the hurdle).
        downside_annualised: Annualised return under the combined downside case.
        profit_on_cost: Base-case absolute profit on cost.

    Returns:
        A score in [0, 100].
    """
    cfg = load_business_config()["deal_score"]
    w = cfg["weights"]
    anchors = cfg["anchors"]
    hurdle = hurdle_for(archetype)

    headroom = annualised_return - hurdle
    headroom_score = _clamp(headroom / float(anchors["hurdle_headroom_full"]))

    downside_score = _clamp(downside_annualised / hurdle) if hurdle > 0 else 0.0

    poc_score = _clamp(profit_on_cost / float(anchors["profit_on_cost_full"]))

    total = (
        float(w["hurdle_headroom"]) * headroom_score
        + float(w["downside_resilience"]) * downside_score
        + float(w["profit_on_cost"]) * poc_score
    )
    return round(100.0 * total, 1)
