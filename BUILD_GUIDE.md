# Deal Engine — Build Guide (Claude Code Desktop, Windows)

A step-by-step path from empty folder to working internal underwriting tool.
Read once end-to-end before starting. Total time to a usable v1: roughly 3–5 focused sessions.

---

## Phase 0 — Prerequisites (30 minutes, one time)

Install these before touching Claude Code. All are free.

### 0.1 Python

Download Python 3.12 from python.org.
**Critical:** on the first installer screen, tick **"Add python.exe to PATH"**. Most Windows Python problems trace back to skipping this box.

Verify in PowerShell:

```powershell
python --version
```

You should see `Python 3.12.x`. If you get an error or the Microsoft Store opens, close PowerShell, reopen it, and try again. If it still fails, reinstall with the PATH box ticked.

### 0.2 Git

Download Git for Windows from git-scm.com. Accept all defaults.

Verify:

```powershell
git --version
```

Then set your identity once:

```powershell
git config --global user.name "Ibrahim"
git config --global user.email "your@email.com"
```

### 0.3 Claude Code Desktop

Download the desktop app from Anthropic and install it. Requires a paid plan (Pro, Max, Team, Enterprise, or Console). Launch it, open the **Code** tab, and complete the browser sign-in.

### 0.4 A GitHub account (optional but recommended)

Not required to build, but a private GitHub repo means your work is backed up off your laptop. Worth 5 minutes.

---

## Phase 1 — Create the project (10 minutes)

### 1.1 Make the folder

In PowerShell:

```powershell
cd $HOME\Documents
mkdir deal-engine
cd deal-engine
git init
```

Use this exact folder for everything. Do not scatter files elsewhere.

### 1.2 Drop in the two spec files

