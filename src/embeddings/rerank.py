"""Reordenado de resultados con un cross-encoder.

QUÉ HACE
    Puntúa pares (consulta, chunk) con un modelo que lee los dos textos a la vez. A
    diferencia de BM25 y del denso, no compara representaciones por separado: ve la
    consulta y el chunk juntos, así que puede desempatar y reordenar mejor el top-N.

POR QUÉ UN CROSS-ENCODER Y NO UN LLM
    Un cross-encoder pequeño (MiniLM) hace una pasada por par y es viable en CPU; un
    LLM generativo sería mucho más caro para la misma tarea de ordenar.

USO
    Lo usa buscar.py cuando se pasa --rerank. El modelo se carga una sola vez por
    proceso gracias a lru_cache.
"""

from functools import lru_cache


@lru_cache(maxsize=None)
def _modelo(nombre: str, max_length: int):
    """Carga el CrossEncoder una sola vez por proceso.

    La importación va aquí dentro para que --modo bm25 --rerank no cargue torch si
    no hace falta, igual que en buscar.py.
    """
    from sentence_transformers import CrossEncoder

    return CrossEncoder(nombre, max_length=max_length)


def puntuar(
    consulta: str,
    textos: list[str],
    *,
    modelo: str,
    batch_size: int = 16,
    max_length: int = 512,
) -> list[float]:
    """Devuelve un score de relevancia por cada texto (más alto = más relevante).

    Los scores son logits del cross-encoder: sirven para ORDENAR, no para compararlos
    con el score RRF ni entre modelos distintos.
    """
    if not textos:
        return []
    scores = _modelo(modelo, max_length).predict(
        [(consulta, t) for t in textos],
        batch_size=batch_size,
        show_progress_bar=False,
    )
    return scores.tolist()


def ordenar(
    candidatos: list[tuple[str, float]], puntuaciones: dict[str, float]
) -> list[tuple[str, float, float]]:
    """Ordena por score del reranker y devuelve (chunk_id, score_rrf, score_rerank).

    Desempate: primero el reranker, luego el RRF y por último el chunk_id, para que el
    resultado sea determinista.
    """
    return sorted(
        ((cid, rrf, puntuaciones[cid]) for cid, rrf in candidatos),
        key=lambda x: (-x[2], -x[1], x[0]),
    )
