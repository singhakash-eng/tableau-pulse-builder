# Pulse Engagement Builder — Web App

A local browser UI that wraps the same flow as the `/run` command: configure an
engagement, edit the metric slate, generate synthetic data with an engineered
story signal, publish to Tableau Pulse, and generate the walkthrough,
methodology, and a Salesforce-template presentation.

Local-only. It reuses your existing `config.json` / PAT via `connections.py`.

## Run

```bash
pip3 install -r ../requirements.txt      # first time (fastapi, uvicorn, matplotlib, python-pptx, …)
python3 app.py
```

Open **http://127.0.0.1:8000**.

## Flow in the UI

1. **Connection** — shows your active Tableau Cloud profile (run `/setup` in the CLI if none).
2. **Engagement** — company (published/fictitious name), persona, use case, history, "uh oh" severity, and two toggles (publish to Pulse, create presentation).
3. **Metric slate** — click *Suggest metric slate* for a persona-based starter (Sales / CFO / Customer-Success), then edit any row: label, role (one primary), type (rate/flow/snapped), sentiment, unit, and why-it-matters. Add or remove metrics.
4. **Build** — streams live progress and, when done, gives download links for the CSV, `.hyper`, walkthrough `.docx`, methodology `.docx`, and the `.pptx` deck, plus the Pulse URL.

## What it reuses

- `connections.py` — auth + profiles (unchanged).
- `engine.py` — factored from the proven generated demo/deck/mockup scripts:
  - `build_dataset` — accelerating signal ramp, per-segment multipliers, `.hyper` output
  - `publish_and_create` — publish datasource, create Pulse definitions (2026.2 payload), group + subscriptions
  - `build_docs` — walkthrough + methodology
  - `build_mockup` — matplotlib metric-card grid PNG (no browser needed)
  - `build_deck` — Salesforce Corporate Template 2026 deck, existing template slides stripped

Uncheck **Publish to Tableau Pulse** for a dry run (data + docs + deck only, nothing hits your site).
