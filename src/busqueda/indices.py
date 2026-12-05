"""Índices de búsqueda cargados en memoria: uno BM25 y uno denso por fuente (book, script).

QUÉ HAY AQUÍ
    Cómo se carga un índice del disco (lo que escribieron embeber_bm25.py y embeber_denso.py)
    y cómo se rankea una consulta en él. Cada índice devuelve SU ranking por separado; la
    fusión de los rankings (RRF) y el reranker son cosa de buscar.py.

    IndiceBM25.rankear   ranking léxico (BM25) de una fuente
    IndiceDenso.rankear  ranking semántico (coseno con el modelo denso) de una fuente

Lo usa buscar.py (BuscadorHibrido); no se ejecuta por sí solo.
"""

from __future__ import annotations

import heapq
import json
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from comun.archivos import leer_jsonl
from embeddings.embeber_bm25 import leer_vocabulario, similitud, vectorizar_consulta


# =============================================================================
# RANKINGS Y COMPROBACIONES (lógica pura)
# =============================================================================

def ranking_bm25(
    consulta: str,
    posicion_termino: dict[str, int],
    registros_chunk: list[dict],
    limite: int,
    source: str,
) -> list[str]:
    """Devuelve los `limite` chunks con mayor puntuación BM25.

    Los chunks con puntuación 0 (ningún término de la consulta) se descartan:
    no son resultados, son relleno.
    """
    indices_consulta, pesos_consulta = vectorizar_consulta(consulta, posicion_termino, source)
    if not indices_consulta:
        return []

    pares_puntuados = (
        (
            similitud(indices_consulta, pesos_consulta, registro["idx"], registro["val"]),
            registro["chunk_id"],
        )
        for registro in registros_chunk
    )
    return [
        chunk_id
        for puntuacion, chunk_id in heapq.nlargest(limite, pares_puntuados)
        if puntuacion > 0
    ]


def ranking_denso(
    vector_consulta: np.ndarray,
    matriz_densa: np.ndarray,
    chunk_ids: list[str],
    limite: int,
) -> list[str]:
    """Devuelve los `limite` chunks más cercanos a la consulta.

    Con vectores normalizados, el coseno es un simple producto matriz x vector.
    """
    similitudes = matriz_densa @ vector_consulta
    indices_ordenados = np.argsort(-similitudes)[:limite]
    return [chunk_ids[indice] for indice in indices_ordenados]


def comprobar_huella(source: str, huella_indice: str | None, huella_actual: str) -> None:
    """Para el programa si el índice no se generó con los chunks actuales."""
    if huella_indice is None:
        sys.exit(
            f"{source}: el índice no tiene huella de chunks (es anterior a esta "
            "comprobación): regéneralo con embeber_bm25.py y embeber_denso.py"
        )
    if huella_indice != huella_actual:
        sys.exit(
            f"{source}: los chunks han cambiado desde que se generó el índice: "
            "regenera con embeber_bm25.py y embeber_denso.py"
        )


# =============================================================================
# ÍNDICES CARGADOS EN MEMORIA
# =============================================================================

@dataclass
class IndiceBM25:
    """Índice léxico de una única fuente (`book` o `script`)."""

    source: str
    posicion_termino: dict[str, int]
    registros_chunk: list[dict]

    @classmethod
    def cargar(cls, carpeta_embeddings: Path, source: str, huella_actual: str) -> "IndiceBM25":
        """Carga el vocabulario y los vectores BM25 de una fuente.

        `huella_actual` es la de los chunks de ahora mismo; si no coincide con la del
        índice, se aborta (ver comprobar_huella).
        """
        archivo_vocabulario = carpeta_embeddings / f"{source}_vocabulario.json"
        archivo_vectores = carpeta_embeddings / f"{source}_vectores.jsonl"

        if not (archivo_vocabulario.exists() and archivo_vectores.exists()):
            sys.exit(f"{source}: faltan índices BM25: ejecuta antes embeber_bm25.py")

        datos_vocabulario = leer_vocabulario(archivo_vocabulario)
        comprobar_huella(source, datos_vocabulario.get("huella_chunks"), huella_actual)

        vocabulario = datos_vocabulario["vocabulario"]
        return cls(
            source=source,
            posicion_termino={termino: indice for indice, termino in enumerate(vocabulario)},
            registros_chunk=leer_jsonl(archivo_vectores),
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]) -> list[str]:
        """Rankea los chunks de esta fuente; con `prefijos`, solo los cuyo id empieza por
        alguno de ellos (generacion/filtros.py). Con () no se filtra."""
        registros_filtrados = (
            self.registros_chunk
            if not prefijos
            else [
                registro
                for registro in self.registros_chunk
                if registro["chunk_id"].startswith(prefijos)
            ]
        )
        return ranking_bm25(
            consulta,
            self.posicion_termino,
            registros_filtrados,
            limite,
            self.source,
        )


