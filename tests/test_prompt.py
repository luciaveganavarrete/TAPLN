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
    construir_prompt_conclusion,
    construir_prompt_fuente,
    es_abstencion,
    extraer_citas,
    validar_citas,
)

CHUNK_LIBRO = {"chunk_id": "hp1:book:ch04:c003", "text": "A large chocolate cake."}
CHUNK_GUION = {"chunk_id": "hp1:script:sc057:c001", "text": "HAGRID: Happy Birthday, Harry."}


class TestPrompt(unittest.TestCase):
    """construir_prompt: estrategia "una_llamada" (la original)."""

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
    """Revisión de la respuesta: común a las dos estrategias."""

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
        # contesta y al final añade la frase: no es una abstención
        self.assertFalse(es_abstencion("A cake [hp1:book:ch04:c003]. The context does not contain the answer."))


class TestPromptFuente(unittest.TestCase):
    """construir_prompt_fuente: estrategia "por_fuente" (la nueva)."""

    def test_solo_lleva_los_pasajes_de_su_fuente(self):
        usuario = construir_prompt_fuente("What does Hagrid give Harry?", "book", [CHUNK_LIBRO]).usuario
        self.assertIn("=== BOOK passages ===", usuario)
        self.assertIn("[hp1:book:ch04:c003]", usuario)
        self.assertNotIn("SCRIPT", usuario)
        self.assertIn("Question: What does Hagrid give Harry?", usuario)
        self.assertIn("answer only the BOOK part", usuario)
        self.assertTrue(usuario.endswith("Answer:"))

    def test_mismas_reglas_que_la_estrategia_original(self):
        original = construir_prompt("q", [], []).sistema
        for fuente in ("book", "script"):
            sistema = construir_prompt_fuente("q", fuente, []).sistema
            for regla in (
                "Do not use outside knowledge",
                "explicitly contains the specific fact",
                "Do not stop at the first answer",
                FRASE_ABSTENCION,
            ):
                with self.subTest(fuente=fuente, regla=regla):
                    self.assertIn(regla, sistema)
                    self.assertIn(regla, original)

    def test_no_lleva_la_regla_de_comparar_fuentes(self):
        self.assertNotIn("In the book:", construir_prompt_fuente("q", "book", []).sistema)

    def test_el_ejemplo_es_de_su_fuente_y_sus_ids_no_existen(self):
        libro = construir_prompt_fuente("q", "book", []).sistema
        guion = construir_prompt_fuente("q", "script", []).sistema
        self.assertEqual(extraer_citas(libro), ["hp1:book:ch99:c98", "hp1:book:ch99:c99"])
        self.assertEqual(extraer_citas(guion), ["hp1:script:sc999:c98", "hp1:script:sc999:c99"])


class TestPromptConclusion(unittest.TestCase):
    """construir_prompt_conclusion: llamada 3 de la estrategia "por_fuente"."""

    def test_lleva_la_pregunta_y_las_dos_respuestas_sin_pasajes(self):
        usuario = construir_prompt_conclusion(
            "What does Hagrid give Harry?", "A cake [hp1:book:ch04:c003].", "An owl [hp1:script:sc057:c001]."
        ).usuario
        self.assertEqual(
            usuario,
            "Question: What does Hagrid give Harry?\n"
            "BOOK answer: A cake [hp1:book:ch04:c003].\n"
            "SCRIPT answer: An owl [hp1:script:sc057:c001].\n\n"
            "Remember: answer only what the question asks, compare the book and the film only "
            "if the question asks for a comparison, and keep the citations in square brackets "
            "after each fact.\n\n"
            "Answer:",
        )
        self.assertNotIn("passages ===", usuario)

    def test_pide_comparar_primero_lo_comun_y_luego_las_diferencias(self):
        sistema = construir_prompt_conclusion("q", "a", "b").sistema
        self.assertIn("Only if the question explicitly compares the book and the film", sistema)
        self.assertIn('first say what both have in common, starting with "In both"', sistema)
        self.assertIn("Answer: In both, Anna gives Tom a scarf", sistema)  # el ejemplo 3
        self.assertNotIn("In the book:", sistema)  # ya no es una línea por fuente

    def test_reglas_de_no_aparece_y_de_abstencion(self):
        sistema = construir_prompt_conclusion("q", "a", "b").sistema
        for frase in (
            f'If one answer is "{FRASE_ABSTENCION}"',  # regla 4
            "say that only that source answers",  # regla 4
            "Never say that the book or the script does not contain something",  # regla 4
            f'If both answers are "{FRASE_ABSTENCION}", or the question asks only about a source',  # regla 5
            f"Answer: {FRASE_ABSTENCION}",  # ejemplo 4
        ):
            with self.subTest(frase=frase):
                self.assertIn(frase, sistema)

    def test_sin_barras_sueltas_en_los_prompts(self):
        # Una "\" seguida de un espacio al final de una línea no une las líneas: se queda
        # dentro del texto que recibe el modelo.
        for prompt in (
            construir_prompt("q", [], []).sistema,
            construir_prompt_fuente("q", "book", []).sistema,
            construir_prompt_conclusion("q", "a", "b").sistema,
        ):
            self.assertNotIn("\\", prompt)

    def test_los_ids_del_ejemplo_no_existen(self):
        sistema = construir_prompt_conclusion("q", "a", "b").sistema
        self.assertEqual(extraer_citas(sistema), ["hp1:book:ch99:c99", "hp1:script:sc999:c99"])


if __name__ == "__main__":
    unittest.main()