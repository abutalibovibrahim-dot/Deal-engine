"""Serialisation helpers: engine dataclasses <-> plain dicts (for DB/UI/JSON).

Kept separate from the calculation modules. Enums serialise to their value;
nested dataclasses recurse. This lets a deal's full result be stored as JSON and
reloaded verbatim, preserving reproducibility.
"""

from __future__ import annotations

import dataclasses
from datetime import date
from enum import Enum
from typing import Any

from .models import (
    Archetype,
    Comp,
    Condition,
    DealInput,
    ExitInput,
    ProjectInput,
    PropertyInput,
    RenovationScope,
)


def to_dict(obj: Any) -> Any:
    """Recursively convert dataclasses/enums/dates into JSON-safe primitives."""
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        return {f.name: to_dict(getattr(obj, f.name)) for f in dataclasses.fields(obj)}
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, dict):
        return {k: to_dict(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_dict(v) for v in obj]
    return obj


def deal_input_to_dict(deal: DealInput) -> dict[str, Any]:
    """Serialise a :class:`DealInput` for storage."""
    return to_dict(deal)


def deal_input_from_dict(data: dict[str, Any]) -> DealInput:
    """Reconstruct a :class:`DealInput` from stored JSON."""
    p = data["property"]
    prop = PropertyInput(
        market_code=p["market_code"],
        area_m2=p["area_m2"],
        asking_price=p["asking_price"],
        condition=Condition(p.get("condition", "fair")),
        address=p.get("address", ""),
        floor=p.get("floor", 0),
        has_lift=p.get("has_lift", False),
        has_outdoor=p.get("has_outdoor", False),
        has_parking=p.get("has_parking", False),
    )
    pr = data["project"]
    project = ProjectInput(
        archetype=Archetype(pr["archetype"]),
        renovation_scope=RenovationScope(pr["renovation_scope"]),
        cycle_months=pr["cycle_months"],
        reno_cost_total=pr.get("reno_cost_total"),
        reno_cost_per_m2=pr.get("reno_cost_per_m2"),
        is_pilot_override=pr.get("is_pilot_override", False),
        contingency_rate=pr.get("contingency_rate"),
    )
    e = data["exit"]
    exit_ = ExitInput(
        exit_price_per_m2=e["exit_price_per_m2"],
        gross_sale_price=e.get("gross_sale_price"),
    )
    return DealInput(property=prop, project=project, exit=exit_)


def comp_from_dict(data: dict[str, Any]) -> Comp:
    """Reconstruct a :class:`Comp` from stored JSON."""
    observed = data.get("observed")
    return Comp(
        price=data["price"],
        area_m2=data["area_m2"],
        condition=Condition(data.get("condition", "fair")),
        floor=data.get("floor", 0),
        has_lift=data.get("has_lift", False),
        has_outdoor=data.get("has_outdoor", False),
        distance_km=data.get("distance_km", 0.0),
        is_sold=data.get("is_sold", False),
        observed=date.fromisoformat(observed) if observed else None,
        note=data.get("note", ""),
    )
