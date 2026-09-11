"""Shared helpers for finanzas-ez scripts.

- Loads Odoo credentials from the odoo skill's config.env (never printed).
- Resolves the group's companies dynamically from res.company (no hardcoded ids).
- Thin read_group / month helpers and CSV output.

Only stdlib. Read-only by construction (uses OdooReadOnlyClient).
"""
from __future__ import annotations

import csv
import os
import sys
from pathlib import Path
from typing import Iterable

ODOO_SKILL = Path.home() / "Documents/Antigravity/claude-skills/odoo"
sys.path.insert(0, str(ODOO_SKILL / "scripts"))

ALIASES = (  # substring (lowercase) -> alias. Order matters.
    ("treats peru", "EZPERU"),
    ("zaia silva", "EZ"),
    ("tradici", "ATA"),
    ("tutti", "TUTTI"),
    ("lazza", "LAZZA"),
)

ACTIVAS = ("EZ", "ATA", "TUTTI", "LAZZA")  # con movimiento tributario; el resto (EZPERU, RADICI, BRUGNERA, FRANCISCO) se excluye por defecto

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def load_config(path: Path = ODOO_SKILL / "config.env") -> None:
    """Populate os.environ from a KEY=VALUE file if the vars are not already set."""
    if not path.exists():
        return
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith("export "):
            line = line[7:]
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and k not in os.environ:
            os.environ[k] = v


def client():
    load_config()
    from odoo_client import OdooConfig, OdooReadOnlyClient  # type: ignore
    return OdooReadOnlyClient(OdooConfig.from_env())


def alias_for(name: str) -> str:
    low = name.lower()
    for needle, alias in ALIASES:
        if needle in low:
            return alias
    return name.split()[0].upper()


def companies(c) -> list[dict]:
    rows = c.execute_kw("res.company", "search_read", [[]], {"fields": ["id", "name", "partner_id"], "order": "id"})
    return [{"id": r["id"], "name": r["name"], "alias": alias_for(r["name"]), "partner_id": r["partner_id"][0]} for r in rows]


def pick_companies(all_companies: list[dict], empresa: str | None) -> list[dict]:
    if not empresa:
        act = [co for co in all_companies if co["alias"] in ACTIVAS]
        return act or all_companies
    wanted = {e.strip().upper() for e in empresa.split(",") if e.strip()}
    out = [co for co in all_companies if co["alias"] in wanted]  # alias exacto primero
    if not out:  # si no, por fragmento del nombre
        out = [co for co in all_companies if any(w in co["name"].upper() for w in wanted)]
    if not out:
        raise SystemExit(f"Empresa '{empresa}' no encontrada. Disponibles: {', '.join(co['alias'] for co in all_companies)}")
    return out


def intercompany_partner_ids(c, all_companies: list[dict]) -> set[int]:
    root = [co["partner_id"] for co in all_companies]
    kids = c.execute_kw("res.partner", "search_read", [[["commercial_partner_id", "in", root]]], {"fields": ["id"], "limit": 500})
    return set(root) | {k["id"] for k in kids}


def month_from_group(r: dict) -> int | None:
    rng = (r.get("__range") or {})
    rng = rng.get("date:month") or rng.get("date") or rng.get("invoice_date:month") or rng.get("invoice_date")
    return int(rng["from"][5:7]) if rng else None


def rg(c, domain: list, fields: list[str], groupby: list[str], limit: int = 5000) -> list[dict]:
    return c.execute_kw("account.move.line", "read_group", [domain, fields, groupby], {"lazy": False, "limit": limit})


def by_month(c, domain: list, measure: str) -> dict[int, float]:
    """Sum `measure` (debit|credit|balance) per month for a domain."""
    out: dict[int, float] = {}
    for r in rg(c, domain, [f"{measure}:sum"], ["date:month"]):
        m = month_from_group(r)
        if m is not None:
            out[m] = out.get(m, 0.0) + (r.get(measure) or 0.0)
    return out


def year_domain(year: int, cid: int, hasta_mes: int = 12, field: str = "date") -> list:
    last_day = {1: 31, 2: 29, 3: 31, 4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30, 10: 31, 11: 30, 12: 31}[hasta_mes]
    return [["parent_state", "=", "posted"], ["company_id", "=", cid],
            [field, ">=", f"{year}-01-01"], [field, "<=", f"{year}-{hasta_mes:02d}-{last_day}"]]


def bimestre(mes: int) -> int:
    return (mes + 1) // 2


def bimestre_label(b: int) -> str:
    return f"{MESES[2 * b - 2]}-{MESES[2 * b - 1]}"


def fmt(n: float | None) -> str:
    if n is None:
        return ""
    return f"{n:,.0f}".replace(",", ".")


def pct(n: float | None) -> str:
    return "" if n is None else f"{100 * n:.2f}%"


def write_csv(path: str | Path, header: list[str], rows: Iterable[Iterable]) -> Path:
    p = Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(header)
        for r in rows:
            w.writerow(list(r))
    return p


def move_lines(c, move_ids: list[int]) -> dict[int, list[dict]]:
    """All lines (debit or credit != 0) for a list of moves, grouped by move id."""
    out: dict[int, list[dict]] = {}
    if not move_ids:
        return out
    for i in range(0, len(move_ids), 200):
        chunk = move_ids[i:i + 200]
        rows = c.execute_kw("account.move.line", "search_read",
                            [[["move_id", "in", chunk]]],
                            {"fields": ["move_id", "account_id", "name", "debit", "credit", "date", "partner_id"],
                             "limit": 20000, "order": "id"})
        for l in rows:
            if l["debit"] or l["credit"]:
                out.setdefault(l["move_id"][0], []).append(l)
    return out


def acc_code(line: dict) -> str:
    return (line["account_id"][1] or "").split(" ", 1)[0]


def has_bank_credit(lines: list[dict]) -> float:
    """Total credited to cash/bank (11xx) in a move — i.e. money out."""
    return sum(l["credit"] for l in lines if acc_code(l).startswith("11"))
