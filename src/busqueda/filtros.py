"""Filtros de búsqueda que se leen en la pregunta: un título, un capítulo del libro o una escena del guion.

QUÉ HACE
    "In chapter 1, where do the Dursleys live?"
        extraer_prefijos(pregunta, ["hp1"]) -> ("hp1:book:ch01",)
        quitar_filtros(pregunta)            -> "In , where do the Dursleys live?"
    El buscador (busqueda/buscar.py) se queda solo con los chunks cuyo id empieza por alguno
    de los prefijos. Sin capítulo ni escena, los prefijos son () y no se filtra nada.
    Si la pregunta nombra un título ("in the Chamber of Secrets", "the second film"), solo se
    busca en ese título: "hp2:" si no hay capítulo ni escena, o "hp2:book:ch01" si los hay.
    Todo con expresiones regulares: sin LLM.

DECISIONES
    - Solo filtran capítulos y escenas. Nombrar una fuente ("in the film script") no filtra:
      las preguntas comparativas nombran las dos (filtrar por fuente queda para más adelante).
    - Se activan con [filtros] activa de recuperacion.toml. Las formas con las que se
      reconoce cada título están en [filtros.titulos]:
      "nombres" (el oficial) y "alias" ("second book", "hp2"...). "second book" y "second film"
      filtran igual: el título entero, libro y guion.
    - Un alias de varias palabras ("first book") también es una expresión normal del inglés
      ("the first book Lockhart signs"), así que solo cuenta detrás de una preposición:
      "in the first book", "of the second film". Uno de una sola palabra ("hp2") no es
      ambiguo y cuenta en cualquier sitio.
    - De la consulta de búsqueda se quitan los alias, que solo sirven para filtrar, pero NO los
      nombres oficiales: "Chamber of Secrets" es también un lugar de la historia, y en
      "What is the Chamber of Secrets?" es justo lo que se busca.
    - Un capítulo o una escena sin título lleva un prefijo por título indexado: con
      ["hp1", "hp2", "hp3"], "chapter 1" es el capítulo 1 de los tres libros. Con título,
      solo el de ese título (o los de los títulos nombrados).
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

# Preposiciones que, delante de un alias de varias palabras, indican que se habla del
# título: "in the first book", "of the second film", "during the third movie".
PREPOSICIONES = r"(?:in|from|of|during|throughout|within)"


def _numero(texto: str) -> int:
    """'1' -> 1, 'One' -> 1."""
    return int(texto) if texto.isdigit() else NUMEROS.index(texto.lower()) + 1


def patron_alias(alias: str) -> re.Pattern:
    """Cómo se reconoce un alias en la pregunta.

    Una palabra ("hp2"): en cualquier sitio. Varias ("first book"): solo detrás de una
    preposición, con "the" opcional ("in the first book"); la preposición forma parte de
    lo reconocido, así quitar_filtros la quita también."""
    palabras = r"\s+".join(re.escape(p) for p in alias.split())
    if len(alias.split()) == 1:
        return re.compile(rf"\b{palabras}\b", re.IGNORECASE)
    return re.compile(rf"\b{PREPOSICIONES}\s+(?:the\s+)?{palabras}\b", re.IGNORECASE)


def extraer_titulos(
    pregunta: str, nombres: dict[str, list[str]], alias: dict[str, list[str]] | None = None
) -> list[str]:
    """Títulos que nombra la pregunta, por su nombre oficial o por un alias.

    `nombres` y `alias` son {título: [formas en minúsculas]}.
    "In the Chamber of Secrets, who ...?" -> ["hp2"]. Sin ninguno, []."""
    texto = pregunta.lower().replace("’", "'")  # apóstrofo curvo -> recto
    alias = alias or {}
    return [
        titulo
        for titulo in dict.fromkeys([*nombres, *alias])  # todos los títulos, sin repetir
        if any(re.search(rf"\b{re.escape(forma)}\b", texto) for forma in nombres.get(titulo, []))
        or any(patron_alias(forma).search(texto) for forma in alias.get(titulo, []))
    ]


def extraer_prefijos(
    pregunta: str,
    titulos: list[str],
    nombres: dict[str, list[str]] | None = None,
    alias: dict[str, list[str]] | None = None,
) -> tuple[str, ...]:
    """Prefijos de chunk_id que pide la pregunta: uno por título y por capítulo o escena.

    `nombres` y `alias` (opcionales, ver extraer_titulos): si la pregunta nombra títulos, solo
    se usan esos; si además no hay capítulo ni escena, el prefijo es el título solo ("hp2:").

    Los prefijos son el id del capítulo o de la escena, sin ":" al final, para que "sc045"
    coja también la escena "sc045A". No se confunden con otros porque el capítulo siempre
    tiene 2 cifras y la escena 3 (ingesta/utilidades.py).
    """
    pedidos = extraer_titulos(pregunta, nombres or {}, alias)
    titulos = pedidos or titulos  # si la pregunta nombra títulos, solo esos
    prefijos = [
        f"{titulo}:book:ch{_numero(capitulo.group(1)):02d}"  # formato de id_parrafo
        for capitulo in PATRON_CAPITULO.finditer(pregunta)
        for titulo in titulos
    ] + [
        id_escena(titulo, escena.group(1).upper())  # "45a" -> sc045A, como en los ids
        for escena in PATRON_ESCENA.finditer(pregunta)
        for titulo in titulos
    ]
    if not prefijos and pedidos:
        prefijos = [f"{titulo}:" for titulo in pedidos]  # solo título: todo ese título
    return tuple(dict.fromkeys(prefijos))  # sin repetidos y en orden


def quitar_filtros(consulta: str, alias: list[str] = ()) -> str:
    """La consulta sin el capítulo, la escena ni los alias de título ("second book"): con el
    filtro puesto, solo serían ruido. Los nombres oficiales de los títulos se quedan.
    Un alias se quita solo donde se reconoce (ver patron_alias)."""
    sin_filtros = PATRON_ESCENA.sub("", PATRON_CAPITULO.sub("", consulta))
    for forma in alias:
        sin_filtros = patron_alias(forma).sub("", sin_filtros)
    return " ".join(sin_filtros.split())