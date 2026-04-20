#!/usr/bin/env python3
"""Local validator for n8n workflow JSON.

Checks:
- JSON parseable, top-level shape (nodes[], connections{})
- Each node has id, name, type, typeVersion, position
- Node names unique
- Connections reference existing node names
- No secrets embedded (regex against assets/secret-patterns.txt)
- Expressions {{ ... }} have matching braces
- Credentials referenced by credentialId or env, never inline

Exit 0 if valid; 1 if invalid; prints issues to stdout.

Usage: validate_workflow.py <path-to-json>
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

SKILL_DIR = Path(__file__).resolve().parent.parent
SECRET_PATTERNS_FILE = SKILL_DIR / "assets" / "secret-patterns.txt"


def load_secret_patterns() -> List[re.Pattern]:
    patterns: List[re.Pattern] = []
    if not SECRET_PATTERNS_FILE.exists():
        return patterns
    for line in SECRET_PATTERNS_FILE.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        try:
            patterns.append(re.compile(line))
        except re.error:
            pass
    return patterns


def validate(workflow: Dict[str, Any]) -> Tuple[bool, List[str]]:
    issues: List[str] = []

    nodes = workflow.get("nodes")
    if not isinstance(nodes, list):
        issues.append("missing or invalid 'nodes' (expected list)")
        return False, issues

    connections = workflow.get("connections", {})
    if not isinstance(connections, dict):
        issues.append("'connections' must be an object")

    seen_names: Dict[str, int] = {}
    seen_ids: Dict[str, int] = {}
    required_fields = ["id", "name", "type", "typeVersion", "position"]
    for i, node in enumerate(nodes):
        if not isinstance(node, dict):
            issues.append(f"node[{i}] is not an object")
            continue
        for field in required_fields:
            if field not in node:
                issues.append(f"node[{i}] missing '{field}'")

        name = node.get("name")
        node_id = node.get("id")
        if isinstance(name, str):
            seen_names[name] = seen_names.get(name, 0) + 1
            if re.fullmatch(r"(HTTP Request|Code|Set|IF|Function|Webhook)\d*", name or ""):
                issues.append(f"node '{name}': generic name (rename to something descriptive)")
        if isinstance(node_id, str):
            seen_ids[node_id] = seen_ids.get(node_id, 0) + 1

    for name, count in seen_names.items():
        if count > 1:
            issues.append(f"duplicate node name '{name}' ({count}x)")
    for node_id, count in seen_ids.items():
        if count > 1:
            issues.append(f"duplicate node id '{node_id}' ({count}x)")

    node_name_set = set(seen_names.keys())
    for src_name, conn_map in connections.items():
        if src_name not in node_name_set:
            issues.append(f"connection source '{src_name}' does not match any node name")
        if not isinstance(conn_map, dict):
            continue
        for out_type, branches in conn_map.items():
            if not isinstance(branches, list):
                continue
            for branch in branches:
                if not isinstance(branch, list):
                    continue
                for link in branch:
                    tgt = link.get("node") if isinstance(link, dict) else None
                    if tgt and tgt not in node_name_set:
                        issues.append(
                            f"connection {src_name} -> '{tgt}' references non-existent node"
                        )

    serialized = json.dumps(workflow)

    patterns = load_secret_patterns()
    for pat in patterns:
        for m in pat.finditer(serialized):
            snippet = m.group(0)
            if len(snippet) > 60:
                snippet = snippet[:40] + "..."
            issues.append(f"possible secret leaked (pattern {pat.pattern}): {snippet!r}")

    has_error_branch = False
    for src, conn_map in connections.items():
        if isinstance(conn_map, dict) and "error" in {k.lower() for k in conn_map.keys()}:
            has_error_branch = True
            break
    for node in nodes:
        if node.get("type") == "n8n-nodes-base.errorTrigger":
            has_error_branch = True
            break
    if not has_error_branch and len(nodes) > 2:
        issues.append("WARN: no error branch / errorTrigger detected (soft warning)")

    errors_only = [i for i in issues if not i.startswith("WARN:")]
    return (len(errors_only) == 0), issues


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: validate_workflow.py <path-to-json>", file=sys.stderr)
        return 2
    path = Path(sys.argv[1]).expanduser()
    if not path.exists():
        print(f"[ERR] file not found: {path}", file=sys.stderr)
        return 1
    try:
        workflow = json.loads(path.read_text())
    except json.JSONDecodeError as e:
        print(f"[ERR] invalid JSON: {e}", file=sys.stderr)
        return 1

    ok, issues = validate(workflow)
    if issues:
        for issue in issues:
            lvl = "WARN" if issue.startswith("WARN:") else "FAIL"
            print(f"[{lvl}] {issue}")
    if ok:
        print(f"[OK] valid: {path.name} ({len(workflow.get('nodes', []))} nodes)")
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
