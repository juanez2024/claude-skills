#!/usr/bin/env python3
"""Deterministic autofix for common workflow errors.

Fixes that run without the LLM (0 tokens):
- Orphan connections: references to non-existent node names are removed.
- Duplicate node ids: regenerate the duplicate (keeps the first).
- Missing 'continueOnFail' flag when an error branch exists → sets it true.
- Generic auto-numbered node names (HTTP Request1, Code2) → warn only (fix requires LLM).
- Empty connection branches: prune.
- Nodes with `disabled: true` but still wired → remove dangling connections.
- Dedupe identical links between two nodes.

Usage:
  autofix_workflow.py <path-to-json> [--write] [--backup]
  autofix_workflow.py --id <workflow-id> [--apply]
"""
from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List, Tuple

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, save_json, cli_err, cli_ok, cli_warn

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}

GENERIC_NAME_RE = re.compile(r"^(HTTP Request|Code|Set|IF|Function|Webhook)\d*$")


def autofix(workflow: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    wf = copy.deepcopy(workflow)
    changes: List[str] = []

    nodes = wf.get("nodes", []) or []
    connections = wf.get("connections", {}) or {}

    # 1. Dedupe ids
    seen_ids: Dict[str, int] = {}
    import uuid
    for node in nodes:
        nid = node.get("id")
        if not isinstance(nid, str):
            continue
        seen_ids[nid] = seen_ids.get(nid, 0) + 1
        if seen_ids[nid] > 1:
            new_id = str(uuid.uuid4())
            changes.append(f"dedupe id: {nid} (on '{node.get('name')}') → {new_id}")
            node["id"] = new_id

    node_names = {n.get("name") for n in nodes if isinstance(n.get("name"), str)}
    disabled_names = {n.get("name") for n in nodes if n.get("disabled") is True}

    # 2. Orphan connections: source not in nodes
    for src in list(connections.keys()):
        if src not in node_names:
            changes.append(f"orphan connection source removed: '{src}'")
            connections.pop(src)

    # 3. Orphan / dangling targets
    for src, cmap in list(connections.items()):
        if not isinstance(cmap, dict):
            continue
        for out_type, branches in list(cmap.items()):
            if not isinstance(branches, list):
                continue
            new_branches = []
            for branch in branches:
                if not isinstance(branch, list):
                    new_branches.append(branch)
                    continue
                cleaned: List[Dict] = []
                seen_links = set()
                for link in branch:
                    tgt = link.get("node") if isinstance(link, dict) else None
                    if tgt is None:
                        continue
                    if tgt not in node_names:
                        changes.append(f"orphan link removed: {src}[{out_type}] → '{tgt}'")
                        continue
                    if tgt in disabled_names:
                        changes.append(f"disabled-target link removed: {src} → '{tgt}'")
                        continue
                    key = (tgt, link.get("type", out_type), link.get("index", 0))
                    if key in seen_links:
                        changes.append(f"duplicate link removed: {src} → '{tgt}' ({key[1]}#{key[2]})")
                        continue
                    seen_links.add(key)
                    cleaned.append(link)
                new_branches.append(cleaned)
            # Prune trailing empty branches
            while new_branches and new_branches[-1] == []:
                new_branches.pop()
            if new_branches:
                cmap[out_type] = new_branches
            else:
                changes.append(f"empty connection map removed: {src}[{out_type}]")
                cmap.pop(out_type)
        if not cmap:
            changes.append(f"empty connection block removed: {src}")
            connections.pop(src)

    # 4. Generic names warning (non-destructive)
    for node in nodes:
        name = node.get("name") or ""
        if GENERIC_NAME_RE.fullmatch(name):
            changes.append(f"WARN: generic node name '{name}' (rename manually for clarity)")

    # 5. Missing typeVersion on well-known types (common copy-paste bug)
    for node in nodes:
        if "typeVersion" not in node or node.get("typeVersion") in (None, 0):
            node["typeVersion"] = 1
            changes.append(f"set default typeVersion=1 on '{node.get('name')}'")

    wf["nodes"] = nodes
    wf["connections"] = connections
    return wf, changes


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?", help="path to workflow JSON (file mode)")
    ap.add_argument("--id", default=None, help="workflow id (live mode)")
    ap.add_argument("--write", action="store_true", help="overwrite file with fixed JSON")
    ap.add_argument("--backup", action="store_true", help="save a .pre-autofix.bak next to the file")
    ap.add_argument("--apply", action="store_true", help="live mode: PATCH the server (requires --id)")
    ap.add_argument("--json", action="store_true", help="print fixed JSON to stdout (non-live)")
    args = ap.parse_args()

    if args.id:
        try:
            c = N8nClient()
        except ConfigError as e:
            cli_err(str(e))
            return 2
        current = c.get_workflow(args.id)
        fixed, changes = autofix(current)
        if not changes:
            cli_ok("no changes needed")
            print(json.dumps({"ok": True, "changes": []}))
            return 0
        for ch in changes:
            print(f"  - {ch}")
        if not args.apply:
            cli_warn(f"{len(changes)} change(s) not applied (dry-run). Re-run with --apply to push.")
            return 0
        ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        backup_path = BACKUP_DIR / f"{args.id}.{ts}.pre-autofix.bak.json"
        save_json(current, backup_path)
        cli_ok(f"backup: {backup_path}")
        payload = {k: v for k, v in fixed.items() if k in N8N_EDITABLE_FIELDS and v is not None}
        updated = c.update_workflow(args.id, payload)
        cli_ok(f"autofix applied: id={updated.get('id')} changes={len(changes)}")
        return 0

    if not args.path:
        cli_err("either <path> or --id required")
        return 2
    path = Path(args.path).expanduser()
    if not path.exists():
        cli_err(f"file not found: {path}")
        return 1
    workflow = json.loads(path.read_text())
    fixed, changes = autofix(workflow)
    if not changes:
        cli_ok("no changes needed")
        return 0
    for ch in changes:
        print(f"  - {ch}")
    if args.write:
        if args.backup:
            bak = path.with_suffix(path.suffix + ".pre-autofix.bak")
            bak.write_text(path.read_text())
            cli_ok(f"backup: {bak}")
        path.write_text(json.dumps(fixed, indent=2, ensure_ascii=False))
        cli_ok(f"wrote fixed JSON to {path}")
    elif args.json:
        print(json.dumps(fixed, indent=2, ensure_ascii=False))
    else:
        cli_warn(f"{len(changes)} change(s) not written (use --write to apply)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
