"""
Pulse Engagement Builder — local web app.

A browser wrapper around the same flow /run performs:
  connect → configure engagement → edit metric slate → generate data →
  publish to Pulse → generate docs → optional Salesforce-template deck.

Run:  python3 webapp/app.py    then open http://127.0.0.1:8000
Local-only: uses your config.json / PAT via connections.py.
"""

import os
import sys
import json
import uuid
import threading
import traceback

# make project root importable (connections.py, engine.py live one level up / here)
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import connections
import engine

app = FastAPI(title="Pulse Engagement Builder")
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# ── in-memory job registry ───────────────────────────────────────────────────
JOBS: dict = {}


class Job:
    def __init__(self):
        self.id = uuid.uuid4().hex[:12]
        self.logs = []
        self.status = "running"     # running | done | error
        self.result = {}
        self.error = None

    def log(self, msg):
        self.logs.append(msg)

    def to_dict(self):
        return {"id": self.id, "status": self.status, "logs": self.logs,
                "result": self.result, "error": self.error}


# ── request models ────────────────────────────────────────────────────────────

class MetricIn(BaseModel):
    label: str
    role: str = "supporting"
    kind: str = "rate"
    sentiment: str = "up"
    unit: str = "number"
    description: str = ""
    why_it_matters: str = ""
    singular: str = "unit"
    plural: str = "units"


class BuildIn(BaseModel):
    company: str
    use_case: str
    persona: str
    metrics: list[MetricIn]
    dimensions: dict = {}
    months_history: int = 24
    signal_magnitude: float = 0.45
    make_deck: bool = True
    publish: bool = True


# ── endpoints ──────────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
def index():
    with open(os.path.join(STATIC_DIR, "index.html")) as f:
        return f.read()


@app.get("/api/connection")
def connection():
    try:
        full = connections.load_full_config()
        active = full.get("active_profile")
        if not active:
            return {"ok": False, "message": "No active profile — run /setup first."}
        prof = full["profiles"][active]
        tc = prof.get("tableau", {})
        return {
            "ok": True,
            "label": prof.get("label", active),
            "server_url": tc.get("server_url", ""),
            "site_name": tc.get("site_name", ""),
        }
    except Exception as e:
        return {"ok": False, "message": str(e)}


@app.post("/api/suggest-metrics")
def suggest_metrics(payload: dict):
    """Heuristic starter slate keyed on persona (editable in the UI)."""
    persona = (payload.get("persona") or "").lower()
    slate = _persona_slate(persona)
    return {"metrics": slate, "dimensions": engine.default_dimensions(payload.get("company", ""))}


@app.post("/api/build")
def build(body: BuildIn):
    job = Job()
    JOBS[job.id] = job
    t = threading.Thread(target=_run_build, args=(job, body), daemon=True)
    t.start()
    return {"job_id": job.id}


@app.get("/api/job/{job_id}")
def job_status(job_id: str):
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "job not found")
    return job.to_dict()


@app.get("/api/download")
def download(path: str):
    # only allow files inside demos/
    full = os.path.abspath(path)
    if not full.startswith(engine.DEMOS) or not os.path.exists(full):
        raise HTTPException(404, "file not found")
    return FileResponse(full, filename=os.path.basename(full))


# ── build worker ──────────────────────────────────────────────────────────

def _run_build(job: Job, body: BuildIn):
    try:
        metrics = [engine.Metric(**m.dict()) for m in body.metrics]
        eng = engine.Engagement(
            company=body.company,
            use_case=body.use_case,
            persona=body.persona,
            metrics=metrics,
            dimensions=body.dimensions or engine.default_dimensions(body.company),
            months_history=body.months_history,
            signal_magnitude=body.signal_magnitude,
        )
        job.log(f"Engagement: {eng.company} — {eng.use_case} ({eng.persona})")

        df, csv_path, hyper_path, dims = engine.build_dataset(eng, job.log)
        job.result["csv"] = csv_path
        job.result["hyper"] = hyper_path

        result = {}
        if body.publish:
            result = engine.publish_and_create(eng, hyper_path, dims, job.log)
            job.result.update(result)
        else:
            job.log("Publish skipped (dry run).")

        docs = engine.build_docs(eng, result, job.log)
        job.result.update(docs)

        if body.make_deck:
            cards = engine.build_mockup(eng, df, job.log)
            if cards:
                job.result["cards_png"] = cards
            deck = engine.build_deck(eng, result, cards, job.log)
            job.result["deck"] = deck

        job.status = "done"
        job.log("✅ Engagement complete.")
    except Exception as e:
        job.status = "error"
        job.error = str(e)
        job.log("✗ " + str(e))
        job.log(traceback.format_exc())


