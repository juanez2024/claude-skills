#!/usr/bin/env python3
"""Own catalogue of goods already classified, so the same input always gets the same subheading.

The catalogue is a JSON file outside the skill folder (it survives skill updates):
  - $ARANCELES_CATALOGO if set (point it to a shared/synced folder to share one catalogue in a team)
  - otherwise ~/.aranceles-importacion/catalogo.json

It stores the classification DECISION (subheading per country, reasoning, confidence).
It never stores rates: duties and taxes are always re-read live from DIAN / SUNAT.

Usage:
  catalogo.py buscar "tapa pet"
  catalogo.py buscar 3923509000
  catalogo.py guardar --nombre "Tapa PET compotera 110 ml" --co 3923509000 --pe 3923509000 \\
        --confianza alta --sustento "RGI 1 y 6; precedente SUNAT R-000111-2021" \\
        [--descripcion "..."] [--alias "tapa presion"] [--proveedor "..."] [--origen China] [--por "Valentina"]
  catalogo.py listar
  catalogo.py exportar catalogo.csv
  catalogo.py importar otro_catalogo.json      # merges entries from a colleague's file
  catalogo.py ruta
"""
import argparse
import csv
import json
import os
import re
import sys
import time
import unicodedata

FIELDS = ["nombre", "descripcion", "alias", "proveedor", "origen", "co", "pe", "confianza", "sustento", "por",
          "fecha", "historial"]


def path():
    custom = os.environ.get("ARANCELES_CATALOGO")
    if custom:
        return os.path.expanduser(custom)
    return os.path.join(os.path.expanduser("~"), ".aranceles-importacion", "catalogo.json")


def load(p=None):
    p = p or path()
    if not os.path.exists(p):
        return []
    with open(p, encoding="utf-8") as fh:
        data = json.load(fh)
    return data.get("items", []) if isinstance(data, dict) else data


