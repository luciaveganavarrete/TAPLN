"""Prueba rápida del reranking (no es un test unitario: carga el modelo de verdad).

Uso, desde la raíz del proyecto:
    python src/embeddings/probar_rerank.py

Comprueba que, con --rerank, los tres bloques (book, script y global) tienen
score_rerank, quedan ordenados por él y no se pierde el score RRF. La primera
ejecución descarga el modelo cross-encoder.
"""

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml  # noqa: E402
from buscar import buscar  # noqa: E402

CONSULTA = "the gamekeeper's gift"
BLOQUES = ("book", "script", "global")


def main() -> None:
    config = cargar_toml("src/config/embeddings.toml")
    sin = buscar(config, CONSULTA, top=5, rerank=False)
    con = buscar(config, CONSULTA, top=5, rerank=True)

    for bloque in BLOQUES:
        print(f"\n[{bloque}]")
        print(f"  sin rerank: {[r['chunk_id'] for r in sin[bloque]]}")
        print(f"  con rerank: {[r['chunk_id'] for r in con[bloque]]}")
        for r in con[bloque]:
            print(f"    {r['chunk_id']}: rrf={r['score']:.4f} "
                  f"rerank={r['score_rerank']:.4f}")

    assert set(sin) == set(BLOQUES) == set(con)
    assert all(len(sin[b]) <= 5 and len(con[b]) <= 5 for b in BLOQUES)
    assert all(r["score_rerank"] is None for b in BLOQUES for r in sin[b])
    assert all(r["score_rerank"] is not None for b in BLOQUES for r in con[b])
    for bloque in BLOQUES:
        scores = [r["score_rerank"] for r in con[bloque]]
        assert scores == sorted(scores, reverse=True), bloque

    print("\nOK: los 3 bloques se rerankean y quedan ordenados por score_rerank.")


if __name__ == "__main__":
    main()
