#!/usr/bin/env python3
"""Asientos completos que tocan una cuenta: para ver cómo se armó una declaración,
un pago o una reclasificación (todas las líneas del asiento, no solo la de la cuenta).

Uso:
  python3 asientos_cuenta.py --cuenta 24950205 --year 2026 --empresa TUTTI [--desde 2026-05-01] [--hasta 2026-08-31] [--min 1000000] [--solo debito|credito]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as cm  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cuenta", required=True, help="código exacto o prefijo con %% (ej. 2495%%)")
    ap.add_argument("--year", type=int)
    ap.add_argument("--desde"); ap.add_argument("--hasta")
    ap.add_argument("--empresa", required=True)
    ap.add_argument("--min", type=float, default=0, help="monto mínimo de la línea en la cuenta")
    ap.add_argument("--solo", choices=["debito", "credito"])
    ap.add_argument("--limite", type=int, default=60, help="máximo de asientos a mostrar")
    a = ap.parse_args()
    if not (a.year or (a.desde and a.hasta)):
        ap.error("indicá --year o --desde/--hasta")
    c = cm.client()
    for co in cm.pick_companies(cm.companies(c), a.empresa):
        dom = [["parent_state", "=", "posted"], ["company_id", "=", co["id"]]]
        dom += [["date", ">=", a.desde or f"{a.year}-01-01"], ["date", "<=", a.hasta or f"{a.year}-12-31"]]
        dom.append(["account_id.code", "=like" if "%" in a.cuenta else "=", a.cuenta])
        if a.solo == "debito": dom.append(["debit", ">", a.min])
        elif a.solo == "credito": dom.append(["credit", ">", a.min])
        elif a.min: dom += ["|", ["debit", ">", a.min], ["credit", ">", a.min]]
        hits = c.execute_kw("account.move.line", "search_read", [dom], {"fields": ["move_id", "date"], "limit": 5000, "order": "date"})
        mids = list(dict.fromkeys(h["move_id"][0] for h in hits))
        print(f"\n{co['alias']} — cuenta {a.cuenta}: {len(mids)} asientos (muestro hasta {a.limite})")
        lines = cm.move_lines(c, mids[:a.limite])
        for mid in mids[:a.limite]:
            ls = lines.get(mid, [])
            if not ls: continue
            print(f"\n--- {ls[0]['move_id'][1]}  {ls[0]['date']}")
            for l in ls:
                print(f"   {l['account_id'][1][:52]:52} {str(l['name'])[:38]:38} D {cm.fmt(l['debit']):>14}  C {cm.fmt(l['credit']):>14}")


if __name__ == "__main__":
    main()
