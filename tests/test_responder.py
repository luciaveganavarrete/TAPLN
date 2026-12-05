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
    """Estrategia "una_llamada" (la original, la que se usa si no se dice otra cosa)."""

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

    def test_filtro_de_titulo(self):
        self.respondedor.nombres_titulos = {"hp2": ["second book"]}
        self.respondedor.alias_titulos = ["second book"]
        with patch("generacion.responder.generar", return_value=respuesta(FRASE_ABSTENCION)):
            resultado = self.respondedor.responder("What happens in the second book?")
        consulta, argumentos = self.respondedor.buscador.llamadas[-1]
        self.assertEqual(argumentos["prefijos"], ("hp2:",))
        self.assertEqual(consulta, "What happens in the ?")  # el alias se quita de la búsqueda
        self.assertEqual(resultado["filters"], ["hp2:"])

    def test_el_nombre_del_titulo_se_queda_en_la_consulta(self):
        self.respondedor = Respondedor({"contexto": {"por_source": 2}, "titulos": {"hp2": {"nombres": ["chamber of secrets"], "alias": ["hp2"]}}}, CONFIG_EMBEDDINGS)
        self.respondedor.buscador = BuscadorFalso()
        with patch("generacion.responder.generar", return_value=respuesta(FRASE_ABSTENCION)):
            resultado = self.respondedor.responder("What is the Chamber of Secrets?")
        consulta, argumentos = self.respondedor.buscador.llamadas[-1]
        self.assertEqual(argumentos["prefijos"], ("hp2:",))
        self.assertEqual(consulta, "What is the Chamber of Secrets?")

    def test_el_resultado_es_serializable_a_json(self):
        json.dumps(self._responder("Cake [hp1:book:ch04:c003]."))

    def test_sin_filtro_busca_con_la_pregunta_tal_cual(self):
        resultado = self._responder("A cake [hp1:book:ch04:c003].")
        consulta, argumentos = self.respondedor.buscador.llamadas[0]
        self.assertEqual(consulta, "What does Hagrid give Harry?")
        self.assertEqual(argumentos["prefijos"], ())
        self.assertEqual(resultado["filters"], [])

    def test_filtro_de_capitulo(self):
        pregunta = "In chapter 1, where do the Dursleys live?"
        with patch("generacion.responder.generar", return_value=respuesta(FRASE_ABSTENCION)) as generar:
            resultado = self.respondedor.responder(pregunta)
        consulta, argumentos = self.respondedor.buscador.llamadas[0]
        self.assertEqual(argumentos["prefijos"], ("hp1:book:ch01",))
        self.assertEqual(consulta, "In , where do the Dursleys live?")  # se busca sin el filtro
        self.assertEqual(resultado["filters"], ["hp1:book:ch01"])
        self.assertIn(f"Question: {pregunta}", generar.call_args.args[1])  # el LLM ve la original


# Lo que "devuelve el LLM" en cada llamada de los tests de "por_fuente".
LIBRO = "A cake [hp1:book:ch04:c003]."
GUION = "An owl [hp1:script:sc057:c001]."
CONCLUSION = (
    "In both the book and the script, Hagrid gives Harry a present: a cake in the book "
    "[hp1:book:ch04:c003] and an owl in the script [hp1:script:sc057:c001]."
)
CONCLUSION_SOLO_LIBRO = (
    "Only the book answers: Hagrid gives Harry a cake [hp1:book:ch04:c003]. "
    "It does not appear in the retrieved script passages."
)


