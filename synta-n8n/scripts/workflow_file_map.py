#!/usr/bin/env python3
"""Map remote workflows ↔ local JSON files.

Helps keep ~/Documents/Antigravity/N8N/*.json in sync with n8n.eliana-zaia.com.

Matching rules (in order):
1. Workflow name case-insensitive match to filename (stripped of extension).
2. Workflow id appears as a comment/field in the file (unlikely but checked).
3. Manual mapping in assets/workflow_map.json (if present): {"<wf-id>": "<relative path>"}

Usage:
  workflow_file_map.py                     # show the map
  workflow_file_map.py --pull <wf-id>      # download remote → local file (auto-named)
  workflow_file_map.py --push <path>       # upload local → remote (create or update matched)
  workflow_file_map.py --sync-status       # show drift between remote and local per flow
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, UTC
from pathlib import Path
from typing import Dict, List, Optional

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, SKILL_DIR, save_json, cli_err, cli_ok, cli_warn

LOCAL_DIR = Path("~/Documents/Antigravity/N8N").expanduser()
MAP_FILE = SKILL_DIR / "assets" / "workflow_map.json"

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}


def load_map() -> Dict[str, str]:
    if MAP_FILE.exists():
        try:
            return json.loads(MAP_FILE.read_text())
        except Exception:
            pass
    return {}


def save_map(m: Dict[str, str]) -> None:
    MAP_FILE.parent.mkdir(parents=True, exist_ok=True)
    MAP_FILE.write_text(json.dumps(m, indent=2))


def _sanitize_filename(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9 _\-\.\&]", "_", name).strip()


def find_local_match(wf: Dict) -> Optional[Path]:
    mp = load_map()
    wf_id = wf.get("id")
    if wf_id and wf_id in mp:
        p = (LOCAL_DIR / mp[wf_id]).resolve()
        if p.exists():
            return p
    name = (wf.get("name") or "").strip().lower()
    if not name:
        return None
    for p in LOCAL_DIR.glob("*.json"):
        if p.stem.lower() == name:
            return p
    return None


def pull(client: N8nClient, wf_id: str) -> Path:
    wf = client.get_workflow(wf_id)
    existing = find_local_match(wf)
    path = existing or (LOCAL_DIR / f"{_sanitize_filename(wf.get('name') or wf_id)}.json")
    LOCAL_DIR.mkdir(parents=True, exist_ok=True)
    if existing and existing.exists():
        bak = BACKUP_DIR / f"local-{existing.stem}.{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.bak.json"
        bak.write_text(existing.read_text())
    # Persist the whole remote workflow (readonly fields included — useful for diffing)
    save_json(wf, path)
    # Update map
    mp = load_map()
    mp[wf_id] = str(path.relative_to(LOCAL_DIR))
    save_map(mp)
    return path


def push(client: N8nClient, path: Path) -> Dict:
    wf = json.loads(path.read_text())
    payload = {k: v for k, v in wf.items() if k in N8N_EDITABLE_FIELDS and v is not None}
    # Try to find id — either in file (wf.id) or by name match on server
    wf_id = wf.get("id")
    mp = load_map()
    if not wf_id:
        for k, v in mp.items():
            if v == str(path.relative_to(LOCAL_DIR)):
                wf_id = k
                break
    if not wf_id:
        remotes = client.list_workflows(limit=200)
        lname = (wf.get("name") or "").strip().lower()
        for r in remotes:
            if (r.get("name") or "").strip().lower() == lname:
                wf_id = r.get("id")
                break
    if wf_id:
        # backup first
        current = client.get_workflow(wf_id)
        bak = BACKUP_DIR / f"{wf_id}.{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}.pre-push.bak.json"
        save_json(current, bak)
        updated = client.update_workflow(wf_id, payload)
        # refresh map
        mp[wf_id] = str(path.relative_to(LOCAL_DIR))
        save_map(mp)
        return {"action": "updated", "id": wf_id, "backup": str(bak)}
    created = client.create_workflow(wf)
    new_id = created.get("id")
    if new_id:
        mp[new_id] = str(path.relative_to(LOCAL_DIR))
        save_map(mp)
    return {"action": "created", "id": new_id}


def sync_status(client: N8nClient) -> List[Dict]:
    remotes = client.list_workflows(limit=200)
    locals_by_name = {p.stem.lower(): p for p in LOCAL_DIR.glob("*.json")} if LOCAL_DIR.exists() else {}
    rows: List[Dict] = []
    remote_names_lower = set()
    for r in remotes:
        name = r.get("name") or ""
        remote_names_lower.add(name.lower())
        local = find_local_match(r)
        if not local:
            rows.append({"name": name, "id": r.get("id"), "status": "remote_only"})
            continue
        remote_str = json.dumps(client.get_workflow(r["id"]), sort_keys=True)
        local_str = json.dumps(json.loads(local.read_text()), sort_keys=True)
        rows.append({
            "name": name,
            "id": r.get("id"),
            "local": str(local),
            "status": "in_sync" if remote_str == local_str else "drift",
        })
    for stem_lower, path in locals_by_name.items():
        if stem_lower not in remote_names_lower:
            rows.append({"name": path.stem, "local": str(path), "status": "local_only"})
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--pull", metavar="WF_ID")
    g.add_argument("--push", metavar="PATH")
    g.add_argument("--sync-status", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.pull:
        p = pull(c, args.pull)
        cli_ok(f"pulled → {p}")
        return 0

    if args.push:
        res = push(c, Path(args.push).expanduser())
        cli_ok(json.dumps(res, indent=2))
        return 0

    if args.sync_status:
        rows = sync_status(c)
        if args.json:
            print(json.dumps(rows, indent=2, ensure_ascii=False))
        else:
            for r in rows:
                status = r["status"]
                name = r.get("name", "?")
                print(f"{status:<12} {name}")
        return 0

    # default: just show the map
    mp = load_map()
    if not mp:
        print("(empty map — use --pull <id> or --sync-status to populate)")
        return 0
    for k, v in mp.items():
        print(f"{k}  ->  {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
