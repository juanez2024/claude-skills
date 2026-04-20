#!/usr/bin/env python3
"""Deploy a workflow to the configured n8n instance.

Create (POST) if --id not provided, otherwise full update (PUT) after backup.

Usage:
  deploy_workflow.py <path-to-json> [--id ID] [--activate] [--force]

Guarantees:
- Runs local validation before any network call.
- If updating: fetches current workflow first, stores to backups/<id>.<ts>.bak.json.
- --force skips the "confirm update" interactive prompt (intended for Claude).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, UTC
from pathlib import Path

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, save_json, load_json, cli_err, cli_ok, cli_warn
from validate_workflow import validate

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}


def _strip_for_put(wf: dict) -> dict:
    """n8n API rejects unknown/readonly fields on PUT. Keep only editable ones."""
    return {k: v for k, v in wf.items() if k in N8N_EDITABLE_FIELDS and v is not None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", help="path to workflow JSON")
    ap.add_argument("--id", default=None, help="workflow ID (update instead of create)")
    ap.add_argument("--activate", action="store_true", help="activate after deploy")
    ap.add_argument("--force", action="store_true", help="skip confirmation prompts")
    args = ap.parse_args()

    path = Path(args.path).expanduser()
    if not path.exists():
        cli_err(f"file not found: {path}")
        return 1

    try:
        wf = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        cli_err(f"invalid JSON: {e}")
        return 1

    ok, issues = validate(wf)
    hard_issues = [i for i in issues if not i.startswith("WARN:")]
    if not ok or hard_issues:
        cli_err("validation failed:")
        for i in issues:
            print(f"  - {i}", file=sys.stderr)
        return 1
    for i in issues:
        if i.startswith("WARN:"):
            cli_warn(i)

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.id:
        try:
            current = c.get_workflow(args.id)
        except Exception as e:
            cli_err(f"could not fetch existing workflow {args.id}: {e}")
            return 1
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_path = BACKUP_DIR / f"{args.id}.{ts}.bak.json"
        save_json(current, backup_path)
        cli_ok(f"backup saved: {backup_path}")

        if not args.force:
            confirm = input(f"Update workflow '{current.get('name')}' (id={args.id})? [y/N]: ").strip().lower()
            if confirm != "y":
                cli_err("aborted by user")
                return 3

        payload = _strip_for_put(wf)
        updated = c.update_workflow(args.id, payload)
        cli_ok(f"updated: id={updated.get('id')} name={updated.get('name')}")
        if args.activate and not updated.get("active"):
            c.activate_workflow(args.id)
            cli_ok("activated")
    else:
        created = c.create_workflow(wf)
        new_id = created.get("id")
        cli_ok(f"created: id={new_id} name={created.get('name')}")
        if args.activate and new_id:
            c.activate_workflow(new_id)
            cli_ok("activated")
        print(new_id)

    return 0


if __name__ == "__main__":
    sys.exit(main())
