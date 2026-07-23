# SPEC.md — Deal Engine Functional Specification

Build in the order of these sections. Each is one session.

---

## 1. System overview

Four layers on a shared data spine:

1. **Market Intelligence** — scores candidate markets across Europe, quarterly.
2. **Deal Underwriting** — values and scores an individual property. *Highest priority.*
3. **Portfolio Tracking** — monitors live projects, feeds actuals back into assumptions.
4. **AI Assistant** — extraction and summarisation only. Built last.

---

## 2. Project structure and data layer

```
deal-engine/
├── CLAUDE.md
├── SPEC.md
├── requirements.txt
├── .gitignore
├── .env                    # API key, gitignored
├── app.py                  # Streamlit entry point
├── config/
│   └── countries/
│       ├── portugal.yaml
│       ├── switzerland.yaml
│       └── spain.yaml
├── engine/
│   ├── underwriting.py
│   ├── comps.py
│   ├── scoring.py
│   ├── market_radar.py
│   ├── permits.py
│   └── models.py           # dataclasses
├── data/
│   └── db.py
├── ui/
│   └── pages/
└── tests/
```

### Database tables

- **countries** — profile reference
- **markets** — market identity: country, region, municipality
- **market_snapshots** — one row per market per quarter, holding the six scoring dimensions and their source
- **deals** — a single underwritten property, storing all inputs, the full result breakdown, the assumptions version used, and status (`pipeline`, `offered`, `acquired`, `rejected`, `exited`)
- **comps** — comparable properties linked to a deal
- **projects** — acquired deals in execution
- **project_actuals** — recorded real costs and dates against plan
- **assumptions** — versioned default values with date and source

Historical deals must always be reproducible with the assumptions they were underwritten under.

---

## 3. Underwriting engine

### Inputs

Property: market, address, area (m²), asking price, condition, floor, lift, outdoor space, parking.
Project: archetype, renovation scope, estimated renovation cost (either total or €/m²), planned cycle in months.
Exit: expected exit price per m² (from the comps module or entered manually).

### Cost stack

Every line comes from the country profile.

**Acquisition**
- Purchase price
- Transfer tax *(Portugal: IMT — progressive on residential; store the full bracket table in config, `TO VERIFY`)*
- Stamp duty *(Portugal: Imposto do Selo, `TO VERIFY`)*
- Notary and registration
- Legal fees
- SPV incorporation and setup
- Buyer-side agency fee, if any

**Renovation**
- Works cost (total, or €/m² × area)
- Architect / technical fees where applicable
- Permit and municipal fees where applicable
- Contingency — percentage, configurable, default meaningful not token

**Holding costs** *(per month × cycle length)*
- Utilities, insurance, condominium charges
- Municipal property tax, pro-rated *(Portugal: IMI, `TO VERIFY`)*
- SPV accounting and administration

**Exit**
- Sale agency commission
- Legal and notary on sale
- Capital gains / corporate tax at project level *(Portugal: IRC plus municipal derrama, `TO VERIFY` — model both the base rate and any reduced rate on initial taxable profit)*

**Upstream** *(reported separately, not in project return)*
- Treaty withholding on dividend to the Geneva Sàrl
- Swiss treatment under the participation exemption

### Outputs

```
total_investment          = acquisition + renovation + holding
gross_profit              = net_sale_proceeds - total_investment
profit_on_cost            = gross_profit / total_investment
annualised_return         = (1 + profit_on_cost) ** (12 / cycle_months) - 1
```

Return the full line-by-line breakdown, the archetype hurdle, the pass/fail, the deal score, all warnings, and every `TO VERIFY` value touched.

Also compute an after-tax figure landing in the Geneva Sàrl, reported separately from the project-level return.

### Sensitivity

Every deal is automatically run under:
- Exit price −5%, −10%, −15%
- Renovation cost +10%, +20%
- Cycle +2 months, +4 months
- A combined downside case: exit −10%, cost +15%, cycle +3 months

