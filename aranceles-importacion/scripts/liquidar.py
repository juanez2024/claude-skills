#!/usr/bin/env python3
"""Deterministic import-tax liquidation for Colombia (CO) and Peru (PE).

It only does arithmetic: every rate must come from the live query
(dian_arancel.py / sunat_arancel.py), never from memory. Amounts stay in the
currency you pass (normally USD); conversion to COP/PEN is done at the official
customs exchange rate of the declaration date, outside this script.

Examples:
  liquidar.py --pais CO --fob 10000 --flete 800 --seguro 50 --arancel 15 --iva 19
  liquidar.py --pais CO --cif 10850 --arancel 0 --iva 19 --antidumping-pct 12.5
  liquidar.py --pais CO --cif 10850 --arancel 0 --iva 19 --icui 20
  liquidar.py --pais PE --cif 10850 --arancel 6 --isc 0 --igv 15.5 --ipm 2.5 --percepcion 3.5
  liquidar.py --pais PE --fob 10000 --flete 800 --seguro-pct 1.5 --arancel 0 --igv 15.5 --ipm 2.5

Output is JSON on stdout.
"""
import argparse
import json
import sys
from decimal import Decimal, ROUND_HALF_UP


def D(x):
    return Decimal(str(x))


def money(x):
    return float(x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def pct(base, rate):
    return base * D(rate) / D(100)


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and choke on accents
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Liquidación de tributos de importación (CO / PE).")
    ap.add_argument("--pais", required=True, choices=["CO", "PE"])
    ap.add_argument("--cif", type=float, help="valor en aduana (CIF). Alternativa: --fob/--flete/--seguro")
    ap.add_argument("--fob", type=float)
    ap.add_argument("--flete", type=float, default=0.0)
    ap.add_argument("--seguro", type=float, help="prima de seguro pagada")
    ap.add_argument("--seguro-pct", type=float, help="si no hay póliza: %% sobre FOB (PE: tasa 'Seguro' de SUNAT)")
    ap.add_argument("--otros-gastos", type=float, default=0.0, help="otros gastos hasta el lugar de importación")
    ap.add_argument("--arancel", type=float, required=True, help="%% arancel/ad valorem aplicable (general o preferencial)")
    ap.add_argument("--derecho-especifico", type=float, default=0.0, help="derecho específico total, en la misma moneda")
    ap.add_argument("--antidumping-pct", type=float, default=0.0, help="%% sobre el valor en aduana")
    ap.add_argument("--antidumping-valor", type=float, default=0.0, help="monto fijo total")
    ap.add_argument("--iva", type=float, help="CO: %% IVA")
    ap.add_argument("--consumo", type=float, default=0.0, help="CO: %% impuesto nacional al consumo, si aplica")
    ap.add_argument("--icui", type=float, default=0.0,
                    help="CO: %% del impuesto a comestibles ultraprocesados (tómelo de fuera_arancel.py icui). "
                         "Base: valor en aduana + arancel + IVA (Concepto DIAN 18714 de 2023)")
    ap.add_argument("--otros-impuestos-pct", type=float, default=0.0,
                    help="CO: %% de otro impuesto nacional causado en la importación, si aplica")
    ap.add_argument("--otros-impuestos-base", choices=["cif_arancel", "cif_arancel_iva"], default="cif_arancel",
                    help="CO: base de ese otro impuesto; confírmela en la norma. Si hay duda, corra ambas")
    ap.add_argument("--otros-impuestos-valor", type=float, default=0.0,
                    help="monto fijo total de impuestos que no son ad valorem (p. ej. por gramo o por unidad), ya calculado")
    ap.add_argument("--isc", type=float, default=0.0, help="PE: %% ISC (sistema al valor)")
    ap.add_argument("--isc-valor", type=float, default=0.0, help="PE: ISC específico total")
    ap.add_argument("--igv", type=float, help="PE: %% IGV")
    ap.add_argument("--ipm", type=float, help="PE: %% IPM")
    ap.add_argument("--percepcion", type=float, default=0.0, help="PE: %% percepción del IGV")
    a = ap.parse_args()

    if a.cif is not None:
        cif = D(a.cif)
        base_detail = {"cif_informado": money(cif)}
    elif a.fob is not None:
        fob = D(a.fob)
        if a.seguro is not None:
            seguro = D(a.seguro)
        elif a.seguro_pct is not None:
            seguro = pct(fob, a.seguro_pct)
        else:
            sys.exit("ERROR: con --fob indique --seguro (prima) o --seguro-pct")
        cif = fob + D(a.flete) + seguro + D(a.otros_gastos)
        base_detail = {"fob": money(fob), "flete": money(D(a.flete)), "seguro": money(seguro),
                       "otros_gastos": money(D(a.otros_gastos))}
    else:
        sys.exit("ERROR: indique --cif o --fob")

    arancel = pct(cif, a.arancel) + D(a.derecho_especifico)
    antidumping = pct(cif, a.antidumping_pct) + D(a.antidumping_valor)
    out = {"pais": a.pais, "valor_en_aduana_cif": money(cif), "detalle_valor": base_detail, "lineas": []}

    def line(concepto, base, tasa, valor, nota=None):
        item = {"concepto": concepto, "base": money(base) if base is not None else None,
                "tasa_pct": tasa, "valor": money(valor)}
        if nota:
            item["nota"] = nota
        out["lineas"].append(item)

    line("Arancel (ad valorem)", cif, a.arancel, arancel,
         "incluye derecho específico" if a.derecho_especifico else None)
    if antidumping:
        line("Derechos antidumping / salvaguardia", cif, a.antidumping_pct or None, antidumping)

    if a.pais == "CO":
        if a.iva is None:
            sys.exit("ERROR: CO requiere --iva")
        base_iva = cif + arancel + antidumping
        iva = pct(base_iva, a.iva)
        line("IVA", base_iva, a.iva, iva, "base = valor en aduana + arancel (+ derechos antidumping)")
        total = arancel + antidumping + iva
        if a.consumo:
            consumo = pct(base_iva, a.consumo)
            line("Impuesto nacional al consumo", base_iva, a.consumo, consumo)
            total += consumo
        if a.icui:
            base_icui = base_iva + iva
            icui = pct(base_icui, a.icui)
            line("Impuesto a comestibles ultraprocesados (ICUI)", base_icui, a.icui, icui,
                 "no recuperable; base = valor en aduana + arancel + IVA (Concepto DIAN 18714 de 2023)")
            total += icui
        if a.otros_impuestos_pct:
            base_otros = base_iva + (iva if a.otros_impuestos_base == "cif_arancel_iva" else D(0))
            otros = pct(base_otros, a.otros_impuestos_pct)
            line("Otro impuesto nacional", base_otros, a.otros_impuestos_pct, otros,
                 "base usada: %s; confirme la base gravable en la norma del impuesto" % a.otros_impuestos_base)
            total += otros
        out["recuperable"] = {"iva_descontable": money(iva),
                              "nota": "el IVA es descontable si el importador es responsable y el bien da derecho"}
        out["costo_no_recuperable"] = money(total - iva)
    else:
        if a.igv is None or a.ipm is None:
            sys.exit("ERROR: PE requiere --igv y --ipm")
        isc = pct(cif + arancel, a.isc) + D(a.isc_valor)
        if isc:
            line("ISC", cif + arancel, a.isc or None, isc, "sistema al valor: base = CIF + ad valorem")
        base_igv = cif + arancel + antidumping + isc
        igv = pct(base_igv, a.igv)
        ipm = pct(base_igv, a.ipm)
        line("IGV", base_igv, a.igv, igv, "base = CIF + ad valorem + ISC + demás derechos")
        line("IPM", base_igv, a.ipm, ipm)
        total = arancel + antidumping + isc + igv + ipm
        recuperable = igv + ipm
        if a.percepcion:
            base_perc = cif + total
            perc = pct(base_perc, a.percepcion)
            line("Percepción del IGV", base_perc, a.percepcion, perc,
                 "pago a cuenta del IGV, no es costo ni entra en total_tributos; base = CIF + tributos de importación")
            out["percepcion_igv"] = money(perc)
            out["desembolso_total_con_percepcion"] = money(total + perc)
        out["recuperable"] = {"igv_ipm": money(recuperable),
                              "nota": "crédito fiscal si el importador tiene derecho a usarlo; la percepción, "
                                      "si se liquidó, es además un pago a cuenta que se recupera"}
        out["costo_no_recuperable"] = money(total - recuperable)

    if a.otros_impuestos_valor:
        fijo = D(a.otros_impuestos_valor)
        line("Otros impuestos (monto fijo informado)", None, None, fijo)
        total += fijo
        out["costo_no_recuperable"] = money(D(str(out["costo_no_recuperable"])) + fijo)
    out["total_tributos"] = money(total)
    out["carga_sobre_cif_pct"] = float((total / cif * 100).quantize(Decimal("0.01"))) if cif else None
    out["advertencia"] = ("Cálculo aritmético en la moneda de entrada. Las tasas deben venir de la consulta en vivo. "
                          "La liquidación oficial se hace en moneda local al tipo de cambio aduanero de la fecha.")
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
