"""Tests del chunking (src/chunking/segmentar.py).

Desde la raíz del proyecto:
    uv run python -m unittest discover -s tests -v

Los tests sintéticos cuentan 1 palabra = 1 token para razonar con números redondos.
Los de la última clase usan el corpus real con el tokenizador del modelo denso, y se
saltan si datos/procesado/ no existe.
"""

import json
import tomllib
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
from chunking.segmentar import _FRASES, dividir_texto, trocear_guion, trocear_libro  # noqa: E402
from chunking.trocear import crear_contador  # noqa: E402


def contar(texto: str) -> int:
    """1 palabra = 1 token."""
    return len(texto.split())


def palabras(n: int, prefijo: str = "w") -> str:
    return " ".join(f"{prefijo}{k}" for k in range(n))


def parrafo(cap: int, n: int, n_palabras: int) -> dict:
    return {
        "unit_id": f"t:book:ch{cap:02d}:p{n:03d}",
        "title": "t",
        "source": "book",
        "chapter": cap,
        "text": palabras(n_palabras, f"c{cap}p{n}_"),
        "meta": {"chapter_title": f"Titulo {cap}", "pages": [cap * 10 + n // 10]},
    }


def escena(num: int, piezas: list[str], cabecera: str = "INT. SALA - DAY") -> dict:
    return {
        "unit_id": f"t:script:sc{num:03d}",
        "title": "t",
        "source": "script",
        "scene": str(num),
        "text": "\n\n".join([cabecera, *piezas]),
        "meta": {
            "heading": cabecera,
            "int_ext": "INT",
            "location": "SALA",
            "time": "DAY",
            "characters": ["HARRY", "RON"],
            "pages": [1, 2],
        },
    }


def dialogo(k: int, n_palabras: int = 8, quien: str = "HARRY") -> str:
    return f"{quien}: {palabras(n_palabras, f'd{k}_')}"


def accion(k: int, n_palabras: int = 8) -> str:
    return palabras(n_palabras, f"a{k}_")


def libro(unidades, **kw):
    params = dict(objetivo=50, maximo=80, solape=15, minimo=0, contar=contar)
    return trocear_libro(unidades, **{**params, **kw})


def guion(unidades, **kw):
    params = dict(objetivo=60, maximo=100, solape=2, minimo=0, corte_en_accion=0.6, contar=contar)
    return trocear_guion(unidades, **{**params, **kw})


class TestDividirTexto(unittest.TestCase):
    def test_no_corta_tras_abreviaturas(self):
        self.assertEqual(_FRASES.split("Mr. Dursley was here. He left."), ["Mr. Dursley was here.", "He left."])
        self.assertEqual(_FRASES.split("Mrs. Figg said no. Then Dr. Who came."), ["Mrs. Figg said no.", "Then Dr. Who came."])

    def test_parte_por_frases_y_reconstruye_el_texto(self):
        texto = " ".join(f"{palabras(9, f's{k}_')}." for k in range(6))  # 6 frases de 9 palabras
        partes = dividir_texto(texto, 25, contar)
        self.assertGreater(len(partes), 1)
        self.assertTrue(all(contar(p) <= 25 for p in partes))
        self.assertEqual(" ".join(partes), texto)

    def test_frase_mas_larga_que_el_maximo_se_parte_por_palabras(self):
        texto = palabras(100)  # una sola "frase" sin puntuación
        partes = dividir_texto(texto, 30, contar)
        self.assertTrue(all(contar(p) <= 30 for p in partes))
        self.assertEqual(" ".join(partes), texto)


class TestLibro(unittest.TestCase):
    def test_no_cruza_capitulos_y_ids_por_capitulo(self):
        uds = [parrafo(c, n, 12) for c in (1, 2) for n in range(1, 13)]
        chunks = libro(uds)
        for c in chunks:
            self.assertEqual(len({i.split(":")[2] for i in c["unit_ids"]}), 1)
        ids = [c["chunk_id"] for c in chunks]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(ids[0], "t:book:ch01:c001")
        self.assertTrue(any(i.startswith("t:book:ch02:c001") for i in ids))

    def test_respeta_maximo_no_corta_parrafos_y_cubre_todo(self):
        uds = [parrafo(1, n, 12) for n in range(1, 31)]
        chunks = libro(uds)
        self.assertTrue(all(c["meta"]["n_tokens"] <= 80 for c in chunks))
        textos = [c["text"] for c in chunks]
        for u in uds:
            self.assertTrue(any(u["text"] in t for t in textos), u["unit_id"])
        self.assertEqual({i for c in chunks for i in c["unit_ids"]}, {u["unit_id"] for u in uds})

    def test_con_cabecera_el_chunk_entero_respeta_el_maximo(self):
        cab = lambda contexto: f"[T - BOOK - {contexto}]"  # 6 palabras = 6 tokens
        uds = [parrafo(1, n, 12) for n in range(1, 31)]
        uds[5]["text"] = palabras(78, "largo")  # cabe en 80, pero no con la cabecera
        for c in libro(uds, cabecera=cab):
            self.assertLessEqual(contar(f"{cab(c['meta']['context'])}\n{c['text']}"), 80, c["chunk_id"])

    def test_solape_repite_el_ultimo_parrafo(self):
        chunks = libro([parrafo(1, n, 12) for n in range(1, 31)], solape=12)
        self.assertEqual(chunks[0]["meta"]["overlap_tokens"], 0)
        for ant, sig in zip(chunks, chunks[1:]):
            self.assertEqual(sig["meta"]["overlap_unit_ids"], [ant["unit_ids"][-1]])
            self.assertEqual(sig["unit_ids"][0], ant["unit_ids"][-1])

    def test_solape_no_supera_el_doble_del_objetivo(self):
        # el último párrafo de cada chunk (30 tokens) pasa de 2 x 10: no hay solape
        chunks = libro([parrafo(1, n, 30) for n in range(1, 10)], solape=10)
        self.assertTrue(all(c["meta"]["overlap_tokens"] == 0 for c in chunks))

    def test_parrafo_mas_largo_que_el_maximo_se_parte_por_frases(self):
        u = parrafo(1, 1, 1)
        u["text"] = " ".join(f"{palabras(30, f's{k}_')}." for k in range(5))  # 5 frases de 30 tokens
        chunks = libro([u], objetivo=40, maximo=70, solape=0)
        self.assertGreater(len(chunks), 1)
        self.assertTrue(all(c["meta"]["n_tokens"] <= 70 for c in chunks))
        self.assertEqual(" ".join(c["text"] for c in chunks), u["text"])  # sin solape: reconstruye el párrafo

    def test_cola_pequena_se_pega_al_chunk_anterior(self):
        uds = [parrafo(1, n, 10) for n in range(1, 7)]  # 60 tokens: 5 párrafos llegan al objetivo
        self.assertEqual(len(libro(uds, minimo=0, solape=0)), 2)
        self.assertEqual(len(libro(uds, minimo=20, solape=0)), 1)

    def test_metadatos(self):
        c = libro([parrafo(2, n, 12) for n in range(1, 8)])[0]
        self.assertEqual(c["source"], "book")
        self.assertEqual(c["meta"]["chapter"], 2)
        self.assertEqual(c["meta"]["chapter_title"], "Titulo 2")
        self.assertEqual(c["meta"]["context"], "Chapter 2: Titulo 2")
        self.assertEqual(c["meta"]["part"], 1)

    def test_tamanos_incoherentes(self):
        with self.assertRaises(ValueError):
            libro([parrafo(1, 1, 5)], objetivo=100, maximo=50)


class TestGuion(unittest.TestCase):
    def test_escena_corta_es_un_chunk_con_el_texto_integro(self):
        u = escena(5, [accion(1), dialogo(1), dialogo(2)])
        (c,) = guion([u])
        self.assertEqual(c["chunk_id"], "t:script:sc005:c001")
        self.assertEqual(c["unit_ids"], ["t:script:sc005"])
        self.assertEqual(c["text"], u["text"])
        self.assertEqual((c["meta"]["part"], c["meta"]["n_parts"]), (1, 1))

    def test_escena_larga_repite_cabecera_respeta_maximo_y_cubre_todo(self):
        piezas = [p for k in range(12) for p in (accion(k), dialogo(k), dialogo(k + 100, quien="RON"))]
        u = escena(7, piezas)
        chunks = guion([u])
        self.assertGreater(len(chunks), 1)
        for c in chunks:
            self.assertTrue(c["text"].startswith("INT. SALA - DAY\n\n"))
            self.assertLessEqual(c["meta"]["n_tokens"], 100)
            self.assertEqual(c["meta"]["characters"], ["HARRY", "RON"])  # hereda los metadatos de la escena
            self.assertEqual(c["meta"]["location"], "SALA")
        for p in piezas:  # ninguna intervención ni acción se corta por dentro
            self.assertTrue(any(p in c["text"] for c in chunks), p)

    def test_cortes_en_mitad_de_conversacion_repiten_dos_intervenciones(self):
        piezas = [dialogo(k, quien="HARRY" if k % 2 else "RON") for k in range(20)]  # sin acciones
        chunks = guion([escena(1, piezas)], objetivo=40, maximo=60, solape=15)  # solape en tokens: 2 intervenciones de 9
        self.assertGreater(len(chunks), 2)
        for ant, sig in zip(chunks, chunks[1:]):
            ant_piezas, sig_piezas = ant["text"].split("\n\n")[1:], sig["text"].split("\n\n")[1:]
            self.assertEqual(sig_piezas[:2], ant_piezas[-2:])
            self.assertGreater(sig["meta"]["overlap_tokens"], 0)

    def test_prefiere_cortar_antes_de_una_accion_y_entonces_no_hay_solape(self):
        # cabecera (4 tokens) + D D D A D D D D...: el corte natural caería entre dos diálogos,
        # pero hay una acción a 34 tokens (>= 0.5 x 60), así que se corta justo antes de ella
        piezas = [dialogo(0), dialogo(1), dialogo(2), accion(0)] + [dialogo(k) for k in range(3, 12)]
        c1, c2, *_ = guion([escena(1, piezas)], corte_en_accion=0.5)
        self.assertEqual(c1["text"].split("\n\n")[1:], piezas[:3])
        self.assertEqual(c2["text"].split("\n\n")[1], piezas[3])
        self.assertEqual(c2["meta"]["overlap_tokens"], 0)

    def test_intervencion_mas_larga_que_el_maximo_se_parte_repitiendo_el_personaje(self):
        piezas = [accion(0), f"HARRY: {' '.join(palabras(8, f'f{k}_') + '.' for k in range(10))}", accion(1)]
        chunks = guion([escena(1, piezas)], objetivo=30, maximo=50, solape=0)
        for c in chunks:
            self.assertLessEqual(c["meta"]["n_tokens"], 50)
        trozos = [p for c in chunks for p in c["text"].split("\n\n")[1:] if p.startswith("HARRY: ")]
        self.assertGreater(len(trozos), 1)

    def test_tamanos_incoherentes(self):
        with self.assertRaises(ValueError):
            guion([escena(1, [accion(0)])], objetivo=200, maximo=100)


@unittest.skipUnless((RAIZ / "datos" / "procesado" / "hp1_book.jsonl").exists(), "no hay datos/procesado")
class TestCorpusReal(unittest.TestCase):
    """Invariantes sobre el corpus real, con los parámetros de src/config/chunking.toml."""

    @classmethod
    def setUpClass(cls):
        with open(RAIZ / "src" / "config" / "chunking.toml", "rb") as f:
            cfg = tomllib.load(f)
        cls.contar = staticmethod(crear_contador(cfg["tokens"]["modelo"]))

        def leer(nombre: str) -> list[dict]:
            with open(RAIZ / "datos" / "procesado" / nombre, encoding="utf-8") as f:
                return [json.loads(linea) for linea in f]

        cls.libro_uds, cls.guion_uds = leer("hp1_book.jsonl"), leer("hp1_script.jsonl")
        cls.cfg = cfg
        cls.libro = trocear_libro(cls.libro_uds, contar=cls.contar, **cfg["libro"])
        cls.guion = trocear_guion(cls.guion_uds, contar=cls.contar, **cfg["guion"])

    def test_ids_unicos(self):
        ids = [c["chunk_id"] for c in self.libro + self.guion]
        self.assertEqual(len(ids), len(set(ids)))

    def test_ningun_chunk_supera_el_maximo(self):
        for c in self.libro:
            self.assertLessEqual(self.contar(c["text"]), self.cfg["libro"]["maximo"], c["chunk_id"])
        for c in self.guion:
            self.assertLessEqual(self.contar(c["text"]), self.cfg["guion"]["maximo"], c["chunk_id"])

    def test_libro_cubre_todos_los_parrafos_sin_mezclar_capitulos(self):
        cap = {u["unit_id"]: u["chapter"] for u in self.libro_uds}
        self.assertEqual({i for c in self.libro for i in c["unit_ids"]}, set(cap))
        for c in self.libro:
            self.assertEqual({cap[i] for i in c["unit_ids"]}, {c["meta"]["chapter"]}, c["chunk_id"])
        textos = [c["text"] for c in self.libro]
        for u in self.libro_uds:  # un párrafo solo puede estar partido si excede el máximo
            if not any(u["text"] in t for t in textos):
                self.assertGreater(self.contar(u["text"]), self.cfg["libro"]["maximo"], u["unit_id"])

    def test_guion_cubre_todas_las_piezas_y_empieza_por_la_cabecera(self):
        por_escena: dict[str, list[str]] = {}
        for c in self.guion:
            por_escena.setdefault(c["unit_ids"][0], []).append(c["text"])
        self.assertEqual(set(por_escena), {u["unit_id"] for u in self.guion_uds})
        for u in self.guion_uds:
            cabecera, *cuerpo = u["text"].split("\n\n")
            textos = por_escena[u["unit_id"]]
            self.assertTrue(all(t.startswith(cabecera) for t in textos), u["unit_id"])
            for p in cuerpo:
                self.assertTrue(any(p in t for t in textos), f"{u['unit_id']}: {p[:50]!r}")


if __name__ == "__main__":
    unittest.main()
