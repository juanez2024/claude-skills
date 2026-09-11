#!/usr/bin/env python3
"""Impuestos causados vs pagados, por empresa y mes — lo que se cruza contra
la hoja de "impuestos pagados" de contabilidad.

Salidas (todas por empresa):
  1. Declaraciones SIMPLE (cuenta 24950205): por bimestre, total por pagar y su
     desglose ICA / RST bruto / descuentos RST / saldo a favor / IVA neto, con
     control de cuadre del asiento.
  2. Pagos de impuestos al banco: todo asiento del año que debita una cuenta de
     impuesto y acredita caja/bancos (11xx), con fecha, glosa y monto.
  3. Retenciones (2365 fuente, 2367 IVA, 2368 ICA): causado por mes vs pagado.
  4. Otros: ICA anual (2412), Fedegan (2805), plásticos (2456), IVA a pagar EZ
     (posición neta 2408 + retenciones IVA a favor 135517).

Uso:
  python3 impuestos_pagos.py --year 2026 [--empresa TUTTI] [--hasta-mes 8] [--csv-dir salidas]
"""
from __future__ import annotations

import argparse
import collections
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as cm  # noqa: E402

PASIVO_RST = "24950205"
CTA = {
    "ica": "51150505", "rst_gasto": "51159505", "rst_desc": "13309505", "sobrante": "13552005",
    "ret_iva": "135517", "iva_gen": "240805", "iva_anu": "240806", "iva_des": "240810", "iva_prorr": "240815",
}
# Cuentas cuyo DÉBITO con contrapartida en banco es un pago de impuesto.
PAGO_PREFIXES = ("2495", "2365", "2367", "2368", "2412", "2456", "2805", "5115", "2408")
LABEL = {"2495": "RST/SIMPLE", "2365": "Rete fuente", "2367": "Rete IVA", "2368": "Rete ICA",
         "2412": "ICA anual", "2456": "Otros (plásticos…)", "2805": "Fedegan", "5115": "Gasto imp. directo", "2408": "IVA"}


def declaraciones_simple(c, co, year, hasta):
    dom = cm.year_domain(year, co["id"], hasta) + [["account_id.code", "=", PASIVO_RST], ["credit", ">", 0]]
    rows = c.execute_kw("account.move.line", "search_read", [dom], {"fields": ["move_id", "date", "credit"], "limit": 500})
    if not rows:
        return []
    mids = sorted({r["move_id"][0] for r in rows})
    lines = cm.move_lines(c, mids)
    out = []
    for mid in mids:
        ls = lines.get(mid, [])
        if cm.has_bank_credit(ls):
            continue  # es un pago, no una declaración
        d = collections.defaultdict(float)
        for l in ls:
            code = cm.acc_code(l)
            if code == PASIVO_RST: d["total"] += l["credit"] - l["debit"]
            elif code == CTA["ica"]: d["ica"] += l["debit"] - l["credit"]
            elif code == CTA["rst_gasto"]: d["rst_bruto"] += l["debit"] - l["credit"]
            elif code == CTA["rst_desc"]: d["rst_desc"] += l["credit"] - l["debit"]
            elif code == CTA["sobrante"]: d["sobrante_aplicado"] += l["credit"]; d["sobrante_generado"] += l["debit"]
            elif code.startswith(CTA["ret_iva"]): d["ret_iva"] += l["credit"] - l["debit"]
            elif code.startswith(CTA["iva_gen"]): d["iva_gen"] += l["debit"] - l["credit"]
            elif code.startswith(CTA["iva_anu"]): d["iva_anu"] += l["credit"] - l["debit"]
            elif code.startswith((CTA["iva_des"], CTA["iva_prorr"])): d["iva_des"] += l["credit"] - l["debit"]
        d["iva_neto"] = d["iva_gen"] - d["iva_anu"] - d["iva_des"] - d["ret_iva"]
        d["rst_neto"] = d["rst_bruto"] - d["rst_desc"] - d["sobrante_aplicado"]
        d["control"] = d["total"] - (d["ica"] + d["rst_neto"] + d["iva_neto"] + d["sobrante_generado"])
        first = ls[0] if ls else {}
        out.append({"fecha": first.get("date"), "asiento": first["move_id"][1] if first else "", "mes": int(first["date"][5:7]) if first else 0, **d})
    return sorted(out, key=lambda x: x["fecha"] or "")


