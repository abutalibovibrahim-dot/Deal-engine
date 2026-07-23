"""The underwriting engine — arithmetic, archetypes, edge cases, sensitivity."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from engine.config import load_country_profile
from engine.models import (
    Archetype,
    ExitInput,
    ProjectInput,
    RenovationScope,
)
from engine.scoring import hurdle_for
from engine.underwriting import (
    _annualise,
    _corporate_tax,
    _progressive_imt,
    underwrite,
)


# --- Component arithmetic ---------------------------------------------------
def test_progressive_imt_uses_correct_bracket():
    brackets = load_country_profile("PT")["acquisition"]["imt"]["brackets"]
    # 200_000 falls in the 0.07 / 9210.31 bracket.
    assert _progressive_imt(200_000, brackets) == pytest.approx(200_000 * 0.07 - 9210.31)
    # 50_000 falls in the first (0.01) bracket.
    assert _progressive_imt(50_000, brackets) == pytest.approx(500.0)


def test_corporate_tax_two_band_plus_derrama():
    node = load_country_profile("PT")["exit"]["corporate_tax"]
    # taxable 100k: 50k@17% + 50k@21% + 100k*1.5% derrama = 8500 + 10500 + 1500.
    assert _corporate_tax(100_000, node) == pytest.approx(20_500.0)


def test_corporate_tax_on_loss_is_zero():
    node = load_country_profile("PT")["exit"]["corporate_tax"]
    assert _corporate_tax(-25_000, node) == 0.0


def test_annualise_matches_formula():
    assert _annualise(0.20, 12) == pytest.approx(0.20)
    assert _annualise(0.20, 6) == pytest.approx(1.20 ** 2 - 1)


def test_annualise_total_loss_guard():
    assert _annualise(-1.5, 12) == -1.0


# --- Full underwrite consistency --------------------------------------------
def test_result_is_internally_consistent(sample_deal):
    r = underwrite(sample_deal)
    assert r.total_investment == pytest.approx(
        r.acquisition_total + r.renovation_total + r.holding_total
    )
    assert r.gross_profit == pytest.approx(r.net_sale_proceeds - r.total_investment)
    assert r.profit_on_cost == pytest.approx(r.gross_profit / r.total_investment)
    assert r.annualised_return == pytest.approx(
        _annualise(r.profit_on_cost, r.cycle_months)
    )
    assert r.passes_hurdle == (r.annualised_return >= r.hurdle_annualised)
    assert 0.0 <= r.deal_score <= 100.0


def test_sensitivity_table_has_all_scenarios(sample_deal):
    r = underwrite(sample_deal)
    # 3 exit deltas + 2 reno deltas + 2 cycle deltas = 7.
    assert len(r.sensitivity) == 7
    assert r.combined_downside.annualised_return <= r.annualised_return


def test_downside_is_worse_than_base(sample_deal):
    r = underwrite(sample_deal)
    worst_exit = next(s for s in r.sensitivity if s.label == "Exit -15%")
    assert worst_exit.annualised_return <= r.annualised_return


def test_warnings_include_to_verify_lines(sample_deal):
    r = underwrite(sample_deal)
    assert any(w.startswith("TO VERIFY") for w in r.warnings)


def test_both_archetypes_use_own_hurdle(sample_deal):
    light = replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.LIGHT,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=10,
            reno_cost_per_m2=300.0,
        ),
    )
    r_sub = underwrite(sample_deal)
    r_light = underwrite(light)
    assert r_sub.hurdle_annualised == hurdle_for(Archetype.SUBSTANTIAL)
    assert r_light.hurdle_annualised == hurdle_for(Archetype.LIGHT)
    assert r_sub.hurdle_annualised != r_light.hurdle_annualised


# --- Edge cases -------------------------------------------------------------
def test_zero_renovation_cost(sample_deal):
    deal = replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=13,
            reno_cost_total=0.0,
        ),
    )
    r = underwrite(deal)
    assert r.renovation_total == pytest.approx(0.0)


def test_exit_below_entry_loses_money(sample_deal):
    deal = replace(sample_deal, exit=ExitInput(exit_price_per_m2=1_000.0))
    r = underwrite(deal)
    assert r.gross_profit < 0
    assert r.passes_hurdle is False
    assert r.corporate_tax == 0.0          # no tax on a loss
    assert r.deal_score == pytest.approx(0.0)


def test_long_holding_lowers_annualised(sample_deal):
    short = underwrite(sample_deal)
    longer = underwrite(replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=30,
            reno_cost_per_m2=600.0,
        ),
    ))
    assert longer.annualised_return < short.annualised_return


# --- Cycle-floor discipline & pilot override --------------------------------
def test_cycle_below_floor_warns(sample_deal):
    deal = replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=9,
            reno_cost_per_m2=600.0,
            is_pilot_override=False,
        ),
    )
    r = underwrite(deal)
    assert any("below the substantial archetype floor" in w for w in r.warnings)


def test_pilot_override_warns_differently(sample_deal):
    deal = replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.INTERIOR_LIGHT,
            cycle_months=9,
            reno_cost_per_m2=600.0,
            is_pilot_override=True,
        ),
    )
    r = underwrite(deal)
    assert any("Pilot override" in w for w in r.warnings)


# --- Permit-driven cost lines ----------------------------------------------
def test_architect_fee_applies_only_when_permit_required(sample_deal):
    structural = replace(
        sample_deal,
        project=ProjectInput(
            archetype=Archetype.SUBSTANTIAL,
            renovation_scope=RenovationScope.STRUCTURAL,
            cycle_months=13,
            reno_cost_per_m2=600.0,
        ),
    )
    r_light = underwrite(sample_deal)                       # interior_light
    r_struct = underwrite(structural)                        # structural
    labels_light = [l.label for l in r_light.renovation_lines]
    labels_struct = [l.label for l in r_struct.renovation_lines]
    assert "Architect / technical fees" not in labels_light
    assert "Architect / technical fees" in labels_struct


def test_breakeven_and_erosion_reported(sample_deal):
    r = underwrite(sample_deal)
    assert r.breakeven_exit_price_per_m2 > 0
    assert math.isfinite(r.exit_erosion_headroom)