**The combined downside case is the number that matters.** Report where the deal breaks even and how much exit price erosion it absorbs before falling under hurdle.

---

## 4. Comparables module

Paste or enter 10–30 comparable properties: price, area, condition, floor, distance, listed or sold, date.

Normalise to €/m². Apply configurable adjustments for condition, floor and lift, outdoor space, and staleness of the observation. Discount asking prices toward realistic transaction levels using a configurable factor per market.

Output a valuation range — low, central, high — plus a **confidence indicator** driven by sample size, dispersion, and the sold-versus-listed mix. Small or wildly dispersed samples must say so loudly. Flag outliers rather than silently dropping them.

---

## 5. European market radar

Score each market 0–100 on six dimensions, weights configurable:

1. **Entry efficiency** — €/m² against local income levels; absolute ticket size against available capital
2. **Momentum** — three-year price trend, transaction volume direction
3. **Yield and exit depth** — gross rental yield as a floor; days-on-market as exit liquidity
4. **Regulatory friction** — permitting speed, renovation rules, tenant law rigidity *(this is where the Decreto-Lei 10/2024 advantage becomes quantified)*
5. **Tax and structure fit** — treaty terms with Switzerland, withholding rates, SPV setup and running cost
6. **Operational reach** — supervision feasibility from Geneva: travel time, language, contractor availability

Store one snapshot per market per quarter with the source of each figure. Display current ranking, change since last quarter, and score history. Portugal is the incumbent benchmark — the radar's purpose is to keep testing whether it still deserves that position.

Initial universe: Portugal (Setúbal, Braga), Switzerland (Vaud, Geneva), Spain (Valencia, Málaga), plus two configurable wildcards.

---

## 6. Streamlit interface

Pages:

1. **New Deal** — input form, live results, sensitivity table, save
2. **Deal Archive** — all deals, sortable and filterable by score, market, status
3. **Comps** — entry and valuation output
4. **Market Radar** — scorecard, rankings, history
5. **Portfolio** — live projects, budget vs. actual
6. **Assumptions** — view and edit defaults, with change history
7. **Assistant** — AI layer

Deal results must be exportable to PDF or Excel for the file, for counsel, and for financing conversations.

---

## 7. Portfolio tracking

For each acquired project: planned vs. actual on every cost line, milestone dates against the planned cycle, and current projected return versus the underwritten return.

On completion, offer to update default assumptions from actuals — **as a prompted suggestion requiring confirmation, never automatically.** Record the change with date and source project.

This is what converts three completed projects into a genuine track record: renovation cost per m² in Setúbal stops being an estimate and becomes a measured fact.

---

## 8. AI assistant layer

Two functions only.

**Listing extraction.** Paste a listing URL or text; return structured fields (area, price, location, condition signals, floor, lift, outdoor space) plus flagged risks — leasehold complications, tenant in place, structural language, unclear title, disputed areas. Everything is a **draft for review**. Nothing writes to the database without confirmation.

**Radar summarisation.** Compare the latest market snapshots against previous quarters and describe in plain language what changed and what it might mean.

API key from `.env`. Never hardcoded, never committed.

---

## 9. Values to verify before trusting any output

The engine ships with `TO VERIFY` markers on every rate not yet confirmed. Confirm these with your Portuguese counsel and Geneva fiduciary, then update the config and clear the flags:

- IMT bracket table for residential acquisitions by an Lda.
- Imposto do Selo rate on acquisition
- IMI rate range in target municipalities
- IRC base rate, any reduced rate on initial taxable profit, and municipal derrama in target municipalities
- Treaty withholding rate on dividends Portugal → Switzerland
- Conditions for the Swiss participation exemption at the Sàrl
- Typical notary, registration, and SPV setup and annual running costs
- Standard sale agency commission in target markets

Until these are confirmed, every output carries a warning. That is deliberate — a model that looks confident on unverified inputs is more dangerous than no model at all.
