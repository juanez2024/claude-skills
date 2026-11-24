#!/usr/bin/env python3
"""Live, read-only queries against the DIAN customs tariff (MUISCA WebArancel, Colombia).

No login, no API key, standard library only. Every call hits the official
source, so the output is what DIAN publishes for the query date.

Usage:
  dian_arancel.py estructura 1806            # tree under a chapter/heading/subheading
  dian_arancel.py notas 18                   # legal notes of the section and chapter
  dian_arancel.py indice "chocolate"         # official alphabetical index
  dian_arancel.py perfil 1806900090          # duty, VAT, agreements, trade remedies, documents
  dian_arancel.py perfil 1806900090 --pais peru
  dian_arancel.py perfil 1806900090 --fecha 20250115

Output is JSON on stdout. Errors go to stderr with exit code 1.
"""
import argparse
import html
import http.cookiejar
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://muisca.dian.gov.co/WebArancel/"
SOURCE = "DIAN - MUISCA, Consulta de Arancel (" + BASE + "DefMenuConsultas.faces)"
TIMEOUT = 60

# Popups of the "Perfil de la mercancía" page: key -> (page, componente)
MEASURES = {
    "gravamen": ("Gravamen", 3),
    "iva": ("Iva", 4),
    "otras_tarifas": ("OtrasTarifas", 5),
    "acuerdos": ("TarifasAcuerdo", 6),
    "proteccion_comercial": ("TarifaMedidaProteccionComercial", 7),
    "regimen_comercio": ("RegimenComercio", 9),
    "documentos_soporte": ("Documentos", 10),
    "restricciones": ("Restricciones", 20),
    "caracteristicas_especiales": ("CaracteristicasEspeciales", 25),
    "precios_referencia": ("PreciosReferencia", 11),
    "cupos": ("CuposMercancia", 56),
    "bienes_capital": ("BienCapital", 24),
    "descripciones_minimas": ("DescripcionesMinimas", 29),
}

# HS chapter -> section (roman numeral as shown by DIAN)
SECTIONS = [
    ("I", 1, 5), ("II", 6, 14), ("III", 15, 15), ("IV", 16, 24), ("V", 25, 27),
    ("VI", 28, 38), ("VII", 39, 40), ("VIII", 41, 43), ("IX", 44, 46), ("X", 47, 49),
    ("XI", 50, 63), ("XII", 64, 67), ("XIII", 68, 70), ("XIV", 71, 71), ("XV", 72, 83),
    ("XVI", 84, 85), ("XVII", 86, 89), ("XVIII", 90, 92), ("XIX", 93, 93),
    ("XX", 94, 96), ("XXI", 97, 98),
]


class Client:
    def __init__(self):
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        self.opener.addheaders = [("User-Agent", "Mozilla/5.0 (arancel-skill)")]

    def request(self, url, data=None):
        if data is not None:
            data = urllib.parse.urlencode(data).encode()
        full = urllib.parse.urljoin(BASE, url)
        last = None
        for attempt in range(3):
            try:
                raw = self.opener.open(full, data, timeout=TIMEOUT).read()
                try:
                    return raw.decode("utf-8")
                except UnicodeDecodeError:
                    return raw.decode("latin1")
            except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                last = exc
                time.sleep(2 * (attempt + 1))
        raise SystemExit(f"ERROR: no se pudo consultar DIAN ({full.split('?')[0]}): {last}")


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


def clean(fragment):
    txt = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", "", fragment)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", txt))
    return re.sub(r"\s+", " ", txt).strip()


def table_rows(page):
    """All table rows of a page as lists of non-empty cell texts."""
    page = re.sub(r"(?is)<script.*?</script>", "", page)
    rows = []
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        # Nested layout tables: the lazy match starts at the outer <tr>; keep the innermost row.
        cut = max(row.lower().rfind("<tr>"), row.lower().rfind("<tr "))
        if cut >= 0:
            row = row[cut:]
        cells = [clean(c) for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row)]
        if any(cells):
            rows.append(cells)
    return rows


