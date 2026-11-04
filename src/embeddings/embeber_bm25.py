"""Índice BM25 (búsqueda léxica) de los chunks: un índice por `source` (book, script).

QUÉ HACE
    Lee los chunks de todos los títulos, tokeniza su texto y guarda, para cada chunk,
    el peso BM25 de cada término que contiene. buscar.py usa esos pesos para puntuar
    una consulta.

POR QUÉ UN ÍNDICE POR SOURCE Y NO UNO POR TÍTULO NI UNO GLOBAL
    La idf de un término depende de en cuántos chunks aparece. Si mezclásemos libro y
    guion en un solo índice, la idf de "Harry" o "Hogwarts" se calcularía sobre textos
    de naturaleza distinta (párrafos de narración vs. escenas con diálogo) y se
    distorsionaría; además, el avgdl (longitud media) es muy distinto en cada uno.
    Un índice por título (hp1, hp2...) tampoco: la idf de un nombre propio debe medirse
    sobre todo el corpus donde se busca, no sobre un libro suelto.
    Los resultados de los dos índices se combinan luego en buscar.py con RRF.

SALIDAS (datos/embeddings/, una pareja por source)
    <source>_vocabulario.json : {"vocabulario": [...], "idf": {...}, "avgdl", "k1", "b", ...}
    <source>_vectores.jsonl   : un registro por chunk {chunk_id, idx: [...], val: [...]}
                                idx = posiciones en el vocabulario (ordenadas)
                                val = peso BM25 de cada término en ese chunk

USO (desde la raíz del proyecto)
    python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
    python src/embeddings/embeber_bm25.py --source book
"""

import argparse
import json
import math
import re
import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml, ruta  # noqa: E402


# =============================================================================
# TOKENIZACIÓN Y STOPWORDS
# =============================================================================

# Un token = una racha de letras/dígitos en minúsculas. El apóstrofo NO forma parte
# del token, así que "didn't" y "didn’t" (recto o curvo) dan lo mismo: "didn" + "t".
#
# Opciones barajadas:
#   a) Conservar el apóstrofo dentro de la palabra ("didn't", "harry's" como un token).
#      Descartada: obliga a normalizar ’ -> ' y a listar cada contracción completa
#      en la stoplist, y "harry's" no coincidiría con "harry" en la consulta.
#   b) Partir por el apóstrofo (la elegida). "harry's" -> "harry" + "s", y los
#      fragmentos sueltos ("t", "s", "ll", "ve"...) se eliminan con la stoplist.
#   c) Usar un tokenizador de NLTK/spaCy. Descartada: dependencia extra para algo
#      que aquí se resuelve con una línea.
_TOKEN = re.compile(r"[a-z0-9]+")

