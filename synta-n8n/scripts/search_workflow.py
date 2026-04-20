#!/usr/bin/env python3
"""AST-style search inside a workflow JSON.

Find nodes by type, parameter regex, credential use, env-var use, LLM model, etc.
Works on local file OR a remote workflow id.

Examples:
  # All LLM nodes in a local flow
  search_workflow.py <path> --type-contains langchain

  # Nodes that read from $env in any parameter
  search_workflow.py <path> --expr-contains '\\$env\\.'

  # Nodes using a specific credential type
  search_workflow.py <path> --credential-type anthropicApi

  # All nodes using a model
  search_workflow.py --id <wf-id> --model-contains claude

  # Any node with a specific URL
  search_workflow.py <path> --param-regex 'url=https://api\\.openai'
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

from n8n_api import N8nClient, ConfigError, cli_err


def _flatten_params(prefix: str, obj: Any, out: List[str]) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            _flatten_params(f"{prefix}.{k}" if prefix else k, v, out)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _flatten_params(f"{prefix}[{i}]", v, out)
    else:
        out.append(f"{prefix}={obj}")


def _node_matches(node: Dict[str, Any], args: argparse.Namespace) -> Dict[str, Any] | None:
    name = node.get("name", "")
    ntype = node.get("type", "")
    tver = node.get("typeVersion")
    disabled = bool(node.get("disabled"))
    params = node.get("parameters", {}) or {}
    creds = node.get("credentials", {}) or {}

    if args.name_contains and args.name_contains.lower() not in name.lower():
        return None
    if args.type_contains and args.type_contains.lower() not in ntype.lower():
        return None
    if args.credential_type and args.credential_type not in creds:
        return None
    if args.disabled_only and not disabled:
        return None
    if args.enabled_only and disabled:
        return None

    param_strs: List[str] = []
    _flatten_params("", params, param_strs)

    if args.param_regex:
        pat = re.compile(args.param_regex)
        if not any(pat.search(s) for s in param_strs):
            return None

    if args.expr_contains:
        needle = args.expr_contains
        found = False
        for s in param_strs:
            if re.search(needle, s):
                found = True
                break
        if not found:
            return None

    if args.model_contains:
        needle = args.model_contains.lower()
        model_found = False
        for s in param_strs:
            if ".model=" in s.lower() or s.lower().startswith("model="):
                if needle in s.lower():
                    model_found = True
                    break
        if not model_found:
            return None

    match = {
        "name": name,
        "type": ntype,
        "typeVersion": tver,
        "disabled": disabled,
        "credentials": sorted(creds.keys()),
    }
    if args.show_params:
        match["parameters_summary"] = param_strs[:20]
    return match


def search(workflow: Dict[str, Any], args: argparse.Namespace) -> List[Dict[str, Any]]:
    results = []
    for node in workflow.get("nodes", []):
        m = _node_matches(node, args)
        if m:
            results.append(m)
    return results


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    src = ap.add_argument_group("source")
    src.add_argument("path", nargs="?", help="path to workflow JSON")
    src.add_argument("--id", default=None, help="remote workflow id")

    flt = ap.add_argument_group("filters")
    flt.add_argument("--name-contains", default=None)
    flt.add_argument("--type-contains", default=None)
    flt.add_argument("--param-regex", default=None)
    flt.add_argument("--expr-contains", default=None, help="regex over flattened param strings")
    flt.add_argument("--credential-type", default=None)
    flt.add_argument("--model-contains", default=None)
    flt.add_argument("--disabled-only", action="store_true")
    flt.add_argument("--enabled-only", action="store_true")

    ap.add_argument("--show-params", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.id:
        try:
            c = N8nClient()
        except ConfigError as e:
            cli_err(str(e))
            return 2
        workflow = c.get_workflow(args.id)
    elif args.path:
        workflow = json.loads(Path(args.path).expanduser().read_text())
    else:
        cli_err("either <path> or --id required")
        return 2

    results = search(workflow, args)
    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        if not results:
            print("(no matches)")
            return 0
        for r in results:
            creds = f" creds={','.join(r['credentials'])}" if r["credentials"] else ""
            dis = " [disabled]" if r["disabled"] else ""
            print(f"- {r['name']}  ({r['type']} v{r['typeVersion']}){creds}{dis}")
        print(f"\n{len(results)} match(es)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
