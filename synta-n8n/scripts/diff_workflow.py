#!/usr/bin/env python3
"""Apply a partial update to a workflow via declarative ops.

Avoids re-sending the entire workflow JSON for small edits. Fetches the live
workflow, applies ops locally, validates, and PUTs back.

Supported ops (YAML/JSON):
  - op: add_node
    node: {full node object}
  - op: remove_node
    name: "Node Name"
  - op: rename_node
    from: "Old Name"
    to: "New Name"
  - op: update_node_parameters
    name: "Node Name"
    parameters: {partial merge into parameters}
  - op: replace_node_parameters
    name: "Node Name"
    parameters: {full replacement}
  - op: set_node_field
    name: "Node Name"
    field: "notes"        # or any top-level field
    value: "..."
  - op: add_connection
    source: "Node A"
    target: "Node B"
    source_output: "main"  # default
    output_index: 0
    input_index: 0
  - op: remove_connection
    source: "Node A"
    target: "Node B"
  - op: set_settings
    settings: {merged into workflow.settings}
  - op: rename_workflow
    name: "New Name"

Usage:
  diff_workflow.py --id <workflow-id> --ops <path-to-ops.json> [--force]
  diff_workflow.py --id <workflow-id> --op-json '<inline-op-json>' [--force]
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from datetime import datetime, UTC
from pathlib import Path
from typing import Any, Dict, List

from n8n_api import N8nClient, ConfigError, BACKUP_DIR, save_json, cli_err, cli_ok
from validate_workflow import validate

N8N_EDITABLE_FIELDS = {"name", "nodes", "connections", "settings", "staticData", "pinData"}


def _find_node(wf: Dict, name: str) -> Dict | None:
    for n in wf.get("nodes", []):
        if n.get("name") == name:
            return n
    return None


def _apply_op(wf: Dict, op: Dict) -> None:
    kind = op.get("op")
    if kind == "add_node":
        node = op["node"]
        if _find_node(wf, node["name"]):
            raise ValueError(f"node '{node['name']}' already exists")
        wf.setdefault("nodes", []).append(node)
    elif kind == "remove_node":
        name = op["name"]
        wf["nodes"] = [n for n in wf.get("nodes", []) if n.get("name") != name]
        conns = wf.get("connections", {}) or {}
        conns.pop(name, None)
        for src, cmap in list(conns.items()):
            for out_type, branches in list(cmap.items()):
                new_branches = []
                for branch in branches:
                    new_branch = [link for link in branch if link.get("node") != name]
                    new_branches.append(new_branch)
                cmap[out_type] = new_branches
    elif kind == "rename_node":
        old, new = op["from"], op["to"]
        node = _find_node(wf, old)
        if not node:
            raise ValueError(f"node '{old}' not found")
        if _find_node(wf, new):
            raise ValueError(f"node '{new}' already exists")
        node["name"] = new
        conns = wf.get("connections", {}) or {}
        if old in conns:
            conns[new] = conns.pop(old)
        for src, cmap in conns.items():
            for out_type, branches in cmap.items():
                for branch in branches:
                    for link in branch:
                        if link.get("node") == old:
                            link["node"] = new
    elif kind == "update_node_parameters":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        params = node.setdefault("parameters", {})
        params.update(op["parameters"] or {})
    elif kind == "replace_node_parameters":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        node["parameters"] = op["parameters"] or {}
    elif kind == "set_node_field":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        node[op["field"]] = op["value"]
    elif kind == "add_connection":
        src = op["source"]
        tgt = op["target"]
        out_type = op.get("source_output", "main")
        out_idx = int(op.get("output_index", 0))
        in_idx = int(op.get("input_index", 0))
        conns = wf.setdefault("connections", {})
        src_map = conns.setdefault(src, {})
        branches = src_map.setdefault(out_type, [])
        while len(branches) <= out_idx:
            branches.append([])
        branches[out_idx].append({"node": tgt, "type": out_type, "index": in_idx})
    elif kind == "remove_connection":
        src = op["source"]
        tgt = op["target"]
        conns = wf.get("connections", {}) or {}
        cmap = conns.get(src, {})
        for out_type, branches in cmap.items():
            for branch in branches:
                branch[:] = [link for link in branch if link.get("node") != tgt]
    elif kind == "set_settings":
        settings = wf.setdefault("settings", {})
        settings.update(op.get("settings", {}) or {})
    elif kind == "rename_workflow":
        wf["name"] = op["name"]
    elif kind == "disable_node":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        node["disabled"] = True
    elif kind == "enable_node":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        node["disabled"] = False
    elif kind == "move_node":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        pos = op.get("position")
        if not (isinstance(pos, list) and len(pos) == 2):
            raise ValueError("'position' must be [x, y]")
        node["position"] = [int(pos[0]), int(pos[1])]
    elif kind == "duplicate_node":
        import uuid
        src_name = op["name"]
        new_name = op["to"]
        src = _find_node(wf, src_name)
        if not src:
            raise ValueError(f"node '{src_name}' not found")
        if _find_node(wf, new_name):
            raise ValueError(f"node '{new_name}' already exists")
        new_node = copy.deepcopy(src)
        new_node["name"] = new_name
        new_node["id"] = op.get("new_id") or str(uuid.uuid4())
        if "position" in op:
            new_node["position"] = op["position"]
        else:
            x, y = src.get("position", [0, 0])
            new_node["position"] = [int(x) + 200, int(y) + 80]
        wf.setdefault("nodes", []).append(new_node)
    elif kind == "disconnect_all":
        name = op["name"]
        if not _find_node(wf, name):
            raise ValueError(f"node '{name}' not found")
        conns = wf.get("connections", {}) or {}
        conns.pop(name, None)
        for src, cmap in list(conns.items()):
            for out_type, branches in list(cmap.items()):
                for branch in branches:
                    branch[:] = [link for link in branch if link.get("node") != name]
    elif kind == "replace_credential":
        name = op["name"]
        cred_type = op["credential_type"]
        new_ref = op["new"]
        node = _find_node(wf, name)
        if not node:
            raise ValueError(f"node '{name}' not found")
        creds = node.setdefault("credentials", {})
        creds[cred_type] = new_ref
    elif kind == "set_continue_on_fail":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        value = bool(op.get("value", True))
        node["continueOnFail"] = value
        if op.get("on_error"):
            node["onError"] = op["on_error"]
    elif kind == "set_retry_on_fail":
        node = _find_node(wf, op["name"])
        if not node:
            raise ValueError(f"node '{op['name']}' not found")
        node["retryOnFail"] = bool(op.get("value", True))
        if "max_tries" in op:
            node["maxTries"] = int(op["max_tries"])
        if "wait_between_tries_ms" in op:
            node["waitBetweenTries"] = int(op["wait_between_tries_ms"])
    elif kind == "add_sticky_note":
        import uuid
        content = op.get("content", "")
        pos = op.get("position", [0, 0])
        size = op.get("size", [320, 200])
        color = int(op.get("color", 4))
        note = {
            "id": op.get("id") or str(uuid.uuid4()),
            "name": op.get("name", f"Sticky Note {len(wf.get('nodes', []))+1}"),
            "type": "n8n-nodes-base.stickyNote",
            "typeVersion": 1,
            "position": [int(pos[0]), int(pos[1])],
            "parameters": {"content": content, "height": int(size[1]), "width": int(size[0]), "color": color},
        }
        wf.setdefault("nodes", []).append(note)
    elif kind == "set_pin_data":
        node_name = op["name"]
        if not _find_node(wf, node_name):
            raise ValueError(f"node '{node_name}' not found")
        pin = wf.setdefault("pinData", {})
        pin[node_name] = op["data"]
    elif kind == "clear_pin_data":
        pin = wf.get("pinData", {}) or {}
        if op.get("name"):
            pin.pop(op["name"], None)
        else:
            wf["pinData"] = {}
    else:
        raise ValueError(f"unknown op: {kind}")


def _strip_for_put(wf: Dict) -> Dict:
    return {k: v for k, v in wf.items() if k in N8N_EDITABLE_FIELDS and v is not None}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    ap.add_argument("--ops", help="path to JSON file with list of ops")
    ap.add_argument("--op-json", help="single op as inline JSON")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    if not args.ops and not args.op_json:
        cli_err("either --ops or --op-json required")
        return 2

    if args.ops:
        ops_list = json.loads(Path(args.ops).expanduser().read_text())
        if not isinstance(ops_list, list):
            ops_list = [ops_list]
    else:
        op = json.loads(args.op_json)
        ops_list = [op] if isinstance(op, dict) else op

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    current = c.get_workflow(args.id)
    ts = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    backup_path = BACKUP_DIR / f"{args.id}.{ts}.bak.json"
    save_json(current, backup_path)
    cli_ok(f"backup saved: {backup_path}")

    modified = copy.deepcopy(current)
    for i, op in enumerate(ops_list):
        try:
            _apply_op(modified, op)
        except Exception as e:
            cli_err(f"op[{i}] ({op.get('op')}) failed: {e}")
            return 1

    ok, issues = validate(modified)
    hard = [x for x in issues if not x.startswith("WARN:")]
    if not ok or hard:
        cli_err("post-diff validation failed:")
        for x in issues:
            print(f"  - {x}", file=sys.stderr)
        return 1

    if not args.force:
        confirm = input(f"Apply {len(ops_list)} op(s) to '{current.get('name')}'? [y/N]: ").strip().lower()
        if confirm != "y":
            cli_err("aborted")
            return 3

    payload = _strip_for_put(modified)
    updated = c.update_workflow(args.id, payload)
    cli_ok(f"updated: id={updated.get('id')} ops_applied={len(ops_list)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
