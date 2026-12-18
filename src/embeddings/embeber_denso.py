"""Fase 4b: índice denso (búsqueda semántica), uno por fuente (book y script).

Convierte cada chunk en un vector con un modelo de sentence-transformers. Dos textos con
el mismo significado quedan cerca aunque no compartan palabras ("scar" y "mark on his
forehead"), justo donde BM25 falla; BM25 acierta con los nombres propios. Por eso se usan
los dos y se combinan en la búsqueda con RRF.

Salidas, en la carpeta "embeddings" de [salidas]:
    <source>_densos.npy:  matriz float32 (n_chunks x dimensión), filas de norma 1
    <source>_densos.json: modelo, prefijos, dimensión, huella de los chunks y chunk_ids
                          (chunk_ids[i] es el chunk de la fila i)
El prefijo de consulta se guarda en el índice y la búsqueda lo lee de ahí, así que siempre
busca con el mismo modelo y prefijo con los que se creó la matriz.

Uso, desde la raíz del proyecto:
    uv run python src/embeddings/embeber_denso.py [--config src/config/recuperacion.toml] [--source book]
"""

import argparse
import json
import sys
from pathlib import Path

import numpy as np

# Se ejecuta por ruta (python src/embeddings/...): añade src/ para poder importar comun/
sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml  # noqa: E402
from comun.chunks import chunks_por_source, huella_chunks  # noqa: E402


def _avisar_si_hay_truncado(fuente: str, textos: list[str], modelo):
    """Avisa si algún chunk pasa del máximo de tokens del modelo (512 en bge): el modelo
    cortaría el resto sin decir nada y esa parte no contaría en su vector."""
    longitudes = [len(ids) for ids in modelo.tokenizer(textos)["input_ids"]]
    truncados = sum(1 for n in longitudes if n > modelo.max_seq_length)
    if truncados:
        print(f"  AVISO {fuente}: {truncados} chunks superan {modelo.max_seq_length} tokens "
              f"(máx. {max(longitudes)}) y se truncarán")


def _indexar_fuente(config: dict, fuente: str, modelo, denso: dict, carpeta: Path):
    """Codifica los chunks de una fuente y guarda la matriz y sus metadatos."""
    chunks = chunks_por_source(config, fuente)
    if not chunks:
        print(f"{fuente}: sin chunks, se omite")
        return
    chunk_ids = [c["chunk_id"] for c in chunks]
    if len(chunk_ids) != len(set(chunk_ids)):  # el id dice qué fila es cada chunk
        sys.exit(f"{fuente}: hay chunk_id repetidos")

    prefijo_documento = denso.get("prefijo_documento", "")
    textos = [prefijo_documento + c["text"] for c in chunks]
    _avisar_si_hay_truncado(fuente, textos, modelo)

    # Vectores de norma 1: el coseno es un producto escalar (matriz @ consulta)
    matriz = modelo.encode(
        textos, batch_size=int(denso.get("batch_size", 32)), normalize_embeddings=True, show_progress_bar=True
    ).astype(np.float32, copy=False)

    np.save(carpeta / f"{fuente}_densos.npy", matriz)
    metadatos = {
        "source": fuente,
        "modelo": denso["modelo"],
        "prefijo_consulta": denso.get("prefijo_consulta", ""),
        "prefijo_documento": prefijo_documento,
        "huella_chunks": huella_chunks(chunks),
        "dimension": int(matriz.shape[1]),
        "n_chunks": int(matriz.shape[0]),
        "chunk_ids": chunk_ids,
    }
    (carpeta / f"{fuente}_densos.json").write_text(json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{fuente}: {matriz.shape[0]} chunks x {matriz.shape[1]} dim")


def embeber_denso(config: dict, source: str | None = None):
    """Carga el modelo una vez y genera el índice denso de cada fuente (o solo de `source`).

    El modelo no tiene valor por defecto en el código.
    """
    fuentes = list(config["sources"])
    if source:
        if source not in fuentes:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(fuentes)})")
        fuentes = [source]
    denso = config.get("denso", {})
    if "modelo" not in denso:
        sys.exit("Falta [denso] modelo = ... en recuperacion.toml")

    # Importación aquí dentro: importar este módulo no carga torch
    from sentence_transformers import SentenceTransformer

    print(f"Cargando modelo {denso['modelo']} ...")
    modelo = SentenceTransformer(denso["modelo"])
    carpeta = Path(config["salidas"]["embeddings"])
    carpeta.mkdir(parents=True, exist_ok=True)
    for fuente in fuentes:
        _indexar_fuente(config, fuente, modelo, denso, carpeta)


def main():
    parser = argparse.ArgumentParser(description="Genera los embeddings densos por fuente.")
    parser.add_argument("--config", default="src/config/recuperacion.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"], help="Solo esta fuente")
    args = parser.parse_args()
    embeber_denso(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()
