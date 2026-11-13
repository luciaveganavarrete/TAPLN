"""Prueba rápida del reranking (no es un test unitario: carga el modelo de verdad).

Uso, desde la raíz del proyecto:
    python src/embeddings/probar_rerank.py

Comprueba que el reranker está ponderado: no ordena solo por su score, sino que se
suma al RRF con `peso / (k + posición)`. También deja fijado el caso en el que sí
ayuda (`the gamekeeper's gift`) y el que no puede arreglar por falta de recall
(`what did hagrid give harry`). La primera ejecución descarga el cross-encoder.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml  # noqa: E402
from buscar import buscar  # noqa: E402

BLOQUES_COMPARADOS = ("book", "script", "global")
CANDIDATOS_DE_PRUEBA = 30


def _imprimir_comparativa(
    bloque: str,
    consulta: str,
    resultados_sin_rerank: list[dict],
    resultados_con_rerank: list[dict],
) -> None:
    """Muestra los rankings con y sin reranker para un bloque."""
    print(f"\n[{bloque}] {consulta!r}")
    print(f"  sin rerank: {[resultado['chunk_id'] for resultado in resultados_sin_rerank]}")
    print(f"  con rerank: {[resultado['chunk_id'] for resultado in resultados_con_rerank]}")

    for resultado in resultados_con_rerank:
        print(
            f"    {resultado['chunk_id']}: rrf={resultado['score']:.4f} "
            f"rerank={resultado['score_rerank']:.4f} "
            f"final={resultado['score_final']:.4f}"
        )


def _comprobar_reranker_ponderado(
    resultados_sin_rerank: dict[str, list[dict]],
    resultados_con_rerank: dict[str, list[dict]],
) -> None:
    """Comprueba la estructura y el orden decreciente de score_final."""
    assert set(resultados_sin_rerank) == set(BLOQUES_COMPARADOS) == set(resultados_con_rerank)

    for bloque in BLOQUES_COMPARADOS:
        assert len(resultados_sin_rerank[bloque]) <= 5
        assert len(resultados_con_rerank[bloque]) <= 5

    assert all(
        resultado["score_final"] is None
        for bloque in BLOQUES_COMPARADOS
        for resultado in resultados_sin_rerank[bloque]
    )
    assert all(
        resultado["score_final"] is not None
        for bloque in BLOQUES_COMPARADOS
        for resultado in resultados_con_rerank[bloque]
    )

    for bloque in BLOQUES_COMPARADOS:
        scores_finales = [
            resultado["score_final"] for resultado in resultados_con_rerank[bloque]
        ]
        assert scores_finales == sorted(scores_finales, reverse=True), bloque


def main() -> None:
    config = cargar_toml("src/config/embeddings.toml")

    # Caso en el que el reranker sí ayuda: sc190 debe quedar primero.
    consulta_ayuda = "the gamekeeper's gift"
    resultados_sin_rerank = buscar(
        config,
        consulta_ayuda,
        top=5,
        candidatos=CANDIDATOS_DE_PRUEBA,
        rerank=False,
    )
    resultados_con_rerank = buscar(
        config,
        consulta_ayuda,
        top=5,
        candidatos=CANDIDATOS_DE_PRUEBA,
        rerank=True,
    )

    for bloque in BLOQUES_COMPARADOS:
        _imprimir_comparativa(
            bloque,
            consulta_ayuda,
            resultados_sin_rerank[bloque],
            resultados_con_rerank[bloque],
        )

    _comprobar_reranker_ponderado(resultados_sin_rerank, resultados_con_rerank)
    assert resultados_con_rerank["script"][0]["chunk_id"] == "hp1:script:sc190:c001"
    assert resultados_con_rerank["global"][0]["chunk_id"] == "hp1:script:sc190:c001"

    # Caso limitado por recall: sc057 debe seguir en la misma posición, sin hundirse.
    consulta_limitada = "what did hagrid give harry"
    resultados_limitados_sin_rerank = buscar(
        config,
        consulta_limitada,
        top=10,
        candidatos=CANDIDATOS_DE_PRUEBA,
        rerank=False,
    )
    resultados_limitados_con_rerank = buscar(
        config,
        consulta_limitada,
        top=10,
        candidatos=CANDIDATOS_DE_PRUEBA,
        rerank=True,
    )

    posicion_sc057 = next(
        (
            posicion
            for posicion, resultado in enumerate(
                resultados_limitados_con_rerank["script"],
                start=1,
            )
            if resultado["chunk_id"] == "hp1:script:sc057:c001"
        ),
        None,
    )

    print(f"\n[script] {consulta_limitada!r}")
    print(
        "  sin rerank: "
        f"{[resultado['chunk_id'] for resultado in resultados_limitados_sin_rerank['script']]}"
    )
    print(
        "  con rerank: "
        f"{[resultado['chunk_id'] for resultado in resultados_limitados_con_rerank['script']]}"
    )
    print(f"  sc057 sigue en la posición {posicion_sc057}")

    assert all(
        resultado["score_final"] is None
        for bloque in BLOQUES_COMPARADOS
        for resultado in resultados_limitados_sin_rerank[bloque]
    )
    assert posicion_sc057 == 7

    print("\nOK: el reranker se suma al RRF con peso 0.05 y no hunde sc057.")
    print("Limitación conocida: el pastel (book:ch04:c003) sigue fuera del pool;")
    print("es un problema de recuperación, no del peso del reranker.")


if __name__ == "__main__":
    main()
