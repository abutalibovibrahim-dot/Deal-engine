"""The underwriting engine — the highest-priority module (SPEC section 3).

Pure functions only: inputs in, a fully-broken-down :class:`UnderwritingResult`
out. No Streamlit, no printing, no DB. Every euro on the cost stack traces to a
config line with its own ``verified`` flag and source, so an unexplainable
number cannot occur (architectural rule #4).

Returns are unleveraged and annualised. The combined downside case is the
number that matters, so it is computed and reported prominently.
"""

from __future__ import annotations

from dataclasses import dataclass

from .config import (
    load_business_config,
    load_country_profile,
    resolve_rate,
)
from .models import (
    Archetype,
    CostLine,
    DealInput,
    PermitStatus,
    SensitivityResult,
    UnderwritingResult,
)
from .permits import check_permit
from .scoring import compute_deal_score, hurdle_for, min_cycle_months


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _cost_line(node: dict, label: str, section: str, base: float) -> CostLine:
    """Build a :class:`CostLine` from a config rate node and a base amount.

    ``percentage``/``percentage_of_works`` multiply ``base``; ``amount`` is a
    flat figure and ignores ``base``.
    """
    rr = resolve_rate(node, label)
    if rr.kind in ("percentage", "percentage_of_works"):
        amount = rr.value * base
    elif rr.kind == "amount":
        amount = rr.value
    else:  # defensive fallback: treat unknown kind as a ratio on base
        amount = rr.value * base
    return CostLine(
        label=label, amount=amount, verified=rr.verified, source=rr.source, section=section
    )


def _imt_line(profile: dict, price: float) -> CostLine:
    """Compute the transfer-tax line (progressive residential or flat %)."""
    node = profile["acquisition"]["imt"]
    kind = node.get("type", "percentage")
    if kind == "progressive_residential":
        amount = _progressive_imt(price, node["brackets"])
    else:
        amount = float(node.get("rate", 0.0)) * price
    return CostLine(
        label="Transfer tax (IMT)",
        amount=amount,
        verified=bool(node.get("verified", False)),
        source=str(node.get("source", "")),
        section="acquisition",
    )


def _progressive_imt(price: float, brackets: list[dict]) -> float:
    """IMT = price * marginal_rate - deduction, using the price's bracket."""
    for br in brackets:
        upper = br.get("up_to")
        if upper is None or price <= float(upper):
            return max(0.0, price * float(br["rate"]) - float(br.get("deduction", 0.0)))
    # Fall through (shouldn't happen if last bracket is unbounded)
    last = brackets[-1]
    return max(0.0, price * float(last["rate"]) - float(last.get("deduction", 0.0)))


def _corporate_tax(taxable_profit: float, node: dict) -> float:
    """IRC (base + any reduced band) plus municipal derrama on taxable profit."""
    tp = max(0.0, taxable_profit)
    threshold = float(node.get("reduced_rate_threshold", 0.0))
    reduced_rate = float(node.get("reduced_rate", node.get("irc_base_rate", 0.0)))
    base_rate = float(node.get("irc_base_rate", 0.0))
    derrama = float(node.get("municipal_derrama", 0.0))

    reduced_band = min(tp, threshold)
    base_band = tp - reduced_band
    irc = reduced_band * reduced_rate + base_band * base_rate
    return irc + tp * derrama


def _annualise(profit_on_cost: float, cycle_months: int) -> float:
    """Annualise a profit-on-cost over the cycle. Guards total-loss cases."""
    base = 1.0 + profit_on_cost
    if base <= 0.0:
        return -1.0
    return base ** (12.0 / cycle_months) - 1.0


# ---------------------------------------------------------------------------
# Core computation (reused by base case and every sensitivity scenario)
# ---------------------------------------------------------------------------
@dataclass
class _Core:
    """Numeric result of one scenario, plus the cost-line breakdown."""

    acquisition_lines: list[CostLine]
    renovation_lines: list[CostLine]
    holding_lines: list[CostLine]
    exit_lines: list[CostLine]
    upstream_lines: list[CostLine]
    acquisition_total: float
    renovation_total: float
    holding_total: float
    total_investment: float
    gross_sale_price: float
    selling_costs: float
    corporate_tax: float
    net_sale_proceeds: float
    gross_profit: float
    profit_on_cost: float
    annualised_return: float
    dividend_withholding: float
    net_to_geneva: float


