"""Lectura de los chunks (los escribe chunking/trocear.py), su huella y el patrón de sus ids."""

import hashlib
import re
import sys

from comun.archivos import leer_jsonl, ruta

# Ids como hp1:book:ch04:c003 o hp1:script:sc057:c001. No exige corchetes porque el modelo
# a veces escribe varias citas en un mismo par: [id1, id2].
PATRON_CHUNK_ID = re.compile(r"[A-Za-z0-9_]+:(?:book|script):[A-Za-z0-9_]+:[A-Za-z0-9_]+")


def chunks_por_source(config: dict, source: str):
    """Los chunks de todos los títulos de config["titulos"] de una fuente ("book" o "script")."""
    chunks_fuente = []
    for titulo in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", titulo)
        if not ruta_chunks.exists():
            sys.exit(f"{titulo}: no hay chunks: ejecuta antes src/chunking/trocear.py")
        chunks_fuente.extend(chunk for chunk in leer_jsonl(ruta_chunks) if chunk["source"] == source)
    return chunks_fuente


def huella_chunks(chunks_fuente: list[dict]):
    """SHA-256 de los ids y textos, en orden. Se guarda en cada índice y se comprueba al
    cargarlo: si se volvió a trocear sin reindexar, los resultados estarían desalineados.
    El separador \\0 evita que dos listas distintas den el mismo texto concatenado."""
    resumen = hashlib.sha256()
    for chunk in chunks_fuente:
        resumen.update(chunk["chunk_id"].encode("utf-8"))
        resumen.update(b"\0")
        resumen.update(chunk["text"].encode("utf-8"))
        resumen.update(b"\0")
    return resumen.hexdigest()
