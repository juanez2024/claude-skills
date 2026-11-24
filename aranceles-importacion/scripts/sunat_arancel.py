#!/usr/bin/env python3
"""Live, read-only queries against the SUNAT customs tariff (Peru, "Tratamiento arancelario por subpartida nacional").

No login, no API key, standard library only. Every call hits the official
source, so the output is what SUNAT publishes today.

Usage:
  sunat_arancel.py estructura 1806           # subpartidas nacionales under a heading (4 to 10 digits)
  sunat_arancel.py buscar chocolate          # text search over SUNAT descriptions
  sunat_arancel.py resoluciones "cobertura"  # classification rulings (precedents) by text or by code
  sunat_arancel.py perfil 1806900000         # ad valorem, ISC, IGV, IPM, agreements, restrictions
  sunat_arancel.py perfil 1806900000 --pais colombia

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

HOSTS = ["http://www.aduanet.gob.pe", "https://www.aduanet.gob.pe"]
PATH = "/itarancel/arancelS01Alias"
SOURCE = "SUNAT - Tratamiento arancelario por subpartida nacional (http://www.aduanet.gob.pe/itarancel/arancelS01Alias)"
TIMEOUT = 60


def fail(msg):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(1)


class Client:
    def __init__(self):
        jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
        self.opener.addheaders = [("User-Agent", "Mozilla/5.0 (arancel-skill)")]
        self.host = None

    def request(self, path, data=None):
        if data is not None:
            data = urllib.parse.urlencode(data, encoding="latin1").encode()
        last = None
        for host in ([self.host] if self.host else HOSTS):
            for attempt in range(2):
                try:
                    try:
                        raw = self.opener.open(host + path, data, timeout=TIMEOUT).read()
                    except urllib.error.HTTPError as exc:
                        if exc.code != 500:
                            raise
                        raw = exc.read()  # SUNAT serves its "no encontrado" pages (and some results) as 500
                    self.host = host
                    return fix(raw.decode("cp1252", errors="replace"))
                except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
                    last = exc
                    time.sleep(2 * (attempt + 1))
        fail("no se pudo consultar SUNAT (%s): %s" % (path.split("?")[0], last))


def fix(text):
    # SUNAT mixes encodings; these are the artefacts seen for Ñ / Ú inside upper-case text.
    return text.replace("Ã¿", "Ñ").replace("Ã‘", "Ñ").replace("Ãš", "Ú")


def clean(fragment):
    txt = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", "", fragment)
    txt = html.unescape(re.sub(r"<[^>]+>", " ", txt)).replace("\xa0", " ")
    return re.sub(r"\s+", " ", txt).strip()


def table_rows(page):
    page = re.sub(r"(?is)<script.*?</script>|<!--.*?-->", "", page)
    rows = []
    for row in re.findall(r"(?is)<tr[^>]*>(.*?)</tr>", page):
        low = row.lower()
        cut = max(low.rfind("<tr>"), low.rfind("<tr "))
        if cut >= 0:
            row = row[cut:]
        cells = [clean(c) for c in re.findall(r"(?is)<t[dh][^>]*>(.*?)</t[dh]>", row)]
        if any(cells):
            rows.append(cells)
    return rows


def digits(code):
    d = re.sub(r"\D", "", code or "")
    if not d:
        fail("código arancelario vacío o inválido: %r" % code)
    return d


def norm(text):
    text = unicodedata.normalize("NFD", text or "")
    return "".join(c for c in text if unicodedata.category(c) != "Mn").upper()


def search(client, code):
    """Runs the query that primes the server session; returns (listing page, detail page) or None."""
    client.request(PATH)
    res = client.request(PATH + "?accion=buscarPartida&esframe=1", {"cod_partida": code, "desc_partida": ""})
    if "No se encuentra partida" in res or "Error 500--" in res:
        return None
    listing = client.request("/itarancel/JSPListadoPartidaArancel.jsp")
    detail = client.request("/itarancel/JSPDetallePartidaArancel.jsp")
    if "Error 500--" in listing or "SUBPARTIDA NACIONAL" not in detail:
        return None
    return listing, detail


# SUNAT only accepts complete 10-digit codes; these tails find an existing one under a shorter prefix.
TAILS = ["000000", "100000", "110000", "101000", "111000", "100010", "110010", "190000", "900000",
         "200000", "210000", "001000", "000010", "109000", "901000", "900010", "120000", "300000"]


def nandina_candidates(code):
    """Existing NANDINA codes under a prefix, taken from the DIAN tree (CO and PE share the first 8 digits)."""
    try:
        import dian_arancel
        dc = dian_arancel.Client()
        page = dc.request("DefConsultaNomenclaturaPorCodigo.faces")
        res = dian_arancel.submit(dc, page, "formConsultaNomenclaturas", {
            "~:codNomenclatura": code,
            "~:btConsultarNomenclatura.x": "5", "~:btConsultarNomenclatura.y": "5"})
        out = []
        for row in dian_arancel.result_rows(dc, res):
            d = re.sub(r"\D", "", row["codigo"])
            if len(d) == 10:
                for cand in (d[:8] + "00", d):
                    if cand not in out:
                        out.append(cand)
        return out
    except (SystemExit, Exception):
        return []


def search_prefix(client, code):
    """SUNAT only answers complete, existing 10-digit codes: find one under the given prefix."""
    if len(code) == 10:
        return search(client, code)
    need = 10 - len(code)
    tried = []
    for cand in [code + t[:need] for t in TAILS[:6]] + nandina_candidates(code)[:12]:
        if cand in tried:
            continue
        tried.append(cand)
        found = search(client, cand)
        if found:
            return found
    return None


def listing_rows(listing):
    out = []
    for row in table_rows(listing):
        cells = [c for c in row if c]
        if not cells:
            continue
        code = cells[0] if re.fullmatch(r"[\d.]+", cells[0]) else ""
        desc = " ".join(cells[1:] if code else cells)
        if desc or code:
            out.append({"codigo": code, "descripcion": desc,
                        "declarable": len(re.sub(r"\D", "", code)) == 10})
    return out


def cmd_estructura(args):
    code = digits(args.codigo)
    if len(code) < 4:
        fail("SUNAT exige al menos la partida (4 dígitos)")
    client = Client()
    found = search_prefix(client, code)
    if not found:
        fail("SUNAT no devolvió subpartidas para %s. SUNAT solo acepta códigos completos: pase una subpartida "
             "nacional de 10 dígitos que exista (las 8 primeras cifras son NANDINA, iguales a las de Colombia), "
             "o use 'buscar <texto>'." % code)
    rows = listing_rows(found[0])
    return {"fuente": SOURCE, "pais": "PE", "fecha_consulta": time.strftime("%Y-%m-%d"), "consulta": code,
            "nota": "SUNAT muestra la partida consultada y sus vecinas, y OMITE los textos intermedios de 6 dígitos "
                    "(p. ej. el de 1806.20). Para comparar niveles use 'dian_arancel.py estructura': los textos "
                    "hasta el dígito 8 (NANDINA) son los mismos. Solo los códigos de 10 dígitos se pueden declarar.",
            "filas": rows}


def cmd_buscar(args):
    client = Client()
    client.request(PATH)
    res = client.request(PATH + "?accion=buscarPartida&esframe=1",
                         {"cod_partida": "", "desc_partida": args.texto.upper()})
    rows = []
    for row in table_rows(res):
        cells = [c for c in row if c]
        if len(cells) >= 2 and re.fullmatch(r"[\d.]{10,13}", cells[0]):
            rows.append({"codigo": cells[0], "descripcion": " ".join(cells[1:])})
    return {"fuente": SOURCE, "pais": "PE", "fecha_consulta": time.strftime("%Y-%m-%d"), "consulta": args.texto,
            "nota": "Búsqueda literal de SUNAT sobre descripciones abreviadas; una sola palabra funciona mejor. "
                    "Que no aparezca un término no significa nada: confirme con 'estructura'.",
            "filas": rows}


def cmd_resoluciones(args):
    q = args.consulta.strip()
    only_digits = re.sub(r"[\s.]", "", q)
    if only_digits.isdigit():
        crit, val = "1", only_digits
    else:
        if len(q) < 3:
            fail("el texto de búsqueda debe tener al menos 3 caracteres")
        crit, val = "2", q.upper()
    client = Client()
    page = client.request("/ol-ad-caInter/regclasInterS01Alias?cmbCriterio=%s&txtValor=%s"
                          % (crit, urllib.parse.quote(val, encoding="latin1")))
    rows = []
    for row in table_rows(page):
        cells = [c for c in row if c]
        if len(cells) >= 4 and re.fullmatch(r"[\d.]{10,13}", cells[0]):
            rows.append({"subpartida": cells[0], "mercancia": cells[1], "resolucion": cells[2], "publicada": cells[3]})
    return {"fuente": "SUNAT - Resoluciones de Clasificación Arancelaria "
                      "(http://www.aduanet.gob.pe/ol-ad-caInter/regclasInterS01Alias)",
            "pais": "PE", "fecha_consulta": time.strftime("%Y-%m-%d"), "consulta": q,
            "nota": "Precedentes: mercancías concretas que SUNAT ya clasificó. Obligan solo al solicitante, pero "
                    "muestran el criterio de la autoridad. Como PE y CO comparten NANDINA (8 dígitos), también "
                    "orientan la clasificación en Colombia. SUNAT muestra las más recientes primero.",
            "filas": rows[: args.max],
            **({"sugerencia": "Sin resultados. Por subpartida, SUNAT busca por prefijo: use un código que exista "
                              "(10 dígitos reales, no rellenado con ceros) o solo los 8 dígitos NANDINA, p. ej. 18062090."}
               if not rows else {})}


def parse_measures(detail):
    m = re.search(r"SUBPARTIDA NACIONAL\s*([\d.]+)", clean(detail))
    code = re.sub(r"\D", "", m.group(1)) if m else ""
    # One block per "TIPO DE PRODUCTO" (a subpartida can carry several tax treatments).
    blocks, current = [], None
    for row in table_rows(detail):
        cells = [c for c in row if c]
        if not cells:
            continue
        if cells[0].upper().startswith("TIPO DE PRODUCTO"):
            current = {"tipo_producto": " ".join(cells[1:])}
            blocks.append(current)
        elif current is not None and len(cells) == 2 and cells[0] != "Gravámenes Vigentes":
            current[cells[0].rstrip(":")] = cells[1]
    return code, blocks


def convention_rows(page):
    header, out = None, []
    for row in table_rows(page):
        if row and row[0] == "PAIS":
            header = row
            continue
        if header and len(row) == len(header):
            item = {h: v for h, v in zip(header, row) if v}
            if item.get("PAIS"):
                out.append(item)
    return out


def preferential(row, general):
    """Ad valorem payable under a convention row, when it can be computed from SUNAT's columns."""
    def num(text):
        m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", text or "")
        return float(m.group(1)) if m else None
    base = row.get("ARANCEL BASE/PREFERENCIAL", "")
    lib = num(row.get("PORCENTAJE LIBERADO ADV", ""))
    value = None
    if "/" in base:
        value = num(base.split("/")[1])
    elif lib is not None and lib >= 100:
        value = 0.0
    elif lib is not None and num(base) is not None:
        value = num(base) * (1 - lib / 100)
    if value is None:
        return None
    if general is not None:
        value = min(value, general)
    return round(value, 3)


