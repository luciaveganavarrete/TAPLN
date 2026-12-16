"""Segmentación del libro en capítulos y párrafos.

Unidad = párrafo, con id <titulo>:book:chNN:pNNN (el nº de párrafo empieza en 1 en cada
capítulo). Todo se decide por la maquetación del PDF, con los parámetros de la [[fuente]]
en ingesta.toml:
  - sangria_parrafo = [empieza párrafo, centrada]: x0 a partir del cual una línea abre
    párrafo nuevo o va centrada (membretes, carteles);
  - hueco_bloque: hueco vertical que rodea listas, cartas y versos.
"""

import re

from ingesta.utilidades import agrupar_lineas, id_parrafo, unir_lineas

# Cabecera de capítulo, línea completa: "CHAPTER 3" o "Chapter12" (así viene en hp3).
# Los capítulos se numeran por orden de aparición, sin leer el número. No se exige negrita
# porque hay texto normal en negrita (el howler de hp2). Un prólogo o epílogo con otra
# cabecera no se reconocería como capítulo.
_CAPITULO = re.compile(r"CHAPTER\s*\d+", re.IGNORECASE)

# Separador de escena ("* * *"): no es texto del libro, se omite.
_SEPARADOR = re.compile(r"(\*\s*)+")


def _avanzar(parrafos: list[dict], j: int, sigue) -> int:
    """Primer índice desde j cuyo párrafo no cumple `sigue`."""
    while j < len(parrafos) and sigue(parrafos[j]):
        j += 1
    return j


def _fin_de_verso(parrafos: list[dict], inicio: int, fin: int) -> int:
    """Fin de un bloque sin hueco de cierre: si su primera línea abre comillas, llega hasta
    la línea que las cierra (un verso); si no, el bloque es solo su primera línea."""
    primera = parrafos[inicio]["lineas"][0]
    if primera.count("“") <= primera.count("”"):
        return inicio + 1
    cierre = next((k for k in range(inicio, fin) if "”" in parrafos[k]["lineas"][0]), None)
    return inicio + 1 if cierre is None else cierre + 1


def _unir_bloques(parrafos: list[dict], conf: dict) -> tuple[list[dict], int]:
    """Une en una sola unidad los bloques que no son prosa. Devuelve (párrafos, nº de bloques).

    En el PDF cada línea de una lista, carta o verso va sangrada o centrada, así que sale
    como un párrafo de una línea. Se unen, siempre entre párrafos de una línea:
      - las líneas centradas seguidas (membretes, carteles);
      - las que van desde un hueco >= hueco_bloque hasta justo antes del siguiente
        (listas, direcciones, firmas, cartas, versos);
      - sin hueco de cierre, un verso entre comillas hasta la línea que las cierra.
    """
    hueco_min, x0_centrada = conf["hueco_bloque"], conf["sangria_parrafo"][1]

    def una_linea(p: dict) -> bool:
        return len(p["lineas"]) == 1

    def centrada(p: dict) -> bool:
        return una_linea(p) and p["x0"] > x0_centrada

    def tras_hueco(p: dict) -> bool:
        # p["hueco"]: distancia a la línea anterior (None si es la primera de la página)
        return p["hueco"] is not None and p["hueco"] >= hueco_min

    salida, bloques, inicio = [], 0, 0
    while inicio < len(parrafos):
        p = parrafos[inicio]
        if centrada(p):
            fin = _avanzar(parrafos, inicio + 1, centrada)
        elif una_linea(p) and tras_hueco(p):
            fin = _avanzar(parrafos, inicio + 1, lambda q: una_linea(q) and not tras_hueco(q))
            if not (fin < len(parrafos) and tras_hueco(parrafos[fin])):
                fin = _fin_de_verso(parrafos, inicio, fin)
        else:
            fin = inicio + 1
        if fin - inicio > 1:
            grupo = parrafos[inicio:fin]
            p = {"lineas": [l for q in grupo for l in q["lineas"]], "pages": set().union(*(q["pages"] for q in grupo))}
            bloques += 1
        salida.append(p)
        inicio = fin
    return salida, bloques


def segmentar_libro(paginas: list[dict], conf: dict, titulo: str) -> tuple[list[dict], dict]:
    """Divide el libro en capítulos y párrafos. Devuelve (unidades, estadísticas).

    Recorre las líneas en orden con un párrafo «abierto» al que se suman líneas:
      - una cabecera de capítulo abre capítulo, y la línea siguiente es su título;
      - lo anterior al capítulo 1 (portada, créditos) se descarta;
      - una línea con sangría (x0 > sangria_parrafo[0]) abre párrafo nuevo;
      - una primera línea de página sin sangría continúa el párrafo de la página anterior.
    """
    capitulos: list[dict] = []  # {num, title, parrafos, page}
    parrafo: dict | None = None  # párrafo abierto; None = la próxima línea abre uno
    leyendo_titulo = False  # la línea anterior era "Chapter N"
    est = {"uniones_entre_paginas": 0, "lineas_descartadas_previas": 0, "separadores_omitidos": 0, "bloques_unidos": 0}

    for pag in paginas:
        top_anterior = None  # top de la línea anterior; None = primera línea de la página
        for linea in agrupar_lineas(pag["words"]):
            if _CAPITULO.fullmatch(linea["text"]):
                capitulos.append({"num": len(capitulos) + 1, "title": "", "parrafos": [], "page": pag["page"]})
                parrafo, leyendo_titulo, top_anterior = None, True, None
                continue
            if leyendo_titulo:
                capitulos[-1]["title"] = linea["text"]
                leyendo_titulo, top_anterior = False, None
                continue
            if not capitulos:
                est["lineas_descartadas_previas"] += 1
                continue
            if _SEPARADOR.fullmatch(linea["text"]):
                est["separadores_omitidos"] += 1
                parrafo, top_anterior = None, None
                continue

            if parrafo and linea["x0"] > conf["sangria_parrafo"][0]:
                parrafo = None
            elif parrafo and top_anterior is None:
                est["uniones_entre_paginas"] += 1
            if parrafo is None:
                hueco = None if top_anterior is None else linea["top"] - top_anterior
                parrafo = {"lineas": [], "pages": set(), "x0": linea["x0"], "hueco": hueco}
                capitulos[-1]["parrafos"].append(parrafo)
            parrafo["lineas"].append(linea["text"])
            parrafo["pages"].add(pag["page"])
            top_anterior = linea["top"]

    for cap in capitulos:
        cap["parrafos"], n = _unir_bloques(cap["parrafos"], conf)
        est["bloques_unidos"] += n

    unidades = [
        {
            "unit_id": id_parrafo(titulo, cap["num"], j),
            "title": titulo,
            "source": "book",
            "chapter": cap["num"],
            "text": unir_lineas(p["lineas"]),
            "meta": {"chapter_title": cap["title"], "pages": sorted(p["pages"])},
        }
        for cap in capitulos
        for j, p in enumerate(cap["parrafos"], start=1)
    ]
    est["capitulos"] = [
        {"num": c["num"], "title": c["title"], "page": c["page"], "parrafos": len(c["parrafos"])} for c in capitulos
    ]
    return unidades, est