def _build(
    deal: DealInput,
    profile: dict,
    *,
    exit_mult: float = 1.0,
    reno_mult: float = 1.0,
    cycle_delta: int = 0,
    permit_required: bool,
) -> _Core:
    """Build the full cost stack and returns for one scenario.

    Args:
        deal: The deal inputs.
        profile: The resolved country profile dict.
        exit_mult: Multiplier on the base gross sale price (sensitivity).
        reno_mult: Multiplier on the works cost (sensitivity).
        cycle_delta: Months to add to the cycle (sensitivity).
        permit_required: Whether architect/permit fee lines apply.
    """
    price = deal.purchase_price()
    area = deal.property.area_m2
    works = deal.works_cost() * reno_mult
    cycle = deal.project.cycle_months + cycle_delta

    acq = profile["acquisition"]
    reno = profile["renovation"]
    hold = profile["holding"]
    ex = profile["exit"]
    up = profile["upstream"]

    # --- Acquisition -------------------------------------------------------
    acquisition_lines = [
        CostLine("Purchase price", price, True, "Deal input", "acquisition"),
        _imt_line(profile, price),
        _cost_line(acq["stamp_duty"], "Stamp duty (Imposto do Selo)", "acquisition", price),
        _cost_line(acq["notary_registration"], "Notary & registration", "acquisition", price),
        _cost_line(acq["legal_fees"], "Legal fees (acquisition)", "acquisition", price),
        _cost_line(acq["spv_setup"], "SPV incorporation & setup", "acquisition", price),
        _cost_line(acq["buyer_agency_fee"], "Buyer-side agency fee", "acquisition", price),
    ]

    # --- Renovation --------------------------------------------------------
    renovation_lines = [
        CostLine("Works cost", works, True, "Deal input", "renovation"),
    ]
    # Architect & permit fees only apply where a permit/technical project is needed.
    if permit_required:
        renovation_lines.append(
            _cost_line(reno["architect_fees"], "Architect / technical fees", "renovation", works)
        )
        renovation_lines.append(
            _cost_line(reno["permit_fees"], "Permit & municipal fees", "renovation", works)
        )
    # Contingency: deal override wins over config default.
    if deal.project.contingency_rate is not None:
        renovation_lines.append(
            CostLine(
                "Contingency",
                deal.project.contingency_rate * works,
                True,
                "Deal override",
                "renovation",
            )
        )
    else:
        renovation_lines.append(
            _cost_line(reno["contingency"], "Contingency", "renovation", works)
        )

    # --- Holding (monthly * cycle; IMI pro-rated) --------------------------
    monthly = hold["monthly"]
    holding_lines = [
        _cost_line(monthly["utilities_insurance_condo"],
                   f"Utilities/insurance/condo x{cycle}mo", "holding", 0.0),
        _cost_line(monthly["spv_admin"], f"SPV admin x{cycle}mo", "holding", 0.0),
    ]
    # Convert the two monthly amounts to totals over the cycle.
    for line in holding_lines:
        line.amount *= cycle
    # IMI: annual rate * base, pro-rated over the cycle.
    imi_node = hold["imi"]
    imi_rr = resolve_rate(imi_node, "Municipal property tax (IMI)")
    imi_amount = imi_rr.value * price * (cycle / 12.0)
    holding_lines.append(
        CostLine("Municipal property tax (IMI), pro-rated", imi_amount,
                 imi_rr.verified, imi_rr.source, "holding")
    )

    # --- Section subtotals & total investment ------------------------------
    acquisition_total = sum(l.amount for l in acquisition_lines)
    renovation_total = sum(l.amount for l in renovation_lines)
    holding_total = sum(l.amount for l in holding_lines)
    total_investment = acquisition_total + renovation_total + holding_total

    # --- Exit --------------------------------------------------------------
    gross_sale_price = deal.gross_sale_price() * exit_mult
    agency = _cost_line(ex["sale_agency_commission"],
                        "Sale agency commission", "exit", gross_sale_price)
    sale_legal = _cost_line(ex["legal_notary_sale"],
                            "Legal & notary (sale)", "exit", gross_sale_price)
    selling_costs = agency.amount + sale_legal.amount

    taxable_profit = gross_sale_price - selling_costs - total_investment
    ctax_node = ex["corporate_tax"]
    corporate_tax = _corporate_tax(taxable_profit, ctax_node)
    tax_line = CostLine(
        "Corporate tax (IRC + derrama)", corporate_tax,
        bool(ctax_node.get("verified", False)), str(ctax_node.get("source", "")), "exit"
    )
    exit_lines = [agency, sale_legal, tax_line]

    net_sale_proceeds = gross_sale_price - selling_costs - corporate_tax

    # --- Returns -----------------------------------------------------------
    gross_profit = net_sale_proceeds - total_investment
    profit_on_cost = gross_profit / total_investment if total_investment else 0.0
    annualised_return = _annualise(profit_on_cost, cycle)

    # --- Upstream (reported separately, NOT in the project return) ---------
    wh_node = up["dividend_withholding"]
    wh_rr = resolve_rate(wh_node, "Dividend withholding (PT->CH)")
    distributable = max(0.0, gross_profit)
    dividend_withholding = distributable * wh_rr.value
    net_to_geneva = (
        distributable - dividend_withholding if gross_profit > 0 else gross_profit
    )
    pex_node = up["swiss_participation_exemption"]
    upstream_lines = [
        CostLine("Dividend withholding (PT->CH)", dividend_withholding,
                 wh_rr.verified, wh_rr.source, "upstream"),
        CostLine("Swiss participation exemption (further CH tax)", 0.0,
                 bool(pex_node.get("applies", False)) and bool(pex_node.get("verified", False)),
                 str(pex_node.get("source", "")), "upstream"),
    ]

    return _Core(
        acquisition_lines=acquisition_lines,
        renovation_lines=renovation_lines,
        holding_lines=holding_lines,
        exit_lines=exit_lines,
        upstream_lines=upstream_lines,
        acquisition_total=acquisition_total,
        renovation_total=renovation_total,
        holding_total=holding_total,
        total_investment=total_investment,
        gross_sale_price=gross_sale_price,
        selling_costs=selling_costs,
        corporate_tax=corporate_tax,
        net_sale_proceeds=net_sale_proceeds,
        gross_profit=gross_profit,
        profit_on_cost=profit_on_cost,
        annualised_return=annualised_return,
        dividend_withholding=dividend_withholding,
        net_to_geneva=net_to_geneva,
    )


