"""Limpieza y segmentación del guion en escenas

Unidad = escena, con id estable <title>:script:scNNN (num de escena original del guion).
Cada línea se clasifica por su sangría (x0) en: cabecera, acción, personaje,
acotación, diálogo o transición. El texto de la escena se reconstruye como
"PERSONAJE: (acotación) diálogo" para que sea legible sin el layout.
"""

import re

from ingesta.utilidades import agrupar_lineas, id_escena, unir_lineas

# Cabecera de escena: "12 INT. HOGWARTS - GREAT HALL - NIGHT 12" (el num se repite a ambos lados)
# Puede no llevar INT./EXT. ("13B CLOSEUP - HARRY'S TRUNK 13B") ni el num final ("62 INT. CLASSROOM - MORNING")
_CABECERA = re.compile(r"^(\d+[A-Z]?)\s+(.+?)(?:\s+\1)?$")
# Marcas de maquetación del guion que no son texto y se descartan:
#   "(CONTINUED)", "(MORE)", "4 CONTINUED: 4" / "4 CONTINUED: (2) 4"  (continuación entre páginas)
#   "3 OMITTED 3" y los rangos omitidos "thru thru", "5 5", "& &"
_RUIDO = re.compile(r"\((?:CONTINUED|MORE)\)|(\d+[A-Z]?)\s+(?:OMITTED|CONTINUED:(?:\s+\(\d+\))?)\s+\1|(\d+[A-Z]?|thru|&)\s+\2")
# Marcas que acompañan al nombre del personaje: fuera de plano (O.S.), voz en off (V.O.)
# y continuación del diálogo en otra página (CONT'D)
_EXTENSION = re.compile(r"\s*\((?:O\.S\.|V\.O\.|CONT'D)\)")

# PARA QUE NO SE REPITAN PERSONAJES EN LOS METADATOS:
# Puntuación espuria al final del nombre ("HAGRID." -> "HAGRID")
_PUNT_FINAL = re.compile(r"[.,:;]+$")
# Cero leído como O por el OCR, solo si está pegado a una letra ("R0N" -> "RON")
_CERO_OCR = re.compile(r"(?<=[A-Z])0|0(?=[A-Z])")

def _tipo_linea(x0: float, conf: dict) -> str:
    """Clasifica una línea según su sangría (x0), con los rangos medidos en ingesta.toml"""
    for tipo in ("numero_escena", "accion", "dialogo", "acotacion", "personaje"):
        lo, hi = conf[tipo] # límites inferior y superior del rango de sangria de este tipo
        if lo <= x0 <= hi: # si la línea empieza dentro del rango es de este tipo
            return tipo

    # Si no encaja en ningún rango
    # si está muy a la derecha es una transición ("CUT TO:")
    # si no es "otro" que extraer_elementos trata como acción para no perder texto
    return "transicion" if x0 >= conf["transicion_min"] else "otro"


def _partir_cabecera(cabecera: str) -> dict:
    """'INT. HOGWARTS - GREAT HALL - NIGHT' -> int_ext, location y time."""
    m = re.match(r"^(INT|EXT)[\./]\s*(.*)$", cabecera)
    resto = m.group(2) if m else cabecera  # cabecera sin el INT./EXT.
    partes = [p.strip() for p in re.split(r"\s+-\s*|\s*-\s+", resto)] # trozos separados por " - "
    tiempo = partes[-1] if len(partes) > 1 else ""  # el último trozo es el momento del día
    lugar = " - ".join(partes[:-1]) if len(partes) > 1 else resto  # el resto es el lugar
    return {"int_ext": m.group(1) if m else "", "location": lugar, "time": tiempo}


def personajes_de(cue: str) -> list[str]:
    """Nombres de personaje normalizados para los metadatos: 'HARRY/RON (O.S.)' -> ['HARRY', 'RON'].
 
    Quita las marcas (O.S.) y (V.O.), separa los nombres unidos con "/" cuando varios personajes hablan a la vez,
    elimina la puntuación final y corrige el cero leído como O por el OCR
    Solo afecta a meta.characters, el texto de la escena se deja tal cual
    """
    nombres = []
    for p in _EXTENSION.sub("", cue).split("/"):  # sin marcas y separado por "/"
        p = _CERO_OCR.sub("O", _PUNT_FINAL.sub("", p.strip()))  # "R0N." -> "RON"
        if p: # si queda algo tras limpiar, lo añadimos a la lista
            nombres.append(p)
    return nombres

