"""Permit checker (Portugal DL 10/2024 and other country regimes).

Returns exactly one of three states — ``not_required``, ``required``,
``uncertain`` — and NEVER guesses (CLAUDE.md). Any scope not explicitly mapped
in the country profile resolves to ``uncertain``. Getting this wrong destroys
timelines, which destroys annualised returns, so the default is caution.
"""

from __future__ import annotations

from .config import load_country_profile
from .models import PermitResult, PermitStatus, RenovationScope


def check_permit(market_code: str, scope: RenovationScope) -> PermitResult:
    """Resolve the permit status for a renovation scope in a given market.

    Args:
        market_code: Country code, e.g. ``PT``.
        scope: The nature of the works.

    Returns:
        A :class:`PermitResult`. Status is ``uncertain`` whenever the scope is
        not explicitly classified in the country profile, or when the profile's
        own permit rules are themselves unverified for a borderline scope.
    """
    profile = load_country_profile(market_code)
    permits = profile.get("permits", {})
    regime = str(permits.get("regime", "unknown regime"))
    rules: dict[str, str] = permits.get("scope_rules", {})
    verified = bool(permits.get("verified", False))
    source = str(permits.get("source", ""))

    raw = rules.get(scope.value)
    if raw is None:
        return PermitResult(
            status=PermitStatus.UNCERTAIN,
            regime=regime,
            reason=(
                f"Scope '{scope.value}' is not classified in the {market_code} "
                "profile. The checker does not guess — verify with counsel."
            ),
            verified=verified,
            source=source,
        )

    try:
        status = PermitStatus(raw)
    except ValueError:
        status = PermitStatus.UNCERTAIN

    reason = {
        PermitStatus.NOT_REQUIRED: (
            f"Under {regime}, '{scope.value}' works do not require a permit."
        ),
        PermitStatus.REQUIRED: (
            f"Under {regime}, '{scope.value}' works affect structure/façade/"
            "envelope/use and require a permit."
        ),
        PermitStatus.UNCERTAIN: (
            f"'{scope.value}' is borderline under {regime} — verify with counsel."
        ),
    }[status]

    return PermitResult(
        status=status, regime=regime, reason=reason, verified=verified, source=source
    )
