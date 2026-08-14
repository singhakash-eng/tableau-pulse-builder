# Pulse Builder — Feature Overview

A Claude Code + local-webapp toolkit for Analytics Success Guides to rapidly build compelling, story-driven **Tableau Pulse** engagements — without writing a line of code. Drive it from the `/run` slash command in Claude Code, or from the browser at `http://127.0.0.1:8000` via `python3 webapp/app.py`.

---

## Core workflow

1. Run `/setup` once to connect your Tableau Cloud PAT
2. Run `/run` — Claude asks which company's engagement to build, the use case, and audience, then proposes 6 relevant metrics
3. Swap or approve the metrics; Claude generates the data and publishes to Pulse
4. Run `/refresh-dates` before a meeting if the engagement is more than a week old

---

## What gets built

- Publishes a `.hyper` datasource to your Tableau Cloud site
- Creates Pulse metric definitions with correct granularities (Month / Quarter / Year)
- Creates a Tableau group and subscribes it to every metric automatically
- Exports the dataset as CSV alongside the demo
- Optionally generates a Salesforce-branded `.pptx` deck (Corporate Template 2026), walkthrough `.docx`, and methodology `.docx`

---

## Standout features

**Conversational analytics design**
Every demo is built to let the audience *solve a problem*, not just see a chart. Data and dimensions are engineered so the presenter can answer four questions in sequence: What is wrong? Where is it worst? Why is it happening? Who is most at risk? Signal is amplified differently by segment so filtering feels like discovery.

**Audience-shaped metric slate**
`/run` asks who the engagement is for (CEO, CFO, VP Sales, COO, CHRO, etc.) and proposes 6 relevant metrics — 1 primary carrying the story signal, 5 supporting for the "why". You can swap any metric before generation.

**Engineered story signal**
24 months of synthetic history with a deliberate metric decline. Supporting metrics lag the primary signal to answer "why" after the audience has already seen "what." Signal severity, onset, and shape are all configurable.

**Date refresh (/refresh-dates)**
Pulse can't use calculated date formulas that shift at query time — so dates go stale over time. Run `/refresh-dates` before a meeting to regenerate data anchored to today and re-publish the `.hyper` (~30 seconds). Existing metrics survive the overwrite.

**Checkpoint / resume**
Every build writes a checkpoint file after each phase. If a run is interrupted, re-running `/run` skips completed phases and picks up where it left off.

**Multi-site support**
`config.json` supports multiple named profiles. Switch between Tableau Cloud sites without re-running setup.

---

## Built-in guardrails

- Credentials live in `config.json` — gitignored, never committed
- The PAT is used only against the Tableau Cloud REST API
- Claude only deletes assets it created (checked against the checkpoint) — anything else requires explicit confirmation
