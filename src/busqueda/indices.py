"""Índices de búsqueda en memoria: uno BM25 y uno denso por fuente (book, script).

Carga del disco lo que escribieron embeber_bm25.py y embeber_denso.py y rankea una
consulta en cada índice por separado. La fusión (RRF) y el reranker están en buscar.py.

Si hay filtros, se aplican ANTES de rankear: solo compiten los chunks cuyo id empieza
por algún prefijo. Filtrando después se gastarían candidatos en chunks descartados.
"""

import heapq
import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from comun.archivos import leer_jsonl
from embeddings.embeber_bm25 import leer_vocabulario, similitud, vectorizar_consulta


def comprobar_huella(source: str, huella_indice: str | None, huella_actual: str):
    """Para si el índice no se generó con los chunks actuales: si no, la búsqueda devolvería
    textos que no corresponden sin dar ningún error."""
    if huella_indice != huella_actual:
        sys.exit(f"{source}: los chunks han cambiado desde que se generó el índice: "
                 "regenera con embeber_bm25.py y embeber_denso.py")


@dataclass
class IndiceBM25:
    source: str
    posicion_termino: dict[str, int]
    registros_chunk: list[dict]  # {chunk_id, idx, val}

    @classmethod
    def cargar(cls, carpeta: Path, source: str, huella_actual: str):
        archivo_vocabulario = carpeta / f"{source}_vocabulario.json"
        archivo_vectores = carpeta / f"{source}_vectores.jsonl"
        if not (archivo_vocabulario.exists() and archivo_vectores.exists()):
            sys.exit(f"{source}: faltan índices BM25: ejecuta antes embeber_bm25.py")
        datos = leer_vocabulario(archivo_vocabulario)
        comprobar_huella(source, datos.get("huella_chunks"), huella_actual)
        return cls(
            source=source,
            posicion_termino={t: i for i, t in enumerate(datos["vocabulario"])},
            registros_chunk=leer_jsonl(archivo_vectores),
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]):
        """Los `limite` chunk_ids con más puntuación BM25 (solo los de `prefijos`, si hay).
        Los que puntúan 0 no comparten ninguna palabra con la consulta y se descartan."""
        registros = self.registros_chunk
        if prefijos:
            registros = [r for r in registros if r["chunk_id"].startswith(prefijos)]
        idx, pesos = vectorizar_consulta(consulta, self.posicion_termino, self.source)
        if not idx:
            return []
        puntuados = ((similitud(idx, pesos, r["idx"], r["val"]), r["chunk_id"]) for r in registros)
        return [chunk_id for puntuacion, chunk_id in heapq.nlargest(limite, puntuados) if puntuacion > 0]


@dataclass
class IndiceDenso:
    source: str
    matriz_densa: np.ndarray  # una fila por chunk, de norma 1
    chunk_ids: list[str]  # chunk de cada fila
    modelo: str
    prefijo_consulta: str

    @classmethod
    def cargar(cls, carpeta: Path, source: str, huella_actual: str):
        """El modelo y el prefijo de consulta se leen del propio índice, no del TOML: así
        siempre se busca con los mismos con los que se creó la matriz."""
        archivo_matriz = carpeta / f"{source}_densos.npy"
        archivo_metadatos = carpeta / f"{source}_densos.json"
        if not (archivo_matriz.exists() and archivo_metadatos.exists()):
            sys.exit(f"{source}: faltan embeddings densos: ejecuta antes embeber_denso.py")
        metadatos = json.loads(archivo_metadatos.read_text(encoding="utf-8"))
        comprobar_huella(source, metadatos.get("huella_chunks"), huella_actual)
        return cls(
            source=source,
            matriz_densa=np.load(archivo_matriz),
            chunk_ids=metadatos["chunk_ids"],
            modelo=metadatos["modelo"],
            prefijo_consulta=metadatos["prefijo_consulta"],
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]):
        """Los `limite` chunk_ids más parecidos a la consulta (solo los de `prefijos`, si hay).
        Con vectores de norma 1, el coseno es el producto matriz @ vector."""
        vector = _vector_consulta_cacheado(self.modelo, self.prefijo_consulta, consulta)
        matriz, chunk_ids = self.matriz_densa, self.chunk_ids
        if prefijos:
            filas = [i for i, chunk_id in enumerate(chunk_ids) if chunk_id.startswith(prefijos)]
            matriz, chunk_ids = matriz[filas], [chunk_ids[i] for i in filas]
        orden = np.argsort(-(matriz @ vector))[:limite]
        return [chunk_ids[i] for i in orden]


@lru_cache(maxsize=None)
def _cargar_modelo_denso(nombre_modelo: str):
    """Una vez por proceso. Se importa aquí para que el modo bm25 no necesite torch."""
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(nombre_modelo)


@lru_cache(maxsize=None)
def _vector_consulta_cacheado(nombre_modelo: str, prefijo_consulta: str, consulta: str):
    """Vector de la consulta. En caché porque se pide una vez por fuente con la misma consulta."""
    modelo = _cargar_modelo_denso(nombre_modelo)
    return modelo.encode(prefijo_consulta + consulta, normalize_embeddings=True).astype(np.float32)
