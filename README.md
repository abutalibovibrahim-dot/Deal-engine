# Deal Engine

Internal real-estate underwriting and market-intelligence tool. Single user.
Optimised for analytical correctness and auditability over polish.

See [CLAUDE.md](CLAUDE.md) for business context and architectural rules, and
[SPEC.md](SPEC.md) for the functional specification.

## Architecture

```
config/                 # ALL country-specific & business rates (never hardcoded)
  countries/*.yaml       #   PT / CH / ES profiles — every rate has a `verified` flag
  business.yaml          #   archetypes, hurdles, deal-score weights, sensitivity
  radar.yaml             #   six-dimension weights + market universe
engine/                 # UI-agnostic pure Python — no Streamlit, no DB, no print()
  config.py              #   config loading + rate resolution
  models.py              #   dataclasses & enums (typed contracts)
  underwriting.py        #   the cost stack, returns, sensitivity  (SPEC §3)
  scoring.py             #   hurdle tests + deterministic deal score
  permits.py             #   3-state permit checker, never guesses  (DL 10/2024)
  comps.py               #   comparables valuation + confidence      (SPEC §4)
  market_radar.py        #   0–100 market scoring                    (SPEC §5)
  portfolio.py           #   budget-vs-actual + assumption feedback  (SPEC §7)
  ai_assistant.py        #   extraction & summarisation ONLY         (SPEC §8)
  reporting.py           #   Excel export
  serialize.py           #   dataclass <-> JSON
data/db.py              # SQLite persistence (separate from the engine)
ui/                     # thin Streamlit shell — calls engine/db only
app.py                  # Streamlit entry point
tests/                  # pytest suite for all financial logic
```

## Setup (Windows)

Python 3.12 must be installed first (see `BUILD_GUIDE.md` Phase 0 — tick
"Add python.exe to PATH").

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Run the tests (do this first)

```bash
pytest -q
```

The suite validates the underwriting arithmetic, both archetypes, edge cases,
the annualisation formula, the permit checker, comps, the radar, DB versioning
and serialisation. No real deal data is used — synthetic values only.

## Run the app

```bash
streamlit run app.py
```

Opens at http://localhost:8501.

## AI layer (optional)

Only the Assistant page needs it. Copy `.env.example` to `.env` and add your
`ANTHROPIC_API_KEY`. The rest of the tool runs without a key.

## ⚠️ Every tax/fee rate is `TO VERIFY`

Per architectural rule #3, the engine invents no numbers. The country profiles
ship with statutory starting points (and labelled estimates for costs with no
public figure), **every one flagged `verified: false`**. The engine surfaces
each unverified value it touches as a warning on the deal result, and the
Assumptions page lists them all. Confirm them with Portuguese counsel and the
Geneva fiduciary, then set `verified: true` in the YAML. Until then, treat all
outputs as provisional — a model that looks confident on unverified inputs is
more dangerous than no model at all.

The list to confirm is in `SPEC.md` §9.
