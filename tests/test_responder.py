"""Tests del flujo de src/generacion/responder.py con buscador y LLM simulados.

Desde la raíz del proyecto:
    python3 -m unittest discover -s tests -v

No cargan modelos, no usan los índices ni llaman a Ollama.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from generacion.llm import RespuestaLLM  # noqa: E402
from generacion.prompt import FRASE_ABSTENCION  # noqa: E402
from generacion.responder import Respondedor  # noqa: E402

CONFIG_EMBEDDINGS = {
    "titulos": ["hp1"],
    "sources": ["book", "script"],
    "salidas": {"embeddings": "no/importa"},
}


def chunk(chunk_id: str, source: str, texto: str) -> dict:
    return {
        "chunk_id": chunk_id,
        "source": source,
        "text": texto,
        "score": 0.03,
        "rank_bm25": 1,
        "rank_denso": 2,
    }


class BuscadorFalso:
    """Devuelve siempre los mismos bloques y recuerda con qué argumentos se le llamó."""

    def __init__(self):
        self.llamadas = []

    def buscar(self, pregunta, **argumentos):
        self.llamadas.append((pregunta, argumentos))
        return {
            "book": [
                chunk("hp1:book:ch04:c003", "book", "Inside was a large, sticky chocolate cake.")
            ],
            "script": [
                chunk(
                    "hp1:script:sc057:c001",
                    "script",
                    "HAGRID: Happy Birthday, Harry. Harry looks at the owl.",
                )
            ],
            "global": [],
        }


def respuesta(texto: str) -> RespuestaLLM:
    return RespuestaLLM(texto, "modelo-falso", "stop", vacia=not texto)


class TestResponder(unittest.TestCase):
    def setUp(self):
        self.respondedor = Respondedor({"contexto": {"por_source": 2}}, CONFIG_EMBEDDINGS)
        self.respondedor.buscador = BuscadorFalso()

    def _responder(self, texto_llm: str) -> dict:
        with patch("generacion.responder.generar", return_value=respuesta(texto_llm)):
            return self.respondedor.responder("What does Hagrid give Harry?")

    def test_pide_al_buscador_las_dos_fuentes_con_por_source(self):
        self._responder("A cake [hp1:book:ch04:c003].")
        _, argumentos = self.respondedor.buscador.llamadas[0]
        self.assertEqual(argumentos["top"], 2)
        self.assertEqual(argumentos["source"], "ambos")

    def test_citas_validas_e_inventadas(self):
        resultado = self._responder("Cake [hp1:book:ch04:c003] and [hp1:book:ch99:c999].")
        self.assertEqual(resultado["citations"], ["hp1:book:ch04:c003"])
        self.assertEqual(resultado["invented_citations"], ["hp1:book:ch99:c999"])
        self.assertFalse(resultado["abstained"])

    def test_contextos_incluyen_libro_y_guion(self):
        resultado = self._responder("An owl [hp1:script:sc057:c001].")
        ids = [contexto["chunk_id"] for contexto in resultado["contexts"]]
        self.assertEqual(ids, ["hp1:book:ch04:c003", "hp1:script:sc057:c001"])

    def test_abstencion(self):
        resultado = self._responder(FRASE_ABSTENCION)
        self.assertTrue(resultado["abstained"])
        self.assertEqual(resultado["citations"], [])

    def test_respuesta_vacia(self):
        resultado = self._responder("")
        self.assertTrue(resultado["empty"])
        self.assertEqual(resultado["answer"], "")

    def test_pasa_los_tokens_reales_de_ollama(self):
        con_tokens = RespuestaLLM(
            "Cake [hp1:book:ch04:c003].",
            "modelo-falso",
            "stop",
            vacia=False,
            tokens_prompt=3000,
            tokens_respuesta=40,
            num_ctx=8192,
        )
        with patch("generacion.responder.generar", return_value=con_tokens):
            resultado = self.respondedor.responder("What does Hagrid give Harry?")
        self.assertEqual(resultado["prompt_tokens"], 3000)
        self.assertEqual(resultado["completion_tokens"], 40)
        self.assertEqual(resultado["num_ctx"], 8192)

    def test_el_resultado_es_serializable_a_json(self):
        json.dumps(self._responder("Cake [hp1:book:ch04:c003]."))


if __name__ == "__main__":
    unittest.main()
