"""Segmentación del guion en escenas.

Unidad = escena, con id <titulo>:script:scNNN (el nº de escena del guion, con letra si la
lleva). Se hace en dos pasos:
  1. extraer_elementos: cada línea se clasifica por su sangría (x0) en cabecera, acción,
     personaje, acotación, diálogo o transición, con los rangos medidos en cada PDF
     (ingesta.toml), y las líneas seguidas del mismo tipo se juntan en un bloque.
  2. componer_escenas: los bloques se agrupan por escena y el texto se reconstruye como
     "PERSONAJE: (acotación) diálogo", para que se entienda sin la maquetación.
"""

import re

from ingesta.utilidades import agrupar_lineas, id_escena, unir_lineas

# Cabecera de escena: "12 INT. HOGWARTS - GREAT HALL - NIGHT 12". El número puede llevar
# letra, puede faltar al final y puede no haber INT./EXT. ("13B CLOSEUP - HARRY'S TRUNK 13B").
_CABECERA = re.compile(r"^(\d+[A-Z]?)\s+(.+?)(?:\s+\1)?$")

# Marcas de maquetación que no son texto: "(CONTINUED)", "(MORE)", "4 CONTINUED: 4",
# "4 CONTINUED: (2) 4", "3 OMITTED 3" y los rangos omitidos ("thru thru", "5 5", "& &").
_RUIDO = re.compile(r"\((?:CONTINUED|MORE)\)|(\d+[A-Z]?)\s+(?:OMITTED|CONTINUED:(?:\s+\(\d+\))?)\s+\1|(\d+[A-Z]?|thru|&)\s+\2")

# Para que un personaje no aparezca con variantes en meta.characters:
_EXTENSION = re.compile(r"\s*\((?:O\.S\.|V\.O\.|CONT'D)\)")  # fuera de plano, voz en off, continúa
_PUNT_FINAL = re.compile(r"[.,:;]+$")  # "HAGRID." -> "HAGRID"
_CERO_OCR = re.compile(r"(?<=[A-Z])0|0(?=[A-Z])")  # "R0N" -> "RON" (solo pegado a una letra)

# Tipos de línea que pueden ocupar varias líneas seguidas y formar un bloque
_TIPOS_MULTILINEA = ("accion", "dialogo", "acotacion")


def _tipo_linea(x0: float, conf: dict) -> str:
    """Tipo de una línea según su sangría. Fuera de todos los rangos: 'transicion' si está
    muy a la derecha ("CUT TO:") y si no 'otro'."""
    for tipo in ("numero_escena", "accion", "dialogo", "acotacion", "personaje"):
        minimo, maximo = conf[tipo]
        if minimo <= x0 <= maximo:
            return tipo
    return "transicion" if x0 >= conf["transicion_min"] else "otro"


def _partir_cabecera(cabecera: str) -> dict:
    """'INT. HOGWARTS - GREAT HALL - NIGHT' -> {int_ext: INT, location: HOGWARTS - GREAT HALL, time: NIGHT}."""
    m = re.match(r"^(INT|EXT)[\./]\s*(.*)$", cabecera)
    resto = m.group(2) if m else cabecera
    partes = [p.strip() for p in re.split(r"\s+-\s*|\s*-\s+", resto)]
    if len(partes) > 1:
        lugar, momento = " - ".join(partes[:-1]), partes[-1]
    else:
        lugar, momento = resto, ""
    return {"int_ext": m.group(1) if m else "", "location": lugar, "time": momento}


def personajes_de(cue: str) -> list[str]:
    """Nombres normalizados para meta.characters: 'HARRY/RON (O.S.)' -> ['HARRY', 'RON'].

    Quita (O.S.), (V.O.) y (CONT'D), separa los nombres que hablan a la vez ("/"), quita la
    puntuación final y cambia el cero leído como O. El texto de la escena no se toca.
    """
    nombres = []
    for nombre in _EXTENSION.sub("", cue).split("/"):
        nombre = _CERO_OCR.sub("O", _PUNT_FINAL.sub("", nombre.strip()))
        if nombre:
            nombres.append(nombre)
    return nombres


