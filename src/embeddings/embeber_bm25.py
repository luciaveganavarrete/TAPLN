"""Fase 4a: índice BM25 (búsqueda léxica), uno por fuente (book y script).

Lee los chunks de todos los títulos, los tokeniza y guarda el peso BM25 de cada término
en cada chunk. Se hace un índice por fuente, y no uno global ni uno por título, porque la
idf y la longitud media se distorsionan al mezclar narración y guion, y lo rara que es una
palabra se debe medir sobre todo lo que se busca.

Salidas, en la carpeta "embeddings" de [salidas]:
    <source>_vocabulario.json: vocabulario (orden alfabético), idf de cada término, avgdl,
                               k1, b y la huella de los chunks
    <source>_vectores.jsonl:   un registro por chunk {chunk_id, idx, val}: posiciones de
                               sus términos en el vocabulario (ordenadas) y sus pesos

La búsqueda (busqueda/indices.py) usa tokenizar, vectorizar_consulta, similitud y
leer_vocabulario de este módulo.

Uso, desde la raíz del proyecto:
    uv run python src/embeddings/embeber_bm25.py [--config src/config/recuperacion.toml] [--source book]
"""

import argparse
import json
import math
import re
import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path

# Se ejecuta por ruta (python src/embeddings/...): añade src/ para poder importar comun/
sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml  # noqa: E402
from comun.chunks import chunks_por_source, huella_chunks  # noqa: E402


# --- Tokenización ----------------------------------------------------------------------

# Un token es una racha de letras o dígitos en minúsculas. El apóstrofo parte la palabra:
# "didn't" y "didn’t" dan lo mismo, y "harry's" da "harry", que coincide con la consulta.
PATRON_TOKEN = re.compile(r"[a-z0-9]+")

# Palabras funcionales del inglés y restos de las contracciones (d, ll, m, re, s, t, ve).
# Sin quitarlas, los chunks largos con muchos "does/have/his" ganaban al que tenía la
# palabra importante. Se mantienen las negaciones, los verbos de diálogo (said, told), los
# números y los nombres propios, que pueden ser parte de la pregunta o de la respuesta.
STOPWORDS_INGLES = frozenset("""
a about above after again against ain all am an and any are aren as at be because been
before being below between both but by can cannot could couldn did didn do does doesn
doing don down during each few for from further had hadn has hasn have haven having he
her here hers herself him himself his how i if in into is isn it its itself just me more
most mustn my myself needn now of off on once only or other our ours ourselves out over
own same she should shouldn so some such than that the their theirs them themselves then
there these they this those through to too under until up very was wasn we were weren
what when where which while who whom why will with won would wouldn you your yours
yourself yourselves
d ll m re s t ve
""".split())

# Por fuente, porque se aplican igual al indexar y al buscar. El guion quita además las
# palabras de formato: cabeceras (INT./EXT.), transiciones y los restos "o" y "v" de
# (O.S.) y (V.O.). "match" no se quita, aunque exista "MATCH CUT": casi siempre es una
# palabra real ("Quidditch match").
STOPWORDS = {
    "book": STOPWORDS_INGLES,
    "script": STOPWORDS_INGLES | frozenset({
        "int", "ext", "ie", "ei",
        "cut", "fade", "dissolve", "smash", "continued", "contd", "cont",
        "o", "v",
    }),
}


def tokenizar(texto: str, source: str):
    """Tokens del texto en minúsculas, sin las palabras vacías de esa fuente."""
    vacias = STOPWORDS.get(source, frozenset())
    return [t for t in PATRON_TOKEN.findall(texto.lower()) if t not in vacias]


# --- BM25 ------------------------------------------------------------------------------

def idf_bm25(df: int, n_chunks: int):
    """idf de Lucene: log(1 + (N - df + 0,5) / (df + 0,5)).

    La clásica, sin el 1 + dentro del log, es negativa para términos que salen en más de
    la mitad de los chunks, y un término frecuente acabaría restando puntos.
    """
    return math.log(1.0 + (n_chunks - df + 0.5) / (df + 0.5))