def save(items):
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump({"version": 1, "items": items}, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def norm(text):
    text = unicodedata.normalize("NFD", str(text or ""))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def code(value, flag):
    if not value:
        return ""
    d = re.sub(r"\D", "", value)
    if len(d) != 10:
        sys.exit("ERROR: %s debe ser una subpartida de 10 dígitos (recibí %r)" % (flag, value))
    return d


def key(item):
    return norm(item.get("nombre")).strip()


def haystack(item):
    return norm(" ".join(str(item.get(f, "")) for f in ("nombre", "descripcion", "alias", "proveedor")))


def cmd_buscar(args):
    items = load()
    q = args.texto.strip()
    d = re.sub(r"[\s.]", "", q)
    if d.isdigit() and len(d) >= 4:
        hits = [i for i in items if i.get("co", "").startswith(d) or i.get("pe", "").startswith(d)]
    else:
        tokens = [t for t in norm(q).split() if len(t) > 1]
        scored = []
        for i in items:
            h = haystack(i)
            n = sum(1 for t in tokens if t in h)
            if tokens and n == len(tokens):
                scored.append((2, i))
            elif tokens and n >= max(1, len(tokens) - 1) and len(tokens) > 1:
                scored.append((1, i))
        hits = [i for s, i in sorted(scored, key=lambda x: -x[0])]
    return {"catalogo": path(), "consulta": q, "coincidencias": hits,
            "nota": "Una coincidencia es una decisión previa sobre ESA mercancía: úsela solo si la mercancía de ahora "
                    "es la misma (misma composición y presentación). Las tarifas se consultan siempre en vivo."}


def cmd_guardar(args):
    items = load()
    entry = {"nombre": args.nombre.strip(), "descripcion": args.descripcion or "", "alias": args.alias or "",
             "proveedor": args.proveedor or "", "origen": args.origen or "",
             "co": code(args.co, "--co"), "pe": code(args.pe, "--pe"),
             "confianza": (args.confianza or "").lower(), "sustento": args.sustento or "",
             "por": args.por or "", "fecha": time.strftime("%Y-%m-%d"), "historial": []}
    if not entry["co"] and not entry["pe"]:
        sys.exit("ERROR: indique al menos --co o --pe")
    for idx, old in enumerate(items):
        if key(old) == key(entry):
            changed = (old.get("co"), old.get("pe")) != (entry["co"] or old.get("co"), entry["pe"] or old.get("pe"))
            hist = old.get("historial", [])
            if changed:
                hist = hist + [{k: old.get(k, "") for k in ("co", "pe", "confianza", "sustento", "por", "fecha")}]
            for f in ("descripcion", "alias", "proveedor", "origen", "co", "pe", "confianza", "sustento", "por"):
                if not entry[f]:
                    entry[f] = old.get(f, "")
            entry["historial"] = hist
            items[idx] = entry
            save(items)
            return {"catalogo": path(), "accion": "reclasificado" if changed else "actualizado", "item": entry}
    items.append(entry)
    save(items)
    return {"catalogo": path(), "accion": "creado", "item": entry}


def cmd_listar(args):
    items = sorted(load(), key=lambda i: (i.get("co") or i.get("pe") or "", key(i)))
    return {"catalogo": path(), "total": len(items),
            "items": [{k: i.get(k, "") for k in ("nombre", "co", "pe", "confianza", "origen", "fecha")} for i in items]}


def cmd_exportar(args):
    items = load()
    with open(args.archivo, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(FIELDS[:-1])
        for i in items:
            w.writerow([i.get(f, "") for f in FIELDS[:-1]])
    return {"exportado": os.path.abspath(args.archivo), "total": len(items)}


def cmd_importar(args):
    incoming = load(args.archivo)
    items = load()
    by_key = {key(i): i for i in items}
    nuevos, conflictos = 0, []
    for inc in incoming:
        k = key(inc)
        if not k:
            continue
        cur = by_key.get(k)
        if cur is None:
            items.append(inc)
            by_key[k] = inc
            nuevos += 1
        elif (cur.get("co"), cur.get("pe")) != (inc.get("co"), inc.get("pe")):
            conflictos.append({"nombre": inc.get("nombre"), "aqui": {"co": cur.get("co"), "pe": cur.get("pe")},
                               "entrante": {"co": inc.get("co"), "pe": inc.get("pe")}})
    save(items)
    return {"catalogo": path(), "agregados": nuevos, "conflictos_sin_tocar": conflictos,
            "nota": "Los conflictos no se sobrescriben: decida cuál es la correcta y use 'guardar'."}


def cmd_ruta(args):
    return {"catalogo": path(), "existe": os.path.exists(path()), "total": len(load()),
            "compartir": "Defina la variable de entorno ARANCELES_CATALOGO apuntando a un archivo en una carpeta "
                         "compartida (p. ej. Google Drive sincronizado) para que el equipo use un solo catálogo."}


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Catálogo propio de mercancías ya clasificadas.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("buscar"); p.add_argument("texto"); p.set_defaults(fn=cmd_buscar)
    p = sub.add_parser("guardar")
    p.add_argument("--nombre", required=True)
    for f in ("descripcion", "alias", "proveedor", "origen", "co", "pe", "sustento", "por"):
        p.add_argument("--" + f)
    p.add_argument("--confianza", choices=["alta", "media", "baja", "Alta", "Media", "Baja"])
    p.set_defaults(fn=cmd_guardar)
    p = sub.add_parser("listar"); p.set_defaults(fn=cmd_listar)
    p = sub.add_parser("exportar"); p.add_argument("archivo"); p.set_defaults(fn=cmd_exportar)
    p = sub.add_parser("importar"); p.add_argument("archivo"); p.set_defaults(fn=cmd_importar)
    p = sub.add_parser("ruta"); p.set_defaults(fn=cmd_ruta)
    args = ap.parse_args()
    json.dump(args.fn(args), sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
