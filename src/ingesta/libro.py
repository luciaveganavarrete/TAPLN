"""Limpieza y segmentación del libro en capítulos y párrafos

Unidad = párrafo, con id <title>:book:chNN:pNNN (num de párrafo dentro del capítulo).
"""

import re

from ingesta.utilidades import agrupar_lineas, id_parrafo, unir_lineas

# Signos con los que puede terminar un párrafo 
# si la última línea de una página no acaba en uno de ellos, se supone que el párrafo sigue en la página siguiente
_FIN_PARRAFO = re.compile(r"[.!?…”’\"—:]$")

# Cabecera de capítulo en negrita: "CHAPTER ONE", "CHAPTER TWENTY-ONE", "Chapter 3"...
# No se interpreta el número escrito (ONE, TWENTY-ONE...), se numera por orden de aparición
_CAPITULO = re.compile(r"CHAPTER\s+.+", re.IGNORECASE)
# OJO!!!!
# Si un libro tiene un prólogo o un epílogo con otro formato de cabecera
# no se detectará como capítulo y habria que ampliar _CAPITULO

def _es_negrita(linea: dict) -> bool:
    """True si todas las palabras de la línea están en negrita (el nombre de la fuente contiene "Bold")"""
    return all("Bold" in w["fontname"] for w in linea["words"])


def segmentar_libro(paginas: list[dict], conf: dict, titulo: str) -> tuple[list[dict], dict]:
    """Divide el libro en capítulos y párrafos. Devuelve (unidades, estadísticas).
 
    Una unidad por párrafo, con su capítulo y sus páginas en los metadatos.
    No corrige nada: solo estructura el texto.
    """
    capitulos: list[dict] = []  # capítulos encontrados: {num, title, parrafos, page}
    # Último párrafo abierto: {"lineas": [...], "pages": {...}
    # None = el siguiente texto abre uno nuevo
    parrafo: dict | None = None
    leyendo_titulo = False  # True justo después de "CHAPTER X", las negritas siguientes son su título
    # Contadores para comprobar que la segmentación salió bien
    est = {"uniones_entre_paginas": 0, "lineas_descartadas_previas": 0}
 
    for pag in paginas:
        # Se descarta el pie de página ("Page N of 226 ...") por su fuente
        palabras = [w for w in pag["words"] if conf["fuente_pie"] not in w["fontname"]]
        lineas = agrupar_lineas(palabras) # palabras -> líneas, de arriba abajo
        top_anterior = None # posición vertical de la línea anterior (None = primera de la página)
        for linea in lineas:
            if _es_negrita(linea):
                # Las negritas son títulos ("CHAPTER ONE" abre un capítulo)
                if _CAPITULO.fullmatch(linea["text"]):
                    parrafo = None # el párrafo anterior era del capítulo anterior, no puede continuar
                    # El num de capítulo es su posición
                    capitulos.append({"num": len(capitulos) + 1, "title": "", "parrafos": [], "page": pag["page"]})
                    leyendo_titulo = True
                elif leyendo_titulo:
                    # Línea en negrita justo después de "CHAPTER X": es el título (puede ocupar varias líneas)
                    capitulos[-1]["title"] = (capitulos[-1]["title"] + " " + linea["text"]).strip()
                # Las negritas antes del capítulo 1 son el título del libro y la autora: se ignoran
                top_anterior = None
                continue
            leyendo_titulo = False # una línea normal, se acabó el título del capítulo
            if not capitulos:
                est["lineas_descartadas_previas"] += 1  # texto antes del capítulo 1 (portada por ejemplo)
                continue
            if top_anterior is None:
                # Primera línea de texto de la página, el párrafo anterior sigue si no acabó en signo de cierre
                if parrafo and _FIN_PARRAFO.search(parrafo["lineas"][-1].strip()):
                    parrafo = None # acabó justo al final de la página, la línea siguiente abre uno nuevo
                elif parrafo:
                    est["uniones_entre_paginas"] += 1  # el párrafo continúa en esta página
            elif linea["top"] - top_anterior > conf["salto_parrafo"]:
                # Hueco vertical mayor que el interlineado normal: párrafo nuevo
                parrafo = None
            if parrafo is None:
                # Párrafo nuevo: se añade ya a su capítulo (en su orden) y se le irán sumando líneas
                parrafo = {"lineas": [], "pages": set()}
                capitulos[-1]["parrafos"].append(parrafo)
            parrafo["lineas"].append(linea["text"])
            parrafo["pages"].add(pag["page"]) # set: cada página se guarda una sola vez
            top_anterior = linea["top"]
 
    # Al terminar, se unen las líneas de cada párrafo en un solo texto
    for cap in capitulos:
        for p in cap["parrafos"]:
            p["text"] = unir_lineas(p.pop("lineas"))
            p["pages"] = sorted(p["pages"])
 
    # Una unidad por párrafo, numerados dentro de su capítulo (p001, p002...)
    unidades = []
    for cap in capitulos:
        for j, p in enumerate(cap["parrafos"], start=1):
            unidades.append(
                {
                    "unit_id": id_parrafo(titulo, cap["num"], j), # ej. hp1:book:ch03:p012
                    "title": titulo,
                    "source": "book",
                    "chapter": cap["num"],
                    "text": p["text"],
                    "meta": {"chapter_title": cap["title"], "pages": p["pages"]},
                }
            )
    # Resumen por capítulo, para comprobar que salieron todos y con sentido
    est["capitulos"] = [
        {"num": c["num"], "title": c["title"], "page": c["page"], "parrafos": len(c["parrafos"])} for c in capitulos
    ]
    return unidades, est