@dataclass
class IndiceDenso:
    """Índice semántico de una única fuente (`book` o `script`)."""

    source: str
    matriz_densa: np.ndarray
    chunk_ids: list[str]
    modelo: str
    prefijo_consulta: str

    @classmethod
    def cargar(cls, carpeta_embeddings: Path, source: str, huella_actual: str) -> "IndiceDenso":
        """Carga la matriz densa y sus metadatos (aborta si los chunks han cambiado)."""
        archivo_matriz = carpeta_embeddings / f"{source}_densos.npy"
        archivo_metadatos = carpeta_embeddings / f"{source}_densos.json"

        if not (archivo_matriz.exists() and archivo_metadatos.exists()):
            sys.exit(f"{source}: faltan embeddings densos: ejecuta antes embeber_denso.py")

        metadatos = json.loads(archivo_metadatos.read_text(encoding="utf-8"))

        # El prefijo se lee del PROPIO índice, no del toml: así la consulta siempre usa
        # el modelo y el prefijo con los que se generó la matriz, aunque el toml cambie.
        if "prefijo_consulta" not in metadatos:
            sys.exit(f"{source}: el índice denso es antiguo: regenéralo con embeber_denso.py")

        comprobar_huella(source, metadatos.get("huella_chunks"), huella_actual)

        return cls(
            source=source,
            matriz_densa=np.load(archivo_matriz),
            chunk_ids=metadatos["chunk_ids"],
            modelo=metadatos["modelo"],
            prefijo_consulta=metadatos["prefijo_consulta"],
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]) -> list[str]:
        """Rankea los chunks de esta fuente; con `prefijos`, solo los cuyo id empieza por
        alguno de ellos (generacion/filtros.py). Con () no se filtra."""
        vector_consulta = _vector_consulta_cacheado(
            self.modelo,
            self.prefijo_consulta,
            consulta,
        )

        if not prefijos:
            return ranking_denso(vector_consulta, self.matriz_densa, self.chunk_ids, limite)

        indices_filtrados = [
            indice
            for indice, chunk_id in enumerate(self.chunk_ids)
            if chunk_id.startswith(prefijos)
        ]
        chunk_ids_filtrados = [self.chunk_ids[indice] for indice in indices_filtrados]
        return ranking_denso(
            vector_consulta,
            self.matriz_densa[indices_filtrados],
            chunk_ids_filtrados,
            limite,
        )


# =============================================================================
# MODELO DENSO (carga perezosa y cacheada)
# =============================================================================

@lru_cache(maxsize=None)
def _cargar_modelo_denso(nombre_modelo: str):
    """Carga el modelo una sola vez por proceso.

    La importación va aquí dentro para que --modo bm25 no necesite torch.
    (Para nomic o gte-v1.5 haría falta SentenceTransformer(..., trust_remote_code=True).)
    """
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(nombre_modelo)


@lru_cache(maxsize=None)
def _vector_consulta_cacheado(
    nombre_modelo: str,
    prefijo_consulta: str,
    consulta: str,
) -> np.ndarray:
    """Vector de la consulta con el prefijo del modelo.

    Se cachea porque, al buscar en dos fuentes, se pide dos veces el mismo vector.
    """
    return _cargar_modelo_denso(nombre_modelo).encode(
        prefijo_consulta + consulta,
        normalize_embeddings=True,
    ).astype(np.float32)