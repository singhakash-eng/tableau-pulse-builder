"""
Delete all Pulse assets for a company from Tableau Cloud.

Deletes:
  - Pulse metric definitions whose name starts with '{Company} - '
  - Groups whose name starts with '{Company} |'
  - Projects whose name starts with '{Company} |' (this cascades: datasources
    and any workbooks under the project are removed as part of the project delete)

Usage:
    python3 delete_demo.py "Meta"
    python3 delete_demo.py "Meta" --yes            # skip confirmation
    python3 delete_demo.py "Meta" --local          # also delete local demo folders
    python3 delete_demo.py --list                  # show everything grouped by company prefix
"""

from __future__ import annotations

import argparse
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
import tableauserverclient as TSC

sys.path.insert(0, str(Path(__file__).resolve().parent))
from connections import (
    get_tableau_token,
    load_config,
    tableau_headers,
)

TS_NS = {"t": "http://tableau.com/api"}
DEMOS_DIR = Path(__file__).resolve().parent / "demos"


# ── Discovery ─────────────────────────────────────────────────────────────────

def list_projects(server, prefix: str) -> list:
    """Projects whose name starts with '{prefix} |'."""
    matches = []
    marker = f"{prefix} |"
    for p in TSC.Pager(server.projects):
        if p.name.startswith(marker):
            matches.append(p)
    return matches


def list_groups(base: str, token: str, site_id: str, prefix: str) -> list[dict]:
    """Groups whose name starts with '{prefix} |'."""
    marker = f"{prefix} |"
    r = requests.get(
        f"{base}/api/3.19/sites/{site_id}/groups?pageSize=1000",
        headers={"x-tableau-auth": token, "Accept": "application/xml"},
    )
    if r.status_code != 200:
        return []
    root = ET.fromstring(r.text)
    out = []
    groups = root.findall(".//t:group", TS_NS) or root.findall(".//group")
    for g in groups:
        name = g.attrib.get("name", "")
        gid = g.attrib.get("id")
        if name.startswith(marker) and gid:
            out.append({"id": gid, "name": name})
    return out


def list_pulse_definitions(base: str, token: str, prefix: str) -> list[dict]:
    """Pulse definitions whose name starts with '{prefix} - '."""
    marker = f"{prefix} - "
    out = []
    next_token = None
    while True:
        url = f"{base}/api/-/pulse/definitions?page_size=100"
        if next_token:
            url += f"&page_token={next_token}"
        r = requests.get(url, headers=tableau_headers(token))
        if r.status_code != 200:
            break
        body = r.json()
        for d in body.get("definitions", []):
            meta = d.get("metadata", {})
            name = meta.get("name", "")
            def_id = meta.get("id")
            if name.startswith(marker) and def_id:
                out.append({"id": def_id, "name": name})
        next_token = body.get("next_page_token")
        if not next_token:
            break
    return out


def list_all_grouped(server, base: str, token: str, site_id: str) -> dict[str, dict]:
    """Return {company_prefix: {projects, groups, definitions}} for everything on the site
    that follows the Pulse Builder naming convention."""
    grouped: dict[str, dict] = {}

    for p in TSC.Pager(server.projects):
        if " |" in p.name:
            prefix = p.name.split(" |", 1)[0].strip()
            grouped.setdefault(prefix, {"projects": [], "groups": [], "definitions": []})
            grouped[prefix]["projects"].append(p)

    r = requests.get(
        f"{base}/api/3.19/sites/{site_id}/groups?pageSize=1000",
        headers={"x-tableau-auth": token, "Accept": "application/xml"},
    )
    if r.status_code == 200:
        root = ET.fromstring(r.text)
        for g in (root.findall(".//t:group", TS_NS) or root.findall(".//group")):
            name = g.attrib.get("name", "")
            if " |" in name:
                prefix = name.split(" |", 1)[0].strip()
                grouped.setdefault(prefix, {"projects": [], "groups": [], "definitions": []})
                grouped[prefix]["groups"].append({"id": g.attrib["id"], "name": name})

    next_token = None
    while True:
        url = f"{base}/api/-/pulse/definitions?page_size=100"
        if next_token:
            url += f"&page_token={next_token}"
        r = requests.get(url, headers=tableau_headers(token))
        if r.status_code != 200:
            break
        body = r.json()
        for d in body.get("definitions", []):
            meta = d.get("metadata", {})
            name = meta.get("name", "")
            if " - " in name:
                prefix = name.split(" - ", 1)[0].strip()
                grouped.setdefault(prefix, {"projects": [], "groups": [], "definitions": []})
                grouped[prefix]["definitions"].append({"id": meta["id"], "name": name})
        next_token = body.get("next_page_token")
        if not next_token:
            break

    return grouped


# ── Deletion ──────────────────────────────────────────────────────────────────

def delete_definition(base: str, token: str, def_id: str) -> int:
    r = requests.delete(
        f"{base}/api/-/pulse/definitions/{def_id}",
        headers={"x-tableau-auth": token, "Accept": "application/json"},
    )
    return r.status_code


