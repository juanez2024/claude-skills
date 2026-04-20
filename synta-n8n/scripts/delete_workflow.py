#!/usr/bin/env python3
"""Delete a workflow with mandatory backup and confirmation.

Usage:
  delete_workflow.py --id <workflow-id> [--force]
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime, UTC

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, save_json, cli_err, cli_ok


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    try:
        current = c.get_workflow(args.id)
    except Exception as e:
        cli_err(f"workflow not found or fetch failed: {e}")
        return 1

    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup = BACKUP_DIR / f"{args.id}.{ts}.pre-delete.bak.json"
    save_json(current, backup)
    cli_ok(f"backup: {backup}")

    if not args.force:
        prompt = f"DELETE workflow '{current.get('name')}' (id={args.id})? [type DELETE]: "
        if input(prompt).strip() != "DELETE":
            cli_err("aborted")
            return 3

    c.delete_workflow(args.id)
    cli_ok(f"deleted: id={args.id} (backup at {backup.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
