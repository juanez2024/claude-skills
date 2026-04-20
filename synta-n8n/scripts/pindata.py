#!/usr/bin/env python3
"""Set or clear pinData on a remote workflow.

pinData is stored on the workflow itself. We fetch, update, and PUT back.
Format: {"<node name>": [[{"json": {...item1}}, {"json": {...item2}}]]}

Usage:
  pindata.py --id <wf-id> --list
  pindata.py --id <wf-id> --set <node-name> --data path.json
  pindata.py --id <wf-id> --clear <node-name>
  pindata.py --id <wf-id> --clear-all
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, UTC
from pathlib import Path

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, save_json, cli_err, cli_ok

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}


def _normalize_items(data: list | dict) -> list:
    """n8n pinData wants [[{"json": item}, {"json": item}]]."""
    if isinstance(data, dict):
        data = [data]
    if not isinstance(data, list):
        raise ValueError("pindata payload must be list or dict")
    wrapped = []
    for item in data:
        if isinstance(item, dict) and "json" in item and len(item) == 1:
            wrapped.append(item)
        else:
            wrapped.append({"json": item})
    return [wrapped]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--set", dest="set_node", metavar="NAME")
    g.add_argument("--clear", dest="clear_node", metavar="NAME")
    g.add_argument("--clear-all", action="store_true")
    ap.add_argument("--data", help="path to JSON file with items (for --set)")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    workflow = c.get_workflow(args.id)

    if args.list:
        pin = workflow.get("pinData") or {}
        if not pin:
            print("(no pinned nodes)")
            return 0
        for k, v in pin.items():
            count = len(v[0]) if v and isinstance(v, list) and isinstance(v[0], list) else 0
            print(f"- {k}  [{count} pinned item(s)]")
        return 0

    pin = workflow.get("pinData") or {}

    if args.set_node:
        if not args.data:
            cli_err("--set requires --data <file>")
            return 2
        # sanity: node must exist
        names = {n.get("name") for n in workflow.get("nodes", [])}
        if args.set_node not in names:
            cli_err(f"node '{args.set_node}' not found in workflow")
            return 1
        data = json.loads(Path(args.data).expanduser().read_text())
        pin[args.set_node] = _normalize_items(data)
        cli_ok(f"prepared pindata for '{args.set_node}'")
    elif args.clear_node:
        if args.clear_node not in pin:
            cli_err(f"no pindata for '{args.clear_node}'")
            return 1
        pin.pop(args.clear_node)
        cli_ok(f"cleared pindata for '{args.clear_node}'")
    elif args.clear_all:
        pin = {}
        cli_ok("cleared all pindata")

    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    bak = BACKUP_DIR / f"{args.id}.{ts}.pre-pindata.bak.json"
    save_json(workflow, bak)
    workflow["pinData"] = pin
    payload = {k: v for k, v in workflow.items() if k in N8N_EDITABLE_FIELDS and v is not None}
    c.update_workflow(args.id, payload)
    cli_ok(f"pindata updated (backup {bak.name})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