def extraer_elementos(paginas: list[dict], conf: dict) -> tuple[list[dict], dict]:
    """Recorre el guion y devuelve la lista plana de elementos con su escena.
 
    Cada elemento es {scene, type, text, page}, 
    y las líneas consecutivas del mismo tipo se agrupan en un bloque.
    """  
    elementos: list[dict] = [] # resultado (elementos en orden de aparición)
    est = {"lineas_otro": [], "lineas_previas": 0} # líneas con sangría rara y líneas antes de la escena 1
    escena = None  # num de la escena actual (none hasta que se encuentra la primera cabecera)
    bloque: dict | None = None # último bloque abierto (varias líneas del mismo tipo)
    top_anterior = None # posición vertical de la línea anterior, para detectar huecos
 
    # La página 1 es la portada por eso la saltamos
    for pag in paginas[1:]:
        top_anterior = None # al cambiar de página no se compara con la anterior
        for linea in agrupar_lineas(pag["words"]):
            # Por encima del margen va la cabecera de la página (nº de página, título corrido): se descarta
            # Y las marcas de maquetación (CONTINUED, OMITTED...) tampoco son texto
            if linea["top"] < conf["margen_superior"] or _RUIDO.fullmatch(linea["text"]):
                continue
            texto, tipo = linea["text"], _tipo_linea(linea["x0"], conf)
            if tipo == "numero_escena":
                m = _CABECERA.match(texto)
                if m: # si coincide con el patrón de cabecera, es una nueva escena
                    # se guarda la cabecera y ningún bloque anterior puede continuar
                    bloque = None
                    escena = m.group(1) # num de escena, las líneas siguientes pertenecen a ella
                    # La cabecera se guarda como elemento propio, sin los números de los lados
                    elementos.append({"scene": escena, "type": "heading", "text": m.group(2), "page": pag["page"]})
                    top_anterior = linea["top"] # referencia para medir el hueco con la línea siguiente
                    continue
                # Si tiene sangría de cabecera pero sin formato de cabecera se trata como acción
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"
            if escena is None:
                est["lineas_previas"] += 1 # texto antes de la primera escena se ignora
                continue
            if tipo == "otro":
                # Sangría que no encaja en ningún rango se trata como acción para no perder texto
                est["lineas_otro"].append((pag["page"], texto[:40]))
                tipo = "accion"
            # Una acotación empieza por "(" o continúa otra sin cerrar; si no, es texto centrado (un cartel): acción
            if tipo == "acotacion" and not texto.startswith("(") and not (
                bloque and bloque["type"] == "acotacion" and not bloque["lineas"][-1].rstrip().endswith(")")
            ):
                tipo = "accion"
            # Esta línea continúa el bloque anterior o empieza uno nuevo?
            # - Acción, diálogo y acotación pueden ocupar varias líneas: si la anterior era
            #   del mismo tipo, se suma a ese bloque
            # - SALVO que haya un hueco vertical entre ellas (son párrafos distintos)
            #   o que la acotación anterior ya se cerrara con ")"
            # - Personaje y transición ocupan una sola línea, asi que siempre empiezan bloque nuevo
            hueco = top_anterior is not None and linea["top"] - top_anterior > conf["salto_bloque"]
            continua = (
                bloque is not None
                and bloque["type"] == tipo
                and tipo in ("accion", "dialogo", "acotacion")
                and not hueco
                and not (tipo == "acotacion" and bloque["lineas"][-1].rstrip().endswith(")"))
            )
            if not continua:
                # Bloque nuevo, se añade ya a elementos (en su orden) y se le irán sumando líneas
                bloque = {"scene": escena, "type": tipo, "lineas": [], "page": pag["page"]}
                elementos.append(bloque)
            bloque["lineas"].append(texto)
            top_anterior = linea["top"]
 
    # Al terminar, se unen las líneas de cada bloque en un solo texto
    for el in elementos: # recorre todos los elementos del guion
        if "lineas" in el: # tiene líneas sueltas? (las cabeceras no)
            el["text"] = unir_lineas(el.pop("lineas")) # las une y las guarda como text
    return elementos, est


