#!/usr/bin/env python3
"""Auditor de IVA — detecta errores de clasificación, pendientes de conciliación y
proporciones incorrectas en un mes, por empresa. Implementa el catálogo de reglas de
Obsidian `concepts/detector-errores-financieros-tributarios.md` (A1–A7, B1–B6, C1–C3).

Uso:
  python3 iva_auditor.py --year 2026 --mes 8 [--empresa EZ,TUTTI] [--md salida.md] [--json salida.json] [--obsidian]
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _common as cm  # noqa: E402
from impuestos_pagos import declaraciones_simple  # noqa: E402

VAULT = Path.home() / "Documents/Cowork/JP Vault"
SEV_ORDER = {"alta": 0, "media": 1, "baja": 2, "info": 3}


def last_day(y, m):
    return (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day


class Audit:
    def __init__(self, c, co, year, mes):
        self.c, self.co, self.y, self.m = c, co, year, mes
        self.cid = co["id"]
        self.d0, self.d1 = f"{year}-{mes:02d}-01", f"{year}-{mes:02d}-{last_day(year, mes):02d}"
        self.findings = []
        self.taxes = {t["id"]: t for t in c.execute_kw("account.tax", "search_read", [[["company_id", "=", self.cid]]], {"fields": ["name", "amount", "type_tax_use"], "limit": 500})}

    # ---------- utilidades ----------
    def add(self, regla, sev, titulo, monto=None, detalle="", evidencia="", accion=""):
        self.findings.append({"empresa": self.co["alias"], "regla": regla, "severidad": sev, "titulo": titulo,
                              "monto": round(monto) if monto is not None else None, "detalle": detalle, "evidencia": evidencia, "accion": accion})

    def sr(self, model, dom, fields, limit=50000, **kw):
        return self.c.execute_kw(model, "search_read", [dom], {"fields": fields, "limit": limit, **kw})

    def bal(self, code_like, hasta=None, desde=None, measure="balance"):
        dom = [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", "<=", hasta or self.d1],
               ["account_id.code", "=like" if "%" in code_like else "=", code_like]]
        if desde:
            dom.append(["date", ">=", desde])
        g = self.c.execute_kw("account.move.line", "read_group", [dom, [f"{measure}:sum"], []], {"lazy": False})
        return (g[0].get(measure) or 0.0) if g else 0.0

    def tax_kind(self, tid):
        t = self.taxes.get(tid)
        if not t:
            return "otro"
        n = t["name"].lower()
        if t["amount"] < 0 or "rte" in n or "rete" in n:
            return "retencion"
        if "iva" in n or t["amount"] > 0:
            return "iva"
        return "otro"

    def iva_treatment(self, tax_ids):
        names = sorted(self.taxes[t]["name"] for t in tax_ids if self.tax_kind(t) == "iva" and t in self.taxes)
        return "/".join(names) if names else "SIN IVA"

    def ret_treatment(self, tax_ids):
        return "/".join(sorted(self.taxes[t]["name"] for t in tax_ids if self.tax_kind(t) == "retencion" and t in self.taxes)) or "sin retención"

    def periodo(self):
        """(inicio, fin, etiqueta) del período de IVA que cierra en este mes, o None si el mes no cierra período."""
        simple = self.co["alias"] != "EZ"
        n = 2 if simple else 4
        if self.m % n:
            return None
        ini = self.m - n + 1
        return f"{self.y}-{ini:02d}-01", self.d1, f"{cm.MESES[ini - 1]}-{cm.MESES[self.m - 1]}"

    # ---------- A. clasificación ----------
    def a_ventas(self):
        ls = self.sr("account.move.line", [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["invoice_date", ">=", self.d0], ["invoice_date", "<=", self.d1],
                                          ["move_id.move_type", "in", ["out_invoice", "out_refund"]], ["display_type", "=", "product"]],
                     ["product_id", "tax_ids", "account_id", "price_subtotal", "move_id", "partner_id"])
        byprod = collections.defaultdict(lambda: collections.defaultdict(float))
        acc_iva = collections.defaultdict(lambda: collections.defaultdict(float))
        cli_ret = collections.defaultdict(lambda: collections.defaultdict(float))
        ejemplos = collections.defaultdict(list)
        for l in ls:
            iva = self.iva_treatment(l["tax_ids"]); prod = l["product_id"][1] if l["product_id"] else "(sin producto)"
            byprod[prod][iva] += l["price_subtotal"]; ejemplos[(prod, iva)].append(l["move_id"][1])
            acc_iva[l["account_id"][1]][iva] += l["price_subtotal"]
            if "19%" in iva and l["partner_id"]:
                cli_ret[l["partner_id"][1]][self.ret_treatment(l["tax_ids"])] += l["price_subtotal"]
        for prod, d in byprod.items():
            sig = {k: v for k, v in d.items() if abs(v) > 50000}
            if len(sig) > 1:
                sev = "alta" if min(abs(v) for v in sig.values()) > 1_000_000 else "media"
                self.add("A1", sev, f"SKU con tratamiento de IVA inconsistente: {prod[:50]}", sum(abs(v) for v in sig.values()),
                         " | ".join(f"{k}: {cm.fmt(v)}" for k, v in sig.items()),
                         "; ".join(f"{k[1][:20]} → {', '.join(sorted(set(ejemplos[k]))[:3])}" for k in ejemplos if k[0] == prod and k[1] in sig),
                         "Definir con el contador el tratamiento único del SKU (gravado 19 %, exento o excluido) y corregir el impuesto en el producto.")
        for acc, d in acc_iva.items():
            low = acc.lower()
            if "devoluc" in low or "din" in low:
                continue
            if "gravad" in low and d.get("SIN IVA", 0) > 50000:
                self.add("A2", "alta", f"Cuenta gravada con ventas sin IVA: {acc[:45]}", d["SIN IVA"], f"SIN IVA {cm.fmt(d['SIN IVA'])} de {cm.fmt(sum(d.values()))}", "", "Revisar las facturas: o falta el IVA o la cuenta está mal.")
            if "gravad" not in low and "export" not in low and acc.startswith("41"):
                con_iva = {k: v for k, v in d.items() if k != "SIN IVA" and "excento" not in k.lower() and "exento" not in k.lower() and v > 50000}
                if con_iva:
                    self.add("A2", "alta", f"Cuenta excluida con IVA cobrado: {acc[:45]}", sum(con_iva.values()), " | ".join(f"{k}: {cm.fmt(v)}" for k, v in con_iva.items()), "", "Reclasificar la venta a la cuenta gravada o quitar el IVA.")
                exento = {k: v for k, v in d.items() if ("excento" in k.lower() or "exento" in k.lower()) and v > 50000}
                if exento:
                    self.add("A1", "media", f"Cuenta excluida con líneas marcadas 'exento': {acc[:45]}", sum(exento.values()), " | ".join(f"{k}: {cm.fmt(v)}" for k, v in exento.items()), "", "Exento ≠ excluido (el exento da descontable). Confirmar clasificación y unificar.")
        for cli, d in cli_ret.items():
            sig = {k: v for k, v in d.items() if v > 500_000}
            if len(sig) > 1:
                self.add("A3", "media", f"Cliente con retención aplicada a veces sí y a veces no: {cli[:45]}", sum(sig.values()), " | ".join(f"{k}: {cm.fmt(v)}" for k, v in sig.items()), "", "Verificar calidad del cliente (gran contribuyente / autorretenedor) y unificar la retención en su ficha.")

    def a_compras(self):
        pl = self.sr("account.move.line", [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", self.d0], ["date", "<=", self.d1],
                                          ["move_id.move_type", "in", ["in_invoice", "in_refund"]], ["display_type", "=", "product"]],
                     ["product_id", "partner_id", "price_subtotal"])
        gen = [l for l in pl if l["product_id"] and ("3202" in l["product_id"][1] or "registro mercantil" in l["product_id"][1].lower())]
        if pl and gen:
            share = len(gen) / len(pl)
            prov = collections.Counter(l["partner_id"][1] for l in gen if l["partner_id"]).most_common(5)
            self.add("A5", "alta" if share > 0.1 else "baja", f"Compras con producto genérico '[3202] Registro Mercantil (copia)': {len(gen)} de {len(pl)} líneas ({share:.0%})",
                     sum(l["price_subtotal"] for l in gen), "Top proveedores: " + ", ".join(f"{p} ({n})" for p, n in prov), "",
                     "Exigir producto real en cada compra: sin él, el IVA no puede atribuirse directo (art. 490 ET) y cae al prorrateo o al gasto.")
        tl = self.sr("account.move.line", [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", self.d0], ["date", "<=", self.d1], ["tax_line_id", "!=", False]],
                     ["account_id", "partner_id", "balance", "move_id", "tax_line_id"])
        gen_acc = [l for l in tl if len(cm.acc_code(l)) <= 6 or "accrued vat" in l["account_id"][1].lower() or "discountable vat" in l["account_id"][1].lower()]
        if gen_acc:
            moves = sorted({l["move_id"][1][:28] for l in gen_acc})
            taxn = collections.Counter(l["tax_line_id"][1] for l in gen_acc).most_common(3)
            self.add("A4", "alta", f"Impuestos/retenciones en cuentas genéricas de Odoo, fuera del PUC ({len(gen_acc)} líneas)", sum(abs(l["balance"]) for l in gen_acc),
                     f"Cuentas: {', '.join(sorted({l['account_id'][1] for l in gen_acc}))}. Impuestos: {', '.join(f'{t} ({n})' for t, n in taxn)}",
                     ", ".join(moves[:6]) + (" …" if len(moves) > 6 else ""),
                     "Corregir la cuenta por defecto del impuesto/diario que genera estas líneas; hoy se arregla con reclasificaciones manuales que no entran a la declaración si se olvidan.")
        mix = collections.defaultdict(lambda: collections.defaultdict(float))
        for l in tl:
            code = cm.acc_code(l)
            if l["partner_id"] and l["balance"] > 0:
                kind = "directo" if code in ("24081005", "24081010", "24081035") else ("prorrateo" if code.startswith("240815") else None)
                if kind:
                    mix[l["partner_id"][1]][kind] += l["balance"]
        for p, d in mix.items():
            if len(d) > 1 and min(d.values()) > 100_000:
                self.add("A6", "baja", f"Proveedor con IVA directo y prorrateo el mismo mes: {p[:45]}", sum(d.values()), " | ".join(f"{k}: {cm.fmt(v)}" for k, v in d.items()), "", "Revisar ítem por ítem: puede ser legítimo (insumos distintos) o codificación inconsistente.")
        costo = [l for l in tl if cm.acc_code(l).startswith("6135") or (cm.acc_code(l).startswith("5") and not cm.acc_code(l).startswith("511570"))]
        if costo:
            self.add("A7", "info", "IVA de compras llevado a costo/gasto directo (no descontable)", sum(l["balance"] for l in costo),
                     ", ".join(f"{k}: {cm.fmt(v)}" for k, v in sorted(collections.Counter({l['account_id'][1][:40]: 0 for l in costo}).items())[:0]) or f"{len(costo)} líneas; cuentas: " + ", ".join(sorted({l['account_id'][1][:35] for l in costo})[:4]),
                     "", "Si el insumo va a un SKU gravado, ese IVA era descontable. Requiere mapa insumo→producto.")

    # ---------- B. conciliación ----------
    def b_pendientes(self):
        drafts = self.sr("account.move", [["company_id", "=", self.cid], ["state", "=", "draft"], ["move_type", "in", ["out_invoice", "out_refund", "in_invoice", "in_refund"]], ["invoice_date", ">=", self.d0], ["invoice_date", "<=", self.d1]], ["name", "amount_total"])
        if drafts:
            self.add("B1", "alta", f"Facturas en borrador con fecha del mes: {len(drafts)}", sum(d["amount_total"] for d in drafts), ", ".join(d["name"] for d in drafts[:8]), "", "Contabilizar o cancelar antes de declarar.")
        y2, m2 = (self.y, self.m - 2) if self.m > 2 else (self.y - 1, self.m + 10)
        late = self.sr("account.move", [["company_id", "=", self.cid], ["state", "=", "posted"], ["move_type", "in", ["in_invoice", "in_refund"]], ["date", ">=", self.d0], ["date", "<=", self.d1], ["invoice_date", "<", f"{y2}-{m2:02d}-01"]], ["name", "invoice_date", "amount_tax", "partner_id"])
        if late:
            self.add("B2", "media", f"Compras contabilizadas este mes con factura de hace más de 2 meses: {len(late)}", sum(x["amount_tax"] for x in late), ", ".join(f"{x['name']} ({x['invoice_date']})" for x in late[:5]), "", "El IVA descontable extemporáneo tiene límite de períodos (art. 496 ET); verificar que aún sea descontable.")
        post = self.sr("account.move", [["company_id", "=", self.cid], ["state", "=", "posted"], ["move_type", "in", ["in_invoice", "in_refund"]], ["invoice_date", ">=", self.d0], ["invoice_date", "<=", self.d1], ["date", ">", self.d1]], ["name", "date", "amount_tax"])
        if post:
            self.add("B2", "info", f"Compras con factura de este mes contabilizadas después del cierre: {len(post)}", sum(x["amount_tax"] for x in post), ", ".join(f"{x['name']} ({x['date']})" for x in post[:5]), "", "Entran al período siguiente; normal si es poco.")
        sf = self.bal("13552005")
        if sf < -1000:
            self.add("B3", "alta", "Saldo a favor (13552005) NEGATIVO: se aplicó más saldo del que existía", sf, f"Saldo al {self.d1}: {cm.fmt(sf)}", "asientos_cuenta.py --cuenta 13552005", "Pedir al contador el soporte del saldo a favor aplicado; si no existe, hay impuesto sin pagar.")
        rv = self.bal("135517%")
        if rv > 1000:
            ult = self.sr("account.move.line", [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["account_id.code", "=like", "135517%"], ["credit", ">", 0], ["date", "<=", self.d1]], ["date"], limit=1, order="date desc")
            dias = (dt.date.fromisoformat(self.d1) - dt.date.fromisoformat(ult[0]["date"])).days if ult else 9999
            self.add("B4", "media" if dias > 240 else "info", f"IVA retenido a favor acumulado (135517): {cm.fmt(rv)}", rv, f"Última aplicación hace {dias} días", "", "Debe aplicarse en la siguiente declaración; si pasan más de dos períodos, hay retenciones sin usar.")
        per = self.periodo()
        if per and self.co["alias"] != "EZ":
            decl = [d for d in declaraciones_simple(self.c, self.co, self.y, self.m) if d["mes"] == self.m]
            if not decl:
                self.add("B5", "media", f"No hay asiento de declaración SIMPLE para {per[2]}", None, "", "", "Contabilizar la declaración (crédito a 24950205) para poder cruzar con el pago.")
            for d in decl:
                if abs(d["control"]) > 5000:
                    self.add("B5", "alta", f"Declaración SIMPLE {per[2]} no cuadra: control {cm.fmt(d['control'])}", d["control"], f"Total {cm.fmt(d['total'])} ≠ ICA+RST neto+IVA neto+sobrante", d["asiento"], "Revisar el asiento línea por línea.")
            b2408 = self.bal("2408%")
            if abs(b2408) > 100_000:
                self.add("B6", "media", f"Saldo en 2408 al cierre del bimestre: {cm.fmt(b2408)}", b2408, "Tras declarar, las cuentas de IVA deberían quedar en cero", "", "Identificar qué facturas quedaron fuera de la declaración (fecha posterior al asiento o cuenta genérica).")

    # ---------- C. proporciones ----------
    def c_proporciones(self):
        per = self.periodo()
        if per:
            p0, p1, lab = per
            g = self.c.execute_kw("account.move.line", "read_group", [[["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", p0], ["date", "<=", p1], ["account_id.code", "=like", "41%"]], ["balance:sum"], ["account_id"]], {"lazy": False})
            grav = sum(-r["balance"] for r in g if "gravad" in r["account_id"][1].lower() or "export" in r["account_id"][1].lower()); tot = sum(-r["balance"] for r in g)
            mix = grav / tot if tot > 0 else None
            # recuperado = créditos a 240815 dentro de asientos de declaración/pago (no facturas); expensado = débitos 511570
            fin_ext = f"{self.y + (self.m == 12)}-{(self.m % 12) + 1:02d}-{last_day(self.y + (self.m == 12), (self.m % 12) + 1):02d}"
            rows = self.sr("account.move.line", [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", p0], ["date", "<=", fin_ext], ["account_id.code", "=like", "240815%"], ["credit", ">", 0], ["move_id.move_type", "=", "entry"]], ["credit", "move_id"])
            mids = {r["move_id"][0] for r in rows}
            lines = cm.move_lines(self.c, sorted(mids))
            recuperado = expensado = 0.0
            for mid, ls in lines.items():
                cred = sum(l["credit"] for l in ls if cm.acc_code(l).startswith("240815"))
                gasto = sum(l["debit"] for l in ls if cm.acc_code(l).startswith("511570"))
                expensado += gasto; recuperado += max(cred - gasto, 0)
            pendiente = self.bal("240815%")
            if mix is not None and (recuperado + expensado) > 0:
                ratio = recuperado / (recuperado + expensado)
                sev = "alta" if abs(ratio - mix) > 0.05 else "info"
                self.add("C1", sev, f"Prorrateo {lab}: recuperado {ratio:.1%} vs venta gravada {mix:.1%}", recuperado + expensado,
                         f"Recuperado {cm.fmt(recuperado)} / a gasto {cm.fmt(expensado)}; pool aún abierto {cm.fmt(pendiente)}", "asientos OPV/PIMP del cierre",
                         "Si la diferencia supera 5 pp, revisar la base del prorrateo (ingresos gravados+exentos / total del período, art. 490 ET)." if sev == "alta" else "")
            elif mix is not None and pendiente > 0:
                self.add("C1", "info", f"Prorrateo {lab}: cierre aún no contabilizado (pool abierto {cm.fmt(pendiente)}; venta gravada {mix:.1%})", pendiente, "", "", "Volver a correr cuando se contabilice la declaración.")
        # C2: IVA generado / venta gravada del mes
        g = self.c.execute_kw("account.move.line", "read_group", [[["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", self.d0], ["date", "<=", self.d1], ["account_id.code", "=like", "41%"], ["move_id.move_type", "in", ["out_invoice", "out_refund"]]], ["balance:sum"], ["account_id"]], {"lazy": False})
        grav = sum(-r["balance"] for r in g if "gravad" in r["account_id"][1].lower())
        def _inv(code, measure):
            dom = [["parent_state", "=", "posted"], ["company_id", "=", self.cid], ["date", ">=", self.d0], ["date", "<=", self.d1],
                   ["account_id.code", "=like", code], ["move_id.move_type", "in", ["out_invoice", "out_refund"]]]
            g = self.c.execute_kw("account.move.line", "read_group", [dom, [f"{measure}:sum"], []], {"lazy": False})
            return (g[0].get(measure) or 0.0) if g else 0.0
        # solo facturas/NC: las reclasificaciones manuales (OPV) inflarían el IVA generado (falso positivo aprendido 2026-09-11)
        gen = _inv("240805%", "credit") - _inv("240806%", "credit") - _inv("240805%", "debit")
        if grav > 1_000_000:
            r = gen / grav
            if not 0.045 <= r <= 0.20:
                self.add("C2", "media", f"IVA generado / venta gravada del mes = {r:.1%} (esperado 5–19 %)", gen, f"IVA generado neto {cm.fmt(gen)} sobre venta gravada {cm.fmt(grav)}", "", "Buscar ventas gravadas sin IVA o IVA en cuentas genéricas.")
        # C3: tarifa efectiva SIMPLE del bimestre = (RST bruto + ICA) / ingresos brutos (41+42), comparada con
        # los bimestres anteriores de la misma empresa con ingresos comparables (>= 50 % del actual). Aprendido 2026-09-11:
        # el recibo SIMPLE es una sola tarifa que incluye ICA; mirar solo el RST (5115) confunde.
        if self.co["alias"] != "EZ" and self.m % 2 == 0:
            def bim(y, mm):
                d0, d1 = f"{y}-{mm - 1:02d}-01", f"{y}-{mm:02d}-{last_day(y, mm):02d}"
                ing = -self.bal("41%", desde=d0, hasta=d1) - self.bal("42%", desde=d0, hasta=d1)
                tot = self.bal("51159505", desde=f"{y}-{mm:02d}-01", hasta=d1, measure="debit") + self.bal("51150505", desde=f"{y}-{mm:02d}-01", hasta=d1, measure="debit")
                return ing, tot
            ing, tot = bim(self.y, self.m)
            if ing > 50_000_000 and tot > 0:
                cur = tot / ing
                hist = []
                for y in (self.y - 1, self.y):
                    for mm in range(2, 13, 2):
                        if (y, mm) >= (self.y, self.m):
                            break
                        i2, t2 = bim(y, mm)
                        if i2 >= 0.5 * ing and t2 > 0:
                            hist.append((f"{y} {cm.bimestre_label(mm // 2)}", t2 / i2))
                if hist:
                    prom = sum(h[1] for h in hist) / len(hist)
                    dev = cur / prom - 1
                    if abs(dev) > 0.15:
                        sev = "media" if dev < 0 else "info"
                        self.add("C3", sev, f"Tarifa efectiva SIMPLE (RST+ICA)/ingresos = {cur:.2%} vs {prom:.2%} en bimestres comparables ({dev:+.0%})",
                                 tot, f"Ingresos brutos {cm.fmt(ing)}; RST+ICA {cm.fmt(tot)}. Comparables: " + ", ".join(f"{h[0]} {h[1]:.2%}" for h in hist[-4:]),
                                 "51159505 + 51150505 vs 41+42", "Con tarifas progresivas, a más ingreso la tasa no baja: pedir la base declarada y la tarifa aplicada al contador." if dev < 0 else "Verificar si cambió el rango de tarifa o si faltó un descuento (saldo a favor, pagos electrónicos).")

    def run(self):
        for step in (self.a_ventas, self.a_compras, self.b_pendientes, self.c_proporciones):
            try:
                step()
            except Exception as e:  # una regla rota no tumba el reporte
                self.add("ERR", "info", f"Regla {step.__name__} falló: {e}", None, "", "", "Revisar el script.")
        self.findings.sort(key=lambda f: SEV_ORDER[f["severidad"]])
        return self.findings


def render_md(year, mes, allf):
    out = [f"---\ntype: reporte\ntags: [alquimia, impuestos, iva, auditoria]\nactualizado: {dt.date.today()}\n---\n",
           f"# Auditoría IVA {cm.MESES[mes - 1]} {year}\n", f"Generado {dt.datetime.now():%Y-%m-%d %H:%M} con `finanzas-ez/scripts/iva_auditor.py`. Reglas: [[concepts/detector-errores-financieros-tributarios]].\n"]
    cnt = collections.Counter(f["severidad"] for f in allf)
    out.append("**Resumen:** " + ", ".join(f"{cnt.get(s, 0)} {s}" for s in SEV_ORDER) + "\n")
    for emp in sorted({f["empresa"] for f in allf}):
        out.append(f"\n## {emp}\n\n| Sev | Regla | Hallazgo | Monto | Detalle | Acción |\n|---|---|---|---|---|---|")
        for f in [x for x in allf if x["empresa"] == emp]:
            out.append(f"| {f['severidad']} | {f['regla']} | {f['titulo']} | {cm.fmt(f['monto']) if f['monto'] is not None else ''} | {(f['detalle'] or '').replace('|', '/')[:160]}{(' · ' + f['evidencia'][:80]) if f['evidencia'] else ''} | {f['accion'][:160]} |")
    return "\n".join(out) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--year", type=int, required=True); ap.add_argument("--mes", type=int, required=True)
    ap.add_argument("--empresa"); ap.add_argument("--md"); ap.add_argument("--json")
    ap.add_argument("--obsidian", action="store_true", help=f"escribir la nota en {VAULT}/projects/alquimia-iva-auditoria-AAAA-MM.md")
    a = ap.parse_args()
    c = cm.client()
    allf = []
    for co in cm.pick_companies(cm.companies(c), a.empresa):
        allf += Audit(c, co, a.year, a.mes).run()
    for emp in sorted({f["empresa"] for f in allf}):
        print(f"\n===== {emp}")
        for f in [x for x in allf if x["empresa"] == emp]:
            print(f"[{f['severidad']:5}] {f['regla']:3} {f['titulo']}" + (f"  ({cm.fmt(f['monto'])})" if f["monto"] is not None else ""))
            if f["detalle"]: print(f"        {f['detalle'][:170]}")
            if f["evidencia"]: print(f"        evidencia: {f['evidencia'][:150]}")
            if f["accion"]: print(f"        → {f['accion'][:170]}")
    md = render_md(a.year, a.mes, allf)
    if a.md: Path(a.md).write_text(md); print(f"\nMD: {a.md}")
    if a.json: Path(a.json).write_text(json.dumps(allf, ensure_ascii=False, indent=1)); print(f"JSON: {a.json}")
    if a.obsidian:
        p = VAULT / "projects" / f"alquimia-iva-auditoria-{a.year}-{a.mes:02d}.md"; p.write_text(md); print(f"Obsidian: {p}")


if __name__ == "__main__":
    main()