Copy `CLAUDE.md` and `SPEC.md` (provided alongside this guide) into `C:\Users\<you>\Documents\deal-engine\`.

These two files are the most important thing you will do in this entire project. Claude Code reads `CLAUDE.md` automatically at the start of every session — it is how the agent knows your business, your hurdle rates, and your architectural rules without you re-explaining them each time.

### 1.3 Open the project in Claude Code Desktop

Open the app → **Code** tab → open folder → select `deal-engine`.

Confirm it picked up your context by asking:

> Read CLAUDE.md and SPEC.md and summarise back to me, in your own words, what we are building and what the architectural rules are.

If the summary is wrong or vague, fix the spec files before writing a single line of code. This is your cheapest possible moment to catch a misunderstanding.

---

## Phase 2 — Session-by-session build

Work in **one session per module.** Do not ask for the whole tool at once — you lose the ability to verify anything, and errors compound silently.

Before each session: start a new session (don't continue an old one). After each session: verify it works, then commit.

---

### Session 1 — Scaffold and data layer

Paste this:

> Set up the project skeleton exactly as described in SPEC.md section 2.
>
> Create the folder structure, a Python virtual environment, a requirements.txt, and a .gitignore that excludes the venv, `*.db` files, `.env`, and `__pycache__`.
>
> Then build the SQLite schema for: countries, markets, deals, comps, projects, and project_actuals. Include a `db.py` module with functions to initialise the database and perform basic CRUD.
>
> Do not build any UI yet. Do not build any financial logic yet. Show me the plan before you start writing files.

**"Show me the plan before you start writing files"** — use this phrase in every session. It lets you catch a wrong direction before it becomes 400 lines of code.

**Verify:** the database file gets created and you can see the tables. Ask Claude Code to write a tiny script that prints the schema.

**Commit:**

```powershell
git add .
git commit -m "Project scaffold and database schema"
```

---

### Session 2 — The underwriting engine (the important one)

> Build the underwriting engine described in SPEC.md section 3.
>
> Rules:
> - Pure Python functions only. No Streamlit, no printing, no database calls inside the calculation functions. They take inputs, return results.
> - Every cost, rate, and assumption comes from the country profile config, never hardcoded in the calculation.
> - Full type hints and docstrings on every function.
> - Return a structured result object containing the full cost stack breakdown, not just the final number.
>
> Show me the plan first, then build it module by module and pause after each one.

**Verify:** run one deal through it by hand and check the arithmetic.

**Commit.**

---

### Session 3 — Test suite and Excel validation (do not skip)

> Write a pytest suite for the underwriting engine covering:
> - A worked example matching my existing Excel model (I will give you the inputs and expected outputs)
> - Both project archetypes
> - Edge cases: zero renovation cost, exit price below entry price, an unusually long holding period
> - Verification that the annualisation formula behaves correctly across different cycle lengths

Then feed it the real numbers from your Excel model and make it match.

**This is the single most valuable session in the build.** An engine that agrees with your validated Excel model to the euro is an engine you can trust in front of a bank, a co-investor, or an authority. One that has never been checked is a liability, and worse, it looks identical from the outside.

**Commit.**

---

### Session 4 — Streamlit interface

> Build the Streamlit interface described in SPEC.md section 6.
>
> The UI must only call functions from the engine and db modules — no financial logic in the UI layer whatsoever.
>
> Start with two pages: "New Deal" (input form → results) and "Deal Archive" (table of saved deals, sortable by score). Show the plan first.

Run it:

```powershell
streamlit run app.py
```

It opens in your browser at `localhost:8501`.

**Commit.**

---

### Session 5 — Comps module

> Build the comparables module from SPEC.md section 4: paste-in table of comparable properties, per-m² normalisation, adjustment factors, and an output valuation range with a confidence indicator based on sample size and dispersion.

**Commit.**

---

### Session 6 — European radar

> Build the market scoring module from SPEC.md section 5: the six-dimension normalised scorecard, quarterly snapshot storage, and a comparison view across markets with score history over time.

**Commit.**

---

### Session 7 — Portfolio tracking

> Build the project tracking module from SPEC.md section 7: budget vs. actual, milestone timeline against planned cycle length, and the feedback mechanism that turns completed-project actuals into updated default assumptions for future underwriting.

**Commit.**

---

### Session 8 — AI layer (last)

> Add the AI assistant described in SPEC.md section 8, using the Anthropic API. Two functions only: (1) paste a property listing, extract structured underwriting inputs and flag risks; (2) summarise what changed across market radar snapshots.
>
> The API key must be read from a `.env` file, never hardcoded. Everything the AI produces is a draft for my review — it must never write directly to the database without my confirmation.

**Commit.**

---

## Phase 3 — Working practices that keep it clean

**One module per session.** Long sessions drift. When a session has achieved its goal, end it and start fresh.

**Always ask for the plan first.** Two minutes of reading a plan saves an hour of unpicking code.

**Commit after every working state.** Git is your undo button. If a session breaks something, `git checkout .` restores you instantly.

**Never let it invent your numbers.** If Claude Code doesn't know your IMT rate or your renovation cost per m², it should ask or read the config — not guess. Say so explicitly when you see it happening.

**Update `CLAUDE.md` as decisions evolve.** Changed a hurdle rate? Added a country? Edit the file. It's the project's memory.

**Keep real deal data out of git.** The `.gitignore` handles the database file. Never commit acquisition prices, vendor names, or margins to a repo — even a private one.

**When something breaks,** paste the full error text into the session and say what you were doing. Don't paraphrase the error.

---

## Phase 4 — Backup (5 minutes, once you have something working)

Create a **private** repo on GitHub, then:

```powershell
git remote add origin https://github.com/<you>/deal-engine.git
git branch -M main
git push -u origin main
```

Push after each session. Your laptop is not a backup strategy.

---

## What "done" looks like for v1

You can paste a Setúbal listing, enter its comps, choose an archetype, and get back a defensible valuation range, a full cost stack, an annualised return, a hurdle verdict, and a permit flag — in under fifteen minutes, with the arithmetic matching your Excel model exactly.

Everything after that is refinement.