# ---------------------------------------------------------------------------
# Sensitivity & break-even
# ---------------------------------------------------------------------------
def _scenario(
    deal: DealInput, profile: dict, label: str, permit_required: bool,
    *, exit_mult: float = 1.0, reno_mult: float = 1.0, cycle_delta: int = 0,
) -> SensitivityResult:
    core = _build(deal, profile, exit_mult=exit_mult, reno_mult=reno_mult,
                  cycle_delta=cycle_delta, permit_required=permit_required)
    return SensitivityResult(
        label=label,
        annualised_return=core.annualised_return,
        profit_on_cost=core.profit_on_cost,
        gross_profit=core.gross_profit,
        passes_hurdle=core.annualised_return >= hurdle_for(deal.project.archetype),
    )


def _solve_exit_mult(fn, target: float, lo: float = 0.0, hi: float = 3.0,
                     iters: int = 80) -> float:
    """Binary-search the exit multiplier where monotone-increasing fn == target."""
    for _ in range(iters):
        mid = (lo + hi) / 2.0
        if fn(mid) < target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
def underwrite(deal: DealInput) -> UnderwritingResult:
    """Underwrite one deal and return the full breakdown.

    Args:
        deal: The complete deal inputs.

    Returns:
        A fully-populated :class:`UnderwritingResult` including the cost stack,
        headline returns, hurdle verdict, deal score, after-tax figure landing
        in the Geneva Sàrl, the permit flag, the automatic sensitivity table,
        the combined downside case, break-even analysis, and every warning
        (including every unverified `TO VERIFY` line the calculation touched).
    """
    profile = load_country_profile(deal.property.market_code)
    business = load_business_config()
    archetype = deal.project.archetype

    permit = check_permit(deal.property.market_code, deal.project.renovation_scope)
    permit_required = permit.status in (PermitStatus.REQUIRED, PermitStatus.UNCERTAIN)

    core = _build(deal, profile, permit_required=permit_required)

    hurdle = hurdle_for(archetype)
    passes = core.annualised_return >= hurdle

    # --- Sensitivity table -------------------------------------------------
    sens_cfg = business["sensitivity"]
    sensitivity: list[SensitivityResult] = []
    for d in sens_cfg["exit_price_deltas"]:
        sensitivity.append(_scenario(deal, profile, f"Exit {d:+.0%}",
                                     permit_required, exit_mult=1.0 + d))
    for d in sens_cfg["reno_cost_deltas"]:
        sensitivity.append(_scenario(deal, profile, f"Reno cost {d:+.0%}",
                                     permit_required, reno_mult=1.0 + d))
    for d in sens_cfg["cycle_month_deltas"]:
        sensitivity.append(_scenario(deal, profile, f"Cycle +{d}mo",
                                     permit_required, cycle_delta=d))

    cd = sens_cfg["combined_downside"]
    combined_downside = _scenario(
        deal, profile, cd["label"], permit_required,
        exit_mult=1.0 + cd["exit_price_delta"],
        reno_mult=1.0 + cd["reno_cost_delta"],
        cycle_delta=cd["cycle_month_delta"],
    )

    # --- Break-even & exit-erosion headroom --------------------------------
    base_pm2 = deal.gross_sale_price() / deal.property.area_m2 if deal.property.area_m2 else 0.0

    def gp_at(mult: float) -> float:
        return _build(deal, profile, exit_mult=mult,
                      permit_required=permit_required).gross_profit

    def ann_at(mult: float) -> float:
        return _build(deal, profile, exit_mult=mult,
                      permit_required=permit_required).annualised_return

    breakeven_mult = _solve_exit_mult(gp_at, 0.0)
    breakeven_exit_price_per_m2 = base_pm2 * breakeven_mult

    hurdle_mult = _solve_exit_mult(ann_at, hurdle)
    exit_erosion_headroom = 1.0 - hurdle_mult   # fraction the exit can fall before < hurdle

    # --- Deal score --------------------------------------------------------
    deal_score = compute_deal_score(
        core.annualised_return, archetype,
        combined_downside.annualised_return, core.profit_on_cost,
    )

    # --- Warnings ----------------------------------------------------------
    warnings = _collect_warnings(deal, core, permit, business)

    return UnderwritingResult(
        market_code=deal.property.market_code,
        archetype=archetype,
        cycle_months=deal.project.cycle_months,
        assumptions_version=str(business.get("version", "unknown")),
        acquisition_lines=core.acquisition_lines,
        renovation_lines=core.renovation_lines,
        holding_lines=core.holding_lines,
        exit_lines=core.exit_lines,
        upstream_lines=core.upstream_lines,
        acquisition_total=core.acquisition_total,
        renovation_total=core.renovation_total,
        holding_total=core.holding_total,
        total_investment=core.total_investment,
        gross_sale_price=core.gross_sale_price,
        selling_costs=core.selling_costs,
        corporate_tax=core.corporate_tax,
        net_sale_proceeds=core.net_sale_proceeds,
        gross_profit=core.gross_profit,
        profit_on_cost=core.profit_on_cost,
        annualised_return=core.annualised_return,
        hurdle_annualised=hurdle,
        passes_hurdle=passes,
        deal_score=deal_score,
        dividend_withholding=core.dividend_withholding,
        net_to_geneva=core.net_to_geneva,
        permit=permit,
        sensitivity=sensitivity,
        combined_downside=combined_downside,
        breakeven_exit_price_per_m2=breakeven_exit_price_per_m2,
        exit_erosion_headroom=exit_erosion_headroom,
        warnings=warnings,
    )


