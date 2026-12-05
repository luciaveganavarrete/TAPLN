"""Limpieza y segmentación del libro en capítulos y párrafos

Unidad = párrafo, con id <title>:book:chNN:pNNN (num de párrafo dentro del capítulo).
"""

import re

from ingesta.utilidades import agrupar_lineas, id_parrafo, unir_lineas

# Cabecera de capítulo, línea completa: "Chapter 3", "Chapter12" (el PDF de hp3 la trae así en el 12)
# No se interpreta el número, se numera por orden de aparición
# No se exige negrita: hay texto de cuerpo en negrita (la carta howler de hp2) que no debe descartarse
_CAPITULO = re.compile(r"CHAPTER\s*\d+", re.IGNORECASE)
# OJO!!!!
# Si un libro tiene un prólogo o un epílogo con otro formato de cabecera
# no se detectará como capítulo y habria que ampliar _CAPITULO

# Separador de escena ("* * *"): no es texto del libro, se omite (y se cuenta en las estadísticas)
_SEPARADOR = re.compile(r"(\*\s*)+")


def _unir_bloques(parrafos: list[dict], conf: dict) -> tuple[list[dict], int]:
    """Une en una sola unidad los bloques que no son prosa: membretes, listas, direcciones, firmas, versos.

    Cada línea de un bloque sale como un párrafo de una línea (va sangrada o centrada),
    así que se reconocen por su maquetado. Se unen, siempre que sean párrafos de una sola línea:
    - las líneas centradas consecutivas (x0 > sangria_parrafo[1]): membretes, carteles;
    - las que empiezan tras un hueco >= hueco_bloque (espacio extra del autor) y acaban
      justo antes de otro hueco >= hueco_bloque: listas, direcciones, firmas, cartas, versos;
    - si no hay hueco de cierre y la primera línea abre una comilla sin cerrar (un verso),
      hasta la línea que la cierra.
    Devuelve (párrafos, nº de bloques unidos).
    """
    hueco_min, centrada = conf["hueco_bloque"], conf["sangria_parrafo"][1]
    una_linea = lambda p: len(p["lineas"]) == 1
    hueco = lambda p: p["hueco"] is not None and p["hueco"] >= hueco_min  # hueco grande sobre la línea anterior
    salida, bloques, i = [], 0, 0
    while i < len(parrafos):
        p, j = parrafos[i], i + 1
        if una_linea(p) and p["x0"] > centrada:
            while j < len(parrafos) and una_linea(parrafos[j]) and parrafos[j]["x0"] > centrada:
                j += 1
        elif una_linea(p) and hueco(p):
            while j < len(parrafos) and una_linea(parrafos[j]) and not hueco(parrafos[j]):
                j += 1
            if not (j < len(parrafos) and hueco(parrafos[j])):  # sin hueco de cierre: ¿verso entre comillas?
                primera = p["lineas"][0]
                cierre = next((k for k in range(i, j) if "”" in parrafos[k]["lineas"][0]), None)
                j = cierre + 1 if primera.count("“") > primera.count("”") and cierre is not None else i + 1
        if j - i > 1:  # bloque de varias líneas: una sola unidad
            p = {"lineas": [t for q in parrafos[i:j] for t in q["lineas"]], "pages": set().union(*(q["pages"] for q in parrafos[i:j]))}
            bloques += 1
        salida.append(p)
        i = j
    return salida, bloques


def segmentar_libro(paginas: list[dict], conf: dict, titulo: str) -> tuple[list[dict], dict]:
    """Divide el libro en capítulos y párrafos. Devuelve (unidades, estadísticas).
 
    Una unidad por párrafo, con su capítulo y sus páginas en los metadatos.
    No corrige nada: solo estructura el texto.
    """
    capitulos: list[dict] = []  # capítulos encontrados: {num, title, parrafos, page}
    # Último párrafo abierto: {"lineas": [...], "pages": {...}
    # None = el siguiente texto abre uno nuevo
    parrafo: dict | None = None
    leyendo_titulo = False  # True justo después de "Chapter X": la línea siguiente es su título
    # Contadores para comprobar que la segmentación salió bien
    est = {"uniones_entre_paginas": 0, "lineas_descartadas_previas": 0, "separadores_omitidos": 0, "bloques_unidos": 0}

    for pag in paginas:
        lineas = agrupar_lineas(pag["words"]) # palabras -> líneas, de arriba abajo
        top_anterior = None # posición vertical de la línea anterior (None = primera de la página)
        for linea in lineas:
            if _CAPITULO.fullmatch(linea["text"]):
                parrafo = None # el párrafo anterior era del capítulo anterior, no puede continuar
                # El num de capítulo es su posición
                capitulos.append({"num": len(capitulos) + 1, "title": "", "parrafos": [], "page": pag["page"]})
                leyendo_titulo = True
                top_anterior = None
                continue
            if leyendo_titulo:
                # Línea justo después de "Chapter X": es el título (una sola línea)
                capitulos[-1]["title"] = linea["text"]
                leyendo_titulo = False
                top_anterior = None
                continue
            if not capitulos:
                est["lineas_descartadas_previas"] += 1  # texto antes del capítulo 1 (portada, créditos)
                continue
            if _SEPARADOR.fullmatch(linea["text"]):
                # Separador de escena: se omite, y el párrafo anterior queda cerrado
                est["separadores_omitidos"] += 1
                parrafo = None
                top_anterior = None
                continue
            if parrafo and linea["x0"] > conf["sangria_parrafo"][0]:
                parrafo = None  # línea sangrada (o centrada): empieza párrafo nuevo
            elif parrafo and top_anterior is None:
                est["uniones_entre_paginas"] += 1  # sin sangría a principio de página: el párrafo continúa
            if parrafo is None:
                # Párrafo nuevo: se añade ya a su capítulo (en su orden) y se le irán sumando líneas
                # hueco = distancia vertical a la línea anterior (None = primera de la página)
                hueco = None if top_anterior is None else linea["top"] - top_anterior
                parrafo = {"lineas": [], "pages": set(), "x0": linea["x0"], "hueco": hueco}
                capitulos[-1]["parrafos"].append(parrafo)
            parrafo["lineas"].append(linea["text"])
            parrafo["pages"].add(pag["page"]) # set: cada página se guarda una sola vez
            top_anterior = linea["top"]

    # Al terminar, se unen los bloques que no son prosa y las líneas de cada párrafo en un solo texto
    for cap in capitulos:
        cap["parrafos"], n = _unir_bloques(cap["parrafos"], conf)
        est["bloques_unidos"] += n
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