def pagos_banco(c, co, year, hasta):
    dom = cm.year_domain(year, co["id"], hasta) + [["debit", ">", 0], "|"] * 0
    ors = []
    for p in PAGO_PREFIXES:
        ors.append(["account_id.code", "=like", p + "%"])
    domain = cm.year_domain(year, co["id"], hasta) + [["debit", ">", 50000]] + ["|"] * (len(ors) - 1) + ors
    rows = c.execute_kw("account.move.line", "search_read", [domain], {"fields": ["move_id"], "limit": 20000})
    mids = sorted({r["move_id"][0] for r in rows})
    lines = cm.move_lines(c, mids)
    out = []
    for mid in mids:
        ls = lines.get(mid, [])
        banco = cm.has_bank_credit(ls)
        if not banco:
            continue
        por_cta = collections.defaultdict(float)
        for l in ls:
            code = cm.acc_code(l)
            if code.startswith(PAGO_PREFIXES) and l["debit"]:
                por_cta[code[:4]] += l["debit"]
        if not por_cta:
            continue
        principal = max(por_cta, key=por_cta.get)
        out.append({"fecha": ls[0]["date"], "mes": int(ls[0]["date"][5:7]), "asiento": ls[0]["move_id"][1],
                    "concepto": LABEL.get(principal, principal), "detalle": "; ".join(f"{k} {cm.fmt(v)}" for k, v in sorted(por_cta.items())),
                    "banco": banco})
    return sorted(out, key=lambda x: x["fecha"])


def retenciones(c, co, year, hasta):
    res = {}
    for pref, nom in (("2365", "Rete fuente"), ("2367", "Rete IVA"), ("2368", "Rete ICA")):
        base = cm.year_domain(year, co["id"], hasta) + [["account_id.code", "=like", pref + "%"]]
        res[nom] = {"causado": cm.by_month(c, base, "credit"), "debitado": cm.by_month(c, base, "debit")}
    return res