def componer_escenas(elementos: list[dict], titulo: str) -> tuple[list[dict], list[tuple[str, str]]]:
    """Agrupa los elementos por escena y reconstruye el texto de cada una.

    Devuelve también las acotaciones que no van seguidas de diálogo (posible error de
    sangría en el PDF), que se conservan como texto suelto y se listan en las estadísticas.
    """
    huerfanas = [] # (num de escena, acotación) sin diálogo detrás

    # Agrupar los elementos por escena
    # elementos es una lista plana de todo el guion 
    # aquí se reparte por num de escena
    # {"12": {"elementos": [...], "pages": {14, 15}}, "13": {...}, ...}
    escenas: dict[str, dict] = {} # num de escena -> sus elementos y páginas
    for el in elementos:
        # setdefault crea la entrada vacía la primera vez que aparece la escena
        esc = escenas.setdefault(el["scene"], {"elementos": [], "pages": set()})
        esc["elementos"].append(el)
        esc["pages"].add(el["page"]) # set, cada página se guarda una sola vez

    # Construir una unidad por escena
    unidades = []
    for num, esc in escenas.items():
        cabecera = next(e["text"] for e in esc["elementos"] if e["type"] == "heading")
        trozos = [cabecera]  # piezas del texto de la escena, en orden; empieza por la cabecera
        personajes = []  # personajes que hablan en la escena, sin repetir y en orden de aparición
        hablante = None  # último personaje que ha aparecido (a él pertenecen los diálogos siguientes)
        acotacion = None  # acotación leída que espera a su diálogo para ponerse delante

        # Se recorren los elementos en el orden del guion
        for el in esc["elementos"]:
            t = el["type"]

            # Una acotación solo se pega al diálogo que la sigue
            # Si lo que viene no es un diálogo, se queda sola:
            # se añade como línea propia (nunca se descarta texto) y se anota como huérfana
            if acotacion and t != "dialogo":
                trozos.append(acotacion)
                huerfanas.append((num, acotacion))
                acotacion = None

            # Nuevo hablante
            # En el texto se usará el nombre tal cual aparece    
            if t == "personaje":
                hablante, acotacion = el["text"], None
                # y en los metadatos, normalizado (HARRY/RON (O.S.) -> HARRY, RON)
                for p in personajes_de(el["text"]):
                    if p not in personajes:
                        personajes.append(p)
            # No se escribe todavía, se guarda para ponerla delante del diálogo
            elif t == "acotacion":
                acotacion = el["text"]
            # "PERSONAJE: (acotación) diálogo"
            # si no hay acotación, solo "PERSONAJE: diálogo"
            # Si no se ha visto ningún personaje antes (no debería pasar), se pone "?" en su lugar
            elif t == "dialogo":
                pre = f"{acotacion} " if acotacion else ""
                trozos.append(f"{hablante or '?'}: {pre}{el['text']}")
                acotacion = None # la acotación ya se ha usado
            elif t in ("accion", "transicion"):
                # Descripción o "CUT TO:": se añaden tal cual
                trozos.append(el["text"])

        # Acotación al final de la escena sin diálogo detrás también es huérfana
        if acotacion:
            trozos.append(acotacion)
            huerfanas.append((num, acotacion))
        unidades.append(
            {
                "unit_id": id_escena(titulo, num), # ej hp1:script:sc012
                "title": titulo,
                "source": "script",
                "scene": num,
                "text": "\n\n".join(trozos), # piezas separadas por una línea en blanco
                "meta": {
                    "heading": cabecera, # cabecera completa
                    **_partir_cabecera(cabecera), # añade int_ext, location y time
                    "characters": personajes, # para filtrar escenas por personaje
                    "pages": sorted(esc["pages"]), # páginas del PDF de la escena, ordenadas
                },
            }
        )
    return unidades, huerfanas