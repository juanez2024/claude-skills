#!/usr/bin/env python3
"""Taxes triggered by an import that the customs tariff query does NOT return.

Parameters (rates, thresholds, UVT, sources) live in references/tarifas_fuera_arancel.json,
read from the law on the date stored in its "validado" field. This script only applies them
and always echoes the source, the validation date and a warning when they may be stale.

Usage:
  fuera_arancel.py revisar --pais CO --subpartida 1806209000 [--plastico]
        # which of these taxes can apply to this subheading
  fuera_arancel.py icui --subpartida 1806209000 --kcal 540 --azucares-anadidos-g 48 \\
        --grasas-saturadas-g 30 --sodio-mg 60 [--sin-azucar-anadido] [--sin-grasa-anadida] [--sin-sodio-anadido]
        # does the product exceed the thresholds? (values per 100 g, from the nutrition table)
  fuera_arancel.py plasticos --gramos-unidad 2.1 --unidades 500000 [--cec-pct 0] [--anio 2026]
  fuera_arancel.py ibua --ml-total 1200000 --azucar-g-100ml 7.5 [--anio 2026]
  fuera_arancel.py percepcion --pais PE [--condicion general|usados|agravada]
"""
import argparse
import json
import os
import re
import sys
import time

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "references", "tarifas_fuera_arancel.json")


def load():
    with open(CONFIG, encoding="utf-8") as fh:
        return json.load(fh)


def by_year(table, year, step=False):
    """Value for the given year; falls back to the latest year known and flags it.

    step=True: the table lists the years in which the value CHANGED, so the last one stays in force."""
    years = sorted(table)
    if str(year) in table:
        return table[str(year)], None
    last = years[-1]
    if step and int(year) > int(last):
        return table[last], None
    if int(year) > int(last):
        return table[last], ("Sin parámetro para %s: se usó el de %s. Confirme el valor vigente en la fuente."
                             % (year, last))
    return table[years[0]], "Sin parámetro para %s: se usó el de %s." % (year, years[0])


def envelope(cfg, section, extra):
    out = {"impuesto": section["nombre"], "norma": section["norma"]}
    out.update(extra)
    out["recuperable"] = section.get("recuperable")
    out["fuentes"] = section.get("fuentes", [])
    out["parametros_validados_el"] = cfg["validado"]
    if time.strftime("%Y") > cfg["validado"][:4]:
        out.setdefault("advertencias", []).append(
            "Los parámetros se validaron en %s y ya cambió el año: reconfirme en la fuente." % cfg["validado"][:4])
    return out


def digits(code):
    return re.sub(r"\D", "", code or "")


def icui_heading(section, sub):
    if sub in section.get("excepciones_subpartida", []):
        return None
    for prefix, desc in section["partidas"].items():
        if sub.startswith(prefix):
            return prefix, desc
    return None


def cmd_revisar(args):
    cfg = load()
    sub = digits(args.subpartida)
    out = {"pais": args.pais, "subpartida": sub, "puede_aplicar": [], "parametros_validados_el": cfg["validado"]}
    if args.pais == "CO":
        icui = cfg["CO"]["icui"]
        hit = icui_heading(icui, sub)
        if hit:
            out["puede_aplicar"].append({
                "impuesto": icui["nombre"], "por_que": "partida listada: %s — %s" % hit,
                "falta_confirmar": "tabla nutricional por 100 g (kcal, azúcares añadidos, grasas saturadas, sodio) y si "
                                   "esos nutrientes fueron ADICIONADOS como ingrediente; use el comando 'icui'",
                "condiciones": icui["condiciones"], "insumo_industrial": icui["insumo_industrial"]})
        if re.match(r"1901|2009|2101|2202|21069021|21069029", sub) and not re.match(r"19019020|19012000", sub):
            ibua = cfg["CO"]["ibua"]
            out["puede_aplicar"].append({"impuesto": ibua["nombre"], "por_que": "partida listada: " + ibua["partidas"],
                                         "falta_confirmar": "gramos de azúcar añadido por 100 ml; use el comando 'ibua'"})
        if args.plastico or sub.startswith("3923"):
            pl = cfg["CO"]["plasticos"]
            out["puede_aplicar"].append({
                "impuesto": pl["nombre"],
                "por_que": "envase/empaque plástico de un solo uso" + (" (partida 39.23)" if sub.startswith("3923") else
                                                                       " que acompaña la mercancía"),
                "falta_confirmar": "peso en gramos por unidad y cantidad; si es de un solo uso; exclusiones; "
                                   "use el comando 'plasticos'",
                "sujeto": pl["sujeto"], "pago": pl["pago"], "exclusiones": pl["exclusiones"], "doctrina": pl["doctrina"]})
        out["nota"] = ("Revise también el empaque: aunque la mercancía no sea plástica, su envase o embalaje plástico de "
                       "un solo uso está gravado (pase --plastico). Impuesto al consumo y al carbono no están aquí.")
    else:
        per = cfg["PE"]["percepcion_igv"]
        out["puede_aplicar"].append({"impuesto": per["nombre"], "por_que": "aplica a casi toda importación gravada con IGV",
                                     "tasas_pct": per["tasas_pct"], "agravada_cuando": per["agravada_cuando"],
                                     "no_aplica": per["no_aplica"], "monto_fijo": per["monto_fijo"]})
        out["nota"] = ("Para Perú este archivo solo cubre la percepción del IGV. ISC, derechos específicos y antidumping "
                       "salen de 'sunat_arancel.py perfil'. No incluye un impuesto peruano a envases plásticos: si la "
                       "mercancía es plástico de un solo uso, verifique la norma peruana vigente aparte.")
    return out


