"""Limpieza y segmentación del libro en capítulos y párrafos (A2 + A5=b).

Unidad = párrafo, con id estable <title>:book:chNN:pNNN (nº de párrafo dentro del capítulo).
"""

import re

from comun import agrupar_lineas, id_parrafo, unir_lineas

# Signos con los que puede terminar un párrafo; si la última línea de una página no
# acaba en uno de ellos, se supone que el párrafo sigue en la página siguiente.
_FIN_PARRAFO = re.compile(r"[.!?…”’\"—:]$")

NUMEROS = {
    n: i
    for i, n in enumerate(
        "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN ELEVEN TWELVE THIRTEEN "
        "FOURTEEN FIFTEEN SIXTEEN SEVENTEEN EIGHTEEN NINETEEN TWENTY".split(),
        start=1,
    )
}


def _es_negrita(linea: dict) -> bool:
    return all("Bold" in w["fontname"] for w in linea["words"])


def segmentar_libro(paginas: list[dict], conf: dict, titulo: str) -> tuple[list[dict], dict]:
    """Devuelve (unidades, estadísticas). No corrige nada: solo estructura el texto."""
    capitulos: list[dict] = []
    # Párrafo en construcción: lista de líneas y páginas
    parrafo: list[str] = []
    pags_parrafo: list[int] = []
    leyendo_titulo = False
    est = {"uniones_entre_paginas": 0, "guiones_unidos": [], "lineas_descartadas_previas": 0}

    def cerrar_parrafo():
        nonlocal parrafo, pags_parrafo
        if parrafo:
            texto = unir_lineas(parrafo, est["guiones_unidos"])
            capitulos[-1]["parrafos"].append({"text": texto, "pages": sorted(set(pags_parrafo))})
        parrafo, pags_parrafo = [], []

    for pag in paginas:
        palabras = [w for w in pag["words"] if conf["fuente_pie"] not in w["fontname"]]
        lineas = agrupar_lineas(palabras)
        top_anterior = None
        for linea in lineas:
            if _es_negrita(linea):
                m = re.fullmatch(r"CHAPTER (\w+)", linea["text"])
                if m:
                    if capitulos:
                        cerrar_parrafo()
                    capitulos.append({"num": NUMEROS[m.group(1)], "title": "", "parrafos": [], "page": pag["page"]})
                    leyendo_titulo = True
                elif leyendo_titulo:
                    capitulos[-1]["title"] = (capitulos[-1]["title"] + " " + linea["text"]).strip()
                # Las negritas antes del capítulo 1 son el título del libro y la autora
                top_anterior = None
                continue
            leyendo_titulo = False
            if not capitulos:
                est["lineas_descartadas_previas"] += 1
                continue
            if top_anterior is None:
                # Primera línea de texto de la página: el párrafo anterior sigue si no acabó en signo de cierre
                if parrafo and _FIN_PARRAFO.search(parrafo[-1].strip()):
                    cerrar_parrafo()
                elif parrafo:
                    est["uniones_entre_paginas"] += 1
            elif linea["top"] - top_anterior > conf["salto_parrafo"]:
                cerrar_parrafo()
            parrafo.append(linea["text"])
            pags_parrafo.append(pag["page"])
            top_anterior = linea["top"]
    cerrar_parrafo()

    unidades = []
    for cap in capitulos:
        for j, p in enumerate(cap["parrafos"], start=1):
            unidades.append(
                {
                    "unit_id": id_parrafo(titulo, cap["num"], j),
                    "title": titulo,
                    "source": "book",
                    "chapter": cap["num"],
                    "text": p["text"],
                    "meta": {"chapter_title": cap["title"], "pages": p["pages"]},
                }
            )
    est["capitulos"] = [
        {"num": c["num"], "title": c["title"], "page": c["page"], "parrafos": len(c["parrafos"])} for c in capitulos
    ]
    return unidades, est
