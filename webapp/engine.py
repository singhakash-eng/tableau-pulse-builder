"""
Reusable engine for the Pulse Engagement web app.

Wraps the same flow /run performs, as callable functions instead of a
generated one-off script:

    build_dataset(...)      -> pandas DataFrame + write .hyper
    publish_hyper(...)      -> publish datasource, return ds id + project
    create_metrics(...)     -> create Pulse definitions, group, subscriptions
    build_docs(...)         -> walkthrough + methodology .docx
    build_deck(...)         -> Salesforce-template .pptx (+ metric-card mockup)

Everything reuses connections.py for auth. The web app (app.py) calls these
inside a background thread and streams progress.
"""

import os
import re
import json
import math
import random
import datetime as dt
from dataclasses import dataclass, field, asdict
from typing import Callable, Optional

import requests

# Import the project's shared auth module (parent dir is on sys.path via app.py)
import connections

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
DEMOS = os.path.join(ROOT, "demos")
TEMPLATE_PPTX = os.path.join(ROOT, " Salesforce Corporate Template 2026.pptx")

TODAY = dt.date.today()

NOISE_SCALE = {"Small": 0.022, "Mid": 0.016, "Large": 0.011, "Global": 0.007}
GRANULARITIES = [
    "GRANULARITY_BY_DAY",
    "GRANULARITY_BY_WEEK",
    "GRANULARITY_BY_MONTH",
    "GRANULARITY_BY_QUARTER",
    "GRANULARITY_BY_YEAR",
]


# ── Config models ───────────────────────────────────────────────────────────

@dataclass
class Metric:
    label: str
    role: str = "supporting"          # "primary" | "supporting"
    kind: str = "rate"                # "flow" | "rate" | "snapped"
    sentiment: str = "up"             # "up" (UP_IS_GOOD) | "down" (DOWN_IS_GOOD)
    unit: str = "number"              # "number" | "currency" | "percent"
    description: str = ""
    why_it_matters: str = ""
    singular: str = "unit"
    plural: str = "units"
    base_low: float = 0.62
    base_high: float = 0.82

    @property
    def pulse_agg(self) -> str:
        return "AGGREGATION_AVERAGE" if self.kind == "rate" else "AGGREGATION_SUM"

    @property
    def number_format(self) -> str:
        if self.unit == "currency":
            return "NUMBER_FORMAT_TYPE_CURRENCY"
        # percentage cannot combine with SUM; rate uses AVERAGE so percent is fine there,
        # but we keep NUMBER for safety across the board except explicit currency.
        if self.unit == "percent" and self.pulse_agg == "AGGREGATION_AVERAGE":
            return "NUMBER_FORMAT_TYPE_PERCENTAGE"
        return "NUMBER_FORMAT_TYPE_NUMBER"

    @property
    def sentiment_type(self) -> str:
        return "SENTIMENT_TYPE_UP_IS_GOOD" if self.sentiment == "up" else "SENTIMENT_TYPE_DOWN_IS_GOOD"


@dataclass
class Engagement:
    company: str                       # fictitious/published name
    use_case: str
    persona: str
    metrics: list                      # list[Metric]
    dimensions: dict = field(default_factory=dict)   # {dim_name: [values]}
    months_history: int = 24
    signal_magnitude: float = 0.45     # 0.15 subtle, 0.28 moderate, 0.45 severe
    onset: int = -6
    duration: int = 3

    @property
    def slug(self) -> str:
        return f"{slugify(self.company)}_{slugify(self.use_case)}"

    @property
    def folder(self) -> str:
        return os.path.join(DEMOS, self.slug)


