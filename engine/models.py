"""Dataclasses and enums shared across the engine.

These are the typed contracts every engine module speaks in. They carry no
behaviour beyond light validation and derived properties, so they can be reused
by the UI, the DB layer, and the tests without pulling in financial logic.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------
class Archetype(str, Enum):
    """Project archetype. Each has its own hurdle and cycle floor."""

    SUBSTANTIAL = "substantial"
    LIGHT = "light"


class Condition(str, Enum):
    """Property condition grade (drives comps adjustment and reno scope)."""

    RUIN = "ruin"
    POOR = "poor"
    FAIR = "fair"
    GOOD = "good"
    RENOVATED = "renovated"


class RenovationScope(str, Enum):
    """Nature of the works — drives the permit checker.

    Keys must match the ``scope_rules`` in each country profile.
    """

    INTERIOR_LIGHT = "interior_light"
    INTERIOR_NON_STRUCTURAL = "interior_non_structural"
    STRUCTURAL = "structural"
    FACADE = "facade"
    ENVELOPE = "envelope"
    USE_CHANGE = "use_change"
    EXTENSION = "extension"


class PermitStatus(str, Enum):
    """The three — and only three — permit states. The checker never guesses."""

    NOT_REQUIRED = "not_required"
    REQUIRED = "required"
    UNCERTAIN = "uncertain"


class DealStatus(str, Enum):
    """Lifecycle status of an underwritten deal."""

    PIPELINE = "pipeline"
    OFFERED = "offered"
    ACQUIRED = "acquired"
    REJECTED = "rejected"
    EXITED = "exited"


# ---------------------------------------------------------------------------
# Underwriting inputs
# ---------------------------------------------------------------------------
@dataclass
class PropertyInput:
    """Physical/commercial facts about the subject property."""

    market_code: str                 # country code, e.g. "PT"
    area_m2: float
    asking_price: float
    condition: Condition = Condition.FAIR
    address: str = ""
    floor: int = 0
    has_lift: bool = False
    has_outdoor: bool = False
    has_parking: bool = False


@dataclass
class ProjectInput:
    """The renovation plan and cycle assumptions."""

    archetype: Archetype
    renovation_scope: RenovationScope
    cycle_months: int
    # Renovation cost is entered as EITHER a total OR a €/m² figure.
    reno_cost_total: float | None = None
    reno_cost_per_m2: float | None = None
    is_pilot_override: bool = False
    contingency_rate: float | None = None   # override the config default if set

    def __post_init__(self) -> None:
        if (self.reno_cost_total is None) == (self.reno_cost_per_m2 is None):
            raise ValueError(
                "Provide exactly one of reno_cost_total or reno_cost_per_m2."
            )
        if self.cycle_months <= 0:
            raise ValueError("cycle_months must be positive.")


@dataclass
class ExitInput:
    """Exit assumption — €/m² from comps or entered manually."""

    exit_price_per_m2: float
    # Optional explicit gross sale price override (else area * price_per_m2).
    gross_sale_price: float | None = None


@dataclass
class DealInput:
    """Everything needed to underwrite one property."""

    property: PropertyInput
    project: ProjectInput
    exit: ExitInput

    def purchase_price(self) -> float:
        return self.property.asking_price

    def works_cost(self) -> float:
        """Resolve renovation works cost from total or €/m²."""
        if self.project.reno_cost_total is not None:
            return self.project.reno_cost_total
        assert self.project.reno_cost_per_m2 is not None
        return self.project.reno_cost_per_m2 * self.property.area_m2

    def gross_sale_price(self) -> float:
        if self.exit.gross_sale_price is not None:
            return self.exit.gross_sale_price
        return self.exit.exit_price_per_m2 * self.property.area_m2


# ---------------------------------------------------------------------------
# Cost stack & results
# ---------------------------------------------------------------------------
@dataclass
class CostLine:
    """One inspectable line of the cost stack (architectural rule #4)."""

    label: str
    amount: float
    verified: bool = True
    source: str = ""
    section: str = ""


@dataclass
class PermitResult:
    """Output of the permit checker."""

    status: PermitStatus
    regime: str
    reason: str
    verified: bool
    source: str


@dataclass
class SensitivityResult:
    """One sensitivity scenario's headline outcome."""

    label: str
    annualised_return: float
    profit_on_cost: float
    gross_profit: float
    passes_hurdle: bool


@dataclass
class UnderwritingResult:
    """Full result of underwriting one deal — headline + complete breakdown."""

    # Inputs echoed for reproducibility
    market_code: str
    archetype: Archetype
    cycle_months: int
    assumptions_version: str

    # Cost stack sections (each a list of CostLine)
    acquisition_lines: list[CostLine]
    renovation_lines: list[CostLine]
    holding_lines: list[CostLine]
    exit_lines: list[CostLine]
    upstream_lines: list[CostLine]

    # Section subtotals
    acquisition_total: float
    renovation_total: float
    holding_total: float
    total_investment: float

    # Exit economics
    gross_sale_price: float
    selling_costs: float
    corporate_tax: float
    net_sale_proceeds: float

    # Headline returns
    gross_profit: float
    profit_on_cost: float
    annualised_return: float

    # Hurdle & score
    hurdle_annualised: float
    passes_hurdle: bool
    deal_score: float

    # After-tax to the Geneva Sàrl (reported SEPARATELY from project return)
    dividend_withholding: float
    net_to_geneva: float

    # Permit + sensitivity + provenance
    permit: PermitResult
    sensitivity: list[SensitivityResult]
    combined_downside: SensitivityResult
    breakeven_exit_price_per_m2: float
    exit_erosion_headroom: float          # fractional exit drop absorbed before falling under hurdle
    warnings: list[str] = field(default_factory=list)

    def all_cost_lines(self) -> list[CostLine]:
        """Every cost line across all sections, in stack order."""
        return (
            self.acquisition_lines
            + self.renovation_lines
            + self.holding_lines
            + self.exit_lines
            + self.upstream_lines
        )


# ---------------------------------------------------------------------------
# Comparables
# ---------------------------------------------------------------------------
@dataclass
class Comp:
    """One comparable property observation."""

    price: float
    area_m2: float
    condition: Condition = Condition.FAIR
    floor: int = 0
    has_lift: bool = False
    has_outdoor: bool = False
    distance_km: float = 0.0
    is_sold: bool = False               # True = sold/transacted, False = listed/asking
    observed: date | None = None        # date of listing/sale
    note: str = ""

    @property
    def raw_price_per_m2(self) -> float:
        return self.price / self.area_m2 if self.area_m2 else 0.0


@dataclass
class AdjustedComp:
    """A comp after normalisation and adjustment to the subject basis."""

    source: Comp
    adjusted_price_per_m2: float
    is_outlier: bool = False
    adjustments_applied: dict[str, float] = field(default_factory=dict)


@dataclass
class CompsValuation:
    """Valuation range plus a confidence indicator (SPEC section 4)."""

    low: float
    central: float
    high: float
    sample_size: int
    sold_share: float
    dispersion_cov: float               # coefficient of variation of adjusted €/m²
    confidence: str                     # "low" | "moderate" | "high"
    confidence_reasons: list[str]
    adjusted_comps: list[AdjustedComp]
    outliers: list[AdjustedComp]
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Market radar
# ---------------------------------------------------------------------------
@dataclass
class MarketSnapshot:
    """Raw scoring inputs for one market in one quarter, with per-figure source."""

    country: str
    region: str
    municipality: str
    quarter: str                        # e.g. "2026-Q3"
    price_income_ratio: float
    price_cagr_3y: float
    gross_yield: float
    friction_index: float               # 0 (frictionless) .. 100 (very heavy)
    fit_index: float                    # 0..100 tax/structure fit
    reach_index: float                  # 0..100 operational reach from Geneva
    sources: dict[str, str] = field(default_factory=dict)


@dataclass
class MarketScore:
    """Scored market: total 0–100 plus each dimension's contribution."""

    country: str
    region: str
    municipality: str
    quarter: str
    dimension_scores: dict[str, float]  # 0..100 per dimension
    weighted_total: float               # 0..100
    role: str = ""
