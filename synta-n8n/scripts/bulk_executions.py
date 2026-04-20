#!/usr/bin/env python3
"""Bulk operations over workflow executions.

Usage:
  bulk_executions.py --workflow <id> --status failed --analyze   # group errors
  bulk_executions.py --workflow <id> --status failed --retry-via-webhook --webhook-path <p>
  bulk_executions.py --workflow <id> --delete --status success   # prune old successes
  bulk_executions.py --workflow <id> --stats                      # success rate, avg duration
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from typing import Any, Dict, List, Optional

import requests

from n8n_api import N8nClient, ConfigError, cli_err, cli_ok, cli_warn
from inspect_execution import summarize


def _extract_error_message(detail: Dict) -> str:
    s = summarize(detail)
    return (s.get("error_message") or "") + " @ " + (s.get("failed_node") or "?")


def analyze(client: N8nClient, wf_id: str, status: Optional[str], limit: int) -> Dict[str, Any]:
    execs = client.list_executions(workflow_id=wf_id, status=status, limit=limit)
    errors = Counter()
    failed_nodes = Counter()
    for e in execs:
        if status == "failed" or e.get("status") == "error":
            detail = client.get_execution(e["id"], include_data=True)
            s = summarize(detail)
            msg = s.get("error_message") or "(no message)"
            errors[msg[:120]] += 1
            if s.get("failed_node"):
                failed_nodes[s["failed_node"]] += 1
    return {
        "sampled": len(execs),
        "top_errors": errors.most_common(10),
        "top_failed_nodes": failed_nodes.most_common(10),
    }


def stats(client: N8nClient, wf_id: str, limit: int) -> Dict[str, Any]:
    execs = client.list_executions(workflow_id=wf_id, limit=limit)
    status_counts = Counter(e.get("status") for e in execs)
    durations = []
    for e in execs:
        st, en = e.get("startedAt"), e.get("stoppedAt")
        if st and en:
            try:
                from datetime import datetime
                dt = (datetime.fromisoformat(en.replace("Z", "+00:00")) - datetime.fromisoformat(st.replace("Z", "+00:00"))).total_seconds()
                durations.append(dt)
            except Exception:
                pass
    avg = round(sum(durations) / len(durations), 2) if durations else None
    return {"total": len(execs), "status_counts": dict(status_counts), "avg_duration_s": avg}


def retry_via_webhook(client: N8nClient, wf_id: str, status: Optional[str], limit: int, path: str) -> Dict[str, Any]:
    execs = client.list_executions(workflow_id=wf_id, status=status, limit=limit)
    url = f"{client.base_url}/webhook/{path.lstrip('/')}"
    results = []
    for e in execs:
        detail = client.get_execution(e["id"], include_data=True)
        # Try to get the original trigger input
        rd = (detail.get("data") or {}).get("resultData") or {}
        run_data = rd.get("runData") or {}
        initial_input = None
        for node_runs in run_data.values():
            if node_runs:
                main = (node_runs[0].get("data") or {}).get("main") or []
                if main and isinstance(main[0], list) and main[0]:
                    first = main[0][0]
                    if isinstance(first, dict) and "json" in first:
                        initial_input = first["json"]
                        break
        if initial_input is None:
            results.append({"id": e["id"], "skipped": "no input payload"})
            continue
        try:
            r = requests.post(url, json=initial_input, timeout=30)
            results.append({"id": e["id"], "retry_status": r.status_code})
        except requests.RequestException as err:
            results.append({"id": e["id"], "error": str(err)})
    return {"retried": len(results), "results": results}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--workflow", required=True)
    ap.add_argument("--status", default=None, help="success|error|failed|running|waiting")
    ap.add_argument("--limit", type=int, default=50)
    act = ap.add_mutually_exclusive_group(required=True)
    act.add_argument("--analyze", action="store_true")
    act.add_argument("--stats", action="store_true")
    act.add_argument("--retry-via-webhook", action="store_true")
    ap.add_argument("--webhook-path", default=None)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.analyze:
        out = analyze(c, args.workflow, args.status, args.limit)
    elif args.stats:
        out = stats(c, args.workflow, args.limit)
    elif args.retry_via_webhook:
        if not args.webhook_path:
            cli_err("--retry-via-webhook requires --webhook-path")
            return 2
        out = retry_via_webhook(c, args.workflow, args.status, args.limit, args.webhook_path)
    else:
        cli_err("pick an action")
        return 2

    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    else:
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
