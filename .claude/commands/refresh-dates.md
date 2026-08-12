# /refresh-dates — Refresh Pulse Demo Dates

Re-generates data anchored to today and re-publishes the `.hyper` datasource. Pulse metrics survive the overwrite and automatically pick up the fresh data. No metric recreation needed.

**Use this when:** a Pulse demo was built days or weeks ago and the sparkline dates look stale. Running `/refresh-dates` makes the most recent data appear as "this week" again.

---

## How it works

1. Reads the demo's checkpoint to find the original build parameters (signal config, dimensions, metrics)
2. Regenerates the synthetic data with `TODAY` as the new anchor date
3. Writes a new `.hyper` file
4. Re-publishes to Tableau Cloud (overwrites the existing datasource — same name, same project)
5. Existing Pulse metrics automatically pick up the new data (no deletion/recreation)
6. Updates the checkpoint with the new `build_date`

**What stays the same:** metric definitions, group subscriptions, project, datasource name
**What changes:** the data (shifted to today), the `.hyper` file, the CSV export

---

## Step 1 — Select demo(s) to refresh

List all demos with a checkpoint:

```bash
python3 -c "
import os, json, glob
from datetime import date

demos_dir = 'demos'
today = date.today()
found = []
for cp_path in sorted(glob.glob(f'{demos_dir}/*/*_checkpoint.json')):
    with open(cp_path) as f:
        cp = json.load(f)
    if not cp.get('csv_done'):
        continue
    slug = os.path.basename(os.path.dirname(cp_path))
    build_date = cp.get('build_date', 'unknown')
    days_old = (today - date.fromisoformat(build_date)).days if build_date != 'unknown' else '?'
    pulse_status = '✓ Pulse' if cp.get('pulse_done') else ''
    print(f'  {slug:45} built: {build_date}  ({days_old}d ago)  {pulse_status}')
    found.append(slug)
if not found:
    print('  No demos found.')
"
```

Then ask:
> "Which demo would you like to refresh? Enter the slug name, or type **all** to refresh everything."

If the user provides a slug directly (e.g. `/refresh-dates acme_pipeline`), match it against available demos and skip the selection prompt.

---

## Step 2 — Regenerate data + re-publish

For each selected demo:

1. Read the checkpoint. Reset the phase flags that gate regeneration:
   ```python
   cp['csv_done'] = False
   cp['pulse_done'] = False
   save_checkpoint(cp)
   ```

2. Run the demo script — the top-level `TODAY = date.today()` re-anchors the whole dataset to now, and the checkpoint logic will handle re-publish:
   ```bash
   python3 demos/{slug}/{slug}_demo.py
   ```

3. The Pulse phase writes a new `.hyper` and re-publishes to the same datasource name in the same project (Overwrite mode). Existing Pulse metrics see the new data. **Do NOT recreate metrics, groups, or subscriptions** — they survive the datasource overwrite.

4. After publish, the script updates the checkpoint:
   ```python
   cp['build_date'] = date.today().isoformat()
   cp['csv_path'] = new_csv_path
   save_checkpoint(cp)
   ```

---

## Step 3 — Verify

> "Refresh complete. The data now runs through today. Open Pulse and verify the trend line shows recent data."

Print a summary:
```
  ✓ {slug}
    Data regenerated: {row_count} rows through {today}
    .hyper re-published to: {datasource_name}
    Pulse metrics: {N} (unchanged — using existing definitions)
    Build date updated: {old_date} → {today}
```

---

## Refreshing "all"

If the user selects **all**:
- Loop through each demo with a checkpoint
- For each: reset `csv_done` + `pulse_done`, run the script, let checkpoint resume handle the rest
- Print a summary table at the end

---

## Notes

- **Metrics survive `.hyper` overwrites** — Pulse definitions persist when the underlying datasource is re-published.
- **`use_dynamic_offset: true`** is set on all metrics as a safety net — Pulse anchors to the most recent data point even if the demo hasn't been refreshed recently.
- **Frequency:** refresh before each demo. Same-week is fine; 2+ weeks old should be refreshed.
- **Speed:** ~30 seconds total (data gen + publish).
