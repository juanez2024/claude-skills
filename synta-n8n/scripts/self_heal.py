#!/usr/bin/env python3
"""Self-heal loop orchestrator.

This script is NOT fully autonomous — it emits a diagnostic that the LLM
(Claude) reads and proposes a fix for, which the LLM then applies via
diff_workflow.py. The loop control (max iterations, when to stop) lives here.

Usage patterns:

  # Step 1: gather state for next iteration
  self_heal.py --id <workflow-id> --state

  # Step 2 (LLM-driven): apply fix via diff_workflow.py or deploy_workflow.py

  # Step 3: rerun test and check
  self_heal.py --id <workflow-id> --check

Exit codes:
  0  last execution succeeded (done)
  1  last execution failed (fix needed)
  2  hit MAX iterations (escalate)
  3  no executions found
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from n8n_api import N8nClient, ConfigError, SKILL_DIR, LOG_DIR, cli_err, cli_warn
from inspect_execution import summarize

STATE_FILE = SKILL_DIR / "logs" / "self_heal_state.json"
MAX_ITER_DEFAULT = 5


def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text())
        except json.JSONDecodeError:
            return {}
    return {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--id", required=True, help="workflow id")
    ap.add_argument("--state", action="store_true", help="emit diagnostic for next LLM fix")
    ap.add_argument("--check", action="store_true", help="check last execution after fix")
    ap.add_argument("--reset", action="store_true", help="reset iter counter for this workflow")
    ap.add_argument("--max-iter", type=int, default=int(os.environ.get("MAX_SELF_HEAL_ITER", MAX_ITER_DEFAULT)))
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    state = load_state()
    wf_state = state.get(args.id, {"iter": 0})

    if args.reset:
        wf_state = {"iter": 0}
        state[args.id] = wf_state
        save_state(state)
        print(json.dumps({"ok": True, "reset": True}))
        return 0

    if args.state or args.check:
        execs = c.list_executions(workflow_id=args.id, limit=1)
        if not execs:
            print(json.dumps({"status": "no_executions"}))
            return 3
        detail = c.get_execution(execs[0]["id"], include_data=True)
        summary = summarize(detail)
        summary["iter"] = wf_state["iter"]
        summary["max_iter"] = args.max_iter

        if summary.get("status") == "success" or (summary.get("finished") and not summary.get("error_message")):
            summary["next_action"] = "done"
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            wf_state = {"iter": 0}
            state[args.id] = wf_state
            save_state(state)
            return 0

        if args.check:
            wf_state["iter"] = wf_state.get("iter", 0) + 1
            state[args.id] = wf_state
            save_state(state)

        if wf_state["iter"] >= args.max_iter:
            summary["next_action"] = "escalate"
            summary["reason"] = f"hit max iterations ({args.max_iter})"
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 2

        summary["next_action"] = "propose_fix"
        summary["hint"] = (
            "Read failed_node + error_message. Build a diff_workflow op "
            "(usually update_node_parameters or replace_node_parameters) to "
            "correct the config, then re-deploy and run test_run again."
        )
        print(json.dumps(summary, indent=2, ensure_ascii=False))
        return 1

    cli_err("either --state, --check, or --reset required")
    return 2


if __name__ == "__main__":
    sys.exit(main())
