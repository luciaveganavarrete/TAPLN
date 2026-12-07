"""Lectura de los chunks ya generados y su huella, compartidas por todo lo que los consume.

Los chunks los escribe chunking/trocear.py y los leen los indexadores (BM25 y denso),
el buscador y, más adelante, la generación y la evaluación. Por eso viven aquí y no en
un módulo de embeddings.
"""

import hashlib
import re
import sys

from comun.archivos import leer_jsonl, ruta

# Un chunk_id tiene la forma hp1:book:ch04:c003 o hp1:script:sc057:c001. La expresión
# busca ids sin exigir corchetes, porque a veces el modelo escribe [id1, id2] en un
# solo par de corchetes. La usan la generación (citas), la evaluación y el juez.
PATRON_CHUNK_ID = re.compile(r"[A-Za-z0-9_]+:(?:book|script):[A-Za-z0-9_]+:[A-Za-z0-9_]+")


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
