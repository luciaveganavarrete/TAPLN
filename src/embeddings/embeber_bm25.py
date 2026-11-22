"""Índice BM25 (búsqueda léxica) de los chunks: un índice por `source` (book, script).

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

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import sys
from bisect import bisect_left
from collections import Counter
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml, ruta  # noqa: E402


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
PATRON_TOKEN = re.compile(r"[a-z0-9]+")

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

# Stopwords por source. Se aplican AL INDEXAR Y AL CONSULTAR con el mismo source: si
# solo se aplicaran en un lado, el vocabulario y la consulta no coincidirían.
# El guion añade términos del formato (cabeceras INT./EXT., transiciones, marcas
# "(O.S.)"/"(V.O.)") que no existen en el libro y no aportan significado.
# Ojo: "o" y "v" son los restos de "O.S." y "V.O." al partir por el punto
# ("s" ya está en STOPWORDS_INGLES).
STOPWORDS: dict[str, frozenset[str]] = {
    "book": STOPWORDS_INGLES,
    "script": STOPWORDS_INGLES | frozenset({
        "int", "ext", "ie", "ei",
        "cut", "fade", "dissolve", "smash", "continued", "contd",
        "o", "v",
    }),
    # "match" NO está: aunque exista la transición "MATCH CUT", en hp1 solo aparece como
    # palabra real ("Quidditch match", "rugby match", "A match STRIKES") y quitarla hacía
    # imposible buscar el partido de Quidditch en el guion.
}


def tokenizar(texto: str, source: str) -> list[str]:
    """Minúsculas, trocea en tokens y descarta las stopwords de ese source."""
    stopwords_fuente = STOPWORDS.get(source, frozenset())
    return [
        termino
        for termino in PATRON_TOKEN.findall(texto.lower())
        if termino not in stopwords_fuente
    ]


# =============================================================================
# BM25
# =============================================================================

def idf_bm25(frecuencia_documental: int, total_chunks: int) -> float:
    """IDF de BM25 en la variante de Lucene.

        idf(df, N) = log(1 + (N - df + 0.5) / (df + 0.5))

    Opciones barajadas:
      a) IDF clásico de Robertson-Spärck Jones, log((N - df + 0.5) / (df + 0.5)):
         se vuelve NEGATIVO si el término está en más de la mitad de los chunks, y
         un término frecuente acabaría restando puntos.
      b) La variante con el "+1" dentro del log (la elegida): siempre positiva.
    """
    numerador = total_chunks - frecuencia_documental + 0.5
    denominador = frecuencia_documental + 0.5
    return math.log(1.0 + numerador / denominador)


def construir_indice(
    chunks_fuente: list[dict],
    k1: float,
    b: float,
    source: str,
) -> tuple[list[str], list[dict], dict]:
    """Devuelve (vocabulario, registros por chunk, metadatos del índice).

    Peso de un término t en un chunk d (fórmula BM25):
        idf(t) * f * (k1 + 1) / (f + k1 * (1 - b + b * dl / avgdl))
    con f = veces que aparece t en d, dl = longitud de d y avgdl = longitud media.
      - k1 controla la saturación: repetir una palabra 10 veces no vale 10 veces más.
      - b controla la normalización por longitud: 0 = ignorarla, 1 = total. Un chunk
        largo tiene más probabilidades de contener un término "por azar".
    """
    tokens_por_chunk = [tokenizar(chunk["text"], source) for chunk in chunks_fuente]
    total_chunks = len(chunks_fuente)

    # df = en cuántos chunks aparece cada término (set: cuenta una vez por chunk).
    frecuencia_documental: Counter[str] = Counter()
    for tokens_chunk in tokens_por_chunk:
        frecuencia_documental.update(set(tokens_chunk))

    # Vocabulario ORDENADO alfabéticamente: los índices son estables entre ejecuciones
    # y, como consecuencia, los vectores de cada chunk quedan ordenados por índice.
    vocabulario = sorted(frecuencia_documental)
    posicion_termino = {termino: indice for indice, termino in enumerate(vocabulario)}

    # Longitud medida DESPUÉS de quitar stopwords, igual que el resto del índice.
    avgdl = sum(len(tokens_chunk) for tokens_chunk in tokens_por_chunk) / total_chunks

    registros_chunk = []
    for chunk, tokens_chunk in zip(chunks_fuente, tokens_por_chunk):
        longitud_chunk = len(tokens_chunk)
        factor_longitud = k1 * (1 - b + b * longitud_chunk / avgdl)
        indices_terminos, pesos_bm25 = [], []

        for termino, frecuencia_termino in sorted(Counter(tokens_chunk).items()):
            indices_terminos.append(posicion_termino[termino])
            pesos_bm25.append(
                idf_bm25(frecuencia_documental[termino], total_chunks)
                * frecuencia_termino
                * (k1 + 1)
                / (frecuencia_termino + factor_longitud)
            )

        registros_chunk.append({
            "chunk_id": chunk["chunk_id"],
            "idx": indices_terminos,
            "val": pesos_bm25,
        })

    # La idf se guarda en el vocabulario solo para poder inspeccionarla a mano.
    metadatos = {
        "source": source,
        "huella_chunks": huella_chunks(chunks_fuente),
        "n_chunks": total_chunks,
        "avgdl": avgdl,
        "k1": k1,
        "b": b,
        "n_terminos": len(vocabulario),
        "idf": {
            termino: idf_bm25(frecuencia_documental[termino], total_chunks)
            for termino in vocabulario
        },
    }
    return vocabulario, registros_chunk, metadatos


# =============================================================================
# CONSULTA (la usa buscar.py)
# =============================================================================

def vectorizar_consulta(
    consulta: str,
    posicion_termino: dict[str, int],
    source: str,
) -> tuple[list[int], list[float]]:
    """Convierte la consulta en un vector disperso: (índices, pesos).

    - Sin repetidos y ordenado (set + sorted): así el resultado no depende del orden
      de las palabras ni de si el usuario repite alguna.
    - Los términos que no están en el vocabulario se ignoran: no pueden puntuar.
    - Peso 1.0 para todos: el peso con idf y longitud ya está en el lado del chunk.
      Alternativa descartada: ponderar también la consulta por idf; con consultas de
      2-5 palabras el efecto es mínimo y complica el código.
    """
    indices_terminos = sorted({
        posicion_termino[termino]
        for termino in tokenizar(consulta, source)
        if termino in posicion_termino
    })
    return indices_terminos, [1.0] * len(indices_terminos)


def similitud(
    indices_consulta: list[int],
    pesos_consulta: list[float],
    indices_documento: list[int],
    pesos_documento: list[float],
) -> float:
    """Producto escalar entre la consulta y un chunk (vectores dispersos).

    Se recorre la CONSULTA (corta) y se busca cada índice en el chunk con búsqueda
    binaria (indices_documento está ordenado desde el indexado).

    Por qué así: la versión anterior era un "merge" de dos listas que SOLO funciona
    si ambas están ordenadas; con la consulta en el orden de las palabras daba
    puntuaciones erróneas en silencio. Esta versión no depende del orden de la
    consulta, así que ese fallo no puede repetirse.
    """
    producto_escalar = 0.0

    for indice, peso in zip(indices_consulta, pesos_consulta):
        posicion = bisect_left(indices_documento, indice)
        if (
            posicion < len(indices_documento)
            and indices_documento[posicion] == indice
        ):
            producto_escalar += peso * pesos_documento[posicion]

    return producto_escalar


# =============================================================================
# LECTURA Y ESCRITURA
# =============================================================================

def leer_jsonl(ruta_archivo: Path) -> list[dict]:
    """Lee un JSONL completo en memoria."""
    with ruta_archivo.open(encoding="utf-8") as archivo:
        return [json.loads(linea) for linea in archivo]


# Alias para no romper los imports de buscar.py.
leer_chunks = leer_vectores = leer_jsonl


def leer_vocabulario(ruta_json: Path) -> dict:
    """Lee el JSON de vocabulario y metadatos de BM25."""
    return json.loads(ruta_json.read_text(encoding="utf-8"))


def guardar_indice(
    carpeta_salida: Path,
    source: str,
    vocabulario: list[str],
    registros_chunk: list[dict],
    metadatos: dict,
) -> None:
    """Guarda el vocabulario y los vectores BM25 de una fuente."""
    (carpeta_salida / f"{source}_vocabulario.json").write_text(
        json.dumps(
            {"vocabulario": vocabulario, **metadatos},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    with (carpeta_salida / f"{source}_vectores.jsonl").open("w", encoding="utf-8") as archivo:
        for registro in registros_chunk:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


# =============================================================================
# ORQUESTACIÓN
# =============================================================================

def huella_chunks(chunks_fuente: list[dict]) -> str:
    """Hash SHA-256 de los ids y textos de los chunks, en orden.

    Se guarda en cada índice al crearlo y buscar.py lo recalcula al cargarlo: si los
    chunks cambiaron (se volvió a trocear) y el índice no se regeneró, no coinciden y
    se avisa, en vez de devolver resultados desalineados sin ningún error.
    El separador \\0 evita que dos chunks distintos den la misma huella al juntar textos.
    """
    resumen = hashlib.sha256()
    for chunk in chunks_fuente:
        resumen.update(chunk["chunk_id"].encode("utf-8"))
        resumen.update(b"\0")
        resumen.update(chunk["text"].encode("utf-8"))
        resumen.update(b"\0")
    return resumen.hexdigest()


def chunks_por_source(config: dict, source: str) -> list[dict]:
    """Devuelve los chunks de TODOS los títulos de un source."""
    chunks_fuente: list[dict] = []

    for titulo in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", titulo)
        if not ruta_chunks.exists():
            sys.exit(f"{titulo}: no hay chunks: ejecuta antes src/chunking/trocear.py")
        chunks_fuente.extend(
            chunk for chunk in leer_jsonl(ruta_chunks) if chunk["source"] == source
        )

    return chunks_fuente


def embeber_bm25(config: dict, source: str | None = None) -> None:
    """Construye y guarda los índices BM25 de las fuentes solicitadas."""
    fuentes = list(config["sources"])
    if source:
        if source not in fuentes:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(fuentes)})")
        fuentes = [source]

    parametros_bm25 = config.get("bm25", {})
    # Valores por defecto de Lucene/Elasticsearch.
    k1 = float(parametros_bm25.get("k1", 1.5))
    b = float(parametros_bm25.get("b", 0.75))

    carpeta_salida = Path(config["salidas"]["embeddings"])
    carpeta_salida.mkdir(parents=True, exist_ok=True)

    for fuente in fuentes:
        chunks_fuente = chunks_por_source(config, fuente)
        if not chunks_fuente:
            print(f"{fuente}: sin chunks, se omite")
            continue

        vocabulario, registros_chunk, metadatos = construir_indice(
            chunks_fuente,
            k1,
            b,
            fuente,
        )
        guardar_indice(carpeta_salida, fuente, vocabulario, registros_chunk, metadatos)
        print(
            f"{fuente}: {metadatos['n_chunks']} chunks, {len(vocabulario)} términos, "
            f"avgdl={metadatos['avgdl']:.1f} (k1={k1}, b={b})"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los índices BM25 por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_bm25(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()
