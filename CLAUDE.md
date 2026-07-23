# CLAUDE.md — Deal Engine

Project context. Read this at the start of every session.

---

## What this is

An internal real estate underwriting and market intelligence tool. Single user. Not a product, not customer-facing. Optimise for analytical correctness and clarity over polish.

## Who owns it

A Geneva-based Sàrl (Switzerland), wholly owned by one shareholder, operating as holding and management entity. A separate Portuguese SPV (Lda.) is incorporated per project. The Geneva entity charges management fees; project profits flow upward as dividends under the Switzerland–Portugal double tax treaty, benefiting from the Swiss participation exemption.

The tool exists to make acquisition decisions systematic, to build an auditable track record, and to continuously test whether current target markets remain the right allocation of capital.

## Current operating markets

- **Portugal — Setúbal Peninsula** (primary) and **Braga** (secondary). Selected by quantitative analysis on price growth, rental yields, and entry price efficiency.
- **Switzerland — Vaud / Geneva.** Strategic target, five-year horizon. Monitored from day one.
- **Watchlist.** Other European markets scored for comparison. The market universe must be configurable, not hardcoded.

---

## Business rules the code must encode

### Project archetypes

| | Substantial renovation | Light renovation |
|---|---|---|
| Share of pipeline | 60–70% | 30–40% |
| Target annualised unleveraged return | ~18% | ~12% |
| Typical full cycle | ~13 months | ~10 months |

A deal must be evaluated against the hurdle rate for its own archetype. The first pilot project runs a compressed ~9-month cycle because properties are pre-identified — treat this as an override, not the default.

### Cycle realism

Full cycle means acquisition through exit and cash received, including sourcing, deed, works, marketing, and sale completion. Early planning assumed 3–6 months; this was corrected to 12–15 months. **Never let a default timeline assumption drift below the archetype baseline.** Optimistic cycle length is the most common way a renovation model overstates returns.

### Returns

Returns are quoted **unleveraged and annualised**. Absolute profit on cost is also reported, but ranking and hurdle tests use the annualised figure, because it is what makes projects of different durations comparable.

### Permits (Portugal)

Decreto-Lei 10/2024 (Simplex Urbanístico) materially reduced permitting requirements. Confirmed with a Portuguese practitioner: **small interior renovations do not require a permit** under current law. Works affecting structure, façade, building envelope, or use classification do.

The permit checker returns one of three states: `not_required`, `required`, `uncertain — verify with counsel`. It must never guess. Getting this wrong destroys timelines, which destroys annualised returns.

---

## Architectural rules — non-negotiable

1. **The engine is UI-agnostic.** All financial logic lives in pure Python functions that take inputs and return results. No Streamlit imports, no `print()`, no database calls inside calculation functions. The UI is a thin shell that may be replaced later; the engine must survive that.

2. **Everything country-specific lives in a country profile config.** Transfer taxes, stamp duty, notary and registration fees, corporate tax rates, treaty withholding rates, agency commissions, permit rules. Never hardcode a rate inside a calculation. Adding a new country must mean adding a config file, not editing the engine.

3. **No invented numbers.** If a rate, cost, or assumption is not in the config, ask — do not fill a plausible value. Any value not yet verified must be explicitly marked `TO VERIFY` in the config and surfaced as a warning in the output.

4. **Every calculation returns its full breakdown**, not just a headline figure. The cost stack must be inspectable line by line. An unexplainable number is a useless number.

5. **The AI layer never decides anything.** It extracts, drafts, and summarises. Hurdle rates, scoring weights, and verdicts are deterministic, auditable code.

6. **Assumptions are versioned.** When a completed project's actuals update a default assumption, the change is recorded with a date and source. Historical deals keep the assumptions they were underwritten with.

---

## Technical stack

- Python 3.12
- Streamlit (UI)
- SQLite (storage, single file)
- pandas, pytest
- Anthropic SDK (AI layer only)

Type hints and docstrings on everything. Tests for all financial logic.

---

## Working style

- Show the plan before writing files.
- One module per session.
- Pause after each module for review.
- Flag anything ambiguous in the spec rather than resolving it silently.

---

## Data sensitivity

This tool holds acquisition prices, margins, vendor information, and pipeline detail. The database file, `.env`, and any exports are gitignored and must stay that way. No real deal data in test fixtures — use synthetic values.
