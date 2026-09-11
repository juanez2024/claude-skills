#!/usr/bin/env python3
"""Tasa impositiva por empresa y mes: venta sin intercompañía vs impuestos directos.

Venta = líneas de producto de facturas/NC de cliente (posted) por fecha de factura,
excluyendo como cliente a las propias empresas del grupo y sus contactos.
Impuestos directos = RST gasto (51159505) + ICA (51150505) + renta (54050505).
IVA se muestra aparte (generado, anuladas, descontable, a gasto) y NO entra en la tasa.

Uso:
  python3 tasa_impositiva.py --year 2025 [--hasta-mes 6] [--empresa EZ] [--csv salidas/tasa.csv]
"""
from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as cm  # noqa: E402

IMP = {"rst": ("51159505",), "ica": ("51150505",), "renta": ("54050505",),
       "iva_gen": ("24080505", "24080510"), "iva_anu": ("24080605", "24080610"),
       "iva_des": ("24081005", "24081010", "24081505", "24081515", "24081035", "24081510"),
       "iva_gasto": ("51157005", "51157010", "51157015")}
MEDIDA = {"rst": "balance", "ica": "balance", "renta": "balance", "iva_gen": "credit", "iva_anu": "credit", "iva_des": "debit", "iva_gasto": "debit"}


def ventas(c, cid, year, hasta, propios):
    """Venta por mes de factura. Intenta read_group por invoice_date; si el servidor
    no lo permite, baja las líneas y agrupa en cliente (mismo método que la validación 2025)."""
    out = collections.defaultdict(float)
    for mt, sig in (("out_invoice", 1), ("out_refund", -1)):
        dom = cm.year_domain(year, cid, hasta, field="invoice_date") + [
            ["move_id.move_type", "=", mt], ["display_type", "=", "product"], ["move_id.partner_id", "not in", sorted(propios)]]
        try:
            for r in cm.rg(c, dom, ["price_subtotal:sum"], ["invoice_date:month"]):
                m = cm.month_from_group(r)
                if m:
                    out[m] += sig * (r.get("price_subtotal") or 0)
            continue
        except Exception:
            pass
        dom = cm.year_domain(year, cid, hasta, field="move_id.invoice_date") + [
            ["move_id.move_type", "=", mt], ["display_type", "=", "product"], ["move_id.partner_id", "not in", sorted(propios)]]
        rows = c.execute_kw("account.move.line", "search_read", [dom], {"fields": ["price_subtotal", "move_id"], "limit": 100000})
        mids = list({r["move_id"][0] for r in rows})
        fechas = {}
        for i in range(0, len(mids), 500):
            for mv in c.execute_kw("account.move", "search_read", [[["id", "in", mids[i:i + 500]]]], {"fields": ["id", "invoice_date"], "limit": 1000}):
                fechas[mv["id"]] = mv["invoice_date"]
        for r in rows:
            out[int(fechas[r["move_id"][0]][5:7])] += sig * r["price_subtotal"]
    return out


def impuestos(c, cid, year, hasta):
    base = cm.year_domain(year, cid, hasta)
    out = {}
    for k, codes in IMP.items():
        dom = base + [["account_id.code", "in", list(codes)]]
        out[k] = cm.by_month(c, dom, MEDIDA[k])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--hasta-mes", type=int, default=12)
    ap.add_argument("--empresa")
    ap.add_argument("--csv")
    a = ap.parse_args()
    c = cm.client()
    todas = cm.companies(c)
    propios = cm.intercompany_partner_ids(c, todas)
    cos = cm.pick_companies(todas, a.empresa)
    meses = range(1, a.hasta_mes + 1)
    rows = []
    grupo = collections.defaultdict(float)
    for co in cos:
        v = ventas(c, co["id"], a.year, a.hasta_mes, propios)
        imp = impuestos(c, co["id"], a.year, a.hasta_mes)
        print(f"\n{'=' * 110}\n{co['alias']} — {co['name']}  {a.year} (sin intercompañía)\n{'=' * 110}")
        print(f"{'mes':5}{'venta':>16}{'RST':>13}{'ICA':>12}{'renta':>13}{'directos':>14}{'tasa':>8}{'IVA gen':>14}{'IVA des':>14}{'IVA neto':>14}")
        tv = td = 0.0
        for m in meses:
            vm = v.get(m, 0.0)
            rst, ica, ren = imp["rst"].get(m, 0.0), imp["ica"].get(m, 0.0), imp["renta"].get(m, 0.0)
            ig, ia, idd, igs = imp["iva_gen"].get(m, 0.0), imp["iva_anu"].get(m, 0.0), imp["iva_des"].get(m, 0.0), imp["iva_gasto"].get(m, 0.0)
            directos = rst + ica + ren
            tasa = directos / vm if vm > 0 else None
            tv += vm; td += directos
            for k, val in (("venta", vm), ("directos", directos), ("iva_neto", ig - ia - idd)):
                grupo[(m, k)] += val
            print(f"{cm.MESES[m - 1]:5}{cm.fmt(vm):>16}{cm.fmt(rst):>13}{cm.fmt(ica):>12}{cm.fmt(ren):>13}{cm.fmt(directos):>14}{cm.pct(tasa):>8}{cm.fmt(ig):>14}{cm.fmt(idd):>14}{cm.fmt(ig - ia - idd):>14}")
            rows.append([co["alias"], a.year, m, round(vm), round(rst), round(ica), round(ren), round(ig), round(ia), round(idd), round(igs),
                         round(directos), round(ig - ia - idd), f"{tasa:.6f}" if tasa is not None else "", "H1" if m <= 6 else "H2"])
        print(f"{'TOTAL':5}{cm.fmt(tv):>16}{'':38}{cm.fmt(td):>14}{cm.pct(td / tv) if tv else '':>8}")
        print("   Recordá: RST e ICA se causan por bimestre (meses impares en cero); la tasa mensual sola no significa nada, usá bimestre o acumulado.")
    tv = sum(v for (m, k), v in grupo.items() if k == "venta"); td = sum(v for (m, k), v in grupo.items() if k == "directos")
    print(f"\nGRUPO {a.year} hasta mes {a.hasta_mes}: venta {cm.fmt(tv)} | impuestos directos {cm.fmt(td)} | tasa {cm.pct(td / tv) if tv else 'n/a'}")
    if a.csv:
        p = cm.write_csv(a.csv, ["empresa", "año", "mes", "venta", "rst", "ica", "renta", "iva_gen", "iva_anu", "iva_des", "iva_gasto", "imp_directos", "iva_neto", "tasa", "periodo"], rows)
        print(f"CSV: {p}  (mismo esquema que la hoja 'Datos' del Excel formulado)")


if __name__ == "__main__":
    main()
