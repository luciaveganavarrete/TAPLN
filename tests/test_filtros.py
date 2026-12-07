"""Tests de los filtros que se leen en la pregunta (src/busqueda/filtros.py).

Desde la raíz del proyecto:
    python3 -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))

from busqueda.filtros import extraer_prefijos, extraer_titulos, quitar_filtros  # noqa: E402

NOMBRES = {
    "hp1": ["philosopher's stone", "first film"],
    "hp2": ["chamber of secrets", "second book"],
    "hp3": ["prisoner of azkaban"],
}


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


class TestTitulo(unittest.TestCase):
    def test_reconoce_el_titulo_por_nombre_o_por_orden(self):
        self.assertEqual(extraer_titulos("Who is in the Chamber of Secrets?", NOMBRES), ["hp2"])
        self.assertEqual(extraer_titulos("In the second book, who?", NOMBRES), ["hp2"])
        self.assertEqual(extraer_titulos("Philosopher’s Stone", {"hp1": ["philosopher's stone"]}), ["hp1"])  # apóstrofo curvo
        self.assertEqual(extraer_titulos("What does Hagrid give Harry?", NOMBRES), [])

    def test_solo_titulo_filtra_todo_el_titulo(self):
        self.assertEqual(extraer_prefijos("In the second book, who?", ["hp1", "hp2", "hp3"], NOMBRES), ("hp2:",))

    def test_titulo_y_capitulo_o_escena(self):
        todos = ["hp1", "hp2", "hp3"]
        self.assertEqual(extraer_prefijos("In chapter 4 of the second book?", todos, NOMBRES), ("hp2:book:ch04",))
        self.assertEqual(extraer_prefijos("In scene 9 of the first film?", todos, NOMBRES), ("hp1:script:sc009",))

    def test_sin_titulo_ni_nombres_no_cambia_nada(self):
        todos = ["hp1", "hp2", "hp3"]
        self.assertEqual(extraer_prefijos("What happens in the second book?", todos), ())
        self.assertEqual(extraer_prefijos("What happens to Harry?", todos, NOMBRES), ())


class TestQuitarFiltros(unittest.TestCase):
    def test_quita_el_capitulo_y_la_escena(self):
        self.assertEqual(
            quitar_filtros("In chapter 1, where do the Dursleys live?"),
            "In , where do the Dursleys live?",
        )
        self.assertEqual(quitar_filtros("What happens in scene 57?"), "What happens in ?")

    def test_quita_los_alias_de_titulo_pero_no_el_nombre(self):
        alias = ["second book", "hp2"]
        # Un alias de varias palabras se quita junto con su preposición ("in the").
        self.assertEqual(quitar_filtros("Who is Dobby in the Second Book?", alias), "Who is Dobby ?")
        pregunta = "What is the Chamber of Secrets?"
        self.assertEqual(quitar_filtros(pregunta, alias), pregunta)

    def test_sin_filtro_no_cambia(self):
        pregunta = "What does Hagrid give Harry for his birthday?"
        self.assertEqual(quitar_filtros(pregunta), pregunta)


if __name__ == "__main__":
    unittest.main()