def extraer_elementos(paginas: list[dict], conf: dict) -> tuple[list[dict], dict]:
    """Recorre el guion y devuelve (elementos, estadísticas).

    Cada elemento es {scene, type, text, page}, en el orden del guion. Se salta la portada
    (página 1), lo que queda por encima de margen_superior (nº de página) y las marcas de
    maquetación. Las líneas con sangría que no encaja se tratan como acción, para no perder
    texto, y se anotan en estadísticas["lineas_otro"].
    """
    elementos: list[dict] = []
    est = {"lineas_otro": [], "lineas_previas": 0}
    escena = None  # nº de la escena actual (None antes de la primera cabecera)
    bloque: dict | None = None  # último bloque, al que se pueden sumar líneas

    for pag in paginas[1:]:
        top_anterior = None
        for linea in agrupar_lineas(pag["words"]):
            if linea["top"] < conf["margen_superior"] or _RUIDO.fullmatch(linea["text"]):
                continue
            texto, tipo = linea["text"], _tipo_linea(linea["x0"], conf)

            if tipo == "numero_escena":
                m = _CABECERA.match(texto)
                if m:
                    escena, bloque, top_anterior = m.group(1), None, linea["top"]
                    elementos.append({"scene": escena, "type": "heading", "text": m.group(2), "page": pag["page"]})
                    continue
                # Sangría de cabecera sin formato de cabecera (una acción que empieza por un número)
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"
            if escena is None:
                est["lineas_previas"] += 1
                continue
            if tipo == "otro":
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"

            acotacion_abierta = (
                bloque is not None and bloque["type"] == "acotacion" and not bloque["lineas"][-1].rstrip().endswith(")")
            )
            # Con sangría de acotación pero sin "(" ni acotación abierta: texto centrado (un cartel)
            if tipo == "acotacion" and not texto.startswith("(") and not acotacion_abierta:
                tipo = "accion"

            # La línea sigue el bloque anterior si es del mismo tipo multilínea, no hay un hueco
            # vertical entre las dos y, si es una acotación, la anterior no se había cerrado.
            # Personajes y transiciones ocupan una línea: siempre abren bloque.
            hueco = top_anterior is not None and linea["top"] - top_anterior > conf["salto_bloque"]
            continua = (
                bloque is not None
                and bloque["type"] == tipo
                and tipo in _TIPOS_MULTILINEA
                and not hueco
                and (tipo != "acotacion" or acotacion_abierta)
            )
            if not continua:
                bloque = {"scene": escena, "type": tipo, "lineas": [], "page": pag["page"]}
                elementos.append(bloque)
            bloque["lineas"].append(texto)
            top_anterior = linea["top"]

    for el in elementos:
        if "lineas" in el:  # las cabeceras ya tienen su texto
            el["text"] = unir_lineas(el.pop("lineas"))
    return elementos, est


def componer_escenas(elementos: list[dict], titulo: str) -> tuple[list[dict], list[tuple[str, str]]]:
    """Agrupa los elementos por escena y monta una unidad por escena.

    La acotación se pone delante del diálogo que la sigue. Si no la sigue un diálogo (un
    fallo de maquetación del original), queda como línea suelta y se devuelve también en la
    lista de acotaciones huérfanas [(escena, acotación)]. Devuelve (unidades, huérfanas).
    """
    escenas: dict[str, dict] = {}  # nº de escena -> {elementos, pages}
    for el in elementos:
        esc = escenas.setdefault(el["scene"], {"elementos": [], "pages": set()})
        esc["elementos"].append(el)
        esc["pages"].add(el["page"])

    unidades, huerfanas = [], []
    for num, esc in escenas.items():
        cabecera = next(e["text"] for e in esc["elementos"] if e["type"] == "heading")
        trozos = [cabecera]  # piezas del texto de la escena, en orden
        personajes = []  # normalizados, sin repetir, en orden de aparición
        hablante = None  # a quién pertenecen los diálogos siguientes (nombre tal cual)
        acotacion = None  # acotación que espera a su diálogo

        for el in esc["elementos"]:
            tipo = el["type"]
            if acotacion and tipo != "dialogo":
                trozos.append(acotacion)
                huerfanas.append((num, acotacion))
                acotacion = None
            if tipo == "personaje":
                hablante, acotacion = el["text"], None
                for p in personajes_de(el["text"]):
                    if p not in personajes:
                        personajes.append(p)
            elif tipo == "acotacion":
                acotacion = el["text"]
            elif tipo == "dialogo":
                delante = f"{acotacion} " if acotacion else ""
                trozos.append(f"{hablante or '?'}: {delante}{el['text']}")
                acotacion = None
            elif tipo in ("accion", "transicion"):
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
                },
            }
        )
    return unidades, huerfanas
