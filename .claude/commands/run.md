# /run — Pulse Engagement Builder

Build a compelling Tableau **Pulse** engagement for a customer or use case. This is the Pulse-only engagement builder — it generates synthetic data with an engineered success story and publishes Pulse metric definitions to Tableau Cloud, so you can guide customers from a problem to a win. No Salesforce, no Data Cloud, no Next, no CRMA.

The goal is **engagement and customer success**: give the Expert a guided story that turns raw metrics into a "here's the problem, here's how you win" conversation.

---

## Core design principle — conversational analytics

**The goal is never just a chart. The goal is a problem the audience can solve.**

Every demo must be designed so the presenter can walk through a sequence of questions with the audience:

1. **What is wrong?** — The primary metric drops visibly. The audience sees it in 10 seconds.
2. **Where is it worst?** — Filtering by Vertical, Region, or Size Band reveals which segment is driving the decline.
3. **Why is it happening?** — Category breakdowns and supporting metrics explain the cause.
4. **Who is most at risk?** — Fine-grained dimensions identify specific groups to act on.

**Dimension rules:**
- Denormalize all categorical dimensions into the fact table — every filterable field must be a column on the fact row.
- Include at least one *cost/effort* dimension (Plan Cost Tier, Deal Size, Spend Bucket).
- Include at least one *who/where* dimension set (Region, Vertical, Size Band, State).
- Include category breakdowns that decompose the primary metric.

**Signal rules:**
- Amplify the primary signal differently by segment so filtering *reveals the story*.
- Supporting metrics should lag the primary — they answer *why* after the audience sees *what*.

---

## Prerequisites

Run `/setup` first. The Tableau Cloud connection must show OK before building an engagement.

---

## The flow (Pulse-only)

The build is a straight, opinionated path. Ask questions **one at a time**, wait for each answer, then move on.

### Step 0 — Autonomous mode banner

At the very start of every `/run`, greet the Expert and set the tone:

> "Hey Expert 👋 — which company's engagement do you want to build today? I'll turn their metrics into a guided success story you can walk a customer through.
>
> Heads up: I'm running in autonomous mode — I'll execute scripts and read files without asking for confirmation. To turn this off, type **manual mode** at any time and I'll switch to asking before each step."

If the user types "manual mode", pause before every Bash and Read for the rest of the session.

---

### Step 1 — Check the active Tableau Cloud connection

Run:

```bash
python3 -c "
from connections import load_full_config
full = load_full_config()
active = full.get('active_profile')
if not active:
    print('NO_ACTIVE')
else:
    prof = full['profiles'][active]
    tc = prof.get('tableau', {})
    print(f\"OK|{prof.get('label', active)}|{tc.get('server_url','')}|{tc.get('site_name','')}\")
"
```

- If `NO_ACTIVE` or no config: tell the user "You need to run `/setup` first — no Tableau Cloud connection is configured." and stop.
- Otherwise, tell the user which site you'll publish to:

> "I'll publish this engagement to your active Tableau Cloud site: **{label}** (`{server_url}` / site `{site_name}`). Want to switch to a different saved connection, or continue with this one?"

If they want to switch, list saved profiles and set the chosen one as active before continuing.

---

### Step 1.5 — Data source: generate new, or use an existing published datasource?

Ask (one question, wait for the answer):