def delete_group(base: str, token: str, site_id: str, group_id: str) -> int:
    r = requests.delete(
        f"{base}/api/3.19/sites/{site_id}/groups/{group_id}",
        headers={"x-tableau-auth": token},
    )
    return r.status_code


def find_local_demo_dirs(company: str) -> list[Path]:
    """Local demos/{slug}/ folders whose slug starts with a normalized company prefix."""
    if not DEMOS_DIR.exists():
        return []
    prefix = company.lower().replace(" ", "_").replace("&", "and")
    prefix = "".join(ch if ch.isalnum() or ch == "_" else "_" for ch in prefix).strip("_")
    hits = []
    for child in DEMOS_DIR.iterdir():
        if child.is_dir() and child.name.startswith(prefix):
            hits.append(child)
    return hits


# ── CLI ───────────────────────────────────────────────────────────────────────

def cmd_list(config):
    server, token, site_id = get_tableau_token(config)
    try:
        base = config["tableau"]["server_url"].rstrip("/")
        grouped = list_all_grouped(server, base, token, site_id)
        if not grouped:
            print("  No demo assets found on this site (nothing matches the naming convention).")
            return
        print()
        print(f"  {'Company':30s}  {'Projects':>10s}  {'Groups':>10s}  {'Definitions':>12s}")
        print(f"  {'-' * 30}  {'-' * 10}  {'-' * 10}  {'-' * 12}")
        for prefix in sorted(grouped.keys()):
            g = grouped[prefix]
            print(f"  {prefix:30s}  {len(g['projects']):>10d}  {len(g['groups']):>10d}  {len(g['definitions']):>12d}")
        print()
    finally:
        server.auth.sign_out()


def cmd_delete(config, company: str, yes: bool, include_local: bool):
    server, token, site_id = get_tableau_token(config)
    try:
        base = config["tableau"]["server_url"].rstrip("/")

        print(f"\n  Discovering assets for company: {company!r} …")
        projects = list_projects(server, company)
        groups = list_groups(base, token, site_id, company)
        definitions = list_pulse_definitions(base, token, company)
        local_dirs = find_local_demo_dirs(company) if include_local else []

        total = len(projects) + len(groups) + len(definitions) + len(local_dirs)
        if total == 0:
            print(f"  Nothing matched. No projects, groups, or definitions start with {company!r}.")
            return

        print()
        if definitions:
            print(f"  Pulse definitions ({len(definitions)}):")
            for d in definitions:
                print(f"    - {d['name']}   ({d['id']})")
        if groups:
            print(f"  Groups ({len(groups)}):")
            for g in groups:
                print(f"    - {g['name']}   ({g['id']})")
        if projects:
            print(f"  Projects ({len(projects)}):  (project delete cascades to datasources inside)")
            for p in projects:
                print(f"    - {p.name}   ({p.id})")
        if local_dirs:
            print(f"  Local demo folders ({len(local_dirs)}):")
            for d in local_dirs:
                print(f"    - {d}")
        print()

        if not yes:
            confirm = input(f"  Delete all {total} of the above? [y/N]: ").strip().lower()
            if confirm not in ("y", "yes"):
                print("  Cancelled — nothing deleted.")
                return

        # Order: definitions → groups → projects → local. Definitions first so
        # subscriptions unwind cleanly before the group they follow disappears.
        errors = 0
        for d in definitions:
            code = delete_definition(base, token, d["id"])
            ok = 200 <= code < 300
            print(f"  {'OK ' if ok else 'ERR'}  definition  {d['name']}  ({code})")
            errors += 0 if ok else 1
        for g in groups:
            code = delete_group(base, token, site_id, g["id"])
            ok = 200 <= code < 300
            print(f"  {'OK ' if ok else 'ERR'}  group       {g['name']}  ({code})")
            errors += 0 if ok else 1
        for p in projects:
            try:
                server.projects.delete(p.id)
                print(f"  OK   project     {p.name}")
            except Exception as e:
                print(f"  ERR  project     {p.name}  ({e})")
                errors += 1
        for d in local_dirs:
            try:
                shutil.rmtree(d)
                print(f"  OK   local dir   {d}")
            except Exception as e:
                print(f"  ERR  local dir   {d}  ({e})")
                errors += 1

        print()
        if errors:
            print(f"  Done with {errors} error(s).")
        else:
            print(f"  Done — all {total} asset(s) deleted for {company!r}.")
    finally:
        server.auth.sign_out()


def main():
    parser = argparse.ArgumentParser(description="Delete all Pulse assets for a company.")
    parser.add_argument("company", nargs="?", help="Company name (e.g. 'Meta'). Case-sensitive prefix match.")
    parser.add_argument("--list", action="store_true", help="List every company prefix found on the site and exit.")
    parser.add_argument("--yes", "-y", action="store_true", help="Skip the confirmation prompt.")
    parser.add_argument("--local", action="store_true", help="Also delete matching local demos/ folders.")
    args = parser.parse_args()

    config = load_config()

    if args.list:
        cmd_list(config)
        return

    if not args.company:
        parser.error("company name is required (or pass --list)")

    cmd_delete(config, args.company, args.yes, args.local)


if __name__ == "__main__":
    main()
