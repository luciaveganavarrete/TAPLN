"""Índice BM25 (léxico) de los chunks, un índice por source (books, scripts).

A diferencia de un índice por título, aquí TODOS los chunks de un mismo source
(todos los libros de la saga, o todos los guiones) comparten un único vocabulario,
una única idf y un único avgdl. Motivos:

  - La idf de BM25 debe calcularse sobre el corpus en el que se busca. Mezclar
    libros y guiones diluye la idf de los nombres propios ("Harry", "Hogwarts"),
    que es justo la virtud de BM25. Separando, cada índice tiene su idf limpia.
  - avgdl muy distinto: párrafos de libro (~200 tok) vs escenas de guion (~350 tok).
  - Términos estructurales del guion ("int", "ext", "cut", "fade"...) no existen
    en el libro: se filtran con una stoplist propia de cada source.

Salidas en datos/embeddings/, una por source:
  - <source>_vocabulario.json: {vocabulario: [termino, ...], idf: {...}, k1, b, ...}
  - <source>_vectores.jsonl:   un registro por chunk {chunk_id, idx: [...], val: [...]}
                               (índices en el vocabulario + peso BM25 de cada término)

El formato de los vectores dispersos es el que consume buscar.py:
    q_idx, q_val = vectorizar_consulta(consulta, pos, source)
    similitud(q_idx, q_val, r["idx"], r["val"])

La stoplist se aplica AL INDEXAR Y AL CONSULTAR con el mismo `source`; si se
aplica solo en un lado, los índices del vocabulario y de la consulta no coinciden.

Uso, desde la raíz del proyecto:
    python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
    python src/embeddings/embeber.py --source book
"""

import argparse
import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml, ruta  # noqa: E402


# TOKENIZACIÓN Y STOPWORDS

# Palabras en minúsculas de al menos 2 caracteres (letras, dígitos, apóstrofes internos).
_TOKEN = re.compile(r"[a-z0-9]+(?:'[a-z0-9]+)*")

# Stopwords por source. Se aplican tanto al indexar como al consultar.
# En guiones, los términos estructurales del formato (cabeceras, transiciones,
# marcas de hablante) no aportan significado y ocupan idf valiosa.
STOPWORDS: dict[str, frozenset[str]] = {
    "book": frozenset(),
    "script": frozenset({
        # cabeceras de escena
        "int", "ext", "ie", "ei",
        # transiciones
        "cut", "to", "fade", "in", "out", "dissolve", "smash", "match",
        "continued", "contd",
        # fragmentos de O.S. / V.O. tras tokenizar ("o.s." -> "o", "s")
        "o", "s", "v",
       
    }),
}


def tokenizar(texto: str, source: str) -> list[str]:
    """Minúsculas, separa por tokens y descarta las stopwords de ese source."""
    stop = STOPWORDS.get(source, frozenset())
    return [t for t in _TOKEN.findall(texto.lower()) if t not in stop]


# LECTURA

def leer_chunks(ruta_jsonl: Path) -> list[dict]:
    with ruta_jsonl.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]


# BM25

def _idf(df: int, n: int) -> float:
    """IDF de BM25 (variante con +0.5 para evitar valores negativos)."""
    return math.log(1.0 + (n - df + 0.5) / (df + 0.5))


def construir_indice(
    chunks: list[dict], k1: float, b: float, source: str, min_df: int = 1
) -> tuple[list[str], list[dict], dict]:
    """Devuelve (vocabulario, registros dispersos por chunk, metadatos del índice)."""
    tokens_por_chunk = [tokenizar(c["text"], source) for c in chunks]
    n = len(chunks)
    if n == 0:
        return [], [], {"n_chunks": 0, "k1": k1, "b": b, "source": source}

    # Document frequency por término
    df: Counter = Counter()
    for toks in tokens_por_chunk:
        df.update(set(toks))  # set: un término cuenta una vez por chunk

    # Vocabulario: términos con df >= min_df, ordenado (índices estables entre ejecuciones)
    vocabulario = sorted(t for t, c in df.items() if c >= min_df)
    pos = {t: i for i, t in enumerate(vocabulario)}

    # Longitud media de los chunks (en tokens, tras stopwords)
    longitudes = [len(t) for t in tokens_por_chunk]
    avgdl = sum(longitudes) / n if n else 0.0

    registros: list[dict] = []
    for chunk, toks, dl in zip(chunks, tokens_por_chunk, longitudes):
        tf = Counter(t for t in toks if t in pos)
        idx: list[int] = []
        val: list[float] = []
        for termino in sorted(tf):  # orden estable dentro del registro
            f = tf[termino]
            idf = _idf(df[termino], n)
            peso = idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * dl / avgdl))
            if peso > 0:
                idx.append(pos[termino])
                val.append(peso)
        registros.append({"chunk_id": chunk["chunk_id"], "idx": idx, "val": val})

    meta = {
        "source": source,
        "n_chunks": n,
        "avgdl": avgdl,
        "k1": k1,
        "b": b,
        "min_df": min_df,
        "n_terminos": len(vocabulario),
        "idf": {t: _idf(df[t], n) for t in vocabulario},
    }
    return vocabulario, registros, meta


