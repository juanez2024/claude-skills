#!/usr/bin/env python3
"""List workflows from the configured n8n instance.

Usage:
  list_workflows.py [--active] [--inactive] [--limit N] [--search TERM] [--json]
"""
from __future__ import annotations

import argparse
import json
import sys

from n8n_api import N8nClient, ConfigError, cli_err


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--active", action="store_true", help="only active workflows")
    ap.add_argument("--inactive", action="store_true", help="only inactive workflows")
    ap.add_argument("--limit", type=int, default=100)
    ap.add_argument("--search", default=None, help="filter by name substring (client-side)")
    ap.add_argument("--json", action="store_true", help="output raw JSON")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    active: bool | None = None
    if args.active:
        active = True
    elif args.inactive:
        active = False

    wfs = c.list_workflows(active=active, limit=args.limit)
    if args.search:
        term = args.search.lower()
        wfs = [w for w in wfs if term in (w.get("name") or "").lower()]

    if args.json:
        print(json.dumps(wfs, indent=2, ensure_ascii=False))
        return 0

    if not wfs:
        print("(no workflows)")
        return 0

    print(f"{'ID':<36}  {'ACTIVE':<7}  NAME")
    for w in wfs:
        print(f"{w.get('id', ''):<36}  {'yes' if w.get('active') else 'no':<7}  {w.get('name', '')}")
    print(f"\n{len(wfs)} workflow(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
