"""Embeddings densos (semánticos) de los chunks: un índice por `source` (book, script).

QUÉ HACE
    Convierte el texto de cada chunk en un vector con un modelo de sentence-transformers.
    Dos textos con significado parecido quedan cerca en el espacio vectorial aunque no
    compartan palabras ("scar" vs "mark on his forehead"). Es lo que BM25 no puede hacer;
    BM25, en cambio, acierta con nombres propios y términos raros. Por eso se usan juntos.

POR QUÉ UN ÍNDICE POR SOURCE
    Mismo motivo que en BM25: el libro y el guion se rankean por separado y se fusionan
    después con RRF en buscar.py. Cada source tiene su matriz y su lista de chunk_ids.

SALIDAS (datos/embeddings/, una pareja por source)
    <source>_densos.npy  : matriz float32 (n_chunks x dim), filas normalizadas (L2)
    <source>_densos.json : modelo, prefijos usados, dimension y chunk_ids
                           (chunk_ids[i] es el chunk de la fila i de la matriz)

CONFIGURACIÓN (embeddings.toml)
    [denso]
    modelo = "BAAI/bge-base-en-v1.5"
    batch_size = 32
    prefijo_consulta = "Represent this sentence for searching relevant passages: "
    prefijo_documento = ""          # opcional; e5 y nomic lo necesitan (ver abajo)

USO (desde la raíz del proyecto)
    python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
    python src/embeddings/embeber_denso.py --source book

IMPORTANTE: si cambias de modelo (o de prefijo de documento), borra antes los
<source>_densos.* y regenera. Un .npy de un modelo con un .json de otro darían
resultados sin sentido sin lanzar ningún error.
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml  # noqa: E402
from embeber_bm25 import chunks_por_source  # noqa: E402  (misma lectura de chunks que BM25)


def embeber_denso(config: dict, source: str | None = None) -> None:
    sources = config["sources"]
    if source:
        if source not in sources:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(sources)})")
        sources = [source]

    params = config.get("denso", {})

    # El modelo NO tiene valor por defecto en el código. Antes lo tenía (mpnet) y el
    # toml usaba otro (bge): un desajuste así provocó que se consultase con el prefijo
    # de un modelo distinto al del índice. Mejor fallar con un mensaje claro.
    if "modelo" not in params:
        sys.exit("Falta [denso] modelo = ... en embeddings.toml")
    nombre_modelo = params["modelo"]
    batch_size = params.get("batch_size", 32)

    # Prefijos. Cada familia de modelos se entrenó con una convención distinta:
    #   all-mpnet-base-v2, all-MiniLM, gte-base ... : ninguno
    #   bge-*-en-v1.5, mxbai, snowflake-arctic      : solo en la consulta (el que
    #       recomiendan: "Represent this sentence for searching relevant passages: ")
    #   e5-*                                        : "query: " y "passage: "
    #   nomic-embed-text                            : "search_query: " y "search_document: "
    # El de la consulta lo aplica buscar.py; el del documento se aplica aquí, al
    # indexar. Ambos se guardan en el .json para poder comprobar que coinciden.
    pref_consulta = params.get("prefijo_consulta", "")
    pref_documento = params.get("prefijo_documento", "")

    # Importación aquí dentro: así importar este módulo (tests, buscar.py) no carga torch.
    from sentence_transformers import SentenceTransformer

    print(f"Cargando modelo {nombre_modelo} ...")
    # Algunos modelos (nomic, gte-v1.5) necesitan SentenceTransformer(..., trust_remote_code=True).
    modelo = SentenceTransformer(nombre_modelo)

    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)

    for src in sources:
        chunks = chunks_por_source(config, src)
        if not chunks:
            print(f"{src}: sin chunks, se omite")
            continue

        # Los ids definen qué fila es cada chunk: si se repiten, la búsqueda sería ambigua.
        ids = [c["chunk_id"] for c in chunks]
        if len(ids) != len(set(ids)):
            sys.exit(f"{src}: hay chunk_id repetidos")

        textos = [pref_documento + c["text"] for c in chunks]

        # Aviso de truncado: cada modelo tiene un máximo de tokens (mpnet 384, bge 512)
        # y lo que lo supera se corta EN SILENCIO, con lo que parte del chunk no
        # contaría en su vector. Nuestras longitudes son una estimación (palabras x 1,5),
        # así que se mide con el tokenizador real del modelo.
        longitudes = [len(t) for t in modelo.tokenizer(textos)["input_ids"]]
        largos = sum(1 for n in longitudes if n > modelo.max_seq_length)
        if largos:
            print(f"  AVISO {src}: {largos} chunks superan {modelo.max_seq_length} tokens "
                  f"(máx. {max(longitudes)}) y se truncarán")

        # normalize_embeddings=True: vectores de norma 1. Opciones barajadas:
        #   a) Sin normalizar y dividir por la norma en cada búsqueda: más trabajo y
        #      fácil de olvidar en un lado.
        #   b) Normalizar aquí (la elegida): el coseno pasa a ser un producto escalar
        #      (matriz @ consulta), que es justo lo que hace buscar.py.
        matriz = modelo.encode(
            textos,
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
        ).astype(np.float32, copy=False)

        np.save(carpeta / f"{src}_densos.npy", matriz)
        meta = {
            "source": src,
            "modelo": nombre_modelo,
            "prefijo_consulta": pref_consulta,
            "prefijo_documento": pref_documento,
            "dimension": int(matriz.shape[1]),
            "n_chunks": int(matriz.shape[0]),
            "chunk_ids": ids,
        }
        (carpeta / f"{src}_densos.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"{src}: {matriz.shape[0]} chunks x {matriz.shape[1]} dim")


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los embeddings densos por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_denso(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()