def construir_indice(chunks: list[dict], k1: float, b: float, source: str):
    """Devuelve (vocabulario, registros por chunk, metadatos).

    Peso de un término t en un chunk d:
        idf(t) · f · (k1 + 1) / (f + k1 · (1 − b + b · dl / avgdl))
    con f = veces que sale t en d y dl = longitud de d (sin palabras vacías). k1 hace que
    repetir una palabra no multiplique su peso; b compensa que un chunk largo contenga más
    términos por azar.
    """
    tokens_por_chunk = [tokenizar(c["text"], source) for c in chunks]
    n_chunks = len(chunks)

    df: Counter[str] = Counter()  # en cuántos chunks sale cada término
    for tokens in tokens_por_chunk:
        df.update(set(tokens))

    # Orden alfabético: las posiciones no cambian entre ejecuciones y los vectores de cada
    # chunk quedan ordenados, que es lo que necesita `similitud`.
    vocabulario = sorted(df)
    posicion = {t: i for i, t in enumerate(vocabulario)}
    avgdl = sum(len(tokens) for tokens in tokens_por_chunk) / n_chunks

    registros = []
    for chunk, tokens in zip(chunks, tokens_por_chunk):
        factor_longitud = k1 * (1 - b + b * len(tokens) / avgdl)
        idx, val = [], []
        for termino, f in sorted(Counter(tokens).items()):
            idx.append(posicion[termino])
            val.append(idf_bm25(df[termino], n_chunks) * f * (k1 + 1) / (f + factor_longitud))
        registros.append({"chunk_id": chunk["chunk_id"], "idx": idx, "val": val})

    metadatos = {
        "source": source,
        "huella_chunks": huella_chunks(chunks),
        "n_chunks": n_chunks,
        "avgdl": avgdl,
        "k1": k1,
        "b": b,
        "n_terminos": len(vocabulario),
        "idf": {t: idf_bm25(df[t], n_chunks) for t in vocabulario},  # solo para revisarla
    }
    return vocabulario, registros, metadatos


# --- Consulta (la usa la búsqueda) ------------------------------------------------------

def vectorizar_consulta(consulta: str, posicion_termino: dict[str, int], source: str):
    """Consulta -> vector disperso (índices ordenados y sin repetir, pesos).

    Peso 1 para cada término: la idf y la longitud ya van en el peso del chunk. Los términos
    que no están en el vocabulario no pueden puntuar y se ignoran.
    """
    idx = sorted({posicion_termino[t] for t in tokenizar(consulta, source) if t in posicion_termino})
    return idx, [1.0] * len(idx)


def similitud(indices_consulta: list[int], pesos_consulta: list[float],
              indices_documento: list[int], pesos_documento: list[float]):
    """Producto escalar entre la consulta y un chunk, los dos como vectores dispersos.

    Recorre la consulta (corta) y busca cada índice en el chunk con búsqueda binaria, así
    que no depende del orden de la consulta. Una versión anterior recorría las dos listas a
    la vez y, si la consulta no venía ordenada, daba puntuaciones erróneas sin avisar.
    """
    total = 0.0
    for indice, peso in zip(indices_consulta, pesos_consulta):
        pos = bisect_left(indices_documento, indice)
        if pos < len(indices_documento) and indices_documento[pos] == indice:
            total += peso * pesos_documento[pos]
    return total


# --- Lectura y escritura ---------------------------------------------------------------

def leer_vocabulario(ruta_json: Path):
    """Vocabulario y metadatos BM25 de una fuente."""
    return json.loads(ruta_json.read_text(encoding="utf-8"))


def guardar_indice(carpeta: Path, source: str, vocabulario: list[str], registros: list[dict], metadatos: dict):
    (carpeta / f"{source}_vocabulario.json").write_text(
        json.dumps({"vocabulario": vocabulario, **metadatos}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    with (carpeta / f"{source}_vectores.jsonl").open("w", encoding="utf-8") as f:
        for registro in registros:
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def embeber_bm25(config: dict, source: str | None = None):
    """Construye y guarda el índice BM25 de cada fuente (o solo de `source`)."""
    fuentes = list(config["sources"])
    if source:
        if source not in fuentes:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(fuentes)})")
        fuentes = [source]

    parametros = config.get("bm25", {})
    k1 = float(parametros.get("k1", 1.5))  # valores por defecto de Lucene
    b = float(parametros.get("b", 0.75))
    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)

    for fuente in fuentes:
        chunks = chunks_por_source(config, fuente)
        if not chunks:
            print(f"{fuente}: sin chunks, se omite")
            continue
        vocabulario, registros, metadatos = construir_indice(chunks, k1, b, fuente)
        guardar_indice(carpeta, fuente, vocabulario, registros, metadatos)
        print(f"{fuente}: {metadatos['n_chunks']} chunks, {len(vocabulario)} términos, "
              f"avgdl={metadatos['avgdl']:.1f} (k1={k1}, b={b})")


def main():
    parser = argparse.ArgumentParser(description="Genera los índices BM25 por fuente.")
    parser.add_argument("--config", default="src/config/recuperacion.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"], help="Solo esta fuente")
    args = parser.parse_args()
    embeber_bm25(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()