class TestResponderPorFuente(unittest.TestCase):
    """Estrategia "por_fuente": una llamada por fuente y una tercera que compara."""

    def setUp(self):
        config = {"contexto": {"por_source": 2}, "estrategia": {"modo": "por_fuente"}}
        self.respondedor = Respondedor(config, CONFIG_EMBEDDINGS)
        self.respondedor.buscador = BuscadorFalso()

    def _responder(
        self, *textos_llm: str, pregunta: str = "What does Hagrid give Harry?"
    ) -> tuple[dict, list[str]]:
        """Cada texto es lo que devuelve una llamada, en orden: libro, guion y conclusión.
        Devuelve el resultado y el mensaje de usuario que recibió cada llamada."""
        with patch(
            "generacion.responder.generar", side_effect=[respuesta(t) for t in textos_llm]
        ) as generar:
            resultado = self.respondedor.responder(pregunta)
        mensajes = [llamada.args[1] for llamada in generar.call_args_list]
        self.assertEqual(len(mensajes), len(textos_llm))  # se usaron todas, ni una más
        return resultado, mensajes

    def test_responden_las_dos_tres_llamadas(self):
        resultado, mensajes = self._responder(LIBRO, GUION, CONCLUSION)
        self.assertEqual(resultado["answer"], CONCLUSION)
        self.assertEqual((resultado["book_answer"], resultado["script_answer"]), (LIBRO, GUION))
        self.assertEqual(resultado["citations"], ["hp1:book:ch04:c003", "hp1:script:sc057:c001"])
        self.assertFalse(resultado["abstained"])

    def test_cada_llamada_ve_solo_su_fuente(self):
        _, (libro, guion, conclusion) = self._responder(LIBRO, GUION, CONCLUSION)
        self.assertIn("=== BOOK passages ===", libro)
        self.assertNotIn("SCRIPT", libro)
        self.assertIn("=== SCRIPT passages ===", guion)
        self.assertNotIn("BOOK", guion)
        self.assertIn(f"BOOK answer: {LIBRO}", conclusion)
        self.assertIn(f"SCRIPT answer: {GUION}", conclusion)

    def test_con_solo_titulo_se_llama_a_las_dos_fuentes(self):
        self.respondedor.nombres_titulos = {"hp2": ["second book"]}
        resultado, mensajes = self._responder(LIBRO, GUION, CONCLUSION, pregunta="What happens in the second book?")
        self.assertEqual(resultado["filters"], ["hp2:"])  # "hp2:" no es de libro ni de guion: las dos

    def test_se_busca_una_sola_vez(self):
        self._responder(LIBRO, GUION, CONCLUSION)
        self.assertEqual(len(self.respondedor.buscador.llamadas), 1)

    def test_si_solo_responde_una_la_llamada_3_lo_compara(self):
        resultado, (_, _, conclusion) = self._responder(LIBRO, FRASE_ABSTENCION, CONCLUSION_SOLO_LIBRO)
        self.assertIn(f"SCRIPT answer: {FRASE_ABSTENCION}", conclusion)  # se lo decimos tal cual
        self.assertEqual(resultado["answer"], CONCLUSION_SOLO_LIBRO)  # y lo escribe el LLM
        self.assertFalse(resultado["abstained"])

    def test_con_filtro_de_capitulo_solo_se_llama_al_libro(self):
        # La pregunta solo pide el libro: no hay nada que comparar ni llamada 3.
        resultado, (libro,) = self._responder(LIBRO, pregunta="In chapter 4, what does Hagrid give?")
        self.assertEqual(resultado["answer"], LIBRO)
        self.assertEqual((resultado["book_answer"], resultado["script_answer"]), (LIBRO, None))
        self.assertIn("=== BOOK passages ===", libro)

    def test_si_no_responde_ninguna_la_llamada_3_se_abstiene(self):
        resultado, (_, _, conclusion) = self._responder(
            FRASE_ABSTENCION, FRASE_ABSTENCION, FRASE_ABSTENCION
        )
        self.assertIn(f"BOOK answer: {FRASE_ABSTENCION}", conclusion)
        self.assertIn(f"SCRIPT answer: {FRASE_ABSTENCION}", conclusion)
        self.assertEqual(resultado["answer"], FRASE_ABSTENCION)
        self.assertTrue(resultado["abstained"])

    def test_si_no_responde_ninguna_y_la_3_se_inventa_algo_no_es_abstencion(self):
        # Las dos fuentes se abstienen, pero la llamada 3 responde con lo que sabe: es un
        # fallo, y tiene que verse (abstained = False).
        resultado, _ = self._responder(FRASE_ABSTENCION, FRASE_ABSTENCION, "Dobby is a house-elf.")
        self.assertEqual(resultado["answer"], "Dobby is a house-elf.")
        self.assertFalse(resultado["abstained"])

    def test_tokens_de_varias_llamadas(self):
        llamadas = [
            RespuestaLLM(t, "m", "stop", vacia=False, tokens_prompt=p, tokens_respuesta=c, num_ctx=8192)
            for t, p, c in ((LIBRO, 3000, 20), (GUION, 2000, 30), (CONCLUSION, 300, 50))
        ]
        with patch("generacion.responder.generar", side_effect=llamadas):
            resultado = self.respondedor.responder("What does Hagrid give Harry?")
        self.assertEqual(resultado["prompt_tokens"], 3000)  # el mayor
        self.assertEqual(resultado["completion_tokens"], 100)  # la suma


if __name__ == "__main__":
    unittest.main()