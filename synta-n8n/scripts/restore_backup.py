#!/usr/bin/env python3
"""Restore a workflow to a previous backup.

Usage:
  restore_backup.py --id <workflow-id> [--backup <path>] [--force]

If --backup omitted: picks the most recent backup for that id.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, load_json, cli_err, cli_ok

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}


def latest_backup(workflow_id: str) -> Path | None:
    candidates = sorted(BACKUP_DIR.glob(f"{workflow_id}.*.bak.json"))
    return candidates[-1] if candidates else None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    ap.add_argument("--backup", default=None)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if args.backup:
        bak = Path(args.backup).expanduser()
    else:
        bak = latest_backup(args.id)
        if not bak:
            cli_err(f"no backup found for id={args.id} in {BACKUP_DIR}")
            return 1

    wf = load_json(bak)
    payload = {k: v for k, v in wf.items() if k in N8N_EDITABLE_FIELDS and v is not None}

    if not args.force:
        confirm = input(f"Restore workflow {args.id} from {bak.name}? [y/N]: ").strip().lower()
        if confirm != "y":
            cli_err("aborted")
            return 3

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    updated = c.update_workflow(args.id, payload)
    cli_ok(f"restored: id={updated.get('id')} name={updated.get('name')} from {bak.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
