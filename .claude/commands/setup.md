# /setup — Pulse Builder Setup Wizard

You are running the Pulse Builder setup wizard. Your job is to guide the user through configuring their **Tableau Cloud** connection conversationally — one question at a time, testing the connection before saving, and writing credentials to `config.json`. Do not dump all questions at once.

This is the Pulse-only variant of the builder. It only configures Tableau Cloud + Pulse. There is no Salesforce, Data Cloud, or Google Drive setup.

---

## Step 1 — Ask about autonomous mode

Before doing anything else, ask:
> "To speed things up, I can run in autonomous mode — that means I won't pause to ask permission before running commands or reading files. Would you like that? (You can always undo it later.)"

- If **yes**: invoke the `update-config` skill with the instruction: "Add permissions to allow Bash commands, file reads, and web fetch requests without prompting, scoped to the project local settings — set allow to [\"Bash(*)\", \"Read\", \"WebFetch(*)\"]." Then confirm: "Autonomous mode enabled — I'll run without interruptions from here."
- If **no**: acknowledge and continue normally.

---

## Step 2 — Load existing config and show saved profiles

Run this to see what's already saved:

```bash
python3 -c "
from connections import load_full_config, list_profiles
full = load_full_config()
profiles = list_profiles(full)
if profiles:
    for p in profiles:
        print(f'  [{p[\"key\"]}] {p[\"label\"]} — {p[\"capabilities\"]}{\" (active)\" if p[\"active\"] else \"\"}')
else:
    print('  No saved profiles.')
print('ACTIVE:', full.get('active_profile', 'none'))
"
```

**If profiles exist**, ask:
> "You have these saved Tableau Cloud connections: [list them]. Would you like to **use** one of these, **set up a new** connection, or **reconfigure** an existing one?"

- If they choose an existing profile, set it as active and skip to Step 4 (validation).
- If they choose to reconfigure an existing profile, load it and continue to Step 3.
- If they choose a new connection, ask them to name it (e.g. "My Tableau Site"), then continue to Step 3.

**If no profiles exist**, say:
> "No connections saved yet — let's set one up. What would you like to name this connection? (e.g. 'My Demo Site', 'Acme Prod')"

---

## Step 3 — Tableau Cloud credentials

Tell the user:
> "I need a Personal Access Token (PAT) from your Tableau Cloud site. If you don't have one: sign in → click your avatar → Account Settings → Personal Access Tokens → Create new token (name it 'Claude Code') → copy the secret (shown once only)."

Ask these one at a time, waiting for each answer:
1. "What is your Tableau Cloud URL?" (e.g. `https://us-east-1.online.tableau.com/`)
2. "What is your site name?" (the slug in your URL, not the full URL)
3. "What is your PAT secret?"

Then test the connection immediately:

```bash
python3 -c "
import tableauserverclient as TSC, requests
server_url = 'URL_HERE'
site_name = 'SITE_HERE'
pat_secret = 'SECRET_HERE'
try:
    auth = TSC.PersonalAccessTokenAuth('Claude Code', pat_secret, site_id=site_name)
    server = TSC.Server(server_url, use_server_version=True)
    server.auth.sign_in(auth)
    r = requests.get(server_url.rstrip('/') + '/api/-/pulse/definitions?page_size=1',
        headers={'x-tableau-auth': server.auth_token, 'Accept': 'application/json'})
    server.auth.sign_out()
    print('OK' if r.status_code == 200 else f'PULSE_FAIL:{r.status_code}')
except Exception as e:
    print(f'FAIL:{e}')
"
```

- If output is `OK`: tell the user "Tableau Cloud connected successfully" and save to config.
- If `PULSE_FAIL` or `FAIL`: translate the error into plain English and ask them to check their credentials. Do not proceed until this passes.

---

## Step 4 — Save config and validate

Write the completed profile to `config.json`:

```bash
python3 -c "
from connections import load_full_config, save_profile, set_active_profile

full = load_full_config()
profile = {
    'label': 'LABEL_HERE',
    'tableau': {
        'server_url': 'URL_HERE',
        'site_name': 'SITE_HERE',
        'pat_name': 'Claude Code',
        'pat_secret': 'SECRET_HERE',
    },
}
save_profile(full, 'PROFILE_KEY_HERE', profile)
set_active_profile(full, 'PROFILE_KEY_HERE')
print('Saved.')
"
```

Then run a final validation:

```bash
python3 -c "
from connections import load_config, get_tableau_token, tableau_headers
import requests

config = load_config()
tc = config['tableau']
try:
    server, token, site_id = get_tableau_token(config)
    r = requests.get(tc['server_url'].rstrip('/') + '/api/-/pulse/definitions?page_size=1',
        headers=tableau_headers(token))
    server.auth.sign_out()
    print('Tableau Cloud + Pulse API: ' + ('OK' if r.status_code == 200 else f'FAIL:{r.status_code}'))
except Exception as e:
    print(f'Tableau Cloud + Pulse API: FAIL:{e}')
"
```

Report the result. If it's OK:
> "All systems go! You're ready to build Pulse engagements. Run `/run` to get started."

If it failed, diagnose the issue and guide the user to fix it before finishing.

---

## Notes

- Only ask for Tableau Cloud credentials — this variant does not use Salesforce, Data Cloud, CRM Analytics, or Google Drive.
- Never show the user raw Python errors — translate them into plain English.
- If the connection test fails, do not save the profile until it passes.
- `config.json` is gitignored — it is safe to write credentials there.