# Stopwords inglesas: palabras tan frecuentes que no discriminan. Su idf ya es casi 0,
# pero sin quitarlas SUMAN puntuación en cualquier chunk largo y ahogan a la palabra
# importante (caso real: "What does harry have on his forehead?" -> solo "forehead"
# aportaba información y perdía frente a chunks con muchos "does/have/his").
#
# Incluye los restos que deja partir las contracciones ("didn't" -> "didn" + "t").
#
# Decisiones sobre qué NO quitar:
#   - "no", "not", "nor": para BM25 da igual, pero conservan la negación en el texto
#     indexado ("did not" vs "did") por si se amplía el sistema.
#   - Verbos de diálogo (said, asked, told): pueden formar parte de una pregunta
#     legítima ("Who told Harry...?"). Medirlo con el test set sería un experimento.
#   - Números y nombres propios: pueden ser la respuesta ("seven", "Hagrid").
_STOP = frozenset("""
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

# Stopwords por source. Se aplican AL INDEXAR Y AL CONSULTAR con el mismo source: si
# solo se aplicaran en un lado, el vocabulario y la consulta no coincidirían.
# El guion añade términos del formato (cabeceras INT./EXT., transiciones, marcas
# "(O.S.)"/"(V.O.)") que no existen en el libro y no aportan significado.
# Ojo: "o" y "v" son los restos de "O.S." y "V.O." al partir por el punto
# ("s" ya está en _STOP).
STOPWORDS: dict[str, frozenset[str]] = {
    "book": _STOP,
    "script": _STOP | frozenset({
        "int", "ext", "ie", "ei",
        "cut", "fade", "dissolve", "smash", "match", "continued", "contd",
        "o", "v",
    }),
}


def tokenizar(texto: str, source: str) -> list[str]:
    """Minúsculas, trocea en tokens y descarta las stopwords de ese source."""
    stop = STOPWORDS.get(source, frozenset())
    return [t for t in _TOKEN.findall(texto.lower()) if t not in stop]


# =============================================================================
# BM25
# =============================================================================

def _idf(df: int, n: int) -> float:
    """IDF de BM25 en la variante de Lucene: log(1 + (N - df + 0.5) / (df + 0.5)).

    Opciones barajadas:
      a) IDF clásico de Robertson-Spärck Jones, log((N - df + 0.5) / (df + 0.5)):
         se vuelve NEGATIVO si el término está en más de la mitad de los chunks, y
         un término frecuente acabaría restando puntos.
      b) La variante con el "+1" dentro del log (la elegida): siempre positiva.
    """
    return math.log(1.0 + (n - df + 0.5) / (df + 0.5))


def construir_indice(
    chunks: list[dict], k1: float, b: float, source: str
) -> tuple[list[str], list[dict], dict]:
    """Devuelve (vocabulario, registros por chunk, metadatos del índice).

    Peso de un término t en un chunk d (fórmula BM25):
        idf(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
    con f = veces que aparece t en d, dl = longitud de d y avgdl = longitud media.
      - k1 controla la saturación: repetir una palabra 10 veces no vale 10 veces más.
      - b controla la normalización por longitud: 0 = ignorarla, 1 = total. Un chunk
        largo tiene más probabilidades de contener un término "por azar".
    """
    tokens_por_chunk = [tokenizar(c["text"], source) for c in chunks]
    n = len(chunks)

    # df = en cuántos chunks aparece cada término (set: cuenta una vez por chunk).
    df: Counter = Counter()
    for toks in tokens_por_chunk:
        df.update(set(toks))

    # Vocabulario ORDENADO alfabéticamente: los índices son estables entre ejecuciones
    # y, como consecuencia, los vectores de cada chunk quedan ordenados por índice.
    vocabulario = sorted(df)
    pos = {t: i for i, t in enumerate(vocabulario)}

    # Longitud medida DESPUÉS de quitar stopwords, igual que el resto del índice.
    avgdl = sum(len(t) for t in tokens_por_chunk) / n

    registros = []
    for chunk, toks in zip(chunks, tokens_por_chunk):
        dl = len(toks)
        norma = k1 * (1 - b + b * dl / avgdl)
        idx, val = [], []
        for termino, f in sorted(Counter(toks).items()):  # orden alfabético = orden de idx
            idx.append(pos[termino])
            val.append(_idf(df[termino], n) * f * (k1 + 1) / (f + norma))
        registros.append({"chunk_id": chunk["chunk_id"], "idx": idx, "val": val})

    # La idf se guarda en el vocabulario solo para poder inspeccionarla a mano.
    meta = {
        "source": source,
        "n_chunks": n,
        "avgdl": avgdl,
        "k1": k1,
        "b": b,
        "n_terminos": len(vocabulario),
        "idf": {t: _idf(df[t], n) for t in vocabulario},
    }
    return vocabulario, registros, meta


# =============================================================================
# CONSULTA (la usa buscar.py)
# =============================================================================

def vectorizar_consulta(consulta: str, pos: dict[str, int], source: str) -> tuple[list[int], list[float]]:
    """Convierte la consulta en un vector disperso: (índices, pesos).

    - Sin repetidos y ordenado (set + sorted): así el resultado no depende del orden
      de las palabras ni de si el usuario repite alguna.
    - Los términos que no están en el vocabulario se ignoran: no pueden puntuar.
    - Peso 1.0 para todos: el peso con idf y longitud ya está en el lado del chunk.
      Alternativa descartada: ponderar también la consulta por idf; con consultas de
      2-5 palabras el efecto es mínimo y complica el código.
    """
    idx = sorted({pos[t] for t in tokenizar(consulta, source) if t in pos})
    return idx, [1.0] * len(idx)


def similitud(q_idx: list[int], q_val: list[float], d_idx: list[int], d_val: list[float]) -> float:
    """Producto escalar entre el vector de la consulta y el de un chunk (dispersos).

    Se recorre la CONSULTA (corta) y se busca cada índice en el chunk con búsqueda
    binaria (d_idx está ordenado desde el indexado).

    Por qué así: la versión anterior era un "merge" de dos listas que SOLO funciona
    si ambas están ordenadas; con la consulta en el orden de las palabras daba
    puntuaciones erróneas en silencio. Esta versión no depende del orden de la
    consulta, así que ese fallo no puede repetirse.
    """
    s = 0.0
    for i, w in zip(q_idx, q_val):
        j = bisect_left(d_idx, i)
        if j < len(d_idx) and d_idx[j] == i:
            s += w * d_val[j]
    return s


# =============================================================================
# LECTURA Y ESCRITURA
# =============================================================================

def leer_jsonl(ruta_jsonl: Path) -> list[dict]:
    with ruta_jsonl.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]


# Alias para no romper los imports de buscar.py.
leer_chunks = leer_vectores = leer_jsonl


def leer_vocabulario(ruta_json: Path) -> dict:
    return json.loads(ruta_json.read_text(encoding="utf-8"))


def _escribir(carpeta: Path, src: str, vocabulario: list[str], registros: list[dict], meta: dict) -> None:
    (carpeta / f"{src}_vocabulario.json").write_text(
        json.dumps({"vocabulario": vocabulario, **meta}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    with (carpeta / f"{src}_vectores.jsonl").open("w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


# =============================================================================
# ORQUESTACIÓN
# =============================================================================

def chunks_por_source(config: dict, source: str) -> list[dict]:
    """Chunks de TODOS los títulos de un source."""
    chunks: list[dict] = []
    for t in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", t)
        if not ruta_chunks.exists():
            sys.exit(f"{t}: no hay chunks: ejecuta antes src/chunking/trocear.py")
        chunks.extend(c for c in leer_jsonl(ruta_chunks) if c["source"] == source)
    return chunks


def embeber_bm25(config: dict, source: str | None = None) -> None:
    sources = config["sources"]
    if source:
        if source not in sources:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(sources)})")
        sources = [source]

    params = config.get("bm25", {})
    k1 = float(params.get("k1", 1.5))  # valores por defecto de Lucene/Elasticsearch
    b = float(params.get("b", 0.75))

    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)

    for src in sources:
        chunks = chunks_por_source(config, src)
        if not chunks:
            print(f"{src}: sin chunks, se omite")
            continue
        vocabulario, registros, meta = construir_indice(chunks, k1, b, src)
        _escribir(carpeta, src, vocabulario, registros, meta)
        print(
            f"{src}: {meta['n_chunks']} chunks, {len(vocabulario)} términos, "
            f"avgdl={meta['avgdl']:.1f} (k1={k1}, b={b})"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los índices BM25 por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_bm25(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()