"""Root conftest: ensures the repo root is importable and provides fixtures.

No real deal data anywhere in the tests — synthetic values only (CLAUDE.md).
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.models import (  # noqa: E402
    Archetype,
    Comp,
    Condition,
    DealInput,
    ExitInput,
    ProjectInput,
    PropertyInput,
    RenovationScope,
)


@pytest.fixture
def sample_property() -> PropertyInput:
    return PropertyInput(
        market_code="PT",
        area_m2=100.0,
        asking_price=200_000.0,
        condition=Condition.POOR,
        address="Synthetic St 1, Setúbal",
        floor=2,
        has_lift=True,
        has_outdoor=True,
    )


@pytest.fixture
def sample_deal(sample_property) -> DealInput:
    """A synthetic substantial-renovation deal that comfortably clears hurdle."""
    return DealInput(
        property=sample_property,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=13,
            reno_cost_per_m2=600.0,
        ),
        exit=ExitInput(exit_price_per_m2=3_800.0),
    )


@pytest.fixture
def sample_comps() -> list[Comp]:
    """A synthetic comp set around ~3,500–4,000 €/m²."""
    return [
        Comp(price=360_000, area_m2=100, condition=Condition.GOOD, floor=2,
             has_lift=True, has_outdoor=True, is_sold=True, observed=date(2026, 4, 1)),
        Comp(price=380_000, area_m2=100, condition=Condition.RENOVATED, floor=3,
             has_lift=True, has_outdoor=False, is_sold=True, observed=date(2026, 3, 1)),
        Comp(price=340_000, area_m2=95, condition=Condition.FAIR, floor=1,
             has_lift=False, has_outdoor=True, is_sold=False, observed=date(2026, 5, 1)),
        Comp(price=400_000, area_m2=105, condition=Condition.GOOD, floor=4,
             has_lift=True, has_outdoor=True, is_sold=False, observed=date(2026, 2, 1)),
        Comp(price=355_000, area_m2=98, condition=Condition.FAIR, floor=2,
             has_lift=True, has_outdoor=False, is_sold=True, observed=date(2026, 6, 1)),
    ]
