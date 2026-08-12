"""
Pulse Builder setup wizard.
Called by the /setup slash command — Claude reads this file and follows the steps.
Can also be run directly: python3 setup.py

Pulse-only variant: only configures Tableau Cloud (PAT) connection.
"""

import sys
import requests

from connections import (
    load_full_config,
    save_profile,
    set_active_profile,
    delete_profile,
    list_profiles,
    get_profile,
    make_profile_key,
    _EMPTY_PROFILE,
)

import copy


# ── Profile helpers ────────────────────────────────────────────────────────────

def is_section_configured(section: str, profile: dict) -> bool:
    s = profile.get(section, {})
    if section == "tableau":
        return bool(s.get("server_url") and s.get("site_name") and s.get("pat_secret"))
    return False


def print_profiles(profiles: list[dict]):
    for i, p in enumerate(profiles, 1):
        active_marker = " ← active" if p["active"] else ""
        print(f"    {i}  {p['label']}  [{p['capabilities']}]{active_marker}")


# ── Profile selection ─────────────────────────────────────────────────────────

def select_profile(full_config: dict) -> tuple[str, dict]:
    profiles = list_profiles(full_config)

    print("\n" + "=" * 60)
    print("  Pulse Builder — Connection Manager")
    print("=" * 60)

    if not profiles:
        print("\n  No saved connections found. Let's set one up.\n")
        return _create_new_profile(full_config)

    print("\n  Saved connections:\n")
    print_profiles(profiles)
    print(f"\n    {len(profiles) + 1}  Set up a new connection")
    print()

    choice = input(f"  Choose a connection (1–{len(profiles) + 1}): ").strip()

    try:
        idx = int(choice) - 1
    except ValueError:
        print("  Invalid choice, try again.")
        return select_profile(full_config)

    if idx == len(profiles):
        return _create_new_profile(full_config)

    if 0 <= idx < len(profiles):
        selected = profiles[idx]
        key = selected["key"]
        set_active_profile(full_config, key)
        print(f"\n  Using: {selected['label']}")
        profile = get_profile(full_config, key)

        action = input("  (U)se as-is, (R)econfigure, or (D)elete? [U]: ").strip().lower()
        if action in ("d", "delete"):
            confirm = input(f"  Delete '{selected['label']}'? This cannot be undone. [y/N]: ").strip().lower()
            if confirm in ("y", "yes"):
                delete_profile(full_config, key)
                print(f"  Deleted '{selected['label']}'.")
                return select_profile(full_config)
            return select_profile(full_config)
        if action in ("r", "reconfigure"):
            return key, profile
        return key, None

    print("  Invalid choice, try again.")
    return select_profile(full_config)


def _create_new_profile(full_config: dict) -> tuple[str, dict]:
    label = input("  Name this connection (e.g. 'My Tableau Site', 'Acme Prod'): ").strip()
    if not label:
        label = "My Org"
    key = make_profile_key(label)

    existing_keys = set(full_config.get("profiles", {}).keys())
    base_key = key
    counter = 2
    while key in existing_keys:
        key = f"{base_key}_{counter}"
        counter += 1

    profile = copy.deepcopy(_EMPTY_PROFILE)
    profile["label"] = label
    return key, profile


# ── Tableau Cloud connection ──────────────────────────────────────────────────

def test_tableau(profile: dict) -> bool:
    try:
        import tableauserverclient as TSC
        tc = profile["tableau"]
        auth = TSC.PersonalAccessTokenAuth(tc["pat_name"], tc["pat_secret"], site_id=tc["site_name"])
        server = TSC.Server(tc["server_url"], use_server_version=True)
        server.auth.sign_in(auth)
        r = requests.get(
            f"{tc['server_url'].rstrip('/')}/api/-/pulse/definitions?page_size=1",
            headers={"x-tableau-auth": server.auth_token, "Accept": "application/json"},
        )
        server.auth.sign_out()
        return r.status_code == 200
    except Exception as e:
        print(f"    Error: {e}")
        return False


def setup_tableau(profile: dict) -> dict:
    print("\n" + "=" * 60)
    print("  Tableau Cloud Connection")
    print("=" * 60)
    print("""
  You'll need a Personal Access Token (PAT) from Tableau Cloud.

  To create one:
    1. Sign in to your Tableau Cloud site
    2. Click your avatar (top right) → Account Settings
    3. Scroll to "Personal Access Tokens"
    4. Click "Create new token", give it a name (e.g. "Claude Code")
    5. Copy the token secret — it's only shown once
""")

    server_url = input("  Tableau Cloud URL (e.g. https://us-east-1.online.tableau.com/): ").strip()
    if not server_url.startswith("http"):
        server_url = "https://" + server_url
    if not server_url.endswith("/"):
        server_url += "/"

    site_name = input("  Site name (the slug in your URL, e.g. 'mycompanysite'): ").strip()
    pat_secret = input("  PAT secret: ").strip()

    profile["tableau"].update({
        "server_url": server_url,
        "site_name": site_name,
        "pat_secret": pat_secret,
    })

    print("\n  Testing connection...", end="", flush=True)
    if test_tableau(profile):
        print(" OK")
        return profile
    else:
        print(" FAILED")
        print("  Check your URL, site name, and PAT secret and try again.")
        sys.exit(1)


# ── Final validation ───────────────────────────────────────────────────────────

def validate_profile(profile: dict):
    print("\n" + "=" * 60)
    print("  VALIDATION — Testing Tableau Cloud connection")
    print("=" * 60)

    ok = test_tableau(profile)
    print(f"  Tableau Cloud + Pulse API:  {'OK' if ok else 'FAIL'}")
    print("=" * 60)
    if ok:
        print("\n  ALL SYSTEMS GO\n  You're ready to build Pulse engagements. Run /run to get started.\n")
    else:
        print("\n  Tableau Cloud connection failed. Re-run /setup and check credentials.\n")


# ── Main entry point ───────────────────────────────────────────────────────────

def run_setup():
    print("\n" + "=" * 60)
    print("  Pulse Builder — Setup Wizard")
    print("=" * 60)

    full_config = load_full_config()
    profile_key, profile = select_profile(full_config)

    if profile is None:
        # Use as-is — just validate
        profile = full_config["profiles"][profile_key]
        validate_profile(profile)
        return

    if is_section_configured("tableau", profile):
        reconfig = input("  Tableau already configured. Reconfigure? [y/N]: ").strip().lower()
        if reconfig in ("y", "yes"):
            profile = setup_tableau(profile)
    else:
        profile = setup_tableau(profile)

    save_profile(full_config, profile_key, profile)
    set_active_profile(full_config, profile_key)
    print(f"\n  Profile '{profile.get('label', profile_key)}' saved and set as active.")

    validate_profile(profile)


if __name__ == "__main__":
    run_setup()