def _persona_slate(persona: str):
    common = lambda label, **k: {"label": label, **k}
    if "sales" in persona or "cro" in persona or "revenue" in persona:
        return [
            {"label": "Win Rate", "role": "primary", "kind": "rate", "sentiment": "up", "unit": "percent",
             "why_it_matters": "Headline sales-efficiency signal and leading indicator of quota risk."},
            {"label": "Pipeline Value", "role": "supporting", "kind": "snapped", "sentiment": "up", "unit": "currency",
             "why_it_matters": "Coverage against target."},
            {"label": "Average Deal Size", "role": "supporting", "kind": "rate", "sentiment": "up", "unit": "currency",
             "why_it_matters": "Shrinking deals erode attainment."},
            {"label": "Sales Cycle Length", "role": "supporting", "kind": "rate", "sentiment": "down", "unit": "number",
             "why_it_matters": "Longer cycles slow revenue."},
            {"label": "Quota Attainment", "role": "supporting", "kind": "rate", "sentiment": "up", "unit": "percent",
             "why_it_matters": "Rep-level health."},
            {"label": "New Logos", "role": "supporting", "kind": "flow", "sentiment": "up", "unit": "number",
             "why_it_matters": "Growth engine."},
        ]
    if "cfo" in persona or "financ" in persona:
        return [
            {"label": "Gross Margin", "role": "primary", "kind": "rate", "sentiment": "up", "unit": "percent",
             "why_it_matters": "Core profitability signal."},
            {"label": "Revenue", "role": "supporting", "kind": "flow", "sentiment": "up", "unit": "currency",
             "why_it_matters": "Top-line growth."},
            {"label": "Operating Expense", "role": "supporting", "kind": "flow", "sentiment": "down", "unit": "currency",
             "why_it_matters": "Cost discipline."},
            {"label": "Days Sales Outstanding", "role": "supporting", "kind": "rate", "sentiment": "down", "unit": "number",
             "why_it_matters": "Cash collection speed."},
            {"label": "Cost per Acquisition", "role": "supporting", "kind": "rate", "sentiment": "down", "unit": "currency",
             "why_it_matters": "Go-to-market efficiency."},
            {"label": "Cash Flow", "role": "supporting", "kind": "flow", "sentiment": "up", "unit": "currency",
             "why_it_matters": "Liquidity."},
        ]
    # default: customer success / ops
    return [
        {"label": "CSAT Score", "role": "primary", "kind": "rate", "sentiment": "up", "unit": "percent",
         "why_it_matters": "Headline satisfaction and leading indicator of churn."},
        {"label": "First Contact Resolution Rate", "role": "supporting", "kind": "rate", "sentiment": "up", "unit": "percent",
         "why_it_matters": "Biggest driver of low CSAT."},
        {"label": "Average Resolution Time", "role": "supporting", "kind": "rate", "sentiment": "down", "unit": "number",
         "why_it_matters": "Rising time signals the team falling behind."},
        {"label": "SLA Compliance Rate", "role": "supporting", "kind": "rate", "sentiment": "up", "unit": "percent",
         "why_it_matters": "Breaches are a renewal threat."},
        {"label": "Ticket Backlog", "role": "supporting", "kind": "snapped", "sentiment": "down", "unit": "number",
         "why_it_matters": "Operational root cause."},
        {"label": "Escalation Rate", "role": "supporting", "kind": "rate", "sentiment": "down", "unit": "percent",
         "why_it_matters": "Predicts at-risk accounts."},
    ]


if __name__ == "__main__":
    import uvicorn
    print("\n  Pulse Engagement Builder — open http://127.0.0.1:8000\n")
    uvicorn.run(app, host="127.0.0.1", port=8000)
