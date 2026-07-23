"""Comparables valuation (SPEC section 4).

Normalise comps to €/m², adjust each to the subject's basis (condition, floor,
lift, outdoor, staleness), discount listed asking prices toward transaction
levels, and output a low/central/high range plus a confidence indicator driven
by sample size, dispersion, and the sold-versus-listed mix. Outliers are flagged
loudly, never silently dropped.

Pure functions, no I/O beyond reading the country profile for adjustment
factors. Uses the stdlib ``statistics`` module (no numpy dependency).
"""

from __future__ import annotations

import statistics
from datetime import date

from .config import load_country_profile
from .models import AdjustedComp, Comp, CompsValuation, Condition, PropertyInput


def _percentile(values: list[float], pct: float) -> float:
    """Linear-interpolation percentile (pct in [0, 100]). Assumes sorted-able."""
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (pct / 100.0)
    lo = int(k)
    hi = min(lo + 1, len(xs) - 1)
    frac = k - lo
    return xs[lo] + (xs[hi] - xs[lo]) * frac


def _months_between(a: date, b: date) -> float:
    return abs((a.year - b.year) * 12 + (a.month - b.month)) + abs(a.day - b.day) / 30.0


def _adjust_one(
    subject: PropertyInput, comp: Comp, adj: dict, discount: float, as_of: date
) -> AdjustedComp:
    """Adjust a single comp's €/m² to the subject basis, tracking each factor."""
    cond_mult = adj["condition"]
    subj_cf = float(cond_mult[subject.condition.value])
    comp_cf = float(cond_mult[comp.condition.value])
    condition_factor = subj_cf / comp_cf if comp_cf else 1.0

    floor_factor = 1.0 + float(adj["floor_per_level"]) * (subject.floor - comp.floor)
    lift_factor = 1.0 + float(adj["lift_bonus"]) * (int(subject.has_lift) - int(comp.has_lift))
    outdoor_factor = 1.0 + float(adj["outdoor_bonus"]) * (
        int(subject.has_outdoor) - int(comp.has_outdoor)
    )

    if comp.observed is not None:
        months_old = _months_between(as_of, comp.observed)
        staleness_factor = max(0.5, 1.0 - float(adj["staleness_per_month"]) * months_old)
    else:
        staleness_factor = 1.0

    asking_factor = 1.0 if comp.is_sold else (1.0 - discount)

    factors = {
        "condition": condition_factor,
        "floor": floor_factor,
        "lift": lift_factor,
        "outdoor": outdoor_factor,
        "staleness": staleness_factor,
        "asking_to_sold": asking_factor,
    }
    adjusted = comp.raw_price_per_m2
    for f in factors.values():
        adjusted *= f

    return AdjustedComp(
        source=comp,
        adjusted_price_per_m2=adjusted,
        adjustments_applied=factors,
    )


def _confidence(sample: int, cov: float, sold_share: float) -> tuple[str, list[str]]:
    """Derive an overall confidence tier as the WORST of three signals."""
    tiers = {"low": 0, "moderate": 1, "high": 2}
    reasons: list[str] = []

    if sample < 8:
        size_t = "low"
    elif sample < 15:
        size_t = "moderate"
    else:
        size_t = "high"
    reasons.append(f"Sample size {sample} → {size_t} confidence.")

    if cov > 0.25:
        disp_t = "low"
    elif cov > 0.15:
        disp_t = "moderate"
    else:
        disp_t = "high"
    reasons.append(f"Dispersion (CoV) {cov:.0%} → {disp_t} confidence.")

    if sold_share < 0.2:
        sold_t = "low"
    elif sold_share < 0.5:
        sold_t = "moderate"
    else:
        sold_t = "high"
    reasons.append(f"Sold share {sold_share:.0%} → {sold_t} confidence.")

    overall = min([size_t, disp_t, sold_t], key=lambda t: tiers[t])
    return overall, reasons


def value_comps(
    subject: PropertyInput,
    comps: list[Comp],
    as_of: date | None = None,
) -> CompsValuation:
    """Produce a valuation range and confidence indicator from comparables.

    Args:
        subject: The property being valued.
        comps: 10–30 comparable observations (fewer is allowed but flagged).
        as_of: Reference date for staleness (defaults to today).

    Returns:
        A :class:`CompsValuation` with low/central/high €/m², confidence tier and
        reasons, the full list of adjusted comps, and any flagged outliers.
    """
    as_of = as_of or date.today()
    profile = load_country_profile(subject.market_code)
    comps_cfg = profile["comps"]
    adj = comps_cfg["adjustments"]
    discount = float(comps_cfg["asking_to_sold_discount"])
    cfg_verified = bool(comps_cfg.get("verified", False))
    cfg_source = str(comps_cfg.get("source", ""))

    warnings: list[str] = []
    if not comps:
        return CompsValuation(
            low=0.0, central=0.0, high=0.0, sample_size=0, sold_share=0.0,
            dispersion_cov=0.0, confidence="low",
            confidence_reasons=["No comparables provided."],
            adjusted_comps=[], outliers=[],
            warnings=["No comparables provided — cannot value."],
        )

    adjusted = [_adjust_one(subject, c, adj, discount, as_of) for c in comps]
    values = [a.adjusted_price_per_m2 for a in adjusted]

    # Outlier flagging via IQR fences (flag, never silently drop).
    q1, q3 = _percentile(values, 25), _percentile(values, 75)
    iqr = q3 - q1
    lo_fence, hi_fence = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    outliers: list[AdjustedComp] = []
    inliers: list[AdjustedComp] = []
    for a in adjusted:
        if a.adjusted_price_per_m2 < lo_fence or a.adjusted_price_per_m2 > hi_fence:
            a.is_outlier = True
            outliers.append(a)
        else:
            inliers.append(a)

    basis = inliers if len(inliers) >= 3 else adjusted   # keep a usable sample
    basis_values = [a.adjusted_price_per_m2 for a in basis]

    central = statistics.median(basis_values)
    low = _percentile(basis_values, 20)
    high = _percentile(basis_values, 80)

    mean = statistics.fmean(basis_values)
    stdev = statistics.pstdev(basis_values) if len(basis_values) > 1 else 0.0
    cov = (stdev / mean) if mean else 0.0

    sold_share = sum(1 for c in comps if c.is_sold) / len(comps)
    confidence, reasons = _confidence(len(comps), cov, sold_share)

    # Loud warnings for weak samples (SPEC: "must say so loudly").
    if len(comps) < 10:
        warnings.append(
            f"Only {len(comps)} comps (10–30 recommended) — treat the range as indicative."
        )
    if cov > 0.25:
        warnings.append(
            f"High dispersion (CoV {cov:.0%}) — comps disagree; range is wide and low-confidence."
        )
    if sold_share < 0.2:
        warnings.append(
            f"Only {sold_share:.0%} of comps are sold/transacted — mostly asking prices, "
            "which overstate value even after the listed→sold discount."
        )
    if outliers:
        warnings.append(f"{len(outliers)} outlier(s) flagged and excluded from the range.")
    if not cfg_verified and cfg_source:
        warnings.append(f"TO VERIFY — comps adjustment factors: {cfg_source}")

    return CompsValuation(
        low=low, central=central, high=high,
        sample_size=len(comps), sold_share=sold_share, dispersion_cov=cov,
        confidence=confidence, confidence_reasons=reasons,
        adjusted_comps=adjusted, outliers=outliers, warnings=warnings,
    )