def forms(page):
    out = []
    for m in re.finditer(r'(?s)<form id="([^"]+)"[^>]*action="([^"]+)"[^>]*>(.*?)</form>', page):
        fid, action, body = m.groups()
        fields = {}
        for inp in re.finditer(r"<input\b[^>]*>", body):
            tag = inp.group(0)
            name = re.search(r'name="([^"]+)"', tag)
            typ = re.search(r'type="([^"]+)"', tag)
            val = re.search(r'value="([^"]*)"', tag)
            if name:
                fields[name.group(1)] = (typ.group(1) if typ else "text", val.group(1) if val else "")
        out.append((fid, action, fields))
    return out


def submit(client, page, form_hint, extra):
    for fid, action, fields in forms(page):
        if form_hint in fid:
            data = {k: v for k, (t, v) in fields.items() if t in ("hidden", "text")}
            data.update({k.replace("~", fid): v for k, v in extra.items()})
            return client.request(action, data)
    fail("la página de DIAN cambió de estructura (formulario '%s' no encontrado)" % form_hint)


def digits(code):
    d = re.sub(r"\D", "", code or "")
    if not d:
        fail("código arancelario vacío o inválido: %r" % code)
    return d


def norm(text):
    text = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").upper()


def today():
    return time.strftime("%Y%m%d")


def iso(yyyymmdd):
    return "%s-%s-%s" % (yyyymmdd[:4], yyyymmdd[4:6], yyyymmdd[6:])


# ---------------------------------------------------------------- estructura