# E/S

def escribir_vocabulario(destino: Path, vocabulario: list[str], meta: dict) -> None:
    datos = {"vocabulario": vocabulario, **meta}
    destino.write_text(
        json.dumps(datos, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def escribir_vectores(destino: Path, registros: list[dict]) -> None:
    with destino.open("w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


# CONSULTA (la usa buscar.py)

def vectorizar_consulta(
    consulta: str, pos: dict[str, int], source: str
) -> tuple[list[int], list[float]]:
    """Convierte una consulta en su vector disperso (idx, val) según el vocabulario.

    Se aplica la MISMA stoplist que al indexar (por eso recibe `source`), o los
    índices del vocabulario y de la consulta no coincidirían.
    Peso de cada término en la consulta: 1.0 si aparece (sin tf ni idf). Suficiente
    para BM25, donde las puntuaciones relevantes ya vienen de los chunks.
    """
    idx: list[int] = []
    val: list[float] = []
    for t in dict.fromkeys(tokenizar(consulta, source)):  # sin repetidos
        if t in pos:
            idx.append(pos[t])
            val.append(1.0)
    return idx, val


def similitud(q_idx: list[int], q_val: list[float], d_idx: list[int], d_val: list[float]) -> float:
    """Producto escalar entre el vector de consulta y el del chunk (ambos dispersos).

    Como los dos vectores están ordenados por índice, basta un merge lineal.
    """
    i = j = 0
    s = 0.0
    while i < len(q_idx) and j < len(d_idx):
        if q_idx[i] == d_idx[j]:
            s += q_val[i] * d_val[j]
            i += 1
            j += 1
        elif q_idx[i] < d_idx[j]:
            i += 1
        else:
            j += 1
    return s


def leer_vocabulario(ruta_json: Path) -> dict:
    return json.loads(ruta_json.read_text(encoding="utf-8"))


def leer_vectores(ruta_jsonl: Path) -> list[dict]:
    return leer_chunks(ruta_jsonl)


# ORQUESTACIÓN

def _chunks_por_source(config: dict, source: str) -> list[dict]:
    """Lee los chunks de todos los títulos para un source dado (libro o guion)."""
    chunks: list[dict] = []
    for t in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", t)
        if not ruta_chunks.exists():
            sys.exit(f"{t}: no hay chunks: ejecuta antes src/chunking/trocear.py")
        chunks.extend(c for c in leer_chunks(ruta_chunks) if c["source"] == source)
    return chunks


def embeber_bm25(config: dict, source: str | None = None) -> None:
    sources = config["sources"]
    if source:
        if source not in sources:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(sources)})")
        sources = [source]

    params = config.get("bm25", {})
    k1 = float(params.get("k1", 1.5))
    b = float(params.get("b", 0.75))
    min_df = int(params.get("min_df", 1))

    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)

    for src in sources:
        chunks = _chunks_por_source(config, src)
        if not chunks:
            print(f"{src}: sin chunks, se omite")
            continue
        vocabulario, registros, meta = construir_indice(chunks, k1, b, src, min_df)
        escribir_vocabulario(carpeta / f"{src}_vocabulario.json", vocabulario, meta)
        escribir_vectores(carpeta / f"{src}_vectores.jsonl", registros)
        print(
            f"{src}: {meta['n_chunks']} chunks, {len(vocabulario)} términos, "
            f"avgdl={meta['avgdl']:.1f} (k1={k1}, b={b}, min_df={min_df}) "
            f"-> {carpeta / (src + '_vocabulario.json')}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los índices BM25 por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_bm25(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()