def _collect_warnings(deal: DealInput, core: _Core, permit, business) -> list[str]:
    """Assemble the warning list: TO VERIFY lines, cycle floor, permit state."""
    warnings: list[str] = []

    # Unverified cost lines (rule #3: surface every TO VERIFY value touched).
    unverified_sources: dict[str, None] = {}
    for line in (core.acquisition_lines + core.renovation_lines + core.holding_lines
                 + core.exit_lines + core.upstream_lines):
        if not line.verified and line.source:
            unverified_sources.setdefault(f"TO VERIFY — {line.label}: {line.source}", None)
    warnings.extend(unverified_sources.keys())

    # Cycle-floor discipline (CLAUDE.md): never below the archetype floor unless pilot.
    floor = min_cycle_months(deal.project.archetype)
    if deal.project.cycle_months < floor:
        if deal.project.is_pilot_override:
            warnings.append(business["pilot_override"]["warning"])
        else:
            warnings.append(
                f"Cycle {deal.project.cycle_months}mo is below the {deal.project.archetype.value} "
                f"archetype floor of {floor}mo. Optimistic cycles overstate annualised returns. "
                "Set is_pilot_override only for pre-identified pilot properties."
            )

    # Permit uncertainty is a timeline risk.
    if permit.status == PermitStatus.UNCERTAIN:
        warnings.append(f"Permit status UNCERTAIN — {permit.reason}")

    return warnings
