"""Reranker opcional: un cross-encoder que reordena los mejores candidatos del RRF.

BM25 y el denso procesan la consulta y el chunk por separado; el cross-encoder los lee
juntos y estima lo relevante que es el chunk. Se usa un modelo pequeño que va en CPU:
un LLM sería mucho más caro para solo ordenar.

No sustituye al RRF: se suma como un ranking más,
    score_final = score_rrf + peso / (k + posición en el orden del reranker)
Con peso 0 queda el RRF solo; con peso 1 vale lo mismo que BM25 o el denso.

Se activa con [rerank] activa de recuperacion.toml (o --rerank en buscar.py), y de ahí
salen también el modelo, los candidatos y el peso.
"""

from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class ParametrosRerank:
    modelo: str
    candidatos: int  # chunks de cada fuente que se puntúan
    batch_size: int
    max_length: int
    peso: float

    @classmethod
    def desde_config(cls, config: dict, *, modelo=None, candidatos=None, peso=None):
        """[rerank] de recuperacion.toml; `modelo`, `candidatos` y `peso`, si se dan, mandan."""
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
    """Carga el modelo una vez por proceso. Se importa aquí para no cargar torch si no se rerankea."""
    from sentence_transformers import CrossEncoder

    return CrossEncoder(nombre_modelo, max_length=max_length)


def puntuar(consulta: str, textos: list[str], *, modelo: str, batch_size: int, max_length: int):
    """Una puntuación por texto (más alta = más relevante). Son logits: sirven para ordenar,
    no para compararlas con el RRF ni entre modelos."""
    if not textos:
        return []
    pares = [(consulta, texto) for texto in textos]
    return _cargar_cross_encoder(modelo, max_length).predict(pares, batch_size=batch_size, show_progress_bar=False).tolist()


def combinar_con_rrf(candidatos_rrf: list[tuple[str, float]], puntuaciones_rerank: dict[str, float], *, peso: float, k: int):
    """[(chunk_id, score_rrf)] -> [(chunk_id, score_rrf, score_rerank, score_final)], de
    mayor a menor score_final. `k` es la misma del RRF; los empates se deshacen por id."""
    orden_rerank = sorted(candidatos_rrf, key=lambda par: (-puntuaciones_rerank[par[0]], par[0]))
    posicion = {chunk_id: n for n, (chunk_id, _) in enumerate(orden_rerank, start=1)}
    resultados = [
        (chunk_id, score_rrf, puntuaciones_rerank[chunk_id], score_rrf + peso / (k + posicion[chunk_id]))
        for chunk_id, score_rrf in candidatos_rrf
    ]
    return sorted(resultados, key=lambda r: (-r[3], r[0]))
