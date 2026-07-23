"""Config loading and the permit checker."""

from __future__ import annotations

import pytest

from engine.config import (
    available_country_codes,
    load_business_config,
    load_country_profile,
    load_radar_config,
    resolve_rate,
)
from engine.models import PermitStatus, RenovationScope
from engine.permits import check_permit


def test_country_profiles_load():
    for code in ("PT", "CH", "ES"):
        profile = load_country_profile(code)
        assert profile["code"] == code
        assert "acquisition" in profile and "exit" in profile


def test_available_country_codes():
    codes = set(available_country_codes())
    assert {"PT", "CH", "ES"} <= codes


def test_radar_weights_sum_to_one():
    cfg = load_radar_config()
    assert abs(sum(cfg["weights"].values()) - 1.0) < 1e-6


def test_business_archetypes_present():
    cfg = load_business_config()
    assert "substantial" in cfg["archetypes"]
    assert "light" in cfg["archetypes"]


def test_resolve_rate_reads_percentage():
    node = {"type": "percentage", "rate": 0.05, "verified": False, "source": "x"}
    rr = resolve_rate(node, "Test")
    assert rr.value == 0.05
    assert rr.is_to_verify is True


def test_resolve_rate_missing_number_raises():
    with pytest.raises(KeyError):
        resolve_rate({"type": "amount", "verified": True}, "NoNumber")


def test_permit_interior_light_not_required_pt():
    res = check_permit("PT", RenovationScope.INTERIOR_LIGHT)
    assert res.status is PermitStatus.NOT_REQUIRED


def test_permit_structural_required_pt():
    res = check_permit("PT", RenovationScope.STRUCTURAL)
    assert res.status is PermitStatus.REQUIRED


def test_permit_uncertain_in_switzerland_for_interior():
    res = check_permit("CH", RenovationScope.INTERIOR_LIGHT)
    assert res.status is PermitStatus.UNCERTAIN


def test_permit_never_guesses_unmapped_scope(monkeypatch):
    # Simulate a scope missing from the profile -> must be UNCERTAIN, not a guess.
    from engine import permits as permits_mod

    original = permits_mod.load_country_profile

    def fake_profile(code):
        prof = dict(original(code))
        prof["permits"] = {"regime": "test", "scope_rules": {}, "verified": True, "source": ""}
        return prof

    monkeypatch.setattr(permits_mod, "load_country_profile", fake_profile)
    res = check_permit("PT", RenovationScope.STRUCTURAL)
    assert res.status is PermitStatus.UNCERTAIN
