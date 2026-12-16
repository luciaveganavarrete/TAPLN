"""Fase 3: trocea las unidades de la ingesta (párrafos y escenas) en chunks.

Para cada título lee datos/procesado/<titulo>_book.jsonl y <titulo>_script.jsonl (salida
de procesar.py) y escribe en la carpeta "chunks" de [salidas]:
  - <titulo>_chunks.jsonl: chunks de libro y guion (contrato I2)
    {chunk_id, source, unit_ids, text, meta};
  - <titulo>_chunks_estadisticas.json: parámetros usados y tamaños, para comparar
    configuraciones.

Cómo se corta lo decide segmentar.py. Este archivo lee y escribe, cuenta los tokens con el
tokenizador real del modelo denso y pone delante de cada chunk una cabecera con el título
y la fuente (y el capítulo, en el libro). La cabecera va dentro de "text" para que la vean
BM25, el modelo denso, el reranker y el LLM.

Uso, desde la raíz del proyecto (--config cambia de configuración, p. ej. las variantes
de tamaño de src/config/experimentos/):
    uv run python -m chunking.trocear [--config src/config/chunking.toml] [--titulo hp1]
"""

import argparse
import json
import statistics
import sys

from transformers import AutoTokenizer

from chunking.segmentar import trocear_guion, trocear_libro
from comun.archivos import cargar_toml, escribir_jsonl, leer_jsonl, ruta


def crear_contador(modelo: str):
    """Devuelve contar(texto): tokens del texto según el tokenizador del modelo, sin los
    dos especiales ([CLS] y [SEP]) que el modelo añade al leerlo."""
    tokenizador = AutoTokenizer.from_pretrained(modelo)
    return lambda texto: len(tokenizador.encode(texto, add_special_tokens=False, verbose=False))


def cabecera_libro(titulo: str, contexto: str):
    """[HP1 - BOOK - Chapter 4: The Keeper of the Keys]"""
    return f"[{titulo.upper()} - BOOK - {contexto}]"


def cabecera_guion(titulo: str):
    """[HP1 - SCRIPT]. El lugar y el momento ya los da la cabecera de la escena, que va
    justo debajo dentro del texto."""
    return f"[{titulo.upper()} - SCRIPT]"


def _anteponer_cabeceras(chunks: list[dict], titulo: str, contar):
    """Pone la cabecera delante del texto de cada chunk y recalcula sus tokens."""
    for chunk in chunks:
        if chunk["source"] == "script":
            cabecera = cabecera_guion(titulo)
        else:
            cabecera = cabecera_libro(titulo, chunk["meta"]["context"])
        chunk["text"] = f"{cabecera}\n{chunk['text']}"
        chunk["meta"]["n_tokens"] = contar(chunk["text"])


def _tamanos(chunks: list[dict]):
    """Mínimo, mediana, media, percentil 90 y máximo de tokens de los chunks."""
    n = sorted(c["meta"]["n_tokens"] for c in chunks)
    return {
        "min": n[0],
        "mediana": statistics.median(n),
        "media": round(statistics.mean(n)),
        "p90": n[int(0.9 * len(n))],
        "max": n[-1],
    }


def _estadisticas(chunks: list[dict], parametros: dict):
    """Parámetros usados y cifras por fuente: nº de chunks, tamaños, chunks con solape y,
    según la fuente, capítulos o escenas enteras y partidas."""
    por_fuente = {}
    for fuente in ("book", "script"):
        cs = [c for c in chunks if c["source"] == fuente]
        if not cs:
            continue
        est = {
            "chunks": len(cs),
            "tokens": _tamanos(cs),
            "chunks_con_solape": sum(1 for c in cs if c["meta"]["overlap_tokens"] > 0),
        }
        if fuente == "script":
            partes_por_escena = {c["unit_ids"][0]: c["meta"]["n_parts"] for c in cs}
            est["escenas_enteras"] = sum(1 for p in partes_por_escena.values() if p == 1)
            est["escenas_partidas"] = sum(1 for p in partes_por_escena.values() if p > 1)
        else:
            est["capitulos"] = len({c["meta"]["chapter"] for c in cs})
        por_fuente[fuente] = est
    return {"parametros": parametros, **por_fuente}


def _imprimir_resumen(titulo: str, est: dict):
    for fuente in ("book", "script"):
        if fuente not in est:
            continue
        e, t = est[fuente], est[fuente]["tokens"]
        if fuente == "script":
            extra = f", {e['escenas_enteras']} escenas enteras y {e['escenas_partidas']} partidas"
        else:
            extra = f", {e['capitulos']} capítulos"
        print(
            f"{titulo}/{fuente}: {e['chunks']} chunks{extra}; tokens "
            f"min {t['min']}, mediana {t['mediana']}, media {t['media']}, p90 {t['p90']}, max {t['max']}; "
            f"{e['chunks_con_solape']} con solape"
        )


def trocear_titulo(config: dict, titulo: str):
    """Trocea el libro y el guion de un título y guarda los chunks y sus estadísticas."""
    contar = crear_contador(config["tokens"]["modelo"])
    libro, guion = config["libro"], config["guion"]

    chunks = trocear_libro(
        leer_jsonl(ruta(config, "unidades", titulo, "book")),
        objetivo=libro["objetivo"],
        maximo=libro["maximo"],
        solape=libro["solape"],
        minimo=libro["minimo"],
        contar=contar,
        cabecera=lambda contexto: cabecera_libro(titulo, contexto),
    ) + trocear_guion(
        leer_jsonl(ruta(config, "unidades", titulo, "script")),
        objetivo=guion["objetivo"],
        # La cabecera [HP1 - SCRIPT] y su salto de línea se ponen después: se descuentan ya
        maximo=guion["maximo"] - contar(cabecera_guion(titulo) + "\n"),
        solape=guion["solape"],
        minimo=guion["minimo"],
        corte_en_accion=guion["corte_en_accion"],
        contar=contar,
    )

    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):
        sys.exit(f"{titulo}: hay chunk_id repetidos")
    _anteponer_cabeceras(chunks, titulo, contar)

    escribir_jsonl(ruta(config, "chunks", titulo), chunks)
    est = _estadisticas(chunks, {k: config[k] for k in ("tokens", "libro", "guion")})
    ruta(config, "chunks_estadisticas", titulo).write_text(
        json.dumps(est, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    _imprimir_resumen(titulo, est)


def main():
    parser = argparse.ArgumentParser(description="Divide párrafos y escenas en chunks.")
    parser.add_argument("--config", default="src/config/chunking.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos los de la configuración)")
    args = parser.parse_args()
    config = cargar_toml(args.config)
    for titulo in [args.titulo] if args.titulo else config["titulos"]:
        trocear_titulo(config, titulo)


if __name__ == "__main__":
    main()