def slugify(s: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", s.lower().strip())
    return s.strip("_") or "item"


def default_dimensions(company: str) -> dict:
    return {
        "Region": ["North America", "EMEA", "APAC", "LATAM"],
        "Segment": ["Enterprise", "Mid-Market", "SMB"],
        "Size Band": ["Small", "Mid", "Large", "Global"],
        "Plan Tier": ["Standard", "Premium", "Unlimited"],
    }


# ── Signal ────────────────────────────────────────────────────────────────

def signal_ramp(d: dt.date, onset=-6, shape="accelerating", duration=3) -> float:
    months_from_today = (d.year - TODAY.year) * 12 + (d.month - TODAY.month)
    months_from_onset = months_from_today - onset
    if months_from_onset <= 0:
        return 0.0
    progress = min(1.0, months_from_onset / duration)
    if shape == "accelerating":
        return progress ** 2
    if shape == "ramp":
        return progress
    if shape == "step":
        return 1.0 if progress >= 0.3 else 0.0
    return progress


def _segment_multipliers(values: list) -> dict:
    """Culprit / moderate / flat / counter-trend spread across dimension values."""
    presets = [2.0, 1.6, 1.0, 0.8, 0.3, -0.10]
    out = {}
    for i, v in enumerate(values):
        out[v] = presets[i] if i < len(presets) else 0.5
    return out


# ── Phase 1: dataset ─────────────────────────────────────────────────────────

def build_dataset(eng: Engagement, log: Callable[[str], None]):
    import pandas as pd
    from tableauhyperapi import (
        HyperProcess, Telemetry, Connection, CreateMode,
        TableDefinition, SqlType, Inserter, TableName, Nullability,
    )

    os.makedirs(eng.folder, exist_ok=True)
    rng = random.Random(42)

    log("Generating synthetic history…")
    dims = eng.dimensions or default_dimensions(eng.company)
    dim_names = list(dims.keys())

    # entities = cartesian-ish sample of dimension combos
    entities = []
    for i in range(40):
        combo = {dn: rng.choice(vals) for dn, vals in dims.items()}
        combo["Entity ID"] = f"E{i:03d}"
        combo["base"] = rng.uniform(0.62, 0.82)
        entities.append(combo)

    # primary metric is the culprit carrier; pick the culprit dimension = first dim
    culprit_dim = dim_names[0]
    seg_mult = _segment_multipliers(dims[culprit_dim])

    # month anchors
    months = []
    for k in range(eng.months_history, -1, -1):
        y = TODAY.year
        m = TODAY.month - k
        while m <= 0:
            m += 12
            y -= 1
        months.append(dt.date(y, m, 1))

    primary = next((m for m in eng.metrics if m.role == "primary"), eng.metrics[0])

    rows = []
    for ent in entities:
        size_band = ent.get("Size Band", "Mid")
        noise = NOISE_SCALE.get(size_band, 0.016)
        mult = seg_mult.get(ent[culprit_dim], 1.0)
        for d in months:
            ramp = signal_ramp(d, eng.onset, "accelerating", eng.duration)
            row = {
                "Record ID": f"{ent['Entity ID']}_{d.strftime('%Y%m%d')}",
                "Date": d,
                "Cell Name": f"{ent[culprit_dim]} · {ent['Entity ID']}",
            }
            for dn in dim_names:
                row[dn] = ent[dn]
            for met in eng.metrics:
                is_primary = met.role == "primary"
                m_ramp = ramp * mult * eng.signal_magnitude * (1.0 if is_primary else 0.7)
                base = rng.uniform(met.base_low, met.base_high)
                if met.kind == "rate":
                    val = base * (1 - m_ramp) if met.sentiment == "up" else base * (1 + m_ramp)
                    val *= (1 + rng.uniform(-noise, noise))
                    val = max(0.01, min(0.999, val))
                else:  # flow / snapped
                    scale = 1000 if met.unit != "currency" else 50000
                    val = base * scale * (1 - m_ramp) if met.sentiment == "up" else base * scale * (1 + m_ramp)
                    val *= (1 + rng.uniform(-noise, noise))
                    val = max(0.0, val)
                row[met.label] = round(val, 4)
            rows.append(row)

    df = pd.DataFrame(rows)
    csv_path = os.path.join(eng.folder, f"{eng.slug}_{TODAY.strftime('%Y%m%d')}.csv")
    df.to_csv(csv_path, index=False)
    log(f"Wrote {len(df):,} rows → {os.path.basename(csv_path)}")

    # write .hyper
    hyper_path = os.path.join(eng.folder, f"{eng.slug}.hyper")
    cols = []
    for c in df.columns:
        if c == "Date":
            cols.append(TableDefinition.Column(c, SqlType.date(), Nullability.NULLABLE))
        elif df[c].dtype.kind in "fi":
            cols.append(TableDefinition.Column(c, SqlType.double(), Nullability.NULLABLE))
        else:
            cols.append(TableDefinition.Column(c, SqlType.text(), Nullability.NULLABLE))
    table = TableDefinition(TableName("Extract", "Extract"), cols)

    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU) as hp:
        with Connection(hp.endpoint, hyper_path, CreateMode.CREATE_AND_REPLACE) as conn:
            conn.catalog.create_schema("Extract")
            conn.catalog.create_table(table)
            with Inserter(conn, table) as ins:
                ins.add_rows(df.values.tolist())
                ins.execute()
    log(f"Built .hyper → {os.path.basename(hyper_path)}")
    return df, csv_path, hyper_path, list(dims.keys())


