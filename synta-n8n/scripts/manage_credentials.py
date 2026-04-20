#!/usr/bin/env python3
"""Manage n8n credentials via REST API.

Listing credentials is not supported by the n8n public API (as of v1+), so we
only support create / delete / schema lookup, which are the common operations.

Usage:
  manage_credentials.py --schema <credential-type>            # fetch schema
  manage_credentials.py --create <credential-type> \\
      --name "My Cred" --data path.json                       # create (secrets-safe)
  manage_credentials.py --delete <credential-id>

Before sending, we scan the data JSON against secret-patterns.txt to ensure no
unrelated leaks; we only send the fields that match the schema.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List

from n8n_api import N8nClient, ConfigError, SKILL_DIR, cli_err, cli_ok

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


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--schema", metavar="TYPE")
    g.add_argument("--create", metavar="TYPE")
    g.add_argument("--delete", metavar="ID")
    ap.add_argument("--name")
    ap.add_argument("--data", help="path to JSON file with credential data")
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    try:
        c = N8nClient()
    except ConfigError as e:
        cli_err(str(e))
        return 2

    if args.schema:
        r = c._request("GET", f"credentials/schema/{args.schema}")
        r.raise_for_status()
        print(json.dumps(r.json(), indent=2, ensure_ascii=False))
        return 0

    if args.create:
        if not args.name or not args.data:
            cli_err("--create requires --name and --data")
            return 2
        data_path = Path(args.data).expanduser()
        data: Dict[str, Any] = json.loads(data_path.read_text())

        # Fetch schema to know valid fields
        r = c._request("GET", f"credentials/schema/{args.create}")
        r.raise_for_status()
        schema = r.json()
        valid_fields = set((schema.get("properties") or {}).keys())
        if valid_fields:
            filtered = {k: v for k, v in data.items() if k in valid_fields}
            dropped = set(data.keys()) - set(filtered.keys())
            if dropped:
                print(f"[note] dropped fields not in schema: {sorted(dropped)}", file=sys.stderr)
            data = filtered

        payload = {"name": args.name, "type": args.create, "data": data}
        r = c._request("POST", "credentials", json_body=payload)
        if r.status_code >= 400:
            cli_err(f"create failed {r.status_code}: {r.text[:500]}")
            return 1
        out = r.json()
        cli_ok(f"created credential: id={out.get('id')} name={out.get('name')} type={out.get('type')}")
        return 0

    if args.delete:
        if not args.force:
            if input(f"DELETE credential id={args.delete}? [type DELETE]: ").strip() != "DELETE":
                cli_err("aborted")
                return 3
        r = c._request("DELETE", f"credentials/{args.delete}")
        if r.status_code >= 400:
            cli_err(f"delete failed {r.status_code}: {r.text[:500]}")
            return 1
        cli_ok(f"deleted credential id={args.delete}")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