def result_rows(client, page):
    """Rows of a 'resultado' listing (code, description, internal id), following the pager."""
    pages = [page]
    opts = re.findall(r'<option value="(\d+)"', page[page.find("lblPaginaActual"):]) if "lblPaginaActual" in page else []
    hidden = re.search(r'name="(hdd[^"]+)"', page)
    select = re.search(r'<select[^>]*name="([^"]+lblPaginaActual)"', page)
    if hidden and select:
        for num in opts[1:]:
            for fid, action, fields in forms(pages[-1]):
                if "Resultado" in fid:
                    data = {k: v for k, (t, v) in fields.items() if t == "hidden"}
                    data[hidden.group(1)] = "1"
                    data[select.group(1)] = num
                    pages.append(client.request(action, data))
                    break
    rows = []
    for pg in pages:
        start = pg.find("Designaci")
        for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", pg[start:] if start > 0 else pg):
            ide = re.search(r"mostrarPerfil\((\d+)\)", row)
            cells = [clean(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
            if not ide or not cells:
                continue
            code = cells[0]
            desc = cells[-1]
            rows.append({"codigo": code, "descripcion": desc, "id_interno": ide.group(1),
                         "declarable": len(re.sub(r"\D", "", code)) == 10})
    return rows


def cmd_estructura(args):
    code = digits(args.codigo)
    if len(code) < 2:
        fail("ingrese al menos el capítulo (2 dígitos)")
    client = Client()
    page = client.request("DefConsultaNomenclaturaPorCodigo.faces")
    res = submit(client, page, "formConsultaNomenclaturas", {
        "~:codNomenclatura": code,
        "~:btConsultarNomenclatura.x": "5", "~:btConsultarNomenclatura.y": "5"})
    rows = result_rows(client, res)
    if not rows:
        fail("DIAN no devolvió nomenclaturas para %s (¿código inexistente?)" % code)
    return {"fuente": SOURCE, "pais": "CO", "fecha_consulta": iso(today()), "consulta": code,
            "nota": "Solo los códigos de 10 dígitos (declarable=true) se pueden declarar. "
                    "Las filas sin código son textos intermedios del desdoblamiento.",
            "filas": [{k: v for k, v in r.items() if k != "id_interno"} for r in rows]}


# --------------------------------------------------------------------- notas

def notes_popup(client, ide, label, fecha):
    page = client.request(
        "DefNotasNomeEstructuraPopUp.faces?numeroNomenclatura=%s&codigoNomenclatura=%s"
        "&fechaConsulta=%s&modoPresentacionSeleccionBO=dialogo" % (ide, urllib.parse.quote(label), fecha))
    out = []
    for row in table_rows(page):
        cells = [c for c in row if c]
        if cells and cells != ["DIAN - MUISCA"] and cells != [label]:
            out.append(" ".join(cells))
    return out


def cmd_notas(args):
    chap = digits(args.capitulo)[:2].zfill(2)
    fecha = args.fecha or today()
    client = Client()
    section = next((s for s, a, b in SECTIONS if a <= int(chap) <= b), None)
    out = {"fuente": SOURCE, "pais": "CO", "fecha_consulta": iso(fecha), "capitulo": chap, "seccion": section,
           "notas_seccion": [], "notas_capitulo": []}
    struct = client.request("DefConsultaEstructuraArancelaria.faces")
    for ide, label in re.findall(r"mostrarNota\((\d+), escape\('([^']+)'\)\)", struct):
        roman = html.unescape(label).split()[-1]
        if roman == section:
            out["notas_seccion"] = notes_popup(client, ide, "SECCION " + roman, fecha)
    page = client.request("DefConsultaNomenclaturaPorCodigo.faces")
    res = submit(client, page, "formConsultaNomenclaturas", {
        "~:codNomenclatura": chap,
        "~:btConsultarNomenclatura.x": "5", "~:btConsultarNomenclatura.y": "5"})
    m = re.search(r"mostrarPerfil\((\d+)\)", res)
    if not m:
        fail("DIAN no devolvió el capítulo %s" % chap)
    out["notas_capitulo"] = notes_popup(client, m.group(1), chap, fecha)
    if not out["notas_seccion"] and not out["notas_capitulo"]:
        out["nota"] = "DIAN no publica notas legales para esta sección/capítulo."
    return out


# -------------------------------------------------------------------- indice

def cmd_indice(args):
    client = Client()
    page = client.request("DefConsultaPorTextoIndiceAlfabetico.faces")
    res = submit(client, page, "formConsultaPorTextoIndice", {
        "~:textoBuscar": args.texto, "~:codAlcance": "SD",
        "~:btConsultarNomenclatura.x": "5", "~:btConsultarNomenclatura.y": "5"})
    rows = result_rows(client, res)
    return {"fuente": SOURCE + " - Índice alfabético arancelario", "pais": "CO", "fecha_consulta": iso(today()),
            "consulta": args.texto,
            "nota": "El índice es una ayuda de búsqueda y es incompleto: que no aparezca un término no "
                    "significa nada. Confirme siempre con 'estructura' y 'notas'.",
            "filas": [{k: v for k, v in r.items() if k != "id_interno"} for r in rows]}


# -------------------------------------------------------------------- perfil

def open_profile(client, code):
    page = client.request("DefConsultaGeneralNomenclaturas.faces")
    res = submit(client, page, "formConsultaNomenclaturas", {
        "~:codNomenclatura": code,
        "~:btConsultarNomenclatura.x": "5", "~:btConsultarNomenclatura.y": "5"})
    ide = re.search(r'strNomenclatura" value="(\d+)"', res)
    cod = re.search(r':codNomenclatura" value="(\d+)"', res)
    if not ide or not cod:
        return None, None, res
    return ide.group(1), cod.group(1), res


def measure(client, page_name, comp, ide, cod, fecha):
    page = client.request(
        "Def%sPopUp.faces?nomenclatura=%s&codNomenclatura=%s&componente=%s&regimen=1"
        "&fechaConsulta=%s&modoPresentacionSeleccionBO=dialogo" % (page_name, ide, cod, comp, fecha))
    page = re.sub(r"(?is)<script.*?</script>", "", page)
    header, data = None, []
    for head, body in re.findall(r"(?is)<thead[^>]*>(.*?)</thead>\s*<tbody[^>]*>(.*?)</tbody>", page):
        header = [clean(c) for c in re.findall(r"(?is)<th[^>]*>(.*?)</th>", head)]
        for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", body):
            cells = [clean(c) for c in re.findall(r"(?is)<td[^>]*>(.*?)</td>", row)]
            if any(cells):
                data.append(cells)
        break
    if not header:
        return []
    out = []
    for row in data:
        if len(row) < len(header):  # trailing empty columns (Hasta, Leg) are sometimes not rendered
            row = row + [""] * (len(header) - len(row))
        if len(row) == len(header):
            item = {h: v for h, v in zip(header, row) if h and h != "Leg" and v not in ("", "...")}
        else:  # ragged row: keep the raw cells rather than guess the columns
            item = {"celdas": [c for c in row if c and c != "..."]}
        if item:
            out.append(item)
    return out


def cmd_perfil(args):
    code = digits(args.codigo)
    if len(code) != 10:
        fail("'perfil' exige la subpartida completa de 10 dígitos (recibí %s). "
             "Use 'estructura %s' para ver las subpartidas declarables." % (code, code[:4]))
    fecha = args.fecha or today()
    client = Client()
    ide, cod, page = open_profile(client, code)
    if not ide:
        fail("DIAN no encontró la subpartida %s. Use 'estructura %s'." % (code, code[:4]))
    if cod != code:
        # MUISCA silently jumps to the first match when the code does not exist.
        fail("la subpartida %s no existe en el arancel colombiano (DIAN devolvió %s). "
             "Use 'estructura %s' para ver las aperturas vigentes." % (code, cod, code[:6]))
    start = page.find("Perfil de la mercanc")
    general = [c for row in table_rows(page[start:]) for c in row if c]
    cut = general.index("MEDIDAS") if "MEDIDAS" in general else len(general)
    general = general[:cut]

    def after(label):
        return general[general.index(label) + 1] if label in general[:-1] else ""

    out = {"fuente": SOURCE, "pais": "CO", "fecha_consulta": iso(fecha), "subpartida": code,
           "datos_generales": {
               "codigo": next((c for c in general if re.fullmatch(r"\d{4}\.\d\d\.\d\d\.\d\d", c)), code),
               "descripcion_jerarquica": after("Descripción"),
               "unidad_fisica": after("Unidad física")}}
    wanted = MEASURES if args.completo else {k: v for k, v in MEASURES.items()
                                               if k not in ("cupos", "bienes_capital", "precios_referencia",
                                                            "caracteristicas_especiales")}
    for key, (page_name, comp) in wanted.items():
        try:
            out[key] = measure(client, page_name, comp, ide, code, fecha)
        except SystemExit as exc:
            out[key] = {"error": str(exc)}
    if args.pais:
        target = norm(args.pais)
        for key in ("acuerdos", "proteccion_comercial"):
            rows = out.get(key)
            if isinstance(rows, list):
                kept = [r for r in rows if target in norm(r.get("País", "")) or not r.get("País")]
                out[key + "_paises_disponibles"] = sorted({r.get("País", "") for r in rows if r.get("País")})
                out[key] = kept
    out["lectura"] = (
        "gravamen = arancel general (NMF). acuerdos = arancel preferencial por país de ORIGEN; solo aplica con "
        "prueba de origen válida y cumpliendo las reglas del acuerdo; si el país no aparece, aplica el general. "
        "proteccion_comercial = antidumping/salvaguardias (se suman al arancel). otras_tarifas = otros gravámenes "
        "que DIAN parametriza por subpartida. Listas vacías = DIAN no registra esa medida para la subpartida. "
        "Si un país trae varias filas con tarifas distintas (p. ej. 'general' y 'casos diferenciales', o contingentes), "
        "DIAN no publica aquí la condición de cada una: repórtelas todas y no elija la más baja sin confirmar en el "
        "texto del acuerdo cuál cubre la mercancía. "
        "MUISCA no siempre refleja impuestos nacionales no aduaneros (ver references/colombia.md).")
    return out


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and choke on accents
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Consulta en vivo del arancel de aduanas de Colombia (DIAN MUISCA).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("estructura", help="árbol de partidas/subpartidas bajo un código (2 a 10 dígitos)")
    p.add_argument("codigo")
    p.set_defaults(fn=cmd_estructura)
    p = sub.add_parser("notas", help="notas legales de la sección y del capítulo")
    p.add_argument("capitulo")
    p.add_argument("--fecha", help="AAAAMMDD (por defecto hoy)")
    p.set_defaults(fn=cmd_notas)
    p = sub.add_parser("indice", help="búsqueda en el índice alfabético arancelario")
    p.add_argument("texto")
    p.set_defaults(fn=cmd_indice)
    p = sub.add_parser("perfil", help="tributos y medidas de una subpartida de 10 dígitos")
    p.add_argument("codigo")
    p.add_argument("--pais", help="filtra acuerdos y medidas de protección por país de origen")
    p.add_argument("--fecha", help="AAAAMMDD (por defecto hoy)")
    p.add_argument("--completo", action="store_true", help="incluye cupos, bienes de capital y precios de referencia")
    p.set_defaults(fn=cmd_perfil)
    args = ap.parse_args()
    if getattr(args, "fecha", None) and not re.fullmatch(r"\d{8}", args.fecha):
        fail("--fecha debe ser AAAAMMDD")
    json.dump(args.fn(args), sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