# ── Phase 2 + 3: publish + Pulse metrics ─────────────────────────────────────

def publish_and_create(eng: Engagement, hyper_path: str, dimensions: list,
                       log: Callable[[str], None]) -> dict:
    import tableauserverclient as TSC

    cfg = connections.load_config()
    base = cfg["tableau"]["server_url"].rstrip("/")
    site_name = cfg["tableau"]["site_name"]
    server, token, site_id = connections.get_tableau_token(cfg)
    stamp = TODAY.strftime("%Y-%m-%d") + " " + dt.datetime.now().strftime("%H:%M")
    proj_name = f"{eng.company} | {stamp}"

    try:
        # cleanup old projects with same company prefix
        for p in TSC.Pager(server.projects):
            if p.name.startswith(f"{eng.company} |"):
                log(f"Removing old project {p.name}")
                server.projects.delete(p.id)

        project = server.projects.create(TSC.ProjectItem(name=proj_name))
        log(f"Created project {proj_name}")

        ds_item = TSC.DatasourceItem(project.id, name=f"{eng.company} - {eng.use_case}")
        ds_item = server.datasources.publish(ds_item, hyper_path, "Overwrite")
        log(f"Published datasource ({ds_item.id})")

        # ── Pulse definitions ──
        created = []
        for met in eng.metrics:
            payload = {
                "name": f"{eng.company} - {met.label}",
                "description": met.why_it_matters or met.description or met.label,
                "specification": {
                    "datasource": {"id": ds_item.id},
                    "basic_specification": {
                        "measure": {"field": met.label, "aggregation": met.pulse_agg},
                        "time_dimension": {"field": "Date"},
                        "filters": [],
                    },
                    "is_running_total": met.pulse_agg == "AGGREGATION_SUM",
                },
                "extension_options": {
                    "allowed_dimensions": dimensions,
                    "allowed_granularities": GRANULARITIES,
                    "offset_from_today": 0,
                    "correlation_candidate_definition_ids": [],
                    "use_dynamic_offset": False,
                },
                "representation_options": {
                    "type": met.number_format,
                    "sentiment_type": met.sentiment_type,
                    "number_units": {"singular_noun": met.singular, "plural_noun": met.plural},
                },
                "insights_options": {"show_insights": True, "settings": []},
                "comparisons": {"comparisons": [
                    {"compare_config": {"comparison": "TIME_COMPARISON_PREVIOUS_PERIOD",
                                        "comparison_period_override": []}, "index": "0"},
                ]},
            }
            r = requests.post(
                f"{base}/api/-/pulse/definitions",
                headers=connections.tableau_pulse_headers(token),
                json=payload,
            )
            if r.status_code >= 300:
                log(f"  ✗ {met.label}: {r.status_code} {r.text[:180]}")
                continue
            def_id = r.json().get("metadata", {}).get("id")
            # PATCH dynamic offset
            requests.patch(
                f"{base}/api/-/pulse/definitions/{def_id}",
                headers={
                    "x-tableau-auth": token,
                    "Content-Type": "application/vnd.tableau.metricqueryservice.v1.UpdateDefinitionRequest+json",
                    "Accept": "application/json",
                },
                json={"extension_options": {"use_dynamic_offset": True}},
            )
            # metric id (for subscription)
            mr = requests.get(f"{base}/api/-/pulse/definitions/{def_id}/metrics",
                              headers=connections.tableau_headers(token))
            metric_id = None
            if mr.status_code < 300:
                metrics_list = mr.json().get("metrics", [])
                if metrics_list:
                    metric_id = metrics_list[0].get("id")
            created.append({"label": met.label, "def_id": def_id, "metric_id": metric_id})
            log(f"  ✓ {met.label}")

        # ── group + subscriptions ──
        group_name = f"{eng.company} | {stamp}"
        group_id = _create_group(base, token, site_id, group_name, log)
        if group_id:
            for c in created:
                if not c["metric_id"]:
                    continue
                requests.post(
                    f"{base}/api/-/pulse/subscriptions:batchCreate",
                    headers=connections.tableau_headers(token),
                    json={"metric_id": c["metric_id"], "followers": [{"group_id": group_id}]},
                )
            log(f"Subscribed group {group_name} to {len(created)} metrics")

        return {
            "project": proj_name,
            "datasource_id": ds_item.id,
            "metrics": created,
            "group": group_name,
            "pulse_url": f"{base}/#/site/{site_name}/pulse",
        }
    finally:
        server.auth.sign_out()


