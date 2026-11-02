"""Embeddings densos de los chunks, un índice por source (books, scripts).

Igual que embeber.py (BM25), pero con vectores semánticos en lugar de léxicos:
todos los chunks de un mismo source comparten una única matriz densa, para que
la búsqueda pueda fusionar los rankings de books y scripts con RRF.

Para cada source lee los chunks de todos los títulos (salida de trocear.py) y
escribe en datos/embeddings/:
  - <source>_densos.npy:  matriz float32 (n_chunks x dim), filas L2 normalizadas
  - <source>_densos.json: {modelo, dimension, chunk_ids} (chunk_ids = orden de filas)

Con vectores normalizados, la similitud coseno es el producto escalar.

Configuración en el toml:
    [denso]
    modelo = "BAAI/bge-base-en-v1.5"   # inglés; para varios idiomas: "BAAI/bge-m3"
    batch_size = 32

Instalación:  pip install sentence-transformers numpy

Uso, desde la raíz del proyecto:
    python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
    python src/embeddings/embeber_denso.py --source book
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml, ruta  # noqa: E402

MODELO_POR_DEFECTO = "sentence-transformers/all-mpnet-base-v2"


def leer_chunks(ruta_jsonl: Path) -> list[dict]:
    with ruta_jsonl.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]


def _chunks_por_source(config: dict, source: str) -> list[dict]:
    """Lee los chunks de todos los títulos para un source dado (libro o guion)."""
    chunks: list[dict] = []
    for t in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", t)
        if not ruta_chunks.exists():
            sys.exit(f"{t}: no hay chunks: ejecuta antes src/chunking/trocear.py")
        chunks.extend(c for c in leer_chunks(ruta_chunks) if c["source"] == source)
    return chunks


def embeber_denso(config: dict, source: str | None = None) -> None:
    sources = config["sources"]
    if source:
        if source not in sources:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(sources)})")
        sources = [source]

    params = config.get("denso", {})
    nombre_modelo = params.get("modelo", MODELO_POR_DEFECTO)
    batch_size = params.get("batch_size", 32)

    try:
        from sentence_transformers import SentenceTransformer
    except ImportError:
        sys.exit("Falta sentence-transformers: pip install sentence-transformers")

    print(f"Cargando modelo {nombre_modelo} ...")
    modelo = SentenceTransformer(nombre_modelo)

    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)

    for src in sources:
        chunks = _chunks_por_source(config, src)
        if not chunks:
            print(f"{src}: sin chunks, se omite")
            continue
        ids = [c["chunk_id"] for c in chunks]
        if len(ids) != len(set(ids)):
            sys.exit(f"{src}: hay chunk_id repetidos")
        matriz = modelo.encode(
            [c["text"] for c in chunks],
            batch_size=batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
        ).astype(np.float32)
        np.save(carpeta / f"{src}_densos.npy", matriz)
        meta = {
            "source": src,
            "modelo": nombre_modelo,
            "dimension": int(matriz.shape[1]),
            "n_chunks": int(matriz.shape[0]),
            "chunk_ids": ids,
        }
        (carpeta / f"{src}_densos.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(
            f"{src}: {matriz.shape[0]} chunks x {matriz.shape[1]} dim "
            f"-> {carpeta / (src + '_densos.npy')}"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los embeddings densos por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_denso(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()