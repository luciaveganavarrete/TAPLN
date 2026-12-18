"""Filtros que se leen en la pregunta: título, capítulo del libro o escena del guion.

    "In chapter 1, where do the Dursleys live?"
        extraer_prefijos(pregunta, ["hp1"]) -> ("hp1:book:ch01",)
        quitar_filtros(pregunta)            -> "In , where do the Dursleys live?"

El buscador se queda solo con los chunks cuyo id empieza por algún prefijo. Todo con
expresiones regulares, sin LLM. Se activan con [filtros] activa de recuperacion.toml, y
las formas de nombrar cada título están en [filtros.titulos]: "nombres" (el oficial) y
"alias" ("second book", "hp2"...).

Reglas:
  - Un título sin capítulo ni escena filtra el título entero ("hp2:"), libro y guion.
  - Un capítulo o escena sin título da un prefijo por cada título indexado ("chapter 1" es
    el capítulo 1 de los tres libros). Si no existe, no hay pasajes y el sistema se abstiene.
  - Nombrar una fuente ("in the film") no filtra: las comparativas nombran las dos, y un
    filtro equivocado quitaría pasajes que el LLM ya no podría ver.
  - Un alias de varias palabras solo cuenta detrás de una preposición ("in the first
    book"), porque "the first book Lockhart signs" no habla del título.
  - De la consulta se quitan los alias y el capítulo o la escena, pero no los nombres
    oficiales: "Chamber of Secrets" también es un lugar de la historia. El LLM que
    responde recibe siempre la pregunta original.
"""

import re

from ingesta.utilidades import id_escena

# Números escritos, en orden ("one" es el 1), hasta el capítulo más alto (22, en hp3)
NUMEROS = (
    "one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty twenty-one twenty-two"
).split()

# "chapter 1" o "Chapter One" (los más largos primero, para que "twenty-one" no se quede
# en "twenty"). La escena solo en cifras, con letra opcional ("scene 45A").
PATRON_CAPITULO = re.compile(
    r"\bchapter\s+(\d+|" + "|".join(sorted(NUMEROS, key=len, reverse=True)) + r")\b",
    re.IGNORECASE,
)
PATRON_ESCENA = re.compile(r"\bscene\s+(\d+[a-z]?)\b", re.IGNORECASE)

PREPOSICIONES = r"(?:in|from|of|during|throughout|within)"


def _numero(texto: str):
    """'1' -> 1, 'One' -> 1."""
    return int(texto) if texto.isdigit() else NUMEROS.index(texto.lower()) + 1


def patron_alias(alias: str):
    """Una palabra ("hp2"): en cualquier sitio. Varias ("first book"): solo detrás de una
    preposición, con "the" opcional. La preposición entra en lo reconocido, así que
    quitar_filtros la quita también."""
    palabras = r"\s+".join(re.escape(p) for p in alias.split())
    if len(alias.split()) == 1:
        return re.compile(rf"\b{palabras}\b", re.IGNORECASE)
    return re.compile(rf"\b{PREPOSICIONES}\s+(?:the\s+)?{palabras}\b", re.IGNORECASE)


def extraer_titulos(pregunta: str, nombres: dict[str, list[str]], alias: dict[str, list[str]] | None = None):
    """Títulos que nombra la pregunta. `nombres` y `alias`: {título: [formas en minúsculas]}.
    "In the Chamber of Secrets, who ...?" -> ["hp2"]."""
    texto = pregunta.lower().replace("’", "'")
    alias = alias or {}
    return [
        titulo
        for titulo in dict.fromkeys([*nombres, *alias])
        if any(re.search(rf"\b{re.escape(forma)}\b", texto) for forma in nombres.get(titulo, []))
        or any(patron_alias(forma).search(texto) for forma in alias.get(titulo, []))
    ]


def extraer_prefijos(pregunta: str, titulos: list[str], nombres: dict | None = None, alias: dict | None = None):
    """Prefijos de chunk_id que pide la pregunta: uno por título y capítulo o escena.

    El prefijo no lleva ":" al final, para que "sc045" coja también "sc045A". No se
    confunden capítulos y escenas porque el capítulo tiene 2 cifras y la escena 3.
    """
    pedidos = extraer_titulos(pregunta, nombres or {}, alias)
    titulos = pedidos or titulos
    prefijos = [
        f"{titulo}:book:ch{_numero(capitulo.group(1)):02d}"
        for capitulo in PATRON_CAPITULO.finditer(pregunta)
        for titulo in titulos
    ] + [
        id_escena(titulo, escena.group(1).upper())
        for escena in PATRON_ESCENA.finditer(pregunta)
        for titulo in titulos
    ]
    if not prefijos and pedidos:
        prefijos = [f"{titulo}:" for titulo in pedidos]
    return tuple(dict.fromkeys(prefijos))


def quitar_filtros(consulta: str, alias: list[str] = ()):
    """La consulta sin el capítulo, la escena ni los alias de título: con el filtro puesto
    solo serían ruido."""
    sin_filtros = PATRON_ESCENA.sub("", PATRON_CAPITULO.sub("", consulta))
    for forma in alias:
        sin_filtros = patron_alias(forma).sub("", sin_filtros)
    return " ".join(sin_filtros.split())