def _create_group(base, token, site_id, name, log) -> Optional[str]:
    import xml.etree.ElementTree as ET
    body = f'<tsRequest><group name="{name}"/></tsRequest>'
    r = requests.post(
        f"{base}/api/3.21/sites/{site_id}/groups",
        headers={"x-tableau-auth": token, "Content-Type": "application/xml"},
        data=body,
    )
    if r.status_code >= 300:
        log(f"Group create failed: {r.status_code}")
        return None
    root = ET.fromstring(r.text)
    grp = root.find(".//{http://tableau.com/api}group")
    if grp is None:
        grp = root.find(".//group")
    return grp.get("id") if grp is not None else None


# ── Phase 4: docs ─────────────────────────────────────────────────────────

def build_docs(eng: Engagement, result: dict, log: Callable[[str], None]) -> dict:
    from docx import Document

    paths = {}
    # walkthrough
    doc = Document()
    doc.add_heading(f"{eng.company} — {eng.use_case}", 0)
    doc.add_paragraph(f"Tableau Pulse engagement · {eng.persona} · Generated {TODAY.isoformat()}")
    doc.add_heading("Demo Scenario", 1)
    doc.add_paragraph(f"A guided conversational-analytics story for the {eng.persona}: "
                      f"what's wrong, where it's worst, why, and who's at risk.")
    doc.add_heading("Metrics Reference", 1)
    for m in eng.metrics:
        doc.add_heading(f"{m.label} ({m.role})", 2)
        doc.add_paragraph(m.description or "—")
        doc.add_paragraph(f"Why it matters: {m.why_it_matters or '—'}")
    doc.add_heading("Assets & Links", 1)
    doc.add_paragraph(f"Pulse: {result.get('pulse_url','')}")
    doc.add_paragraph(f"Project: {result.get('project','')}")
    doc.add_paragraph(f"Group: {result.get('group','')}")
    wt = os.path.join(eng.folder, f"{eng.slug}_demo_walkthrough.docx")
    doc.save(wt)
    paths["walkthrough"] = wt

    # methodology
    m2 = Document()
    m2.add_heading(f"{eng.company} — Metric Methodology", 0)
    m2.add_paragraph(f"Use case: {eng.use_case} · Persona: {eng.persona} · "
                     f"Grain: monthly · History: {eng.months_history} months")
    m2.add_heading("Data Generation Approach", 1)
    m2.add_paragraph(f"Accelerating signal ramp, onset {eng.onset} months, duration {eng.duration}, "
                     f"magnitude {eng.signal_magnitude}. Supporting metrics lag at 0.7× the primary.")
    m2.add_paragraph("Per-segment multipliers spread a culprit (2.0×), moderates, a flat segment, "
                     "and one counter-trend segment (-0.10×) across the first dimension.")
    m2.add_heading("Per-Metric Methodology", 1)
    for m in eng.metrics:
        m2.add_heading(m.label, 2)
        m2.add_paragraph(f"Role: {m.role} · Classification: {m.kind} · Aggregation: {m.pulse_agg}")
        m2.add_paragraph(f"Sentiment: {m.sentiment_type} · Format: {m.number_format}")
    meth = os.path.join(eng.folder, f"{eng.slug}_metric_methodology.docx")
    m2.save(meth)
    paths["methodology"] = meth
    log("Generated walkthrough + methodology docs")
    return paths


# ── Phase 5: mockup image + deck ──────────────────────────────────────────

