"""Limpieza y segmentación del guion en escenas (A2 + A4=a + A5=b).

Unidad = escena, con id estable <title>:script:scNNN (nº de escena original del guion).
Cada línea se clasifica por su sangría (x0) en: cabecera, acción, personaje,
acotación, diálogo o transición. El texto de la escena se reconstruye como
"PERSONAJE: (acotación) diálogo" para que sea legible sin el layout.
"""

import re

from comun import agrupar_lineas, id_escena, unir_lineas

_CABECERA = re.compile(r"^(\d+[A-Z]?)\s+((?:INT|EXT)[\./].*?)\s+\1$")
_NUM_PAGINA = re.compile(r"^\d+\.$")
_EXTENSION = re.compile(r"\s*\((?:O\.S\.|V\.O\.|CONT'D)\)")


def _tipo_linea(x0: float, conf: dict) -> str:
    for tipo in ("numero_escena", "accion", "dialogo", "acotacion", "personaje"):
        lo, hi = conf[tipo]
        if lo <= x0 <= hi:
            return tipo
    return "transicion" if x0 >= conf["transicion_min"] else "otro"


def _partir_cabecera(cabecera: str) -> dict:
    """'INT. HOGWARTS - GREAT HALL - NIGHT' -> int_ext, location y time."""
    m = re.match(r"^(INT|EXT)[\./]\s*(.*)$", cabecera)
    resto = m.group(2) if m else cabecera
    partes = [p.strip() for p in re.split(r"\s+-\s+", resto)]
    tiempo = partes[-1] if len(partes) > 1 else ""
    lugar = " - ".join(partes[:-1]) if len(partes) > 1 else resto
    return {"int_ext": m.group(1) if m else "", "location": lugar, "time": tiempo}


def personajes_de(cue: str) -> list[str]:
    """'HARRY/RON (O.S.)' -> ['HARRY', 'RON']. Solo normaliza la marca; no corrige erratas."""
    return [p.strip() for p in _EXTENSION.sub("", cue).split("/") if p.strip()]


def extraer_elementos(paginas: list[dict], conf: dict) -> tuple[list[dict], dict]:
    """Recorre el guion y devuelve la lista plana de elementos con su escena."""
    elementos: list[dict] = []
    est = {"guiones_unidos": [], "lineas_otro": [], "lineas_previas": 0}
    escena = None
    bloque: dict | None = None
    top_anterior = None

    def cerrar_bloque():
        nonlocal bloque
        if bloque:
            bloque["text"] = unir_lineas(bloque.pop("lineas"), est["guiones_unidos"])
            elementos.append(bloque)
        bloque = None

    # La página 1 es la portada
    for pag in paginas[1:]:
        top_anterior = None
        for linea in agrupar_lineas(pag["words"]):
            texto, tipo = linea["text"], _tipo_linea(linea["x0"], conf)
            if tipo == "transicion" and _NUM_PAGINA.match(texto):
                continue
            if tipo == "numero_escena":
                m = _CABECERA.match(texto)
                if m:
                    cerrar_bloque()
                    escena = m.group(1)
                    elementos.append({"scene": escena, "type": "heading", "text": m.group(2), "page": pag["page"]})
                    top_anterior = linea["top"]
                    continue
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"
            if escena is None:
                est["lineas_previas"] += 1
                continue
            if tipo == "otro":
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"
            # Personaje, acotación y transición siempre abren bloque; acción y diálogo
            # siguen el bloque anterior del mismo tipo salvo que haya hueco vertical.
            hueco = top_anterior is not None and linea["top"] - top_anterior > conf["salto_bloque"]
            continua = (
                bloque is not None
                and bloque["type"] == tipo
                and tipo in ("accion", "dialogo", "acotacion")
                and not hueco
                and not (tipo == "acotacion" and bloque["lineas"][-1].rstrip().endswith(")"))
            )
            if not continua:
                cerrar_bloque()
                bloque = {"scene": escena, "type": tipo, "lineas": [], "page": pag["page"]}
            bloque["lineas"].append(texto)
            top_anterior = linea["top"]
    cerrar_bloque()
    return elementos, est


def componer_escenas(elementos: list[dict], titulo: str) -> tuple[list[dict], list[tuple[str, str]]]:
    """Agrupa los elementos por escena y reconstruye el texto de cada una.

    Devuelve también las acotaciones que no van seguidas de diálogo (posible error de
    sangría en el PDF), que se conservan como texto suelto para el informe.
    """
    huerfanas = []
    escenas: dict[str, dict] = {}
    for el in elementos:
        esc = escenas.setdefault(el["scene"], {"elementos": [], "pages": set()})
        esc["elementos"].append(el)
        esc["pages"].add(el["page"])

    unidades = []
    for num, esc in escenas.items():
        cabecera = next(e["text"] for e in esc["elementos"] if e["type"] == "heading")
        trozos, personajes, correcciones = [cabecera], [], []
        hablante, acotacion = None, None
        for el in esc["elementos"]:
            correcciones += el.get("meta", {}).get("correcciones", [])
            t = el["type"]
            if acotacion and t != "dialogo":
                # Nunca se descarta texto: la acotación huérfana queda como línea propia
                trozos.append(acotacion)
                huerfanas.append((num, acotacion))
                acotacion = None
            if t == "personaje":
                hablante, acotacion = el["text"], None
                for p in personajes_de(el["text"]):
                    if p not in personajes:
                        personajes.append(p)
            elif t == "acotacion":
                acotacion = el["text"]
            elif t == "dialogo":
                pre = f"{acotacion} " if acotacion else ""
                trozos.append(f"{hablante or '?'}: {pre}{el['text']}")
                acotacion = None
            elif t in ("accion", "transicion"):
                trozos.append(el["text"])
        if acotacion:
            trozos.append(acotacion)
            huerfanas.append((num, acotacion))
        unidades.append(
            {
                "unit_id": id_escena(titulo, num),
                "title": titulo,
                "source": "script",
                "scene": num,
                "text": "\n\n".join(trozos),
                "meta": {
                    "heading": cabecera,
                    **_partir_cabecera(cabecera),
                    "characters": personajes,
                    "pages": sorted(esc["pages"]),
                    **({"correcciones": sorted(set(correcciones))} if correcciones else {}),
                },
            }
        )
    return unidades, huerfanas
