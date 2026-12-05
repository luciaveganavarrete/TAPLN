"""Combinación ponderada del reranker con el RRF.

QUÉ HACE
    Puntúa pares (consulta, chunk) con un modelo que lee los dos textos a la vez. A
    diferencia de BM25 y del denso, no compara representaciones por separado: ve la
    consulta y el chunk juntos, así que puede inclinar el orden del top-N.

POR QUÉ UN CROSS-ENCODER Y NO UN LLM
    Un cross-encoder pequeño (MiniLM) hace una pasada por par y es viable en CPU; un
    LLM generativo sería mucho más caro para la misma tarea de ordenar.

CÓMO SE COMBINA
    El reranker NO sustituye al RRF: se suma como una opinión más.

        score_final = score_rrf + peso / (k + posición_rerank)

    Con peso=0 queda el RRF puro; con peso=1 el reranker vale como un ranking
    BM25/denso completo. El valor actual del toml (0.05) solo desempata e inclina.

USO
    Lo usa buscar.py cuando se pide rerank (--rerank en la línea de comandos o
    rerank = true en generacion.toml). El modelo se carga una sola vez por proceso
    gracias a lru_cache. Todos los parámetros salen de [rerank] en recuperacion.toml.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

# (chunk_id, score_rrf, score_rerank, score_final)
ResultadoOrdenado = tuple[str, float, float, float]


@dataclass(frozen=True)
class ParametrosRerank:
    """Parámetros resueltos del cross-encoder para una búsqueda."""

    modelo: str
    candidatos: int
    batch_size: int
    max_length: int
    peso: float

    @classmethod
    def desde_config(
        cls,
        config: dict,
        *,
        modelo: str | None = None,
        candidatos: int | None = None,
        peso: float | None = None,
    ) -> "ParametrosRerank":
        """Los valores de [rerank] en recuperacion.toml, con los que se cambien desde la
        línea de comandos (modelo, candidatos, peso) por encima."""
        seccion = config["rerank"]
        return cls(
            modelo=modelo or seccion["modelo"],
            candidatos=int(candidatos if candidatos is not None else seccion["candidatos"]),
            batch_size=int(seccion["batch_size"]),
            max_length=int(seccion["max_length"]),
            peso=float(peso if peso is not None else seccion["peso"]),
        )


@lru_cache(maxsize=None)
def _cargar_cross_encoder(nombre_modelo: str, max_length: int):
    """Carga el CrossEncoder una sola vez por proceso.

    La importación va aquí dentro para que --modo bm25 --rerank no cargue torch si
    no hace falta, igual que en buscar.py.
    """
    from sentence_transformers import CrossEncoder

    return CrossEncoder(nombre_modelo, max_length=max_length)


def puntuar(
    consulta: str,
    textos: list[str],
    *,
    modelo: str,
    batch_size: int,
    max_length: int,
) -> list[float]:
    """Devuelve un score de relevancia por cada texto (más alto = más relevante).

    Los scores son logits del cross-encoder: sirven para ORDENAR, no para compararlos
    con el score RRF ni entre modelos distintos.
    """
    if not textos:
        return []

    pares_consulta_chunk = [(consulta, texto) for texto in textos]
    scores = _cargar_cross_encoder(modelo, max_length).predict(
        pares_consulta_chunk,
        batch_size=batch_size,
        show_progress_bar=False,
    )
    return scores.tolist()


def combinar_con_rrf(
    candidatos_rrf: list[tuple[str, float]],
    puntuaciones_rerank: dict[str, float],
    *,
    peso: float,
    k: int,
) -> list[ResultadoOrdenado]:
    """Combina RRF y reranker y devuelve (chunk_id, rrf, rerank, final).

    El reranker entra como un ranking más: su posición se convierte en
    `peso / (k + posición)`. Así no puede hundir un chunk con mucho RRF salvo que
    la diferencia sea pequeña. `k` debe ser el mismo que usa RRF.
    """
    posicion_rerank = {
        chunk_id: posicion
        for posicion, (chunk_id, _) in enumerate(
            sorted(
                candidatos_rrf,
                key=lambda par: (-puntuaciones_rerank[par[0]], par[0]),
            ),
            start=1,
        )
    }

    resultados = (
        (
            chunk_id,
            score_rrf,
            puntuaciones_rerank[chunk_id],
            score_rrf + peso / (k + posicion_rerank[chunk_id]),
        )
        for chunk_id, score_rrf in candidatos_rrf
    )

    return sorted(resultados, key=lambda resultado: (-resultado[3], resultado[0]))