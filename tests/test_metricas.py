"""Tests del módulo común de evaluación (src/evaluacion/metricas.py).

Desde la raíz del proyecto:
    python -m unittest tests.test_metricas -v

No necesitan red, modelos ni el corpus.
"""

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from evaluacion.metricas import (  # noqa: E402
    bootstrap_ic,
    comparar_pareado,
    evaluar_ranking,
    f1_y_recall_tokens,
    metricas_generacion,
    prueba_aleatorizacion,
    unidades_gold,
)

# Qué unidades (párrafos o escenas) contiene cada chunk.
UNIDADES = {
    "hp1:book:ch05:c029": {"hp1:book:ch05:p250"},
    "hp1:book:ch05:c030": {"hp1:book:ch05:p255", "hp1:book:ch05:p258"},
    "hp1:script:sc001:c001": {"hp1:script:sc001"},
}
# Lo que recibe el generador: el ranking de cada fuente.
BLOQUES = {
    "book": ["hp1:book:ch05:c029", "otro", "hp1:book:ch05:c030"],
    "script": ["otro", "hp1:script:sc001:c001"],
}


class TestEvidencia(unittest.TestCase):
    def test_unidades_gold_sin_repetir_y_en_orden(self):
        registro = {"gold_evidence": ["hp1:book:ch01:p002", {"unit_id": "hp1:script:sc001"}, "hp1:book:ch01:p002"]}
        self.assertEqual(unidades_gold(registro), ["hp1:book:ch01:p002", "hp1:script:sc001"])

    def test_sin_evidencia(self):
        self.assertEqual(unidades_gold({"gold_evidence": []}), [])


class TestRanking(unittest.TestCase):
    def test_una_evidencia_en_el_puesto_3_del_libro(self):
        r = evaluar_ranking(BLOQUES, ["hp1:book:ch05:p258"], UNIDADES, (1, 3))
        self.assertEqual(r["primer_rango"], 3)
        self.assertAlmostEqual(r["rr"], 1 / 3)
        self.assertEqual(r["hit"], {1: 0, 3: 1})

    def test_comparativa_cuenta_cada_fuente_en_su_ranking(self):
        # La escena está en el puesto 2 del guion y el párrafo en el 3 del libro.
        r = evaluar_ranking(BLOQUES, ["hp1:book:ch05:p258", "hp1:script:sc001"], UNIDADES, (1, 2, 3))
        self.assertEqual(r["rr"], 0.5)
        self.assertEqual(r["recall"], {1: 0.0, 2: 0.5, 3: 1.0})

    def test_evidencia_no_recuperada(self):
        r = evaluar_ranking(BLOQUES, ["hp1:book:ch17:p187"], UNIDADES, (8,))
        self.assertEqual((r["primer_rango"], r["rr"], r["hit"][8]), (None, 0.0, 0))


class TestEstadistica(unittest.TestCase):
    def test_aleatorizacion_y_bootstrap(self):
        # Sin diferencias, p = 1 y el IC es [0, 0]; con todas a favor, p pequeña e IC positivo
        self.assertEqual(prueba_aleatorizacion([0.0] * 10, 999, 0), 1.0)
        self.assertEqual(bootstrap_ic([0.0] * 10, 999, 0), (0.0, 0.0))
        self.assertLess(prueba_aleatorizacion([1.0] * 12, 999, 0), 0.01)
        self.assertGreater(bootstrap_ic([1.0, 0.0] * 10, 999, 0)[0], 0.0)

    def test_comparar_pareado_sin_ic_ni_p_en_dev(self):
        c = comparar_pareado([0.0, 1.0], [1.0, 1.0], remuestreos=100, semilla=0)
        self.assertEqual((c["ic95"], c["p"]), (None, None))

    def test_comparar_pareado_cuenta_por_pregunta(self):
        c = comparar_pareado([0.0, 1.0, 1.0], [1.0, 1.0, 0.0], remuestreos=100, semilla=0)
        self.assertEqual((c["mejoran"], c["empeoran"], c["empatan"]), (1, 1, 1))
        self.assertEqual(c["diferencia"], 0.0)


class TestRespuesta(unittest.TestCase):
    def test_f1_ignora_ids_de_chunk_y_articulos(self):
        f1, recall = f1_y_recall_tokens(
            "Harry's wand is holly and phoenix feather [hp1:book:ch05:c030].",
            "Holly and phoenix feather, eleven inches.",
        )
        self.assertAlmostEqual(f1, 4 / 7)
        self.assertAlmostEqual(recall, 4 / 6)

    def test_abstenerse_con_respuesta_cuenta_como_cero(self):
        registro = {"gold_evidence": ["hp1:book:ch05:p258"], "reference_answer": "Holly."}
        resultado = {"answer": "...", "citations": [], "invented_citations": [], "abstained": True}
        m = metricas_generacion(resultado, registro, UNIDADES)
        self.assertEqual((m["f1"], m["token_recall"], m["cita_evidencia"]), (0.0, 0.0, 0))

    def test_cita_un_chunk_que_contiene_la_evidencia(self):
        registro = {"gold_evidence": ["hp1:book:ch05:p258"], "reference_answer": "Holly."}
        resultado = {"answer": "Holly [hp1:book:ch05:c030].", "citations": ["hp1:book:ch05:c030"],
                     "invented_citations": [], "abstained": False}
        self.assertEqual(metricas_generacion(resultado, registro, UNIDADES)["cita_evidencia"], 1)


class TestScriptsUsanElModuloComun(unittest.TestCase):
    def test_evaluar_recuperacion_usa_las_funciones_del_modulo_comun(self):
        from evaluacion import evaluar_recuperacion, metricas

        self.assertIs(evaluar_recuperacion.evaluar_ranking, metricas.evaluar_ranking)


if __name__ == "__main__":
    unittest.main()