# Pulse Builder

A Claude Code skill for Tableau Solutions Engineers to rapidly build compelling **Tableau Pulse** demos. Pulse-only variant — no Salesforce, no Data Cloud, no Tableau Next, no CRM Analytics.

## Demo design principle — conversational analytics

Every demo should let the audience *solve a problem*, not just see a chart. Design data and dimensions so the presenter can walk the audience through a sequence of questions:

1. **What is wrong?** — The primary metric signal makes the problem unmissable within 10 seconds
2. **Where is it worst?** — Filters like Vertical, Region, or Size Band drill into the segment driving the decline
3. **Why is it happening?** — Supporting metrics and category breakdowns explain the cause
4. **Who is most at risk?** — Fine-grained dimensions let the audience identify specific groups to act on

**Dimension design rules:**
- Every filterable field must be a column on the fact row. Denormalize all categorical dimensions.
- Include at least one dimension that explains *cost or effort* (Plan Cost Tier, Deal Size, Spend Bucket) — usually the root cause the audience cares most about.
- Include at least one *who/where* dimension (Region, Vertical, Size Band).

**Signal design rules for drillable stories:**

- **Differentiate signal magnitude by segment** — never apply the same multiplier to all rows. One or two segments should be the clear culprit (multiplier 1.5–2.5×), one or two moderate (0.8–1.2×), and at least one flat or slightly improving (0.0–0.3×).

- **Counter-trend segment** — assign a small negative multiplier (e.g. `-0.10`) to one segment so it trends slightly upward while everything else declines. This makes the overall average misleading on purpose — the "aha" moment is when the audience filters to the culprit and sees the damage.

- **Signal ramp shape** — use `"accelerating"` (quadratic) as the default, not linear. Accelerating mirrors how real problems manifest (slow at first, steeper toward the present):
  ```python
  def signal_ramp(d, onset=-6, shape="accelerating", duration=3):
      months_from_today = (d.year - TODAY.year) * 12 + (d.month - TODAY.month)
      months_from_onset = months_from_today - onset
      if months_from_onset <= 0:
          return 0.0
      progress = min(1.0, months_from_onset / duration)
      if shape == "accelerating": return progress ** 2
      if shape == "ramp":         return progress
      if shape == "step":         return 1.0 if progress >= 0.3 else 0.0
      return progress
  ```
  `onset` is a negative int (months before today). `duration` is how many months to reach full magnitude. Because the accelerating shape stays flat early, set `SIGNAL_MAGNITUDE` higher than you'd think (0.45–0.55).

- **Noise scale by size band** — smaller/lower-volume segments need more noise; larger segments should be smoother:
  ```python
  NOISE_SCALE = {"Small": 0.022, "Mid": 0.016, "Large": 0.011, "Global": 0.007}
  ```

- **Supporting metrics lag the primary** — multiply supporting metrics by `0.7×` the primary ramp so redemption drops first, then points, then participation. Never move all metrics simultaneously at full magnitude.

- **Base value variation per client** — assign each entity a randomized base value (e.g. `base = random.uniform(0.62, 0.82)`) so starting levels vary realistically.

## Commands

- **/setup** — Configure your Tableau Cloud PAT connection
- **/run** — Story-driven Pulse engagement builder: asks which company's engagement to build + audience, proposes metrics, generates data, publishes to Pulse
- **/refresh-dates** — Regenerate data anchored to today and re-publish the `.hyper` before a meeting
- **/update** — Pull the latest version of the tool

## Project structure

- `connections.py` — Tableau Cloud auth + profile management; import this everywhere
- `setup.py` — setup wizard logic called by /setup
- `pulse_validator.py` — optional weekly canary validator that catches upcoming payload changes on the 10ax pod
- `config.json` — per-SE credentials (gitignored)
- `config.json.template` — safe to commit
- `demos/` — generated demo scripts and CSV exports land here

## Credentials & config

All credentials live in `config.json`. Never hardcode credentials in demo scripts. Always call `connections.load_config()` to read them.

The config has one top-level section per profile:
- `tableau` — `server_url`, `site_name`, `pat_name`, `pat_secret`

## Auth pattern

```python
from connections import get_tableau_token, tableau_headers, tableau_pulse_headers
server, auth_token, site_id = get_tableau_token()
# Always sign out when done: server.auth.sign_out()
```

## Key API endpoints

**Tableau Cloud REST (versioned URL):**
- `POST /api/{version}/sites/{site_id}/groups` (XML content-type) — create group
- `GET /api/{version}/sites/{site_id}/groups?pageSize=100` (XML) — list groups for cleanup

**Tableau Pulse (`/api/-/pulse/...`):**
- `POST /api/-/pulse/definitions` — create metric (use `tableau_pulse_headers`)
- `GET /api/-/pulse/definitions/{id}/metrics` — get metric ID (use this for subscriptions, NOT the definition ID)
- `PATCH /api/-/pulse/definitions/{id}` — update `use_dynamic_offset` after creation (use `Content-Type: application/vnd.tableau.metricqueryservice.v1.UpdateDefinitionRequest+json`)
- `POST /api/-/pulse/subscriptions:batchCreate` — subscribe group; use plain `application/json` content type
- `POST /api/-/pulse/insights/ban` and `.../brief` — live insights for docs/BAN summaries

## Data generation rules