def build_mockup(eng: Engagement, df, log: Callable[[str], None]) -> Optional[str]:
    """Render a Pulse-style metric-card grid PNG using matplotlib (no browser needed)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as e:
        log(f"matplotlib unavailable, skipping mockup: {e}")
        return None

    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    fig.patch.set_facecolor("#f4f6fb")
    for ax, m in zip(axes.flat, eng.metrics[:6]):
        ax.set_facecolor("white")
        for s in ax.spines.values():
            s.set_visible(False)
        series = df.groupby("Date")[m.label].mean().sort_index()
        latest = series.iloc[-1]
        prev = series.iloc[-2] if len(series) > 1 else latest
        pct = (latest - prev) / prev * 100 if prev else 0
        good = (pct >= 0) == (m.sentiment == "up")
        color = "#2e7d32" if good else "#c8373b"
        if m.unit == "percent":
            big = f"{latest*100:.1f}%"
        elif m.unit == "currency":
            big = f"${latest/1000:.1f}k"
        else:
            big = f"{latest:,.0f}"
        ax.plot(range(len(series)), series.values, color="#3b6fe0", lw=2)
        ax.set_xticks([]); ax.set_yticks([])
        ax.text(0.03, 0.92, m.label, transform=ax.transAxes, fontsize=12,
                fontweight="bold", color="#172b4d", va="top")
        ax.text(0.03, 0.72, big, transform=ax.transAxes, fontsize=26,
                fontweight="bold", color="#172b4d", va="top")
        arrow = "▲" if pct >= 0 else "▼"
        ax.text(0.03, 0.5, f"{arrow} {abs(pct):.1f}% vs prior period",
                transform=ax.transAxes, fontsize=11, color=color, va="top")
    fig.suptitle(f"{eng.company} — Pulse Metric Cards", fontsize=18,
                 fontweight="bold", color="#172b4d")
    out = os.path.join(eng.folder, f"{eng.slug}_pulse_cards.png")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out, dpi=110, facecolor=fig.get_facecolor())
    plt.close(fig)
    log("Rendered metric-card mockup")
    return out


def build_deck(eng: Engagement, result: dict, cards_img: Optional[str],
               log: Callable[[str], None]) -> str:
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.text import PP_ALIGN

    if not os.path.exists(TEMPLATE_PPTX):
        raise FileNotFoundError(f"Salesforce template not found: {TEMPLATE_PPTX}")

    prs = Presentation(TEMPLATE_PPTX)
    L = prs.slide_layouts

    # The Salesforce template ships with many example slides; remove them so the
    # deck contains only our content (layouts/masters/theme are preserved).
    _strip_slides(prs)

    def pick_layout(*needs):
        """Pick a layout whose placeholder types loosely match need count."""
        best, best_score = L[0], -1
        for lay in L:
            names = [ph.placeholder_format.type for ph in lay.placeholders]
            score = 0
            has_pic = any("PICTURE" in str(n) for n in names)
            if "picture" in needs and has_pic:
                score += 3
            score += min(len(names), needs.count("body") + 1)
            if score > best_score:
                best, best_score = lay, score
        return best

    def set_title(slide, text):
        for ph in slide.placeholders:
            if ph.placeholder_format.idx == 0:
                ph.text = text
                return
        # fallback textbox
        textbox(slide, Inches(0.6), Inches(0.4), Inches(12), Inches(1), [text], 32, True)

    def set_ph(slide, idx, text):
        for ph in slide.placeholders:
            if ph.placeholder_format.idx == idx:
                ph.text = text
                return True
        return False

    def bullets(slide, idx, items):
        for ph in slide.placeholders:
            if ph.placeholder_format.idx == idx:
                tf = ph.text_frame; tf.clear()
                for i, it in enumerate(items):
                    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    p.text = it
                return True
        # fallback textbox
        textbox(slide, Inches(0.7), Inches(2.2), Inches(12), Inches(4.5),
                ["• " + it for it in items], 16)
        return False

    def textbox(slide, x, y, w, h, lines, size=16, bold=False, color=(23, 43, 77),
                align=PP_ALIGN.LEFT):
        tb = slide.shapes.add_textbox(x, y, w, h); tf = tb.text_frame
        tf.word_wrap = True
        for i, ln in enumerate(lines):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.alignment = align
            r = p.add_run(); r.text = ln
            r.font.size = Pt(size); r.font.bold = bold
            r.font.color.rgb = RGBColor(*color)
        return tb

    def add(layout):
        return prs.slides.add_slide(layout)

    title_layout = L[0]
    body_layout = pick_layout("body", "body")
    pic_layout = pick_layout("picture")

    primary = next((m for m in eng.metrics if m.role == "primary"), eng.metrics[0])

    # 1 cover
    s = add(title_layout)
    set_title(s, f"{eng.company} — {eng.use_case}")
    set_ph(s, 1, f"Tableau Pulse Engagement · {eng.persona}")
    set_ph(s, 2, f"Generated {TODAY.isoformat()}")

    # 2 what is pulse
    s = add(body_layout)
    set_title(s, "What is Tableau Pulse?")
    bullets(s, _first_body_idx(s), [
        "Automated metric monitoring + AI-driven insights, delivered where people work.",
        "Follow the metrics that matter — no dashboard building required.",
        "Pulse flags meaningful changes automatically and explains them in plain language.",
        "Delivered in-product, by email, and in Slack; ask follow-ups with Pulse Concierge.",
    ])

    # 3 anatomy of a card (drawn)
    s = add(pick_layout())
    set_title(s, "Anatomy of a Pulse Metric")
    from pptx.util import Inches as I
    cx, cy, cw, ch = I(0.7), I(2.0), I(6.6), I(4.6)
    card = s.shapes.add_shape(1, cx, cy, cw, ch)
    card.fill.solid(); card.fill.fore_color.rgb = RGBColor(255, 255, 255)
    card.line.color.rgb = RGBColor(210, 216, 224); card.line.width = Pt(1.5)
    textbox(s, cx + I(0.3), cy + I(0.2), cw - I(0.6), I(0.6), [primary.label], 22, True)
    textbox(s, cx + I(0.3), cy + I(0.95), cw - I(0.6), I(1.0), ["84.6%"], 48, True)
    textbox(s, cx + I(0.3), cy + I(2.0), cw - I(0.6), I(0.5), ["▼ 5.1% vs prior period"], 16, True, (200, 55, 55))
    textbox(s, cx + I(0.3), cy + I(2.7), cw - I(0.6), I(0.5), ["Month to Date · Enterprise / APAC"], 13, False, (110, 120, 138))
    textbox(s, cx + I(0.3), cy + I(3.4), cw - I(0.6), I(1.0),
            [f"Insight: {primary.label} is down, driven by the Enterprise segment in APAC."], 12, False, (60, 70, 90))
    for text, off in [("Metric — the KPI name", 0.2), ("Value — number + direction", 1.2),
                      ("Trend — the sparkline", 2.0), ("Scope — time range + segment", 2.7),
                      ("Insights — plain-language narrative", 3.4)]:
        textbox(s, I(7.7), cy + I(off), I(5.5), I(0.6), ["●  " + text], 16, True)

    # 4 metric cards screenshot
    if cards_img and os.path.exists(cards_img):
        s = add(pic_layout)
        set_title(s, f"{eng.company} Pulse Metric Cards")
        placed = False
        for ph in s.placeholders:
            if "PICTURE" in str(ph.placeholder_format.type):
                try:
                    ph.insert_picture(cards_img); placed = True; break
                except Exception:
                    pass
        if not placed:
            s.shapes.add_picture(cards_img, Inches(0.8), Inches(1.8), width=Inches(8.5))

    # 5 metric definitions
    s = add(body_layout)
    set_title(s, "Metric Definitions")
    bullets(s, _first_body_idx(s),
            [f"{m.label}: {m.why_it_matters or m.description or '—'}" for m in eng.metrics])

    # 6 insights supplement
    s = add(body_layout)
    set_title(s, "Insights Supplement Metrics")
    bullets(s, _first_body_idx(s), [
        "How do members of a dimension contribute? — Top Drivers",
        "What is the normal range? — Benchmark Breakdown",
        "Is value concentrated in a few members? — Risky Monopoly",
        "What is the current trend? — Current Trend / Forecast",
        "Which records are outliers? — Records & Transactions",
    ])

    # 7 the story
    s = add(body_layout)
    set_title(s, "The Story: From Symptom to At-Risk Accounts")
    bullets(s, _first_body_idx(s), [
        "What's wrong? — the primary metric slips; looks mild on the surface.",
        "Where is it worst? — filter to the culprit segment/region/tier.",
        "Why? — supporting metrics move in sequence and explain the cause.",
        "Who's at risk? — record-level outliers name the specific accounts.",
    ])

    out = os.path.join(eng.folder, f"{eng.slug}_pulse_overview.pptx")
    prs.save(out)
    log(f"Built deck → {os.path.basename(out)} ({len(prs.slides._sldIdLst)} slides)")
    return out


def _strip_slides(prs):
    """Delete all existing slides from a presentation, keeping masters/layouts."""
    xml_slides = prs.slides._sldIdLst
    for sldId in list(xml_slides):
        rId = sldId.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
        try:
            prs.part.drop_rel(rId)
        except Exception:
            pass
        xml_slides.remove(sldId)


def _first_body_idx(slide) -> int:
    for ph in slide.placeholders:
        if ph.placeholder_format.idx != 0:
            return ph.placeholder_format.idx
    return 1
