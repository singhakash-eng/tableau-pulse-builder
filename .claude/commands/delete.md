# /delete — Delete all Pulse assets for a company

Removes everything a `/run` engagement created for one company: Pulse metric definitions, the follower group, and the timestamped project (which cascades to datasources inside).

**Use this when:** you're done with an engagement, or a previous build partially failed and you want a clean slate before rebuilding.

Naming convention it matches (case-sensitive prefix, set by `/run`):
- Pulse definitions:  `{Company} - {Metric Label}`
- Groups:             `{Company} | {timestamp}`
- Projects:           `{Company} | {timestamp}`  (project delete cascades to datasources)

---

## Argument

The company name is passed inline: `/delete Meta`.

If the user didn't pass a name, ask:
> "Which company would you like to delete? (case-sensitive — matches the exact prefix used by /run, e.g. `Meta`, `Walmart`)"

If they type **list** or aren't sure what's on the site, run the list command first (Step 2 below).

---

## Step 1 — Check active connection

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

If `NO_ACTIVE`: tell the user to run `/setup` first and stop.

Otherwise tell them which site you'll delete from and confirm:
> "About to delete from **{label}** (`{server_url}` / site `{site_name}`). Continue?"

---

## Step 2 — (Optional) List what's on the site

If the user typed **list**, or you want to help them pick, run:

```bash
python3 delete_demo.py --list
```

This prints one row per company prefix with the count of projects, groups, and Pulse definitions. Show it to the user and ask which prefix to delete.

---

## Step 3 — Dry-run preview, then confirm

Run the delete without `--yes` so the script prints the discovered assets first and prompts for confirmation:

```bash
python3 delete_demo.py "{Company}"
```

The script's own prompt is `[y/N]`. In this Claude Code flow, however, you should:

1. Run the script with `--yes` NOT set on the first call so we can see the discovery output — but instead of pushing the user through the script's stdin prompt, capture the discovered list and re-ask the user directly:

   > "Found {N} assets under `{Company}`:
   > - {N_defs} Pulse definitions
   > - {N_groups} groups
   > - {N_projects} projects (project delete cascades to datasources)
   >
   > Delete all of them? (yes / no)"

2. If the user says yes, re-run with `--yes`:

   ```bash
   python3 delete_demo.py "{Company}" --yes
   ```

3. If the user says yes AND also wants the local `demos/{slug}/` folder(s) gone:

   ```bash
   python3 delete_demo.py "{Company}" --yes --local
   ```

Ask about local folder cleanup as a separate follow-up — never delete local folders without an explicit yes.

---

## Step 4 — Report

Print a short summary:
- Company prefix deleted
- Count of definitions / groups / projects removed
- Any errors returned by individual REST calls
- Whether local folders were also removed

---

## Notes

- **Order of deletion matters.** The script deletes definitions first (so subscriptions unwind), then groups, then projects. Project deletion cascades to any datasource inside — no separate datasource cleanup is needed.
- **Case-sensitive prefix match.** `Meta` will not match `meta` or `META`. If the user's casing doesn't match anything, offer `--list` to show the actual prefixes on the site.
- **Not reversible.** There's no undo. Confirm before running with `--yes`.
- **Local `demos/` folders are opt-in.** By default the script leaves the local scripts, CSVs, and hyper files alone — pass `--local` to remove them too.
