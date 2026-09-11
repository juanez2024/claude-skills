#!/usr/bin/env python3
"""IVA descontable: cuánto se recupera, cuánto se pierde y por qué.

Por empresa y mes: IVA generado, anuladas, descontable directo, pool de prorrateo,
IVA llevado a gasto (5115 70xx) e IVA llevado a costo (impuesto en compras que
aterriza fuera de 2408). Además: mix de venta gravada/excluida por cuenta de
ingreso, pool de prorrateo por proveedor (con la cuenta y el producto con que se
contabilizó) e IVA perdido como % de la venta.

Uso:
  python3 iva_analisis.py --year 2026 --empresa EZ [--hasta-mes 8] [--top 25]
"""
from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as cm  # noqa: E402

GRUPOS = {  # nombre -> (prefijos de cuenta, medida)
    "IVA generado": (("240805",), "credit"),
    "Anuladas": (("240806",), "credit"),
    "Descontable directo": (("24081005", "24081010", "24081035"), "debit"),
    "Pool prorrateo": (("240815",), "debit"),
    "IVA a gasto (no descontable)": (("511570",), "debit"),
}
NO_IVA_ACCTS = ("2408", "1355", "2365", "2367", "2368", "2805", "2404", "2412")


def por_mes(c, cid, year, hasta):
    base = cm.year_domain(year, cid, hasta)
    out = {}
    for nom, (prefs, med) in GRUPOS.items():
        dom = base + ["|"] * (len(prefs) - 1) + [["account_id.code", "=like", p + "%"] for p in prefs]
        if nom in ("IVA generado", "Anuladas", "Descontable directo", "Pool prorrateo"):
            dom = dom + [["move_id.move_type", "in", ["out_invoice", "out_refund", "in_invoice", "in_refund"]]]
        out[nom] = cm.by_month(c, dom, med)
    return out


def iva_a_costo(c, cid, year, hasta):
    """Líneas de impuesto (tax_line_id) de compras que no van a 2408 ni retenciones: IVA capitalizado en costo/gasto."""
    dom = cm.year_domain(year, cid, hasta) + [["tax_line_id", "!=", False], ["move_id.move_type", "in", ["in_invoice", "in_refund"]]]
    rows = cm.rg(c, dom, ["balance:sum"], ["account_id", "tax_line_id"])
    out = []
    for r in rows:
        code = (r["account_id"][1] or "").split(" ", 1)[0]
        if code.startswith(NO_IVA_ACCTS):
            continue
        out.append((r["account_id"][1], r["tax_line_id"][1], r["balance"]))
    return sorted(out, key=lambda x: -abs(x[2]))


def mix_ventas(c, cid, year, hasta):
    dom = cm.year_domain(year, cid, hasta) + [["account_id.code", "=like", "41%"]]
    rows = cm.rg(c, dom, ["balance:sum"], ["account_id"])
    out = []
    for r in rows:
        name = r["account_id"][1]
        low = name.lower()
        clase = "gravada" if "gravad" in low else ("exenta/export" if "export" in low else "excluida/sin IVA")
        if "devoluc" in low or "din" in low and "comercial" in low:
            clase = "devoluciones/descuentos"
        out.append((name, clase, -r["balance"]))
    return sorted(out, key=lambda x: -abs(x[2]))


