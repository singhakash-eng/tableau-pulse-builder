"""
Core connection module for Pulse Builder.
Handles Tableau Cloud (PAT) auth only — the Pulse-only variant of the builder.
Supports multiple named profiles so SEs can switch between orgs.
"""

import json
import os
import requests
import tableauserverclient as TSC

CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

_EMPTY_PROFILE = {
    "tableau": {
        "server_url": "",
        "site_name": "",
        "pat_name": "Claude Code",
        "pat_secret": "",
    },
}


# ── File-level helpers ─────────────────────────────────────────────────────────

def load_full_config() -> dict:
    """Load the raw config file. Migrates old flat format to profiles automatically."""
    if not os.path.exists(CONFIG_FILE):
        return {"active_profile": None, "profiles": {}}

    with open(CONFIG_FILE) as f:
        raw = json.load(f)

    if "profiles" not in raw:
        profile = {
            "label": raw.get("_label", "Default"),
            "tableau": raw.get("tableau", {}),
        }
        migrated = {
            "active_profile": "default",
            "profiles": {"default": profile},
        }
        save_full_config(migrated)
        return migrated

    return raw


def save_full_config(full_config: dict):
    with open(CONFIG_FILE, "w") as f:
        json.dump(full_config, f, indent=2)


def load_config(profile_key: str = None) -> dict:
    """
    Returns the active profile's {tableau} dict.
    Main entry point for all auth code. Pass profile_key to load a specific profile.
    """
    full = load_full_config()
    key = profile_key or full.get("active_profile")
    if not key or key not in full.get("profiles", {}):
        raise RuntimeError(
            "No active connection profile found. Run /setup to configure one."
        )
    return full["profiles"][key]


# ── Profile management ─────────────────────────────────────────────────────────

def list_profiles(full_config: dict) -> list[dict]:
    """Returns list of profile summaries for display."""
    active = full_config.get("active_profile")
    result = []
    for key, profile in full_config.get("profiles", {}).items():
        tc = profile.get("tableau", {})
        has_tableau = bool(tc.get("pat_secret") and tc.get("site_name"))
        caps = ["Tableau Cloud"] if has_tableau else []
        result.append({
            "key": key,
            "label": profile.get("label", key),
            "capabilities": ", ".join(caps) if caps else "not configured",
            "active": key == active,
        })
    return result


def get_profile(full_config: dict, key: str) -> dict:
    """Return a profile dict by key, or an empty profile template."""
    import copy
    return copy.deepcopy(full_config.get("profiles", {}).get(key, _EMPTY_PROFILE))


def save_profile(full_config: dict, key: str, profile: dict):
    """Write a profile back to the full config and persist to disk."""
    if "profiles" not in full_config:
        full_config["profiles"] = {}
    full_config["profiles"][key] = profile
    if full_config.get("active_profile") is None:
        full_config["active_profile"] = key
    save_full_config(full_config)


def set_active_profile(full_config: dict, key: str):
    full_config["active_profile"] = key
    save_full_config(full_config)


def delete_profile(full_config: dict, key: str):
    full_config.get("profiles", {}).pop(key, None)
    if full_config.get("active_profile") == key:
        remaining = list(full_config.get("profiles", {}).keys())
        full_config["active_profile"] = remaining[0] if remaining else None
    save_full_config(full_config)


def make_profile_key(label: str) -> str:
    """Turn a human label into a safe dict key."""
    import re
    key = label.lower().strip()
    key = re.sub(r"[^a-z0-9]+", "_", key)
    key = key.strip("_")
    return key or "profile"


# ── Tableau Cloud (Pulse) ──────────────────────────────────────────────────────

def get_tableau_token(config=None):
    """Returns (server, auth_token, site_id) for Tableau Cloud REST API calls."""
    if config is None:
        config = load_config()
    tc = config["tableau"]
    auth = TSC.PersonalAccessTokenAuth(tc["pat_name"], tc["pat_secret"], site_id=tc["site_name"])
    server = TSC.Server(tc["server_url"], use_server_version=True)
    server.auth.sign_in(auth)
    return server, server.auth_token, server.site_id


def tableau_headers(auth_token):
    return {
        "x-tableau-auth": auth_token,
        "Accept": "application/json",
        "Content-Type": "application/json",
    }


def tableau_pulse_headers(auth_token):
    return {
        "x-tableau-auth": auth_token,
        "Content-Type": "application/vnd.tableau.metricqueryservice.v1.CreateDefinitionRequest+json",
        "Accept": "application/json",
    }


# ── Validation ────────────────────────────────────────────────────────────────

def validate_all():
    """Test the active profile's Tableau Cloud + Pulse connection."""
    config = load_config()
    tc = config["tableau"]
    results = {}

    print("\nPulse Builder — Connection Validation")
    print("=" * 50)

    try:
        server, auth_token, site_id = get_tableau_token(config)
        base = tc["server_url"].rstrip("/")
        r = requests.get(
            f"{base}/api/-/pulse/definitions?page_size=1",
            headers=tableau_headers(auth_token),
        )
        r.raise_for_status()
        server.auth.sign_out()
        print(f"  Tableau Cloud (PAT):   OK  — site: {tc['site_name']}")
        print(f"  Tableau Pulse API:     OK  — {r.status_code}")
        results["tableau"] = True
    except Exception as e:
        print(f"  Tableau Cloud:         FAIL — {e}")
        results["tableau"] = False

    print("=" * 50)
    all_ok = all(results.values())
    print(f"  Overall: {'ALL SYSTEMS GO' if all_ok else 'ISSUES FOUND — see above'}\n")
    return all_ok


if __name__ == "__main__":
    validate_all()
