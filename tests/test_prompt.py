"""Tests de la lógica pura de la generación (src/generacion/prompt.py).

Desde la raíz del proyecto:
    python3 -m unittest discover -s tests -v

No hacen ninguna llamada de red ni necesitan el corpus.
"""

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from generacion.prompt import (  # noqa: E402
    FRASE_ABSTENCION,
    construir_prompt,
    es_abstencion,
    extraer_citas,
    validar_citas,
)

CHUNK_LIBRO = {"chunk_id": "hp1:book:ch04:c003", "text": "A large chocolate cake."}
CHUNK_GUION = {"chunk_id": "hp1:script:sc057:c001", "text": "HAGRID: Happy Birthday, Harry."}


class TestPrompt(unittest.TestCase):
    def test_incluye_ids_textos_y_pregunta(self):
        prompt = construir_prompt("What does Hagrid give Harry?", [CHUNK_LIBRO], [CHUNK_GUION])
        for esperado in (
            "[hp1:book:ch04:c003]",
            "A large chocolate cake.",
            "[hp1:script:sc057:c001]",
            "Happy Birthday",
            "Question: What does Hagrid give Harry?",
        ):
            self.assertIn(esperado, prompt.usuario)

    def test_bloques_book_y_script_en_ese_orden(self):
        usuario = construir_prompt("q", [CHUNK_LIBRO], [CHUNK_GUION]).usuario
        self.assertLess(usuario.index("BOOK passages"), usuario.index("SCRIPT passages"))

    def test_bloque_vacio_lo_indica(self):
        usuario = construir_prompt("q", [CHUNK_LIBRO], []).usuario
        self.assertIn("(no relevant passages found)", usuario)

    def test_el_sistema_pide_citas_y_abstencion(self):
        sistema = construir_prompt("q", [], []).sistema
        self.assertIn(FRASE_ABSTENCION, sistema)
        self.assertIn("square brackets", sistema)

    def test_el_sistema_pide_citar_solo_pasajes_que_contengan_el_dato(self):
        sistema = construir_prompt("q", [], []).sistema
        self.assertIn("explicitly contains the specific fact", sistema)

    def test_el_recordatorio_de_citar_va_despues_de_la_pregunta(self):
        usuario = construir_prompt("What?", [CHUNK_LIBRO], [CHUNK_GUION]).usuario
        self.assertLess(usuario.index("Question: What?"), usuario.index("Remember:"))
        self.assertTrue(usuario.endswith("Answer:"))

    def test_los_ids_del_ejemplo_no_existen_en_el_corpus(self):
        # Si el modelo copia el ejemplo, esas citas deben salir como inventadas.
        sistema = construir_prompt("q", [], []).sistema
        ids_ejemplo = set(extraer_citas(sistema))
        self.assertEqual(ids_ejemplo, {"hp1:book:ch99:c99", "hp1:script:sc999:c99"})
        _, inventadas = validar_citas(
            "Scarf [hp1:book:ch99:c99].", {"hp1:book:ch04:c003"}
        )
        self.assertEqual(inventadas, ["hp1:book:ch99:c99"])


class TestCitas(unittest.TestCase):
    def test_extrae_sin_repetir_y_en_orden(self):
        respuesta = (
            "A cake [hp1:book:ch04:c003] and an owl [hp1:script:sc057:c001]. "
            "Again [hp1:book:ch04:c003]."
        )
        self.assertEqual(
            extraer_citas(respuesta), ["hp1:book:ch04:c003", "hp1:script:sc057:c001"]
        )

    def test_varios_ids_en_unos_mismos_corchetes(self):
        respuesta = "Both [hp1:book:ch04:c003, hp1:script:sc057:c001]."
        self.assertEqual(len(extraer_citas(respuesta)), 2)

    def test_distingue_validas_de_inventadas(self):
        respuesta = "Yes [hp1:book:ch04:c003] and [hp1:book:ch99:c999]."
        validas, inventadas = validar_citas(respuesta, {"hp1:book:ch04:c003"})
        self.assertEqual(validas, ["hp1:book:ch04:c003"])
        self.assertEqual(inventadas, ["hp1:book:ch99:c999"])

    def test_sin_citas(self):
        self.assertEqual(validar_citas("No ids here.", {"hp1:book:ch04:c003"}), ([], []))

    def test_abstencion(self):
        self.assertTrue(es_abstencion("The context does not contain the answer."))
        self.assertTrue(es_abstencion("the context DOES NOT contain the answer."))
        self.assertFalse(es_abstencion("A cake [hp1:book:ch04:c003]."))


if __name__ == "__main__":
    unittest.main()