- **Grain**: one row per entity per time period (weekly default, monthly for slower-moving metrics)
- **History**: 24 months back from today
- **Percentages**: always store as decimals (0.35 not 35)
- **Column names**: business-friendly with spaces and proper caps ("Approval Rate" not "approval_rate")
- **`METRIC_CONFIG`**: define all metrics in a single list of dicts with at minimum: `label`, `field`, `agg`, `description`, `why_it_matters`, `singular`, `plural`, `sentiment`, `pulse_agg`. Optionally include a `goal` dict for known thresholds.
- **Pulse datasource publish**: always publish the `.hyper` file directly — `server.datasources.publish(ds_item, hyper_path, "Overwrite")`. **Do NOT publish a `.tdsx`** — Pulse never indexes `.tdsx` on Tableau Cloud.
- **Time dimension**: reference the raw `Date` column, not a calculated `Display Date` field. Use `/refresh-dates` to keep data current instead of calc fields.
- **Pulse goals/thresholds**: the REST API `datasource_goals` field does NOT work programmatically. Include constant target columns in the `.hyper` (e.g. `Attendance Target = 0.85`) and document the UI setup step in the summary.
- **Surrogate `Record ID`**: format `{entity_id}_{date_YYYYMMDD}`.

## Metric classification (always classify before writing code)

| Type | Aggregation | Time default | Example |
|------|-------------|--------------|---------|
| Flow | `AGGREGATION_SUM` | Year to Date | Volume, Revenue, Originations |
| Rate/Average | `AGGREGATION_AVERAGE` | Last Month | Approval Rate, Retention % |
| Snapped | `AGGREGATION_SUM` (on snapshot rows) | Last Month | AUM, Pipeline, Headcount |

## Known pitfalls (2026.2)

- **2026.2 payload validation**: `POST /api/-/pulse/definitions` requires fields previously optional. Missing any causes a generic 400 with no detail. Required as of 2026.2:
  1. `insights_options` must be present — `{"show_insights": true, "settings": []}` is enough
  2. `comparisons` must be present — `{"comparisons": [{"compare_config": {"comparison": "TIME_COMPARISON_PREVIOUS_PERIOD", "comparison_period_override": []}, "index": "0"}]}`
  3. `AGGREGATION_AVERAGE` requires `is_running_total: false`
  4. `NUMBER_FORMAT_TYPE_PERCENTAGE` cannot be combined with `AGGREGATION_SUM` — use `_NUMBER` for rate metrics or use `AGGREGATION_AVERAGE`.
- **Always publish `.hyper`, never `.tdsx`.** Pulse indexes `.hyper` in seconds; `.tdsx` never indexes on Cloud — metric creation fails with 404.
- **`extension_options` is required** in POST — include `allowed_dimensions`, `allowed_granularities`, `offset_from_today`, `correlation_candidate_definition_ids`, `use_dynamic_offset`. PATCH separately to set `use_dynamic_offset: true`.
- **`allowed_dimensions`** must be a flat list of field-name strings — `["Region", "Program Type"]`. Objects like `[{"field": "Region"}]` cause 400.
- **Definition ID** is nested under `metadata.id` — parse `r.json().get("metadata", {}).get("id")`.
- **Subscriptions payload (2026.2)**: `{"metric_id": "...", "followers": [{"group_id": "..."}]}` — flat structure. The old `{"subscriptions": [...]}` wrapper returns 400.
- **Do NOT include `temporality: 'TEMPORALITY_UNSPECIFIED'`** — read-only; POST rejects it.
- **Subscription requests need `Content-Type: application/json`** — do NOT reuse the metric-creation vendor MIME (that causes 404).
- **Group creation returns XML** — parse with namespace-aware `find`. Never use `element or fallback` on an XML `Element` (evaluates element truthiness). Pattern: `grp = root.find(".//{http://tableau.com/api}group"); if grp is None: grp = root.find(".//group")`.
- **Metric ID for subscriptions** comes from `GET /definitions/{id}/metrics` — NOT the definition ID.
- **Granularities** must include `GRANULARITY_BY_MONTH` + `_BY_QUARTER` + `_BY_YEAR` minimum or slicers won't load.
- **Definitions pagination**: use `next_page_token`, not `page=N` (the latter returns empty after page 1).
- **Group cleanup**: before creating a new group, delete existing groups whose name starts with `{Company} |`.
- **`datasource_goals` field** doesn't accept any payload — always 400. Use constant target columns in the datasource and document UI setup.
- **Pulse Insights API (BAN + Brief)**:
  - Endpoints: `POST /api/-/pulse/insights/ban` and `.../insights/brief`
  - Content-Type: vendor MIME — `application/vnd.tableau.pulse.insightsservice.v1.GenerateInsightBundleBANRequest+json` for BAN, `application/vnd.tableau.pulse.embeddingsservice.v1.GenerateInsightBriefRequest+json` for brief.
  - `now` must be date-only `YYYY-MM-DD`. Timestamps with time components cause 400.
  - Use `"language": "LANGUAGE_EN_US"` and `"locale": "LOCALE_EN_US"` enums, not plain strings.
  - `brief` uses `action_type: "ACTION_TYPE_SUMMARIZE"` with `"role": "ROLE_USER"`.
- **Checkpoint/resume**: write `{slug}_checkpoint.json` in the demo folder after each phase; skip completed phases on re-run.