def cmd_icui(args):
    cfg = load()
    sec = cfg["CO"]["icui"]
    sub = digits(args.subpartida)
    hit = icui_heading(sec, sub)
    u = sec["umbrales"]
    year = args.anio or time.strftime("%Y")
    rate, warn = by_year(sec["tarifa_pct_por_anio"], year, step=True)
    checks = []
    if args.kcal:
        if args.azucares_anadidos_g is not None and not args.sin_azucar_anadido:
            pct = args.azucares_anadidos_g * u["kcal_por_g_azucar"] / args.kcal * 100
            checks.append({"nutriente": "azúcares añadidos", "pct_energia": round(pct, 1),
                           "umbral_pct": u["azucares_anadidos_pct_energia"],
                           "supera": pct >= u["azucares_anadidos_pct_energia"]})
        if args.grasas_saturadas_g is not None and not args.sin_grasa_anadida:
            pct = args.grasas_saturadas_g * u["kcal_por_g_grasa"] / args.kcal * 100
            checks.append({"nutriente": "grasas saturadas", "pct_energia": round(pct, 1),
                           "umbral_pct": u["grasas_saturadas_pct_energia"],
                           "supera": pct >= u["grasas_saturadas_pct_energia"]})
        if args.sodio_mg is not None and not args.sin_sodio_anadido:
            ratio = args.sodio_mg / args.kcal
            checks.append({"nutriente": "sodio", "mg_por_kcal": round(ratio, 2), "mg_por_100g": args.sodio_mg,
                           "umbral": ">= %s mg/kcal o >= %s mg/100 g" % (u["sodio_mg_por_kcal"], u["sodio_mg_por_100g"]),
                           "supera": ratio >= u["sodio_mg_por_kcal"] or args.sodio_mg >= u["sodio_mg_por_100g"]})
    over = any(c["supera"] for c in checks)
    if not hit:
        verdict = "NO APLICA: la subpartida no está en las partidas gravadas."
    elif not checks:
        verdict = "PARTIDA GRAVADA, falta la tabla nutricional (por 100 g) para saber si supera los umbrales."
    elif over:
        verdict = ("APLICA, si el producto es ultraprocesado y el nutriente que supera el umbral fue adicionado como "
                   "ingrediente (los valores marcados con --sin-...-anadido no se evaluaron). Criterio práctico: "
                   "'adicionado' = azúcar, sal/sodio o grasa figuran en la lista de ingredientes (no solo los que "
                   "trae naturalmente la materia prima); 'ultraprocesado' = formulación industrial con varios "
                   "ingredientes y aditivos. Diga en la respuesta qué supuso.")
    else:
        verdict = "NO APLICA con estos valores: ningún nutriente adicionado supera su umbral."
    out = envelope(cfg, sec, {
        "subpartida": sub, "partida_gravada": ("%s — %s" % hit) if hit else None,
        "evaluacion_umbrales": checks, "resultado": verdict, "tarifa_pct": rate if hit else None,
        "base_importacion": sec["base_importacion"], "pago": sec["pago"],
        "insumo_industrial": sec["insumo_industrial"], "tratamiento": sec["tratamiento"],
        "como_liquidar": "liquidar.py --pais CO ... --icui %s  (base: valor en aduana + arancel + IVA)" % rate})
    if warn:
        out.setdefault("advertencias", []).append(warn)
    return out


