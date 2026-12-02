"""Tests de la segmentación del libro (src/ingesta/libro.py). Solo librería estándar.

Desde la raíz del proyecto:
    uv run python -m unittest tests.test_libro -v
"""

import unittest

from ingesta.libro import segmentar_libro

CONF = {"sangria_parrafo": [90, 100], "hueco_bloque": 40}


def linea(texto: str, x0: float, top: float) -> list[dict]:
    """Una línea = una palabra por cada trozo de texto, todas a la misma altura."""
    return [{"text": t, "x0": x0 + i, "top": top} for i, t in enumerate(texto.split())]


def pagina(n: int, *lineas: list[dict]) -> dict:
    return {"page": n, "words": [w for l in lineas for w in l]}


class TestSegmentarLibro(unittest.TestCase):
    def test_cabecera_sin_espacio_y_titulo(self):
        pags = [
            pagina(1, linea("Credits here", 72, 100)),  # antes del capítulo 1: se descarta
            pagina(
                2,
                linea("Chapter12", 72, 90),
                linea("The Patronus", 230, 130),  # título: la línea siguiente
                linea("First paragraph.", 94.5, 190),
                linea("Second one.", 94.5, 215),
            ),
        ]
        unidades, est = segmentar_libro(pags, CONF, "t")
        self.assertEqual(est["capitulos"][0]["title"], "The Patronus")
        self.assertEqual(est["lineas_descartadas_previas"], 1)
        self.assertEqual([u["text"] for u in unidades], ["First paragraph.", "Second one."])
        self.assertEqual(unidades[0]["unit_id"], "t:book:ch01:p001")

    def test_union_entre_paginas_por_sangria(self):
        pags = [
            pagina(1, linea("Chapter 1", 72, 90), linea("Title", 230, 130), linea("One sentence.", 94.5, 190)),
            pagina(2, linea("continues here.", 72, 75)),  # sin sangría: sigue el párrafo, aunque acabe en punto
            pagina(3, linea("New one.", 94.5, 75)),  # sangrada: párrafo nuevo
        ]
        unidades, est = segmentar_libro(pags, CONF, "t")
        self.assertEqual([u["text"] for u in unidades], ["One sentence. continues here.", "New one."])
        self.assertEqual(est["uniones_entre_paginas"], 1)

    def test_separador_de_escena_se_omite(self):
        pags = [pagina(1, linea("Chapter 1", 72, 90), linea("T", 230, 130), linea("Before.", 94.5, 190),
                       linea("* * *", 302, 215), linea("After.", 94.5, 266))]
        unidades, est = segmentar_libro(pags, CONF, "t")
        self.assertEqual([u["text"] for u in unidades], ["Before.", "After."])
        self.assertEqual(est["separadores_omitidos"], 1)

    def test_bloques_se_mantienen_unidos(self):
        pags = [pagina(
            1, linea("Chapter 1", 72, 90), linea("T", 230, 130),
            linea("He read:", 94.5, 190),
            linea("HOGWARTS SCHOOL", 243, 215), linea("of WITCHCRAFT", 205, 241),  # membrete centrado
            linea("UNIFORM", 94.5, 292), linea("1. A hat", 94.5, 318), linea("2. A cloak", 94.5, 344),  # lista: hueco 51 delante
            linea("Next paragraph.", 94.5, 395),  # hueco 51 detrás: cierra la lista
            linea("“Yes.”", 94.5, 421), linea("“No.”", 94.5, 447),  # diálogo suelto: NO es un bloque
        )]
        textos = [u["text"] for u in segmentar_libro(pags, CONF, "t")[0]]
        self.assertEqual(textos, ["He read:", "HOGWARTS SCHOOL of WITCHCRAFT", "UNIFORM 1. A hat 2. A cloak",
                                  "Next paragraph.", "“Yes.”", "“No.”"])

    def test_verso_con_comilla_abierta_sin_hueco_de_cierre(self):
        pags = [pagina(
            1, linea("Chapter 1", 72, 90), linea("T", 230, 130),
            linea("He sang:", 94.5, 190),
            linea("“ Sunshine, daisies,", 94.5, 241), linea("Turn this rat yellow. ”", 94.5, 267),  # tras hueco 51
            linea("Then it ended.", 94.5, 293),  # hueco normal: no hay hueco de cierre
        )]
        textos = [u["text"] for u in segmentar_libro(pags, CONF, "t")[0]]
        self.assertEqual(textos, ["He sang:", "“ Sunshine, daisies, Turn this rat yellow. ”", "Then it ended."])


if __name__ == "__main__":
    unittest.main()
