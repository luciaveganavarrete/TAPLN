"""Tests del filtro por prefijos de src/embeddings/buscar.py, con índices diminutos.

Desde la raíz del proyecto:
    python3 -m unittest discover -s tests -v

No usan los índices reales ni cargan el modelo denso (el vector de la consulta se simula).
"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "src" / "embeddings"))  # buscar.py importa embeber_bm25 así

from buscar import IndiceBM25, IndiceDenso  # noqa: E402

CAPITULO_1 = "hp1:book:ch01:c001"
CAPITULO_5 = "hp1:book:ch05:c029"

# Dos chunks que contienen "owl"; el del capítulo 5 puntúa más.
BM25 = IndiceBM25(
    source="book",
    posicion_termino={"owl": 0},
    registros_chunk=[
        {"chunk_id": CAPITULO_1, "idx": [0], "val": [1.0]},
        {"chunk_id": CAPITULO_5, "idx": [0], "val": [2.0]},
    ],
)

# El chunk del capítulo 5 es el más parecido a la consulta simulada [1, 0].
DENSO = IndiceDenso(
    source="book",
    matriz_densa=np.array([[0.0, 1.0], [1.0, 0.0]], dtype=np.float32),
    chunk_ids=[CAPITULO_1, CAPITULO_5],
    modelo="no/importa",
    prefijo_consulta="",
)


class TestFiltroPorPrefijos(unittest.TestCase):
    def setUp(self):
        vector = np.array([1.0, 0.0], dtype=np.float32)
        parche = patch("buscar._vector_consulta_cacheado", return_value=vector)
        parche.start()
        self.addCleanup(parche.stop)

    def test_sin_prefijos_no_filtra(self):
        for indice in (BM25, DENSO):
            with self.subTest(indice=indice.__class__.__name__):
                self.assertEqual(indice.rankear("owl", 10, ()), [CAPITULO_5, CAPITULO_1])

    def test_con_prefijo_solo_quedan_sus_chunks(self):
        for indice in (BM25, DENSO):
            with self.subTest(indice=indice.__class__.__name__):
                self.assertEqual(indice.rankear("owl", 10, ("hp1:book:ch01",)), [CAPITULO_1])

    def test_capitulo_que_no_existe_da_lista_vacia_sin_error(self):
        for indice in (BM25, DENSO):
            with self.subTest(indice=indice.__class__.__name__):
                self.assertEqual(indice.rankear("owl", 10, ("hp1:book:ch18",)), [])


if __name__ == "__main__":
    unittest.main()