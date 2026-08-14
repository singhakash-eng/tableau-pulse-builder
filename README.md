# Pulse Builder

A Claude Code + local web-app toolkit for **Analytics Success Guides** to rapidly stand up story-driven **Tableau Pulse** engagements. Purpose-built for Pulse — from metric selection through data generation, publish, subscription setup, and (optionally) a Salesforce-branded presentation.

Two ways to drive it:

- **`/run` in Claude Code** — conversational, guided by the prompt in `.claude/commands/run.md`
- **Local web app** — a FastAPI browser UI in `webapp/` that exposes the same flow

---

## What it produces

- Synthetic 24-month dataset with an engineered "story signal" (a deliberate decline that creates urgency, differentiated by segment so filtering feels like discovery)
- `.hyper` datasource published to your Tableau Cloud site
- Pulse metric definitions (2026.2 API) with the correct granularities and comparisons
- A Tableau group subscribed to every metric automatically
- Optional walkthrough `.docx`, methodology `.docx`, and a `.pptx` deck built on the **Salesforce Corporate Template 2026**

---

## Prerequisites

- **Python 3.10+**
- **Claude Code** installed (only if you want to drive the flow via the `/run` slash command)
- A **Tableau Cloud** site with a Personal Access Token

---

## Installation

```bash
git clone <this repo>
cd Pulse-Updated

python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Every time you reopen a shell, re-run `source .venv/bin/activate` before using the tool.

### Configure Tableau Cloud (one time)

In Claude Code:

```
/setup
```

Walks you through connecting your Tableau Cloud PAT, tests the connection, and saves it to `config.json` (gitignored — never committed).

If you don't have Claude Code installed, copy `config.json.template` to `config.json` and fill in the fields manually; the app reads it via `connections.py`.

---

## Option A — drive from Claude Code

```
/run
```

Claude will:
1. Confirm which Tableau Cloud site to publish to
2. Ask which company's engagement to build (and optionally research it)
3. Ask for the use case and audience (CEO, CFO, VP Sales, Customer Success, …)
4. Propose 6 relevant metrics — keep, swap, or regenerate
5. Generate synthetic data with the story signal baked in
6. Publish the `.hyper` to your Tableau Cloud site
7. Create the Pulse metric definitions
8. Create a group and subscribe it to every metric
9. Optionally build a Salesforce-template deck

### Refresh a demo before a meeting

```
/refresh-dates
```

Regenerates data anchored to today and re-publishes the `.hyper` (~30 seconds). Metric definitions, group, and subscriptions survive the overwrite.

### Tear a demo down

```
/delete
```

Removes every Pulse asset (definitions, group, subscriptions, datasource) for a given company.

---

## Option B — drive from the local web app

```bash
python3 webapp/app.py
```

Open **http://127.0.0.1:8000** in your browser. Same flow: check connection, name the engagement, edit the metric slate, run the build, download the CSV / `.hyper` / docs / deck.

Local-only — reuses your existing `config.json` via `connections.py`.

See `webapp/README.md` for details.

---

## Project structure

```
Pulse-Builder/
├── connections.py                                # Tableau Cloud auth + profile management
├── setup.py                                      # Setup wizard logic called by /setup
├── delete_demo.py                                # Teardown logic called by /delete
├── pulse_validator.py                            # Weekly canary validator (optional)
├── config.json.template                          # Safe to commit; shows required fields
├── config.json                                   # Your credentials (gitignored)
├── requirements.txt
├── CLAUDE.md                                     # Project instructions Claude Code reads
├── OVERVIEW.md                                   # Feature overview
│
├── Salesforce Corporate Template 2026.pptx       # ← required for deck generation; DO NOT delete
├── Tableau Pulse.pptx                            # Reference deck the generator mirrors
│
├── .claude/commands/                             # Slash-command prompts
│   ├── run.md            # /run
│   ├── setup.md          # /setup
│   ├── refresh-dates.md  # /refresh-dates
│   ├── delete.md         # /delete
│   └── update.md         # /update
│
├── webapp/                                       # Local FastAPI web app
│   ├── app.py                                    # Entry point (python3 webapp/app.py)
│   ├── engine.py                                 # Reusable engagement engine
│   ├── build_cloud_bridge_deck.py                # Standalone Cloud+Bridge enablement deck builder
│   ├── static/index.html                         # Frontend
│   └── README.md
│
└── demos/                                        # Generated demo outputs (gitignored)
```

---

## Important — the Salesforce template must stay

The deck generator opens `./ Salesforce Corporate Template 2026.pptx` (note the leading space in the filename) directly. `.gitignore` excludes generated `.pptx` files but explicitly **whitelists** the two root templates so they are committed to the repo. Do not delete or rename them.

---

## Security notes

- `config.json` is gitignored — credentials never leave your machine
- The PAT is stored locally and used only against the Tableau Cloud REST API
- Never hardcode credentials in demo scripts — always call `connections.load_config()`
- Claude Code only deletes assets it created (checked against a checkpoint file) — anything else requires explicit confirmation

---

## Multi-site support

`config.json` supports multiple named profiles so you can switch between Tableau Cloud sites without re-running setup. Use `/setup` to add or reconfigure a profile.
