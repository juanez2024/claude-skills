#!/usr/bin/env python3
"""Ficha financiera pública de una empresa colombiana por NIT o nombre.

Fuentes (públicas, sin auth):
  * Supersociedades SIIS (maestro + balance) y datos.gov.co prwj-nzxa (P&G con impuesto de renta).
  * Si no está en Supersociedades: REPS (prestadores de salud, dataset c36g-9fc2) para
    identificar IPS, y explicación de por qué no hay cifras (IPS → Supersalud; micro → no reporta).

Cifras en millones de COP (las fuentes reportan en miles). Uso:
  python3 empresa_publica.py --nit 890807529
  python3 empresa_publica.py --nombre "normandy" [--ciiu C1040]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
import urllib.parse
import urllib.request

SIIS = "https://siis.ia.supersociedades.gov.co/siis_backend/api/v1/qr"
SOCRATA_ER = "https://www.datos.gov.co/resource/prwj-nzxa.json"
REPS = "https://www.datos.gov.co/resource/c36g-9fc2.json"
STATUTORY = {2021: 31.0, 2022: 35.0, 2023: 35.0, 2024: 35.0, 2025: 35.0, 2026: 35.0}
PRIO = {"individual": 0, "separado": 1, "consolidado": 2}
CONCEPTS = {"ingresos de actividades ordinarias": "ingresos", "ganancia bruta": "bruta", "gastos de administracion": "admin",
            "gastos de ventas": "ventas", "costos financieros": "fin", "ganancia (perdida) antes de impuestos": "pretax",
            "ingreso (gasto) por impuestos": "tax", "ganancia (perdida)": "neta"}
UA = {"User-Agent": "finanzas-ez/1.0 (+antigravity)", "Content-Type": "application/json"}


def _get(url, params=None, timeout=90):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        return json.loads(r.read().decode())


def _post(url, body, timeout=90):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=UA, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        txt = r.read().decode()
    if not txt.startswith("{"):
        raise RuntimeError("SIIS rechazó la consulta (devolvió HTML). No usar sort/collapse/aggs.")
    return json.loads(txt)


def norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9 ()]", "", s).strip()


def prio(p):
    p = (p or "").lower()
    return next((v for k, v in PRIO.items() if k in p), 9)


def concept_key(c):
    c = norm(c).replace("prdida", "perdida").replace("administracin", "administracion")
    return CONCEPTS.get(c)


def nit_dv(nit9: str) -> int:
    primes = [3, 7, 13, 17, 19, 23, 29, 37, 41, 43, 47, 53, 59, 67, 71]
    s = sum(int(d) * p for d, p in zip(reversed(nit9), primes))
    r = s % 11
    return r if r < 2 else 11 - r


def parse_nit(raw: str):
    digits = re.sub(r"\D", "", raw)
    if len(digits) == 10:
        base, dv = digits[:9], int(digits[9])
        return base, dv, nit_dv(base) == dv
    return digits[:9], None, None


def siis(index, query, size=100):
    return [h["_source"] for h in _post(f"{SIIS}/{index}/_search", {"size": size, "query": query})["hits"]["hits"]]


def buscar(nombre, ciiu=None):
    must = [{"match": {"nombreEmpresa": {"query": nombre, "operator": "and"}}}]
    if ciiu:
        must.append({"match_phrase": {"actividadesEconomicas": ciiu}})
    best = {}
    for h in siis("siis_empresas", {"bool": {"must": must}}, 60):
        cur = best.get(h["NIT"])
        if cur is None or (h["fechaCorte"], -prio(h["puntoEntrada"])) > (cur["fechaCorte"], -prio(cur["puntoEntrada"])):
            best[h["NIT"]] = h
    rows = []
    for h in best.values():
        f = h.get("financieros") or {}
        rows.append((h["NIT"], h["nombreEmpresa"], h.get("ciudad"), (h.get("actividadesEconomicas") or [""])[0], h["fechaCorte"][:4], (f.get("ingresosEmpresa") or 0) / 1e3))
    return sorted(rows, key=lambda x: -x[5])


def ficha(nit):
    bal = siis("siis_financieros", {"term": {"NIT": nit}})
    by_year = {}
    for s in bal:
        y = int(s["fechaCorte"][:4]); pe = s["infoEmpresa"]["puntoEntrada"]
        if y not in by_year or prio(pe) < prio(by_year[y]["infoEmpresa"]["puntoEntrada"]):
            by_year[y] = s
    if not by_year:
        return None
    er = {}
    for r in _get(SOCRATA_ER, {"nit": nit, "periodo": "Periodo Actual", "$limit": 5000}):
        y = int(r["fecha_corte"][:4])
        if "consolidad" in r["punto_entrada"].lower():
            continue
        k = concept_key(r["concepto"])
        if not k:
            continue
        p = prio(r["punto_entrada"]); slot = er.setdefault(y, {"_prio": 9})
        if p < slot["_prio"]:
            er[y] = {"_prio": p}; slot = er[y]
        if p == slot["_prio"]:
            slot[k] = float(r["valor"]) / 1e3
    meta = by_year[max(by_year)]
    anios, prev = [], None
    for y in sorted(by_year):
        s = by_year[y]; ri, sf = s["resultadoIntegral"], s["situacionFinanciera"]; e = er.get(y, {})
        ing = e.get("ingresos", ri["ingreso"] / 1e3); neta = e.get("neta", ri["gananciaPerdida"] / 1e3)
        pretax, tax = e.get("pretax"), e.get("tax")
        emp = s.get("empleados") or {}
        anios.append({"anio": y, "punto": s["infoEmpresa"]["puntoEntrada"], "ingresos": ing, "var": (ing / prev - 1) if prev else None,
                      "bruta": e.get("bruta"), "admin": e.get("admin"), "ventas": e.get("ventas"), "fin": e.get("fin"),
                      "pretax": pretax, "tax": tax, "tasa": (tax / pretax) if (pretax or 0) > 0 and tax is not None else None,
                      "neta": neta, "activos": sf["activo"] / 1e3, "pasivos": sf["pasivo"] / 1e3, "patrimonio": sf["patrimonio"] / 1e3,
                      "roe": (neta / (sf["patrimonio"] / 1e3)) if sf["patrimonio"] else None,
                      "empleados": int((emp.get("hombres") or 0) + (emp.get("mujeres") or 0)) or None, "er": bool(e)})
        prev = ing
    return {"nombre": meta["nombreEmpresa"], "ciudad": meta.get("ciudad"), "departamento": meta.get("departamento"),
            "actividad": (meta.get("actividadesEconomicas") or [""])[0], "estado": meta.get("estado"),
            "constitucion": meta.get("fechaConstitucion"), "anios": anios}


def reps(nit):
    try:
        return _get(REPS, {"numeroidentificacion": nit, "$limit": 20}, timeout=60)
    except Exception:
        return []


def f(n, d=0):
    return "" if n is None else f"{n:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def p(x):
    return "" if x is None else f"{100 * x:.1f}%"


def print_ficha(nit, fc):
    print(f"\n{fc['nombre']}  NIT {nit}  |  {fc.get('ciudad')}, {fc.get('departamento')}  |  {fc.get('actividad')}")
    print(f"Constituida {fc.get('constitucion')}  |  estado Supersociedades: {fc.get('estado')}  |  cifras en MILLONES de COP")
    hdr = f"{'año':5}{'ingresos':>11}{'var':>8}{'m.bruto':>9}{'admin%':>8}{'vtas%':>7}{'UAI':>10}{'renta':>9}{'t.efect':>8}{'neta':>10}{'m.neto':>8}{'activos':>11}{'pasivos':>11}{'patrim.':>11}{'ROE':>7}{'empl':>6}"
    print(hdr)
    for a in fc["anios"]:
        ing = a["ingresos"] or 0
        print(f"{a['anio']:<5}{f(ing):>11}{p(a['var']):>8}{p((a['bruta'] or 0) / ing if ing and a['bruta'] is not None else None):>9}"
              f"{p((a['admin'] or 0) / ing if ing and a['admin'] is not None else None):>8}{p((a['ventas'] or 0) / ing if ing and a['ventas'] is not None else None):>7}"
              f"{f(a['pretax']):>10}{f(a['tax']):>9}{p(a['tasa']):>8}{f(a['neta']):>10}{p(a['neta'] / ing if ing else None):>8}"
              f"{f(a['activos']):>11}{f(a['pasivos']):>11}{f(a['patrimonio']):>11}{p(a['roe']):>7}{a['empleados'] or '':>6}")
    if any(not a["er"] for a in fc["anios"]):
        print("   (años sin detalle de P&G en datos.gov.co: ingresos y neta salen del SIIS; sin impuesto de renta)")
    print("   Tasa efectiva = impuesto / utilidad antes de impuestos (nominal 35% desde 2022). Pasivos ↓ con patrimonio ↑ = desendeuda; patrimonio ↑ > neta = no reparte dividendos o capitalizó.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--nit"); g.add_argument("--nombre")
    ap.add_argument("--ciiu"); ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    if a.nombre:
        rows = buscar(a.nombre, a.ciiu)
        if not rows:
            print("Sin resultados en Supersociedades. Puede ser cooperativa, persona natural, IPS (Supersalud) o microempresa no obligada.")
            return
        print(f"{'NIT':11}{'empresa':60}{'ciudad':24}{'CIIU':8}{'corte':6}{'ingresos MM':>13}")
        for nit, nom, ciu, act, corte, ing in rows:
            print(f"{nit:11}{nom[:59]:60}{str(ciu)[:23]:24}{str(act)[:7]:8}{corte:6}{f(ing):>13}")
        return
    nit, dv, ok = parse_nit(a.nit)
    if dv is not None:
        print(f"NIT {nit}-{dv}: dígito de verificación {'correcto' if ok else 'INCORRECTO (el correcto sería ' + str(nit_dv(nit)) + ')'}")
    fc = ficha(nit)
    if fc:
        if a.json:
            print(json.dumps({"nit": nit, **fc}, ensure_ascii=False, indent=1, default=str)); return
        print_ficha(nit, fc); return
    print(f"NIT {nit}: no reporta a Supersociedades.")
    r = reps(nit)
    if r:
        print("Está en el REPS (prestador de servicios de salud) → sus estados financieros los recibe Supersalud, no Supersociedades:")
        seen = set()
        for x in r:
            k = (x.get("nombreprestador"), x.get("nombresede"), x.get("municipiosededesc"))
            if k in seen: continue
            seen.add(k); print(f"   {x.get('nombreprestador')} | sede {x.get('nombresede')} | {x.get('municipiosededesc')} | {x.get('claseprestador')} | cód. {x.get('codigoprestador')}")
        print("   Supersalud publica catálogos por IPS solo hasta 2021 y su servidor solo responde desde Colombia/EE.UU. (ver references/recetas.md).")
    else:
        print("Tampoco está en el REPS. Probablemente microempresa/persona natural (no obligada) o vigilada por otra superintendencia. Fuentes que quedan: RUES (identidad), directorios (Informa/EMIS: rango de ventas, patrimonio, variaciones).")


if __name__ == "__main__":
    main()
