"""Portfolio tracking helpers (SPEC section 7).

Pure functions that compare an underwritten plan against recorded actuals and
propose assumption updates from completed projects. The proposal is exactly that
— a suggestion requiring confirmation. Nothing here mutates config or the
database; the UI applies a change only after the user confirms it (and the DB
records it with date and source, per rule #6).
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class LineVariance:
    """Planned vs actual for one cost line."""

    cost_line: str
    planned: float
    actual: float

    @property
    def delta(self) -> float:
        return self.actual - self.planned

    @property
    def pct(self) -> float:
        return (self.delta / self.planned) if self.planned else 0.0


@dataclass
class AssumptionSuggestion:
    """A proposed default-assumption update derived from a completed project."""

    scope: str          # country code or 'business'
    key: str            # dotted assumption path
    old_value: float | None
    new_value: float
    source: str         # date + project reference
    rationale: str


def budget_variance(
    planned: dict[str, float], actual: dict[str, float]
) -> list[LineVariance]:
    """Build a planned-vs-actual variance list across all known cost lines.

    Args:
        planned: Cost line -> planned amount (from the underwriting result).
        actual: Cost line -> actual amount recorded against the project.

    Returns:
        One :class:`LineVariance` per cost line seen in either mapping.
    """
    keys = sorted(set(planned) | set(actual))
    return [
        LineVariance(cost_line=k, planned=float(planned.get(k, 0.0)),
                     actual=float(actual.get(k, 0.0)))
        for k in keys
    ]


def projected_profit_on_cost(
    net_sale_proceeds: float,
    actual_total_investment: float,
) -> float:
    """Projected profit on cost using actual investment to date + remaining plan.

    Args:
        net_sale_proceeds: Expected (or realised) net sale proceeds.
        actual_total_investment: Best current estimate of total investment,
            blending actuals recorded so far with the remaining planned lines.

    Returns:
        Projected profit on cost as a fraction.
    """
    if actual_total_investment <= 0:
        return 0.0
    return (net_sale_proceeds - actual_total_investment) / actual_total_investment


def suggest_reno_cost_per_m2(
    area_m2: float,
    actual_works_cost: float,
    current_default: float | None,
    project_ref: str,
    completed_on: str,
) -> AssumptionSuggestion:
    """Propose a renovation €/m² default from a completed project's actual works.

    This converts a completed project's actual into a measured fact — but only as
    a suggestion. The UI must ask for confirmation before it is recorded.

    Args:
        area_m2: Renovated area.
        actual_works_cost: Actual works cost incurred.
        current_default: The current default €/m² (if any).
        project_ref: Identifier of the source project.
        completed_on: ISO date the project completed.

    Returns:
        An :class:`AssumptionSuggestion` (never auto-applied).
    """
    new_value = round(actual_works_cost / area_m2, 2) if area_m2 else 0.0
    return AssumptionSuggestion(
        scope="PT",
        key="renovation.works_per_m2",
        old_value=current_default,
        new_value=new_value,
        source=f"{completed_on} — project {project_ref} actuals",
        rationale=(
            f"Actual works {actual_works_cost:,.0f} over {area_m2:.0f} m² = "
            f"{new_value:,.2f} €/m². Confirm before adopting as a default."
        ),
    )
