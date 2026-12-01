"""Tests de los filtros que se leen en la pregunta (src/generacion/filtros.py).

Desde la raíz del proyecto:
    python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from generacion.filtros import extraer_prefijos, quitar_filtros  # noqa: E402


class TestExtraerPrefijos(unittest.TestCase):
    def test_capitulo_en_cifras_o_en_palabras(self):
        for pregunta in (
            "In chapter 1, where do the Dursleys live?",
            "In Chapter One, where do the Dursleys live?",
            "What happens in CHAPTER ONE?",
        ):
            with self.subTest(pregunta=pregunta):
                self.assertEqual(extraer_prefijos(pregunta, ["hp1"]), ("hp1:book:ch01",))

    def test_capitulo_de_dos_palabras_y_capitulo_que_no_existe(self):
        self.assertEqual(extraer_prefijos("In chapter twenty-one?", ["hp3"]), ("hp3:book:ch21",))
        # hp1 tiene 17 capítulos: filtra igual (no habrá pasajes y se abstendrá)
        self.assertEqual(extraer_prefijos("In chapter 18?", ["hp1"]), ("hp1:book:ch18",))

    def test_escena(self):
        self.assertEqual(extraer_prefijos("In scene 57?", ["hp1"]), ("hp1:script:sc057",))
        self.assertEqual(extraer_prefijos("In scene 45a?", ["hp1"]), ("hp1:script:sc045A",))

    def test_el_prefijo_de_escena_coge_tambien_la_escena_con_letra(self):
        (prefijo,) = extraer_prefijos("In scene 45?", ["hp1"])
        self.assertTrue("hp1:script:sc045:c001".startswith(prefijo))
        self.assertTrue("hp1:script:sc045A:c001".startswith(prefijo))
        self.assertFalse("hp1:script:sc046:c001".startswith(prefijo))

    def test_un_prefijo_por_titulo(self):
        self.assertEqual(
            extraer_prefijos("In chapter 1?", ["hp1", "hp2", "hp3"]),
            ("hp1:book:ch01", "hp2:book:ch01", "hp3:book:ch01"),
        )

    def test_sin_filtro(self):
        for pregunta in (
            "What does Hagrid give Harry for his birthday?",
            "In which chapter does Hagrid first appear?",
            "What is the first chapter where Hagrid appears?",
            "How is the Put-Outer introduced in the book versus the film script?",
        ):
            with self.subTest(pregunta=pregunta):
                self.assertEqual(extraer_prefijos(pregunta, ["hp1"]), ())


class TestQuitarFiltros(unittest.TestCase):
    def test_quita_el_capitulo_y_la_escena(self):
        self.assertEqual(
            quitar_filtros("In chapter 1, where do the Dursleys live?"),
            "In , where do the Dursleys live?",
        )
        self.assertEqual(quitar_filtros("What happens in scene 57?"), "What happens in ?")

    def test_sin_filtro_no_cambia(self):
        pregunta = "What does Hagrid give Harry for his birthday?"
        self.assertEqual(quitar_filtros(pregunta), pregunta)


if __name__ == "__main__":
    unittest.main()