def pool_por_proveedor(c, cid, year, hasta, top):
    dom = cm.year_domain(year, cid, hasta) + [["account_id.code", "=like", "240815%"], ["debit", ">", 0]]
    rows = cm.rg(c, dom, ["debit:sum"], ["partner_id"])
    rows.sort(key=lambda r: -r["debit"])
    total = sum(r["debit"] for r in rows)
    out = []
    for r in rows[:top]:
        pid = r["partner_id"] and r["partner_id"][0]
        nombre = r["partner_id"][1] if r["partner_id"] else "(sin tercero)"
        ctas, prods = "", ""
        if pid:
            base = cm.year_domain(year, cid, hasta) + [["partner_id", "=", pid], ["move_id.move_type", "in", ["in_invoice", "in_refund"]], ["display_type", "=", "product"]]
            g = cm.rg(c, base, ["balance:sum"], ["account_id"])
            ctas = "; ".join(f"{x['account_id'][1][:28]}={cm.fmt(x['balance'])}" for x in sorted(g, key=lambda x: -x["balance"])[:3])
            g2 = c.execute_kw("account.move.line", "read_group", [base, ["balance:sum"], ["product_id"]], {"lazy": False, "limit": 4, "orderby": "balance desc"})
            prods = " | ".join(str(x["product_id"] and x["product_id"][1])[:30] for x in g2)
        out.append((nombre, r["debit"], ctas, prods))
    return total, out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--empresa", required=True)
    ap.add_argument("--hasta-mes", type=int, default=12)
    ap.add_argument("--top", type=int, default=20)
    a = ap.parse_args()
    c = cm.client()
    meses = range(1, a.hasta_mes + 1)
    for co in cm.pick_companies(cm.companies(c), a.empresa):
        print(f"\n{'=' * 100}\n{co['alias']} — {co['name']}  IVA {a.year} hasta mes {a.hasta_mes}\n{'=' * 100}")
        pm = por_mes(c, co["id"], a.year, a.hasta_mes)
        print(f"{'':30}" + "".join(f"{cm.MESES[m - 1]:>12}" for m in meses) + f"{'TOTAL':>15}")
        tot = {}
        for nom, d in pm.items():
            tot[nom] = sum(d.get(m, 0) for m in meses)
            print(f"{nom:30}" + "".join(f"{cm.fmt(d.get(m, 0)):>12}" for m in meses) + f"{cm.fmt(tot[nom]):>15}")
        costo = iva_a_costo(c, co["id"], a.year, a.hasta_mes)
        iva_costo = sum(x[2] for x in costo)
        print(f"\nIVA de compras que aterriza fuera de 2408 (a costo/gasto directo): {cm.fmt(iva_costo)}")
        for acc, tax, v in costo[:10]:
            print(f"   {acc[:48]:48} {tax[:34]:34} {cm.fmt(v):>14}")
        mix = mix_ventas(c, co["id"], a.year, a.hasta_mes)
        grav = sum(v for _, k, v in mix if k == "gravada")
        excl = sum(v for _, k, v in mix if k == "excluida/sin IVA")
        exp = sum(v for _, k, v in mix if k == "exenta/export")
        venta = sum(v for _, _, v in mix)
        print(f"\nMix de venta por cuenta de ingreso (clasificación por nombre de cuenta; confirmar con contador):")
        for name, k, v in mix:
            print(f"   {name[:58]:58} {k:24} {cm.fmt(v):>16}")
        base_prorr = grav + exp + excl
        print(f"\n   Gravada {cm.fmt(grav)} | exenta/export {cm.fmt(exp)} | excluida {cm.fmt(excl)} → % gravada+exenta = {cm.pct((grav + exp) / base_prorr) if base_prorr else 'n/a'}")
        pool_total, pool = pool_por_proveedor(c, co["id"], a.year, a.hasta_mes, a.top)
        print(f"\nPool de prorrateo (240815xx débitos) = {cm.fmt(pool_total)}. Top {a.top} proveedores, con cuenta y producto de la compra:")
        for nombre, v, ctas, prods in pool:
            print(f"   {nombre[:42]:42} {cm.fmt(v):>13}  {ctas[:70]}")
            if prods:
                print(f"   {'':42} {'':13}  productos: {prods[:90]}")
        perdido = tot["IVA a gasto (no descontable)"] + iva_costo
        print(f"\nRESUMEN {co['alias']}: IVA perdido = a gasto {cm.fmt(tot['IVA a gasto (no descontable)'])} + a costo {cm.fmt(iva_costo)} = {cm.fmt(perdido)}"
              f" → {cm.pct(perdido / venta) if venta else 'n/a'} de la venta ({cm.fmt(venta)}).")
        print("   Palancas: (1) atribución directa de compras de gravados hoy en el pool (art. 490 ET); (2) codificación real de producto/cuenta en compras;"
              " (3) revisar con contador la clasificación gravado/excluido de cada SKU.")


if __name__ == "__main__":
    main()