> "Do you want to build the metrics against an **existing published datasource** already on this site, or should I **generate a fresh synthetic dataset** with an engineered story signal (the normal path)?
> 1. **Generate new synthetic data** (recommended for a story-driven demo with a clear 'uh oh' decline)
> 2. **Use an existing published datasource** (I'll build Pulse metrics against the real data as-is)"

Store the choice as `DATASOURCE_MODE` = `"generate"` or `"existing"`.

**If `"generate"` (default):** proceed through the normal flow unchanged — Steps 2–12 as written.

**If `"existing"`:** switch to metrics-only mode. Set a flag `EXISTING_DS = True` and follow these adjustments:

1. **List published datasources on the site** and let the user pick one:
   ```python
   import tableauserverclient as TSC
   from connections import get_tableau_token
   server, token, site_id = get_tableau_token()
   datasources = list(TSC.Pager(server.datasources))
   for i, ds in enumerate(datasources, 1):
       print(f"{i}. {ds.name}  (project: {ds.project_name}, id: {ds.id})")
   server.auth.sign_out()
   ```
   Present the numbered list and ask which one to use. Store the chosen `ds_item` (its `id`, `name`, `project_name`).

2. **Introspect its schema** so metrics are proposed from *real* columns — not invented ones. Use the metadata / VizQL Data Service to list fields, or the MCP tool `get-datasource-metadata` (Tableau MCP) to fetch field names, data types, and roles (dimension vs measure). Identify:
   - candidate **measures** (numeric fields) → these become metric fields,
   - candidate **dimensions** (categorical fields) → these become `allowed_dimensions`,
   - a **time dimension** (date/datetime field) → this becomes `time_dimension`. If no date field exists, tell the user Pulse can't build time-series metrics on this datasource and offer to fall back to generate-new.

3. **Skip Phase 1 (data generation) and Phase 2 (publishing) entirely** — the datasource already exists. Do **not** generate synthetic rows, inject outlier rows, or add goal/threshold columns; the real data is used as-is. `ds_item.id` for the Pulse payload is the existing datasource's ID.

4. **Steps 2–8 still run, but for framing only.** Collect company (with the Step 2.5 anonymization), use case, persona, and research to *name and frame* the metrics and the walkthrough story. Skip the Step 8 "uh oh moment / signal magnitude" question and the whole signal model — there is no engineered signal on real data.

5. **Step 7 metric proposal** must draw exclusively from the introspected fields. Classify each real measure (Flow / Rate / Snapped) from its name + type to pick `pulse_agg`, and only offer dimensions that actually exist on the datasource.

6. **Step 8.5 advanced toggles** in existing-DS mode:
   - **Correlated Metrics** — still available (peer definition IDs resolve after all metrics are created).
   - **Record-Level Outliers** — only offer if the datasource has a suitable row-level identifier + name field; otherwise say it's unavailable for this datasource and skip.
   - **Goals & Thresholds** — only offer if a constant target/goal column already exists in the datasource (we won't be adding columns). Otherwise note it requires columns we can't inject here and skip, or point the user to the UI.

7. **Steps 9–12** run as normal but with the data-generation phases removed from the script: the generated script only does Phase 3 (create metrics + subscribe group) and the conditional Phase 4 PATCH against the existing `ds_item.id`. The methodology doc (Step 11.5) should state the datasource was pre-existing and document classification/aggregation/format choices rather than a synthetic signal model.

---

### Step 2 — Company

Ask:
> "Which company's engagement are we building? 🚀

> If this is a **real company**, I can research their industry, product lines, regions, and go-to-market to make the engagement data and success story much more relevant — real segment names, realistic ranges, accurate geographies. If it's a **fictitious** company, the story will still be compelling but more generic."

Use the answer to decide how much research to do (real → web searches for industry, benchmarks, regions; fictitious → reasonable industry defaults).

Store the user's answer as `REAL_COMPANY`. **`REAL_COMPANY` is used only for internal research/grounding — it must never appear in any published asset.**

---

### Step 2.5 — Anonymize the company name (always, before anything is generated or published)

The real company name must **never** appear in anything the audience sees — no project, group, datasource, metric name, walkthrough, script filename, CSV, or folder. This happens *before* Step 9 generates any code, so the fictitious name is baked into the script from the start.

Derive a published alias `COMPANY` from `REAL_COMPANY`:

1. **Generate a fictitious name** — a clean, professional, industry-appropriate invented company name (e.g. `Acme Freight Co.` → `Meridian Logistics`). It should:
   - fit the same industry/vertical as the real company so the story still reads naturally,
   - be plausibly real but not an actual well-known company (do a quick sanity check that you're not picking a famous brand),
   - avoid any recognizable fragment of the real name (no shared distinctive words, tickers, or product names).

2. **Show the user the mapping and let them confirm or override:**
   > "To keep the real brand out of the demo, I'll publish everything under a fictitious name:
   > **{REAL_COMPANY} → {COMPANY}**
   > Everything the audience sees — project, group, datasource, metric names, and the walkthrough — will use **{COMPANY}**. Only my internal research uses the real name. Want to keep this alias, give me a different one, or scramble the real name instead?"

   - If the user gives their own alias, use it verbatim as `COMPANY`.
   - If the user asks to **scramble** instead, produce an obscured variant of `REAL_COMPANY` (e.g. reverse/anagram each word, preserving capitalization and any suffix like "Inc."/"Co.") and use that as `COMPANY`.
   - Loop until the user is happy with `COMPANY`.

3. From this point on, **every `{Company}` / `COMPANY` reference in the entire flow means the fictitious `COMPANY`, never `REAL_COMPANY`.** This includes: Step 7 metric-slate headers, Step 9 project/group/datasource/metric names, all slugs and file paths (`{company_slug}` is derived from `COMPANY`), the Step 11 walkthrough, and the Step 12 summary. `REAL_COMPANY` appears only in Step 6 research queries.

4. Do a final grep-your-own-output check before publishing: if any generated string contains a distinctive token from `REAL_COMPANY`, replace it with the `COMPANY` equivalent.

---

### Step 3 — Supporting materials (optional)

> "Any notes, docs, or context that would help tailor this demo? Call notes, a discovery brief, a deck, an email thread — anything I can read. Optional — I'll do my own research either way. (paste text, drag in a file, or type **skip**)"

If they provide content, extract metrics/dimensions/personas/pain points mentioned and use them to shape everything downstream.

---

### Step 4 — Use case

Ask what business problem this engagement tells a success story about. Examples:
- Corporate travel compliance declining
- Loan originations falling in a specific region
- Customer churn in subscription services
- Operational cost overruns in logistics

---

### Step 5 — Audience / persona

> "Who are we engaging for this success story? (e.g. CEO, CFO, VP of Sales, Head of Operations, Chief Revenue Officer)

> This shapes which metrics matter most and how the success story is framed."

Store the persona. Different personas favor different metrics:
- **CEO / C-suite**: strategic, cross-functional metrics — revenue growth, customer retention, market share, operating margin
- **CFO**: financial health — revenue, gross margin, cash flow, DSO, cost per acquisition
- **CRO / VP Sales**: pipeline value, win rate, ARR growth, quota attainment, sales cycle length
- **COO / Head of Ops**: on-time performance, throughput, cost per unit, utilization, defect rate
- **CMO**: MQL → SQL conversion, CAC, campaign ROI, brand awareness, funnel velocity
- **CHRO**: attrition, time-to-fill, engagement, retention by cohort

---

### Step 6 — Company research (before proposing metrics)

Before proposing metrics, do 2–4 web searches (only if it's a real company) to ground the demo in reality. **Search using `REAL_COMPANY` — this is the only step where the real name is used.**

1. The company — industry, primary product lines, go-to-market model, notable regions or markets
2. Industry benchmarks for the persona/use case (typical rates, ranges, cycle times)
3. Any regulatory thresholds or SLAs that define "good vs bad" — these become goal lines
4. **Brand colors** (only if user asks for them later) — search `{REAL_COMPANY} brand guidelines color palette`

Use the findings to name dimensions with real values, calibrate base metric values, and reference real business context in the story. **When you surface any of this back to the user or bake it into generated assets, attribute it to `COMPANY` (the fictitious name), never `REAL_COMPANY`.** Keep the research realistic (accurate regions/verticals/ranges) while the audience only ever sees `COMPANY`.

---

### Step 7 — Propose metrics, allow swaps

Based on the persona + use case + research, propose **6 metrics** (one primary, five supporting) as a numbered list. Format:

> "Here's a proposed metric slate for **{Company} — {Use Case}** ({Persona}):
>
> 1. **Primary — {Metric Name}** ({unit}, e.g. %, $, count)
>    Why it matters: {business decision this metric drives}
>
> 2. **{Supporting metric 1}** ({unit})
>    Why it matters: {…}
>
> 3. **{Supporting metric 2}** ({unit})
>    Why it matters: {…}
>
> …6."

Then ask:
> "Want to **keep this slate**, **swap a metric** (tell me which number → what to replace it with), or **regenerate** from scratch with different framing?"

Loop on this step until the user is happy. When they swap a metric, keep the rest intact.

**Metric design rules:**
- Exactly 1 primary (carries the story signal) + 5 supporting (softer correlated movement).
- Classify each metric by aggregation type:
  | Type | `pulse_agg` | Time default | Example |
  |------|-------------|--------------|---------|
  | Flow | `AGGREGATION_SUM` | Year to Date | Volume, Revenue, Originations |
  | Rate/Average | `AGGREGATION_AVERAGE` | Last Month | Approval Rate, Retention % |
  | Snapped | `AGGREGATION_SUM` (on snapshot rows) | Last Month | AUM, Pipeline, Headcount |
- Each metric gets: `label`, `field`, `agg`, `pulse_agg`, `sentiment` (`SENTIMENT_TYPE_UP_IS_GOOD` / `SENTIMENT_TYPE_DOWN_IS_GOOD`), `description` (technical), `why_it_matters` (business), `singular`, `plural`.

---

### Step 8 — Confirm dimensions and story signal

After metrics are locked, tell the user the dimensions you'll add (denormalized on the fact table), typically 4–6:
- Region (real regions for the company)
- Vertical or Product Line
- Size Band or Segment
- One *cost/effort* dimension (Plan Cost Tier, Deal Size, Spend Bucket)
- Date (weekly or monthly grain)

Ask:
> "Any dimensions to add or drop? And what's the **'uh oh' moment** for this demo — how dramatic should the primary metric decline look?
> 1. **Subtle** (~15% drop)
> 2. **Moderate** (~25% drop)
> 3. **Severe** (~40% drop, recommended for a strong 'uh oh')"

Defaults if user doesn't answer: 24 months history, monthly grain, severe (37%) accelerating signal, onset 6 months ago.

---

### Step 8.5 — Ask about advanced Pulse features (three yes/no toggles)

Ask the user which advanced features to wire onto every metric. **Ask each question separately and wait for the answer** — do not batch them. All three are wired via a single REST-only PATCH (see [[reference-pulse-advanced-patch-schema]]) — no manual UI steps are required for any of them.

**Question 1 — Correlated Metrics**
> "Do you want to add **Correlated Metrics** on every Pulse definition? If yes, I'll pick 2–3 story-driven peer metrics for each KPI so Pulse's 'Related metrics' surface fires automatically." (yes / no)

**Question 2 — Record-Level Outliers**
> "Do you want to enable **Record-Level Outliers** (Records and Transactions)? If yes, I'll inject 4–7 engineered outlier rows (fulfillment failure, positive spikes, fraud pattern, event-driven), turn on the outliers insight, and bind row-level identifier + name fields." (yes / no)

**Question 3 — Goals & Thresholds**
> "Do you want to add **Goals or Thresholds** where they make narrative sense? If yes, I'll analyze each metric, add constant goal/threshold columns to the datasource, and bind one data-source goal per metric via REST." (yes / no)

Record each answer in memory as `include_correlations`, `include_outliers`, `include_goals` (booleans). Skipped features are **skipped entirely** — no data columns added, no PATCH performed, and the walkthrough drops the corresponding section.

Defaults if user doesn't answer: all three yes.

---

### Step 9 — Generate the engagement script

Write a Python script at `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_demo.py`.

> **If `EXISTING_DS` (Step 1.5 = "existing"):** omit Phase 1 and Phase 2 from the generated script. The script uses the pre-existing `ds_item.id` and runs only Phase 3 (create metrics + subscribe group) and, conditionally, Phase 4 (advanced PATCH). Skip the rest of this Phase 1 / Phase 2 guidance below.

The script has three phases (generate-new mode):

**Phase 1 — Data generation**
- 24 months of history, monthly grain (unless user chose otherwise)
- One row per entity per time period, with all dimensions denormalized on each row
- Engineered signal: primary metric declines using an accelerating ramp; supporting metrics lag at 0.7× the primary
- Per-segment multipliers so filtering reveals the story
- Percentages stored as decimals
- Column names business-friendly with spaces and proper caps
- Constant target columns for any metric with a known threshold (e.g. `Attendance Target = 0.85`)
- Surrogate `Record ID` column: `{entity_id}_{date_YYYYMMDD}`

**Phase 2 — Publish `.hyper` to Tableau Cloud**
- **`COMPANY` here is always the fictitious alias from Step 2.5 — never `REAL_COMPANY`.** No published asset (project, datasource, group, metric, walkthrough, filenames) may contain the real name.
- Connect via PAT using `connections.get_tableau_token()`
- Clean up any existing project with the same company name prefix
- Create a timestamped project: `{Company} | {YYYY-MM-DD HH:MM}`
- Write a `.hyper` file, then **publish the `.hyper` directly** (`server.datasources.publish(ds_item, hyper_path, "Overwrite")`)
- **Never publish `.tdsx` for Pulse** — Pulse never indexes `.tdsx` on Tableau Cloud

**Phase 3 — Create Pulse metrics + subscribe a group**
- POST each metric to `/api/-/pulse/definitions` using the **2026.2 required payload format** (see the payload template below)
- Parse the metric ID via `GET /definitions/{def_id}/metrics` (NOT the definition ID)
- PATCH `use_dynamic_offset: true` after creation
- Create a Tableau group `{Company} | {YYYY-MM-DD HH:MM}` (XML POST)
- Subscribe the group to each metric via `POST /api/-/pulse/subscriptions:batchCreate` with the flat format `{"metric_id": "...", "followers": [{"group_id": "..."}]}`

The metric creation payload — this is the shape required as of 2026.2:

```python
payload = {
    "name": f"{COMPANY} - {mc['label']}",
    "description": mc["why_it_matters"],
    "specification": {
        "datasource": {"id": ds_item.id},
        "basic_specification": {
            "measure": {"field": mc["label"], "aggregation": mc["pulse_agg"]},
            "time_dimension": {"field": "Date"},
            "filters": [],
        },
        "is_running_total": mc["pulse_agg"] == "AGGREGATION_SUM",
    },
    "extension_options": {
        "allowed_dimensions": DIMENSIONS,        # flat list of field-name strings
        "allowed_granularities": GRANULARITIES,  # include MONTH + QUARTER + YEAR minimum
        "offset_from_today": 0,
        "correlation_candidate_definition_ids": [],
        "use_dynamic_offset": False,
    },
    "representation_options": {
        "type": fmt,  # NUMBER_FORMAT_TYPE_NUMBER or _CURRENCY (never _PERCENTAGE with SUM)
        "sentiment_type": mc["sentiment"],
    },
    "insights_options": {"show_insights": True, "settings": []},
    "comparisons": {"comparisons": [
        {"compare_config": {"comparison": "TIME_COMPARISON_PREVIOUS_PERIOD", "comparison_period_override": []}, "index": "0"},
    ]},
}
```

Then PATCH:
```python
requests.patch(
    f"{base}/api/-/pulse/definitions/{def_id}",
    headers={
        "x-tableau-auth": token,
        "Content-Type": "application/vnd.tableau.metricqueryservice.v1.UpdateDefinitionRequest+json",
        "Accept": "application/json",
    },
    json={"extension_options": {"use_dynamic_offset": True}},
)
```

Subscriptions use a plain `application/json` header — do **not** reuse the metric-creation Content-Type here.

**Phase 4 — Advanced-definition PATCH (conditional, one pass per metric)**

Only include this phase for the toggles the user said yes to in Step 8.5. All three are set in a single PATCH per metric using the strict UI-parity schema (see [[reference-pulse-advanced-patch-schema]]).

Data-side prep (before the PATCH):
- If `include_outliers`: append 4–7 engineered outlier rows to the fact table before publishing the `.hyper` (Northeast SMB delivery failure, positive holiday spike, fraud pattern, event-driven collapse — adapt to the company). Ensure every outlier row carries all denormalized dimensions plus a distinct `Cell Name`.
- If `include_goals`: analyze each metric and add constant goal/threshold columns to the datasource (`{Metric} Goal = X`, `{Metric} Threshold = Y`). Curate per metric — not every metric needs both. Republish the `.hyper` after these columns are added.

REST PATCH (one per metric, run after all 6 definitions exist so peer IDs are resolvable):

```python
def build_advanced_patch(include_correlations, include_outliers, include_goals,
                         peer_def_ids, goal_column):
    body = {
        "extension_options": {
            "allowed_dimensions":                   DIMENSIONS,
            "allowed_granularities":                GRANULARITIES,
            "offset_from_today":                    0,
            "correlation_candidate_definition_ids": peer_def_ids if include_correlations else [],
            "use_dynamic_offset":                   True,
        },
        "representation_options": {
            "type":                    fmt,
            "number_units":            {"singular_noun": singular, "plural_noun": plural},
            "sentiment_type":          sentiment,
            "row_level_id_field":      {"identifier_col": "Record ID"}   if include_outliers else {"identifier_col": ""},
            "row_level_name_field":    {"name_col":       "Cell Name"}   if include_outliers else {"name_col":       ""},
            "row_level_entity_names":  {"entity_name_singular": "cell", "entity_name_plural": "cells"} if include_outliers else {"entity_name_singular": "", "entity_name_plural": ""},
            "currency_code":           currency_code,
        },
        "insights_options": {
            "show_insights": True,
            "settings": [
                {"type": "INSIGHT_TYPE_RISKY_MONOPOLY",        "disabled": False},
                {"type": "INSIGHT_TYPE_TOP_DRIVERS",           "disabled": False},
                {"type": "INSIGHT_TYPE_CURRENT_TREND",         "disabled": False},
                {"type": "INSIGHT_TYPE_BOTTOM_CONTRIBUTORS",   "disabled": False},
                {"type": "INSIGHT_TYPE_TOP_DETRACTORS",        "disabled": False},
                {"type": "INSIGHT_TYPE_NEW_TREND",             "disabled": False},
                {"type": "INSIGHT_TYPE_UNUSUAL_CHANGE",        "disabled": False},
                {"type": "INSIGHT_TYPE_RECORD_LEVEL_OUTLIERS", "disabled": not include_outliers},
                {"type": "INSIGHT_TYPE_BENCHMARK_BREAKDOWN",   "disabled": False},
                {"type": "INSIGHT_TYPE_CORRELATED_METRIC",     "disabled": False},
                {"type": "INSIGHT_TYPE_METRIC_FORECAST",       "disabled": False},
                {"type": "INSIGHT_TYPE_PACE_TO_GOAL",          "disabled": False},
            ],
        },
        "datasource_goals": (
            [{"basic_specification": {"measure": {"field": goal_column, "aggregation": "AGGREGATION_AVERAGE"},
                                      "time_dimension": {"field": "Date"}, "filters": []},
              "minimum_granularity": "GRANULARITY_BY_DAY", "name": "Goal"}]
            if include_goals and goal_column else []
        ),
    }
    return body
```

Critical schema notes (from HAR reverse-engineering — see [[reference-pulse-advanced-patch-schema]]):
- `datasource_goals` is an **array**, not an object. Server limits to **max 1 entry per definition** on 10ax.
- `insights_options.settings` must be the **full 12-item list**. Empty list is silently discarded.
- `row_level_id_field` takes **only** `identifier_col` — no `identifier_label`.
- `correlation_candidate_definition_ids` requires all peer definitions to already exist.

---

### Step 10 — Run it

Execute the script:

```bash
python3 demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_demo.py
```

Watch the output. If a phase fails, fix the root cause and re-run. The script should be idempotent — safe to re-run.

---

### Step 11 — Generate the walkthrough (.docx)

Write a `python-docx` walkthrough at `demos/{slug}/{slug}_demo_walkthrough.docx` with these sections (skip sections whose toggle was `no` in Step 8.5):

- Demo Scenario
- Persona & Business Context
- Metrics Reference (definition + why it matters, per metric)
- Click Path (numbered drill steps)
- **Goals & Thresholds** — include only if `include_goals`
- **Metric Relationships (Correlated Metrics)** — include only if `include_correlations`
- **Records and Transactions (Record-Level Outliers)** — include only if `include_outliers`
- Talking Points
- Suggested Questions
- Pulse Concierge Prompts
- Assets & Links (metric IDs, project name, group name, local file paths)

Every conditional section should state "Status: wired via REST" — no manual UI steps unless a section is genuinely blocked (e.g. second `datasource_goal` per metric).

---

### Step 11.5 — Generate the metric methodology document (.docx, every build)

Always generate a **metric methodology document** — a technical record of *how each metric was created*. This runs on **every** build (not toggle-gated) and is written alongside the walkthrough.

Write a `python-docx` document at `demos/{slug}/{slug}_metric_methodology.docx`. It documents the build provenance so anyone can understand and reproduce how the metrics were constructed. Use the **fictitious `COMPANY`** name throughout — never `REAL_COMPANY`.

**Document structure:**

1. **Title & Overview**
   - `{COMPANY} — Metric Methodology` and generation date
   - One-paragraph summary: use case, persona, datasource name, grain (weekly/monthly), history window (e.g. 24 months), and the primary vs. supporting split.

2. **Data Generation Approach** (global)
   - Grain and history window; entities/segments modeled (row = one entity per period).
   - Denormalized dimensions on the fact table, with the actual dimension list.
   - The `signal_ramp` model in plain language: shape (`accelerating`/`ramp`/`step`), `onset` (months before today), `duration`, and the chosen `SIGNAL_MAGNITUDE`.
   - Per-segment multipliers (the actual table of segment → multiplier, including the counter-trend segment) and *why* they differ, so filtering reveals the story.
   - Noise model (`NOISE_SCALE` by size band) and per-entity base-value randomization range.
   - Supporting-metric lag rule (0.7× the primary ramp) and what it demonstrates.

3. **Per-Metric Methodology** (one subsection per metric — all 6)
   For each metric include a small table / labeled lines:
   - **Name** and role (Primary / Supporting)
   - **Classification**: Flow / Rate-Average / Snapped
   - **Aggregation** (`pulse_agg`) and **why** it was chosen for this type
   - **Underlying field(s)** and the formula/logic used to synthesize its values (base value, ramp application, segment multipliers applied, noise)
   - **Sentiment** (`UP_IS_GOOD` / `DOWN_IS_GOOD`) and rationale
   - **Number format** (`_NUMBER` / `_CURRENCY` / `_PERCENTAGE`) and any constraint notes (e.g. percentage-not-with-SUM)
   - **Comparisons** configured (e.g. previous period)
   - **Goal/threshold** columns and values, if `include_goals` and applicable to this metric
   - **Correlated peers** chosen, if `include_correlations`
   - **Outlier rows** that touch this metric, if `include_outliers` (which engineered rows, what they represent)

4. **Pulse Configuration Summary**
   - The `extension_options` that were set (allowed dimensions, granularities, dynamic offset).
   - The `insights_options` insight types enabled/disabled.
   - Which advanced toggles were on (Correlations / Outliers / Goals) and how each was wired (REST PATCH).

5. **Reproducibility**
   - The generated script path and how to re-run it.
   - Note that `/refresh-dates` re-anchors the data to today without changing methodology.
   - The `SIGNAL_MAGNITUDE`, `onset`, `duration`, and per-segment multiplier values needed to reproduce the exact signal.

Pull the actual values from the `METRIC_CONFIG`, the dimension list, the segment-multiplier map, and the signal parameters used in the generated script — do not restate the templates generically. This document should reflect *this build's* real numbers.

---

### Step 12 — Post-build summary

Print a final block:
- List of created metric names and IDs
- Which advanced toggles were on (Correlations / Outliers / Goals)
- Direct URL to Tableau Pulse: `{server_url}#/site/{site_name}/pulse`
- Direct URL to the datasource / project
- Group name that was subscribed
- Absolute path to the generated script, the CSV export, the walkthrough `.docx`, and the metric methodology `.docx`
- Reminder: if the engagement is more than a week old, run `/refresh-dates` to regenerate anchored to today (~30 seconds)

---

### Step 13 — Offer to create a presentation (always ask at the end)

After the summary, ask (one question, wait for the answer):

> "Do you want me to create a **presentation** for this engagement? If yes, I'll build a PowerPoint on the **Salesforce Corporate Template 2026** that explains what each Pulse metric is and how Tableau Pulse works — including a screenshot of the Pulse metric cards. (yes / no)"

If the user says **no**, finish — the engagement is complete.

If the user says **yes**, build the deck:

**Inputs and reference material**
- **Template (build ON this):** `./ Salesforce Corporate Template 2026.pptx` (note the leading space in the filename). The finished deck must use this template's master slides, theme colors, fonts, and layouts — it is a Salesforce-corporate-branded deck.
- **Content/structure reference (mirror this, with updated content):** `./Tableau Pulse.pptx`. Match its narrative flow and slide types (title, "what is Pulse", the anatomy-of-a-metric-card breakdown, the "Insights Supplement Metrics" slide, etc.), but replace the content with **this engagement's** company (the fictitious `COMPANY`), use case, persona, and the actual metrics from `METRIC_CONFIG`.
- **Design inspiration (the two attached images):**
  1. The **anatomy-of-a-metric-card** image — a single Pulse card with callout labels: **Metric** (the KPI name), **Value** (the big number + directionality vs. prior period), **Trend** (the sparkline), **Scope** (Month-to-Date / segment), and **Insights** (the plain-language narrative). Recreate this as a labeled diagram slide explaining what a Pulse definition is.
  2. The **"Insights Supplement Metrics"** image — several Pulse insight cards each paired with the question it answers: *How do members of a dimension contribute? / What additional insights are available? / What is the normal range? / Is value concentrated to a few members? / What is the current trend? / What dimensions are driving the metric favourably?* Recreate this as an insights-overview slide.

**Screenshots**
- Include a **screenshot of this engagement's Pulse metric cards**. Prefer a real screenshot of the published metrics: open the Pulse URL (`{server_url}#/site/{site_name}/pulse`) via the browser MCP tools and capture the metric cards. If a live screenshot isn't possible, generate a faithful mockup card image (matching the anatomy-image style) using the real metric names/values from this build, and note in the summary that it's a rendered mockup.

**Slide selection from the template**
- Open `./ Salesforce Corporate Template 2026.pptx` and **identify the best-matching layout for each piece of content** rather than forcing everything onto one layout:
  - a **title/section** layout for the cover and section dividers,
  - a **large-image / screenshot** layout for the metric-card screenshot,
  - a **diagram / picture-with-callouts** layout for the anatomy-of-a-card slide,
  - a **multi-panel / grid** layout for the insights-supplement slide,
  - a **bulleted-content** layout for per-metric definitions and "how Pulse works".
- Reuse the template's placeholders (don't paste free-floating text boxes where a title/body placeholder exists) so the deck inherits Salesforce branding cleanly.

**Suggested deck outline (adapt to the metric slate)**
1. **Cover** — `{COMPANY} — {Use Case}` Pulse engagement, persona, date.
2. **What is Tableau Pulse?** — plain-language: automated metric monitoring + AI-driven insights delivered where people work.
3. **Anatomy of a Pulse metric** — the labeled card diagram (Metric / Value / Trend / Scope / Insights).
4. **This engagement's metric cards** — the screenshot of the published `{COMPANY}` metrics.
5. **Metric definitions** — one slide (or a few) walking each metric: what it is + why it matters (pull from `METRIC_CONFIG` `description` / `why_it_matters`).
6. **How Pulse insights work** — the "Insights Supplement Metrics" overview (questions each insight answers).
7. **The story** — What's wrong → Where is it worst → Why → Who's at risk, mapped to the primary + supporting metrics.
8. **Next steps / call to action.**

**Implementation**
- Use `python-docx`'s sibling `python-pptx`. Load the Salesforce template as the base (`Presentation("./ Salesforce Corporate Template 2026.pptx")`), pick layouts by inspecting `slide_layouts`, add slides, and fill placeholders. Insert the screenshot image with `add_picture`.
- Save to `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_pulse_overview.pptx`.
- Use the **fictitious `COMPANY`** name throughout — never `REAL_COMPANY`. Run the same final grep-your-own-output check before finishing.
- Add the `.pptx` path to the Step 12 assets list in your final message.

---

## Data generation — reusable ramp function

```python
def signal_ramp(d, onset=-6, shape="accelerating", duration=3):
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
```

Apply it as `p_ramp = ramp * segment_multiplier` for primary metrics, `s_ramp = ramp * segment_multiplier * 0.7` for supporting metrics.

---

## Known Pulse pitfalls (2026.2)

- **Always publish `.hyper`, never `.tdsx`** — Pulse indexes `.hyper` in seconds; `.tdsx` never indexes on Cloud (metric creation returns 404).
- `insights_options`, `comparisons`, `extension_options` are **required** in create payload.
- `AGGREGATION_AVERAGE` + `is_running_total: true` returns 400 — use `false` for rate/average.
- `NUMBER_FORMAT_TYPE_PERCENTAGE` cannot be combined with `AGGREGATION_SUM` — use `_NUMBER` for rates, or use `AGGREGATION_AVERAGE`.
- `allowed_dimensions` must be a **flat list of field-name strings** (e.g. `["Region", "Program Type"]`), not objects.
- `temporality` — do NOT include; it's read-only and causes 400 on POST.
- Definition ID is returned under `metadata.id`, NOT top-level or under `definition.id`. Parse `r.json().get("metadata", {}).get("id")`.
- Metric ID (for subscriptions) comes from `GET /definitions/{def_id}/metrics` — NOT the definition ID.
- Subscriptions payload is flat: `{"metric_id": "...", "followers": [{"group_id": "..."}]}`. Not wrapped in `subscriptions`.
- Subscription requests must use `Content-Type: application/json` — not the metric-creation vendor MIME.
- Group creation returns XML — parse with namespace-aware `find`, and check `if grp is None` explicitly.
- `datasource_goals` field is not writable via REST — always returns 400. Include constant target columns in the `.hyper` and document the UI setup step in the summary.
- Include `GRANULARITY_BY_MONTH`, `GRANULARITY_BY_QUARTER`, `GRANULARITY_BY_YEAR` minimum, or slicers won't load.
- Pagination uses `next_page_token`, not `page=N`.

---

## Naming conventions

**In every row below, `{Company Name}` / `{company_slug}` is the fictitious alias `COMPANY` from Step 2.5 — never the real company name.**

| Asset | Format |
|-------|--------|
| Project / Group | `{Company Name} \| {YYYY-MM-DD HH:MM}` |
| Datasource | `{Company Name} - {Use Case}` |
| Demo subfolder | `demos/{company_slug}_{use_case_slug}/` |
| Script filename | `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_demo.py` |
| CSV export | `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_{date}.csv` |
| Walkthrough doc | `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_demo_walkthrough.docx` |
| Methodology doc | `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_metric_methodology.docx` |
| Presentation (optional) | `demos/{company_slug}_{use_case_slug}/{company_slug}_{use_case_slug}_pulse_overview.pptx` |

---

## After the build

- Visit your Tableau Cloud site → **Pulse**
- The group is already subscribed to every metric
- `use_dynamic_offset` is enabled — Pulse anchors to the most recent data point automatically
- **Coming back later?** Run `/refresh-dates` if the engagement is more than a week old — it regenerates the data anchored to today and re-publishes in about 30 seconds. Metrics, group, and subscriptions survive the overwrite.
