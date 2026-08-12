# Pulse Builder

A Claude Code tool built for the **Analytics Success Guides** to rapidly stand up compelling **Tableau Pulse** demos for customer engagements. Purpose-built for Pulse — from metric selection through data generation, publish, and subscription setup.

---

## What it does

- Asks for the company, use case, and target audience (CEO / CFO / VP Sales / etc.)
- Proposes a slate of 6 relevant Pulse metrics (1 primary + 5 supporting) — you can swap any of them
- Generates synthetic data with an engineered "uh oh" signal (a deliberate metric decline that creates urgency)
- Publishes a `.hyper` datasource to Tableau Cloud
- Creates Pulse metric definitions and a Tableau group subscribed to every metric
- Exports the underlying dataset as CSV alongside the demo

---

## Prerequisites

- **Python 3.10+** — check with `python3 --version`
- **VS Code** with the **Claude Code extension** installed
- A **Tableau Cloud** site with a Personal Access Token

---

## Getting started

### Step 1 — Open the folder in VS Code

**File → Open Folder…** → select the `Pulse-Builder` folder → click **Open**.

### Step 2 — Install dependencies

Open a terminal in VS Code (`` Cmd+` `` / `` Ctrl+` ``) and run:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

> **Windows:** use `.venv\Scripts\activate` instead of `source .venv/bin/activate`.

Every time you reopen VS Code, re-run `source .venv/bin/activate` before using the tool.

### Step 3 — Configure Tableau Cloud

In the Claude Code chat, type:

```
/setup
```

Claude will walk you through connecting your Tableau Cloud PAT one step at a time, test the connection, and save everything to `config.json`.

### Step 4 — Build a Pulse engagement

Once setup passes, type:

```
/run
```

Claude will:
1. Confirm which Tableau Cloud site to publish to
2. Ask which company's engagement to build and (optionally) research it
3. Ask for the use case and the target audience (CEO, CFO, VP Sales, etc.)
4. Propose 6 relevant metrics — you can keep, swap, or regenerate
5. Generate the synthetic data with the story signal baked in
6. Publish the `.hyper` to your Tableau Cloud site
7. Create the Pulse metric definitions
8. Create a group and subscribe it to every metric

### Step 5 — Refresh before a meeting

Pulse demos are anchored to a build date. If the demo is more than a week old, run:

```
/refresh-dates
```

It regenerates the data anchored to today and re-publishes the `.hyper` (~30 seconds). The metric definitions, group, and subscriptions survive the overwrite.

### Step 6 — Delete a demo

To tear down all Pulse assets for a company (metric definitions, group, subscriptions, and datasource), run:

```
/delete
```

Claude will prompt for the company name and remove every Pulse asset associated with it from your Tableau Cloud site.

---

## Project structure

```
Pulse-Builder/
├── connections.py          # Tableau Cloud auth + profile management
├── setup.py                # Setup wizard logic called by /setup
├── delete_demo.py          # Teardown logic called by /delete
├── config.json.template    # Safe to commit — shows required fields
├── config.json             # Your credentials — gitignored, never commit
├── pulse_validator.py      # Optional weekly canary validator for Pulse API changes
├── requirements.txt
├── CLAUDE.md               # Project instructions for Claude
├── .claude/
│   ├── commands/
│   │   ├── run.md          # /run slash command
│   │   ├── delete.md        # /delete slash command
│   │   ├── refresh-dates.md # /refresh-dates slash command
│   │   ├── setup.md         # /setup slash command
│   │   └── update.md        # /update slash command
│   └── settings.local.json # Local Claude permissions (gitignored)
└── demos/                  # Generated demo scripts and outputs
```

---

## Multi-site support

`config.json` supports multiple named profiles so you can switch between Tableau Cloud sites without re-running setup. Use `/setup` to add or reconfigure a profile.

---

## Security notes

- `config.json` is gitignored — credentials never leave your machine
- The PAT is stored locally and used only against the Tableau Cloud REST API
- Claude Code's autonomous mode (which allows script execution without confirmation prompts) is opt-in during setup
