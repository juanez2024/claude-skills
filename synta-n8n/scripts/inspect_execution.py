#!/usr/bin/env python3
"""Inspect an execution: status, failed node, error, node-by-node summary.

Usage:
  inspect_execution.py --id <execution-id>
  inspect_execution.py --workflow-id <id> [--last N]
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Any, Dict, List

from n8n_api import N8nClient, ConfigError, cli_err, cli_warn


def summarize(exec_detail: Dict[str, Any]) -> Dict[str, Any]:
    data = exec_detail.get("data") or {}
    result_data = data.get("resultData") or {}
    run_data = result_data.get("runData") or {}

    node_summary: List[Dict[str, Any]] = []
    for node_name, runs in run_data.items():
        if not runs:
            continue
        last = runs[-1]
        err = last.get("error") if isinstance(last, dict) else None
        main = None
        try:
            main = last.get("data", {}).get("main", [])
        except Exception:
            pass
        item_count = 0
        if isinstance(main, list) and main and isinstance(main[0], list):
            item_count = len(main[0])
        node_summary.append({
            "node": node_name,
            "error": (err or {}).get("message") if err else None,
            "items_out": item_count,
            "execution_time_ms": last.get("executionTime") if isinstance(last, dict) else None,
        })

    err = result_data.get("error")
    failed_node = None
    error_message = None
    if err:
        error_message = err.get("message")
        node = err.get("node")
        if isinstance(node, dict):
            failed_node = node.get("name")

    return {
        "id": exec_detail.get("id"),
        "workflowId": exec_detail.get("workflowId"),
        "status": exec_detail.get("status"),
        "finished": exec_detail.get("finished"),
        "failed_node": failed_node,
        "error_message": error_message,
        "nodes": node_summary,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", default=None)
    ap.add_argument("--workflow-id", default=None)
    ap.add_argument("--last", type=int, default=1)
    ap.add_argument("--errors-only", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.id:
        try:
            detail = c.get_execution(args.id, include_data=True)
        except Exception as e:
            cli_err(f"could not fetch execution {args.id}: {e}")
            return 1
        summary = summarize(detail)
        if args.errors_only and not summary.get("error_message"):
            print("{}")
            return 0
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 0

    if not args.workflow_id:
        cli_err("either --id or --workflow-id required")
        return 2

    execs = c.list_executions(workflow_id=args.workflow_id, limit=args.last)
    if not execs:
        cli_warn("no executions found")
        return 0

    results = []
    for e in execs:
        detail = c.get_execution(e["id"], include_data=True)
        results.append(summarize(detail))
    if args.errors_only:
        results = [r for r in results if r.get("error_message")]
    print(json.dumps(results, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