def posicion_iva(c, co, year, hasta):
    """Saldo neto por mes de 2408 (negativo = por pagar) y retenciones IVA a favor (135517)."""
    base = cm.year_domain(year, co["id"], hasta)
    iva = cm.by_month(c, base + [["account_id.code", "=like", "2408%"]], "balance")
    ret = cm.by_month(c, base + [["account_id.code", "=like", "135517%"]], "balance")
    return iva, ret


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--empresa", help="alias o parte del nombre; varias separadas por coma")
    ap.add_argument("--hasta-mes", type=int, default=12)
    ap.add_argument("--csv-dir", help="carpeta donde dejar CSVs (uno por tabla)")
    a = ap.parse_args()

    c = cm.client()
    cos = cm.pick_companies(cm.companies(c), a.empresa)
    csv_rows = {"declaraciones": [], "pagos": [], "retenciones": []}
    for co in cos:
        print(f"\n{'=' * 100}\n{co['alias']} — {co['name']}  ({a.year}, hasta mes {a.hasta_mes})\n{'=' * 100}")
        decl = declaraciones_simple(c, co, a.year, a.hasta_mes)
        if decl:
            print("\n1) Declaraciones SIMPLE (crédito a 24950205). Lo que la hoja de pagos separa en ICA + RST + IVA:")
            print(f"{'bimestre':9}{'fecha':11}{'asiento':22}{'TOTAL':>14}{'ICA':>12}{'RST bruto':>13}{'desc.RST':>12}{'saldo fav.':>12}{'IVA neto':>14}{'control':>10}")
            for d in decl:
                print(f"{cm.bimestre_label(cm.bimestre(d['mes'])):9}{d['fecha']:11}{d['asiento'][:21]:22}{cm.fmt(d['total']):>14}{cm.fmt(d['ica']):>12}"
                      f"{cm.fmt(d['rst_bruto']):>13}{cm.fmt(d['rst_desc'] + d['sobrante_aplicado']):>12}{cm.fmt(-d['sobrante_generado']) if d['sobrante_generado'] else '':>12}"
                      f"{cm.fmt(d['iva_neto']):>14}{cm.fmt(d['control']):>10}")
                csv_rows["declaraciones"].append([co["alias"], a.year, d["mes"], d["fecha"], d["asiento"], round(d["total"]), round(d["ica"]),
                                                  round(d["rst_bruto"]), round(d["rst_desc"]), round(d["sobrante_aplicado"]), round(d["sobrante_generado"]),
                                                  round(d["iva_gen"]), round(d["iva_anu"]), round(d["iva_des"]), round(d["ret_iva"]), round(d["iva_neto"]), round(d["control"])])
            print("   RST neto a pagar = RST bruto − descuentos − saldo a favor aplicado. 'control' debe ser ~0 (ajustes al peso).")
        pagos = pagos_banco(c, co, a.year, a.hasta_mes)
        print(f"\n2) Pagos de impuestos con salida de banco ({len(pagos)} asientos):")
        print(f"{'fecha':11}{'concepto':20}{'asiento':40}{'banco':>16}  detalle (cuenta→débito)")
        for p in pagos:
            print(f"{p['fecha']:11}{p['concepto']:20}{p['asiento'][:39]:40}{cm.fmt(p['banco']):>16}  {p['detalle'][:70]}")
            csv_rows["pagos"].append([co["alias"], a.year, p["mes"], p["fecha"], p["concepto"], p["asiento"], round(p["banco"]), p["detalle"]])
        ret = retenciones(c, co, a.year, a.hasta_mes)
        print("\n3) Retenciones: causado en el mes (se paga el mes siguiente) vs debitado en el mes:")
        meses = range(1, a.hasta_mes + 1)
        print(f"{'':14}" + "".join(f"{cm.MESES[m - 1]:>12}" for m in meses))
        for nom, d in ret.items():
            if not any(d["causado"].values()) and not any(d["debitado"].values()):
                continue
            print(f"{nom + ' caus.':14}" + "".join(f"{cm.fmt(d['causado'].get(m, 0)):>12}" for m in meses))
            print(f"{nom + ' deb.':14}" + "".join(f"{cm.fmt(d['debitado'].get(m, 0)):>12}" for m in meses))
            for m in meses:
                csv_rows["retenciones"].append([co["alias"], a.year, m, nom, round(d["causado"].get(m, 0)), round(d["debitado"].get(m, 0))])
        iva, retiva = posicion_iva(c, co, a.year, a.hasta_mes)
        if not decl:  # régimen ordinario (IVA se declara aparte)
            print("\n4) IVA régimen ordinario — saldo neto del mes en 2408 (negativo = a pagar) y retenciones IVA a favor (135517):")
            print(f"{'':14}" + "".join(f"{cm.MESES[m - 1]:>12}" for m in meses))
            print(f"{'2408 neto':14}" + "".join(f"{cm.fmt(iva.get(m, 0)):>12}" for m in meses))
            print(f"{'135517 neto':14}" + "".join(f"{cm.fmt(retiva.get(m, 0)):>12}" for m in meses))
            print("   Sumá los meses del período (cuatrimestre o bimestre) que NO incluyan el asiento de pago; el pago aparece en la tabla 2.")
    if a.csv_dir:
        d = Path(a.csv_dir)
        cm.write_csv(d / f"impuestos declaraciones {a.year}.csv", ["empresa", "año", "mes", "fecha", "asiento", "total", "ica", "rst_bruto", "rst_desc", "sobrante_aplicado", "sobrante_generado", "iva_gen", "iva_anu", "iva_des", "ret_iva", "iva_neto", "control"], csv_rows["declaraciones"])
        cm.write_csv(d / f"impuestos pagos banco {a.year}.csv", ["empresa", "año", "mes", "fecha", "concepto", "asiento", "banco", "detalle"], csv_rows["pagos"])
        cm.write_csv(d / f"impuestos retenciones {a.year}.csv", ["empresa", "año", "mes", "retencion", "causado", "debitado"], csv_rows["retenciones"])
        print(f"\nCSV en {d.resolve()}")


if __name__ == "__main__":
    main()
