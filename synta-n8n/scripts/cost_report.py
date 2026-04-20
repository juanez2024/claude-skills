#!/usr/bin/env python3
"""Estimate per-execution token and USD cost for a workflow.

Scans all LLM/chat nodes, reads configured model and maxTokens, and estimates
the per-run cost at max. Also analyzes recent executions (if any) to show
actual average cost.

Pricing is seeded for common models (Apr 2026) and cached in
assets/model-prices.json — edit there to update. Unknown models show $?.

Usage:
  cost_report.py <path>                         # estimate from JSON file
  cost_report.py --id <wf-id>                   # estimate + actual usage if executions exist
  cost_report.py --id <wf-id> --executions 20   # sample last 20 execs for actual cost
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from n8n_api import N8nClient, ConfigError, SKILL_DIR, cli_err

PRICES_FILE = SKILL_DIR / "assets" / "model-prices.json"

# Default prices: USD per 1M tokens. Seeded Apr 2026 — verify and edit.
DEFAULT_PRICES: Dict[str, Dict[str, float]] = {
    "claude-haiku-4-5": {"input": 1.00, "output": 5.00},
    "claude-sonnet-4-7": {"input": 3.00, "output": 15.00},
    "claude-opus-4-5": {"input": 15.00, "output": 75.00},
    "gpt-4o-mini": {"input": 0.15, "output": 0.60},
    "gpt-4o": {"input": 2.50, "output": 10.00},
    "gpt-4.1": {"input": 2.00, "output": 8.00},
    "gpt-4.1-mini": {"input": 0.40, "output": 1.60},
    "o4-mini": {"input": 1.10, "output": 4.40},
    "gemini-2.5-flash": {"input": 0.10, "output": 0.40},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00},
}


def load_prices() -> Dict[str, Dict[str, float]]:
    if PRICES_FILE.exists():
        try:
            return json.loads(PRICES_FILE.read_text())
        except Exception:
            pass
    # Seed the file so users can edit
    PRICES_FILE.parent.mkdir(parents=True, exist_ok=True)
    PRICES_FILE.write_text(json.dumps(DEFAULT_PRICES, indent=2))
    return DEFAULT_PRICES


def _match_model(model: str, prices: Dict[str, Dict[str, float]]) -> Optional[str]:
    model_l = (model or "").lower()
    for key in prices:
        if key.lower() in model_l:
            return key
    # common aliases
    aliases = {
        "haiku": "claude-haiku-4-5",
        "sonnet": "claude-sonnet-4-7",
        "opus": "claude-opus-4-5",
        "chatgpt-4o-latest": "gpt-4o",
        "chatgpt-4o": "gpt-4o",
        "gpt4o": "gpt-4o",
        "gpt-4-turbo": "gpt-4o",
    }
    for alias, canonical in aliases.items():
        if alias in model_l and canonical in prices:
            return canonical
    return None


def _is_llm_node(node: Dict) -> bool:
    t = node.get("type", "")
    if not t:
        return False
    keywords = ["lmchat", "openai", "anthropic", "googleai", "gemini", "mistral", "ollama", "langchain"]
    return any(k in t.lower() for k in keywords)


def _extract_model(node: Dict) -> Optional[str]:
    params = node.get("parameters", {}) or {}
    # Common parameter names for model
    for key in ("model", "modelId", "modelName", "chatModel"):
        v = params.get(key)
        if isinstance(v, dict):
            v = v.get("value") or v.get("name")
        if isinstance(v, str) and v:
            return v
    # Sometimes inside options
    options = params.get("options") or {}
    for key in ("model", "modelId"):
        v = options.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def _extract_max_tokens(node: Dict) -> Optional[int]:
    params = node.get("parameters", {}) or {}
    options = params.get("options") or {}
    for src in (params, options):
        for key in ("maxTokens", "maxOutputTokens", "max_tokens", "maxTokensToSample"):
            v = src.get(key)
            if isinstance(v, (int, float)):
                return int(v)
    return None


def estimate(workflow: Dict[str, Any], prices: Dict[str, Dict[str, float]]) -> Tuple[List[Dict], float]:
    rows = []
    total_max = 0.0
    for node in workflow.get("nodes", []):
        if not _is_llm_node(node):
            continue
        model = _extract_model(node) or "?"
        max_tok = _extract_max_tokens(node)
        match = _match_model(model, prices)
        row = {
            "node": node.get("name"),
            "type": node.get("type"),
            "model_configured": model,
            "model_matched": match,
            "max_tokens": max_tok,
            "cost_estimate_usd_max": None,
            "warning": None,
        }
        if match and max_tok:
            p = prices[match]
            # Assume 1000 input tokens as a baseline if unknown. User can adjust.
            input_cost = p["input"] * 1000 / 1_000_000
            output_cost = p["output"] * max_tok / 1_000_000
            row["cost_estimate_usd_max"] = round(input_cost + output_cost, 6)
            total_max += row["cost_estimate_usd_max"]
        elif not max_tok:
            row["warning"] = "max_tokens not set (cost unbounded)"
        elif not match:
            row["warning"] = f"unknown model; add pricing to {PRICES_FILE.name}"
        rows.append(row)
    return rows, total_max


def actual_from_executions(client: N8nClient, wf_id: str, limit: int, prices: Dict) -> Dict:
    execs = client.list_executions(workflow_id=wf_id, limit=limit)
    total_input = 0
    total_output = 0
    total_usd = 0.0
    sampled = 0
    for e in execs:
        detail = client.get_execution(e["id"], include_data=True)
        run_data = ((detail.get("data") or {}).get("resultData") or {}).get("runData") or {}
        for node_runs in run_data.values():
            for run in node_runs:
                if not isinstance(run, dict):
                    continue
                usage = None
                data_main = (run.get("data") or {}).get("main") or []
                for branch in data_main:
                    if not isinstance(branch, list):
                        continue
                    for item in branch:
                        if isinstance(item, dict) and isinstance(item.get("json"), dict):
                            u = item["json"].get("usage") or item["json"].get("tokenUsage")
                            if isinstance(u, dict):
                                usage = u
                                break
                if not usage:
                    continue
                sampled += 1
                it = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
                ot = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
                total_input += it
                total_output += ot
                model = usage.get("model") or ""
                match = _match_model(model, prices)
                if match:
                    p = prices[match]
                    total_usd += p["input"] * it / 1_000_000 + p["output"] * ot / 1_000_000
    return {
        "executions_sampled": len(execs),
        "llm_calls_with_usage": sampled,
        "total_input_tokens": total_input,
        "total_output_tokens": total_output,
        "total_usd": round(total_usd, 6),
        "avg_usd_per_execution": round(total_usd / max(len(execs), 1), 6) if execs else 0,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("path", nargs="?")
    ap.add_argument("--id", default=None)
    ap.add_argument("--executions", type=int, default=0, help="sample recent executions for actuals")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    prices = load_prices()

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

    rows, total_max = estimate(workflow, prices)
    actual = None
    if args.id and args.executions > 0:
        actual = actual_from_executions(c, args.id, args.executions, prices)

    if args.json:
        print(json.dumps({"per_node": rows, "total_max_usd": round(total_max, 6), "actual": actual}, indent=2))
        return 0

    if not rows:
        print("(no LLM nodes found)")
        return 0
    print(f"{'NODE':<35} {'MODEL':<28} {'MAX_TOK':<9} {'MAX $ / run':<14}")
    for r in rows:
        cost = f"${r['cost_estimate_usd_max']}" if r["cost_estimate_usd_max"] is not None else "?"
        warn = f"  ⚠ {r['warning']}" if r["warning"] else ""
        print(f"{(r['node'] or '')[:34]:<35} {(r['model_configured'] or '')[:27]:<28} {str(r['max_tokens'] or '-'):<9} {cost:<14}{warn}")
    print(f"\nTotal max $/run (estimated, 1k input tokens assumed): ${round(total_max, 6)}")

    if actual:
        print("\nActual (from recent executions):")
        for k, v in actual.items():
            print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