def cmd_plasticos(args):
    cfg = load()
    sec = cfg["CO"]["plasticos"]
    year = args.anio or time.strftime("%Y")
    uvt, warn = by_year(sec["uvt_cop_por_anio"], year)
    grams = args.gramos_unidad * args.unidades
    taxed = grams * (1 - (args.cec_pct or 0) / 100)
    per_gram = sec["tarifa_uvt_por_gramo"] * uvt
    total = taxed * per_gram
    out = envelope(cfg, sec, {
        "anio": str(year), "uvt_cop": uvt, "tarifa_cop_por_gramo": round(per_gram, 4),
        "gramos_totales": round(grams, 2), "gramos_gravados": round(taxed, 2),
        "impuesto_cop": round(total), "impuesto_cop_por_unidad": round(total / args.unidades, 4) if args.unidades else None,
        "base": sec["base"], "sujeto": sec["sujeto"], "pago": sec["pago"], "exclusiones": sec["exclusiones"],
        "doctrina": sec["doctrina"], "tratamiento": sec["tratamiento"],
        "nota": "Va en pesos y se paga en la declaración anual, no en la importación: repórtelo aparte de liquidar.py."})
    if warn:
        out.setdefault("advertencias", []).append(warn)
    return out


def cmd_ibua(args):
    cfg = load()
    sec = cfg["CO"]["ibua"]
    year = args.anio or time.strftime("%Y")
    table, warn = by_year(sec["tarifa_cop_por_100ml_por_anio"], year)
    rate = 0
    for bracket in table:
        if args.azucar_g_100ml >= bracket["desde_g"]:
            rate = bracket["cop"]
    out = envelope(cfg, sec, {"anio": str(year), "azucar_g_por_100ml": args.azucar_g_100ml,
                              "tarifa_cop_por_100ml": rate, "impuesto_cop": round(args.ml_total / 100 * rate),
                              "partidas": sec["partidas"], "base": sec["base"], "pago": sec["pago"]})
    if warn:
        out.setdefault("advertencias", []).append(warn)
    return out


def cmd_percepcion(args):
    cfg = load()
    sec = cfg["PE"]["percepcion_igv"]
    return envelope(cfg, sec, {
        "condicion": args.condicion, "tasa_pct": sec["tasas_pct"][args.condicion], "tasas_pct": sec["tasas_pct"],
        "agravada_cuando": sec["agravada_cuando"], "base": sec["base"], "monto_fijo": sec["monto_fijo"],
        "no_aplica": sec["no_aplica"], "tratamiento": sec["tratamiento"], "tipo_cambio": sec["tipo_cambio"],
        "como_liquidar": "liquidar.py --pais PE ... --percepcion %s" % sec["tasas_pct"][args.condicion]})


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Impuestos de importación que no salen del arancel (CO / PE).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("revisar")
    p.add_argument("--pais", required=True, choices=["CO", "PE"])
    p.add_argument("--subpartida", required=True)
    p.add_argument("--plastico", action="store_true", help="la mercancía es o llega en envase/empaque plástico de un solo uso")
    p.set_defaults(fn=cmd_revisar)
    p = sub.add_parser("icui")
    p.add_argument("--subpartida", required=True)
    p.add_argument("--kcal", type=float, help="energía por 100 g")
    p.add_argument("--azucares-anadidos-g", type=float)
    p.add_argument("--grasas-saturadas-g", type=float)
    p.add_argument("--sodio-mg", type=float)
    p.add_argument("--sin-azucar-anadido", action="store_true")
    p.add_argument("--sin-grasa-anadida", action="store_true")
    p.add_argument("--sin-sodio-anadido", action="store_true")
    p.add_argument("--anio")
    p.set_defaults(fn=cmd_icui)
    p = sub.add_parser("plasticos")
    p.add_argument("--gramos-unidad", type=float, required=True)
    p.add_argument("--unidades", type=float, required=True)
    p.add_argument("--cec-pct", type=float, help="%% de los gramos amparado por Certificación de Economía Circular")
    p.add_argument("--anio")
    p.set_defaults(fn=cmd_plasticos)
    p = sub.add_parser("ibua")
    p.add_argument("--ml-total", type=float, required=True)
    p.add_argument("--azucar-g-100ml", type=float, required=True)
    p.add_argument("--anio")
    p.set_defaults(fn=cmd_ibua)
    p = sub.add_parser("percepcion")
    p.add_argument("--pais", choices=["PE"], default="PE")
    p.add_argument("--condicion", choices=["general", "usados", "agravada"], default="general")
    p.set_defaults(fn=cmd_percepcion)
    args = ap.parse_args()
    json.dump(args.fn(args), sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