def restriction_rows(page):
    out, seen = [], set()
    for row in table_rows(page):
        cells = [c for c in row if c]
        key = " | ".join(cells)
        if cells and key not in seen and not key.startswith("Retornar"):
            seen.add(key)
            out.append(cells if len(cells) > 1 else cells[0])
    return out


def cmd_perfil(args):
    code = digits(args.codigo)
    if len(code) != 10:
        fail("'perfil' exige la subpartida nacional completa de 10 dígitos (recibí %s). "
             "Use 'estructura %s' para ver las subpartidas declarables." % (code, code[:4]))
    client = Client()
    res = search(client, code)
    if not res:
        fail("la subpartida %s no existe en el arancel peruano. Use 'estructura %s' (o 'buscar <texto>') "
             "para ver las aperturas vigentes." % (code, code[:4]))
    listing, detail = res
    found, blocks = parse_measures(detail)
    if found != code or not blocks:
        fail("SUNAT no devolvió medidas para la subpartida %s (devolvió %r). "
             "Use 'estructura %s' para ver las aperturas vigentes." % (code, found, code[:4]))
    desc = [r for r in listing_rows(listing) if re.sub(r"\D", "", r["codigo"]) == code]
    out = {"fuente": SOURCE, "pais": "PE", "fecha_consulta": time.strftime("%Y-%m-%d"), "subpartida": code,
           "descripcion": desc[0]["descripcion"] if desc else "",
           "medidas_impositivas": blocks}
    q = "&cod_partida=" + code
    conv = convention_rows(client.request(PATH + "?accion=consultarConvenio" + q))
    out["convenios_paises_disponibles"] = sorted({r["PAIS"] for r in conv})
    if args.pais:
        target = norm(args.pais)[:10]  # SUNAT truncates country names to 10 chars
        conv = [r for r in conv if norm(r["PAIS"]).startswith(target) or target.startswith(norm(r["PAIS"]))]
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*%\s*", blocks[0].get("Ad / Valorem", ""))
    general = float(m.group(1)) if m else None
    for row in conv:
        pref = preferential(row, general)
        if pref is not None:
            row["ad_valorem_a_pagar_pct_calculado"] = pref
    out["convenios"] = conv
    out["restricciones"] = restriction_rows(client.request(PATH + "?accion=consultarPartidaRestriccion" + q))
    mins = client.request(PATH + "?accion=consultarPartidaDescripciones" + q)
    out["descripciones_minimas"] = [" ".join(c for c in row if c) for row in table_rows(mins)
                                    if any(c.startswith("DESCR") for c in row)]
    out["lectura"] = (
        "Valor Ad / Valorem = arancel general (NMF). convenios = preferencia por país de ORIGEN: "
        "'ARANCEL BASE/PREFERENCIAL' y 'PORCENTAJE LIBERADO ADV' (100% liberado = ad valorem 0%; "
        "'6%/0%' = base/preferencial); solo aplica con certificado de origen válido, y las filas con "
        "OBSERVACION o P.NALADISA aplican solo a la mercancía allí descrita. Seguro = tasa de la tabla "
        "de seguros que SUNAT usa cuando no hay póliza. N.A. = no aplica a la subpartida. "
        "ad_valorem_a_pagar_pct_calculado = lo que se pagaría con ese convenio (calculado; tope: el general). "
        "tipo_producto es el rótulo del tratamiento vigente (con un solo bloque no indica régimen especial). "
        "En convenios, un 'ARANCEL BASE' sin barra (p. ej. 9%) es el arancel base histórico del acuerdo sobre el "
        "que se aplica el porcentaje liberado, no lo que se paga. descripcion trae solo el último nivel: el texto "
        "completo de la jerarquía sale de 'dian_arancel.py estructura' (mismos 8 dígitos NANDINA). "
        "La percepción del IGV no sale en esta consulta (ver references/peru.md).")
    return out


def main():
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252 and choke on accents
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description="Consulta en vivo del arancel de aduanas del Perú (SUNAT).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("estructura", help="subpartidas nacionales bajo una partida (4 a 10 dígitos)")
    p.add_argument("codigo")
    p.set_defaults(fn=cmd_estructura)
    p = sub.add_parser("buscar", help="búsqueda por texto en las descripciones de SUNAT")
    p.add_argument("texto")
    p.set_defaults(fn=cmd_buscar)
    p = sub.add_parser("resoluciones", help="precedentes de clasificación de SUNAT por subpartida o por texto")
    p.add_argument("consulta")
    p.add_argument("--max", type=int, default=40)
    p.set_defaults(fn=cmd_resoluciones)
    p = sub.add_parser("perfil", help="tributos y medidas de una subpartida nacional de 10 dígitos")
    p.add_argument("codigo")
    p.add_argument("--pais", help="filtra convenios por país de origen")
    p.set_defaults(fn=cmd_perfil)
    args = ap.parse_args()
    json.dump(args.fn(args), sys.stdout, ensure_ascii=False, indent=1)
    print()


if __name__ == "__main__":
    main()
