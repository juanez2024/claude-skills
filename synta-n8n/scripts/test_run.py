#!/usr/bin/env python3
"""Trigger a test execution for a workflow and print results.

Note: n8n's official REST API does not expose a generic "execute workflow" endpoint
for non-webhook triggers. We use two paths:

1. If the workflow has a Webhook trigger: POST to the webhook URL with --payload.
2. Otherwise: activate briefly and rely on the trigger firing, or instruct the
   caller to run from n8n UI. For tests, prefer webhook-triggered workflows.

Usage:
  test_run.py --id <workflow-id> [--webhook-path PATH] [--payload FILE|-]
  test_run.py --id <workflow-id> --show-last  # show last execution instead
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import requests

from n8n_api import N8nClient, ConfigError, cli_err, cli_ok, cli_warn


def find_webhook_path(workflow: dict) -> str | None:
    for node in workflow.get("nodes", []):
        if node.get("type", "").endswith("webhook"):
            params = node.get("parameters", {}) or {}
            p = params.get("path")
            if p:
                return str(p)
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True)
    ap.add_argument("--webhook-path", default=None)
    ap.add_argument("--payload", default=None, help="path to JSON payload, or '-' for stdin")
    ap.add_argument("--show-last", action="store_true", help="print last execution")
    ap.add_argument("--limit", type=int, default=1)
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.show_last:
        execs = c.list_executions(workflow_id=args.id, limit=args.limit)
        if not execs:
            cli_warn("no executions found")
            return 0
        for e in execs:
            status = e.get("status", "?")
            finished = e.get("finished")
            print(f"exec={e.get('id')} status={status} finished={finished} started={e.get('startedAt')}")
        last_id = execs[0].get("id")
        if last_id:
            detail = c.get_execution(last_id, include_data=True)
            print(json.dumps({
                "id": detail.get("id"),
                "status": detail.get("status"),
                "finished": detail.get("finished"),
                "workflowId": detail.get("workflowId"),
                "stoppedAt": detail.get("stoppedAt"),
                "error": _extract_error(detail),
            }, indent=2, ensure_ascii=False))
        return 0

    workflow = c.get_workflow(args.id)
    path = args.webhook_path or find_webhook_path(workflow)
    if not path:
        cli_err(
            "workflow has no webhook node; cannot trigger via REST API. "
            "Use --show-last to inspect last execution, or run from n8n UI."
        )
        return 1

    if args.payload:
        if args.payload == "-":
            payload = json.loads(sys.stdin.read() or "{}")
        else:
            payload = json.loads(Path(args.payload).expanduser().read_text())
    else:
        payload = {}

    base = c.base_url
    test_url = f"{base}/webhook-test/{path.lstrip('/')}"
    prod_url = f"{base}/webhook/{path.lstrip('/')}"

    for label, url in [("test", test_url), ("prod", prod_url)]:
        try:
            r = requests.post(url, json=payload, timeout=30)
            cli_ok(f"{label} webhook {url} → {r.status_code}")
            print(r.text[:2000])
            if r.status_code < 400:
                return 0
        except requests.RequestException as e:
            cli_warn(f"{label} webhook error: {e}")
    cli_err("both webhook endpoints failed")
    return 1


def _extract_error(exec_detail: dict) -> dict | None:
    data = exec_detail.get("data") or {}
    result_data = data.get("resultData") or {}
    error = result_data.get("error")
    if not error:
        return None
    return {
        "node": error.get("node", {}).get("name") if isinstance(error.get("node"), dict) else None,
        "message": error.get("message"),
        "type": error.get("name") or error.get("type"),
    }


if __name__ == "__main__":
    sys.exit(main())
