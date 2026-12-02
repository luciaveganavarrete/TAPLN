"""Tests de la segmentación del guion (src/ingesta/guion.py). Solo librería estándar.

Desde la raíz del proyecto:
    uv run python -m unittest tests.test_guion -v
"""

import unittest

from ingesta.guion import _CABECERA, _RUIDO, extraer_elementos, personajes_de

CONF = {"numero_escena": [60, 75], "accion": [110, 120], "dialogo": [184, 190], "acotacion": [243, 254],
        "personaje": [285, 290], "transicion_min": 370, "salto_bloque": 18, "margen_superior": 40}


def linea(texto: str, x0: float, top: float) -> list[dict]:
    return [{"text": texto, "x0": x0, "top": top}]


class TestGuion(unittest.TestCase):
    def test_cabecera_con_y_sin_int_ext_o_numero_final(self):
        for texto, esperado in [
            ("12 INT. GREAT HALL - NIGHT 12", "INT. GREAT HALL - NIGHT"),
            ("2A EXT. PRIVET DRIVE - DAY 2A", "EXT. PRIVET DRIVE - DAY"),
            ("13B CLOSEUP - HARRY'S TRUNK 13B", "CLOSEUP - HARRY'S TRUNK"),  # sin INT/EXT
            ("62 INT. CLASSROOM - MORNING", "INT. CLASSROOM - MORNING"),  # sin número final
        ]:
            self.assertEqual(_CABECERA.match(texto).group(2), esperado)

    def test_ruido_de_maquetacion(self):
        for texto in ["(CONTINUED)", "(MORE)", "4 CONTINUED: 4", "4 CONTINUED: (2) 4", "3 OMITTED 3",
                      "thru thru", "5 5", "44A 44A", "& &"]:
            self.assertTrue(_RUIDO.fullmatch(texto), texto)
        for texto in ["12 INT. HALL - NIGHT 12", "10 20", "(turning)", "He CONTINUED walking"]:
            self.assertFalse(_RUIDO.fullmatch(texto), texto)

    def test_cont_d_solo_se_quita_de_los_metadatos(self):
        self.assertEqual(personajes_de("UNCLE VERNON (CONT'D)"), ["UNCLE VERNON"])
        self.assertEqual(personajes_de("HARRY (O.S.)"), ["HARRY"])

    def test_se_descartan_cabecera_de_pagina_y_marcas(self):
        pagina = {"page": 2, "words": [w for l in [
            linea("THE CHAMBER - Rev. 1/28/02 2.", 114.5, 30.3),  # cabecera corrida: por encima del margen
            linea("4 CONTINUED: 4", 68.4, 54.8),
            linea("13B CLOSEUP - HARRY'S TRUNK 13B", 68.4, 80),  # escena sin INT/EXT
            linea("Stuffed with clothes.", 115.2, 104),
            linea("(CONTINUED)", 424.8, 704),
            linea("5 OMITTED 5", 68.4, 740),
        ] for w in l]}
        elementos, est = extraer_elementos([{"page": 1, "words": []}, pagina], CONF)
        self.assertEqual([(e["type"], e["text"]) for e in elementos],
                         [("heading", "CLOSEUP - HARRY'S TRUNK"), ("accion", "Stuffed with clothes.")])

    def test_cartel_centrado_no_es_acotacion_pero_la_acotacion_de_dos_lineas_si(self):
        pagina = {"page": 2, "words": [w for l in [
            linea("2 INT. ROOM - DAY 2", 68.4, 50),
            linea("a TITLE CARD appears:", 115.2, 74),
            linea("Prisoner of Azkaban", 244.3, 98),  # x0 de acotación, pero no empieza por "(": cartel
            linea("HARRY", 288, 134),
            linea("(sloppy", 244.8, 146), linea("sip)", 252, 158),  # acotación de dos líneas
            linea("Hello.", 187.2, 170),
        ] for w in l]}
        elementos, est = extraer_elementos([{"page": 1, "words": []}, pagina], CONF)
        self.assertEqual([(e["type"], e["text"]) for e in elementos if e["type"] != "heading"],
                         [("accion", "a TITLE CARD appears:"), ("accion", "Prisoner of Azkaban"), ("personaje", "HARRY"),
                          ("acotacion", "(sloppy sip)"), ("dialogo", "Hello.")])


if __name__ == "__main__":
    unittest.main()
