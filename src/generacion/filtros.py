"""Filtros de búsqueda que se leen en la pregunta: un capítulo del libro o una escena del guion.

QUÉ HACE
    "In chapter 1, where do the Dursleys live?"
        extraer_prefijos(pregunta, ["hp1"]) -> ("hp1:book:ch01",)
        quitar_filtros(pregunta)            -> "In , where do the Dursleys live?"
    El buscador (embeddings/buscar.py) se queda solo con los chunks cuyo id empieza por alguno
    de los prefijos. Sin capítulo ni escena, los prefijos son () y no se filtra nada.
    Todo con expresiones regulares: sin LLM.

DECISIONES
    - Solo filtran capítulos y escenas. Nombrar una fuente ("in the film script") no filtra:
      las preguntas comparativas nombran las dos (filtrar por fuente queda para más adelante).
    - Un prefijo por título indexado: con ["hp1"] es uno; con ["hp1", "hp2", "hp3"] sería el
      capítulo 1 de los tres libros. Reconocer el título ("the second book") queda para más
      adelante: entonces bastará con quedarse con los prefijos de ese título.
    - Un capítulo o una escena que no existen filtran igual: no hay pasajes y el sistema se
      abstiene.
    - El capítulo se reconoce en cifras o en palabras ("chapter 1", "Chapter One", como lo
      escribe el libro), hasta "twenty-two" (hp3, el más largo de hp1-hp3, tiene 22). La
      escena, solo en cifras, con letra opcional ("scene 45A").
    - "the first chapter where…" no filtra: "first" no es un número de capítulo.
    - quitar_filtros quita de la consulta de búsqueda justo lo que se ha reconocido. El LLM
      recibe siempre la pregunta original.
"""

import re

from ingesta.utilidades import id_escena

# Números escritos, en orden: "one" es el 1.
NUMEROS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two"
).split()

# Los más largos primero, para que "twenty-one" no se quede en "twenty".
PATRON_CAPITULO = re.compile(
    r"\bchapter\s+(\d+|" + "|".join(sorted(NUMEROS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
PATRON_ESCENA = re.compile(r"\bscene\s+(\d+[a-z]?)\b", re.IGNORECASE)


def _numero(texto: str) -> int:
    """'1' -> 1, 'One' -> 1."""
    return int(texto) if texto.isdigit() else NUMEROS.index(texto.lower()) + 1


def extraer_prefijos(pregunta: str, titulos: list[str]) -> tuple[str, ...]:
    """Prefijos de chunk_id que pide la pregunta: uno por título y por capítulo o escena.

    Los prefijos son el id del capítulo o de la escena, sin ":" al final, para que "sc045"
    coja también la escena "sc045A". No se confunden con otros porque el capítulo siempre
    tiene 2 cifras y la escena 3 (ingesta/utilidades.py).
    """
    prefijos = [
        f"{titulo}:book:ch{_numero(capitulo.group(1)):02d}"  # formato de id_parrafo
        for capitulo in PATRON_CAPITULO.finditer(pregunta)
        for titulo in titulos
    ] + [
        id_escena(titulo, escena.group(1).upper())  # "45a" -> sc045A, como en los ids
        for escena in PATRON_ESCENA.finditer(pregunta)
        for titulo in titulos
    ]
    return tuple(dict.fromkeys(prefijos))  # sin repetidos y en orden


def quitar_filtros(consulta: str) -> str:
    """La consulta sin el capítulo ni la escena: con el filtro puesto, solo serían ruido."""
    sin_filtros = PATRON_ESCENA.sub("", PATRON_CAPITULO.sub("", consulta))
    return " ".join(sin_filtros.split())