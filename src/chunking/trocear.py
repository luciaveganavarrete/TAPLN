"""Divide las unidades de la ingesta (párrafos y escenas) en chunks listos para indexar

Para cada título de la configuración, lee datos/procesado/<titulo>_book.jsonl y
<titulo>_script.jsonl (salida de procesar.py) y escribe en datos/chunks/:
  - <titulo>_chunks.jsonl: chunks de libro y guion {chunk_id, source, unit_ids, text, meta}
  - <titulo>_chunks_estadisticas.json: parámetros usados y tamaños, para comparar configuraciones

Este archivo NO decide cómo se corta el texto: eso lo hace segmentar.py. Solo agrupa,
reparte y antepone una cabecera estructural (título y fuente) a cada chunk; en el guion se
suma a la cabecera de la escena, que ya viene en el texto (B5-b).

Uso, desde la raíz del proyecto:
    python -m chunking.trocear --config src/config/chunking.toml [--titulo hp1]
"""

import argparse
import json
import statistics
import sys
from collections.abc import Callable

from transformers import AutoTokenizer

from chunking.segmentar import Contador, trocear_guion, trocear_libro
from comun.archivos import cargar_toml, escribir_jsonl, leer_jsonl, ruta


def crear_contador(modelo: str) -> Contador:
    """contar(texto): tokens del texto según el tokenizador real del modelo denso, sin los dos
    tokens especiales ([CLS] y [SEP]) que el modelo añade al leerlo."""
    tokenizador = AutoTokenizer.from_pretrained(modelo)
    return lambda texto: len(tokenizador.encode(texto, add_special_tokens=False, verbose=False))


def _tamanos(chunks: list[dict]) -> dict:
    """Resumen de tamaños (en tokens) de una lista de chunks."""
    # Cogemos el num de tokens de cada chunk y los ordenamos de menor a mayor
    # (Hace falta ordenar para poder sacar el mínimo, el máximo y el percentil 90.)
    n = sorted(c["meta"]["n_tokens"] for c in chunks)
    return {
        "min": n[0], # el chunk más pequeño
        "mediana": statistics.median(n),  # el valor central (no le afectan los extremos)
        "media": round(statistics.mean(n)), # el promedio, redondeado a entero
        "p90": n[int(0.9 * len(n))], # percentil 90: el 90 % de los chunks mide esto o menos
        "max": n[-1], # el chunk más grande
    }


def _estadisticas(chunks: list[dict], parametros: dict) -> dict:
    """Construye el diccionario de estadísticas que se guarda en el .json.
 
    Calcula por separado las cifras del libro y del guion, y añade los
    parámetros de configuración usados (así, al probar varias configuraciones,
    cada archivo de estadísticas dice con qué parámetros se generó).
    """
    por_fuente = {} # aquí iremos guardando {"book": {...}, "script": {...}}
    for fuente in ("book", "script"):
        # Nos quedamos solo con los chunks de esta fuente (libro o guion)
        cs = [c for c in chunks if c["source"] == fuente]
        # si no hay chunks de esta fuente, se salta (evita errores con listas vacías)
        if not cs:
            continue

        # Estadísticas comunes a las dos fuentes
        est = {
            "chunks": len(cs), # cuántos chunks hay
            "tokens": _tamanos(cs), # min / mediana / media / p90 / max
            "chunks_con_solape": sum(1 for c in cs if c["meta"]["overlap_tokens"] > 0), # cuántos chunks empiezan con texto repetido del chunk anterior
        }
        if fuente == "script":
            # Una escena larga se parte en varios chunks, todos con el mismo unit_ids[0].
            # Con un diccionario {id_escena: n_parts} cada escena cuenta UNA sola vez.
            escenas = {c["unit_ids"][0]: c["meta"]["n_parts"] for c in cs}
            # n_parts == 1 -> la escena cupo entera en un solo chunk
            est["escenas_enteras"] = sum(1 for p in escenas.values() if p == 1)
            # n_parts > 1  -> la escena hubo que partirla en varios chunks
            est["escenas_partidas"] = sum(1 for p in escenas.values() if p > 1)
        else:
            # Libro: cuántos capítulos distintos hay (un set elimina repetidos)
            est["capitulos"] = len({c["meta"]["chapter"] for c in cs})
        por_fuente[fuente] = est
    
    # Resultado final: primero los parámetros y luego las cifras de cada fuente
    return {"parametros": parametros, **por_fuente}


def _cabecera(titulo: str, source: str, contexto: str) -> str:
    """[HP1 - BOOK - Chapter 4: The Keeper of the Keys]"""
    return f"[{titulo.upper()} - {source.upper()} - {contexto}]"


def _cabecera_guion(titulo: str) -> str:
    """[HP1 - SCRIPT]: solo título y fuente. El lugar y el momento ya los trae la cabecera
    de la escena, que va justo debajo dentro del texto del chunk."""
    return f"[{titulo.upper()} - SCRIPT]"


def _cabecera_estructural(chunk: dict, titulo: str) -> str:
    """Cabecera común para que el chunk se entienda sin leer los anteriores.

    Libro, por ejemplo: [HP1 - BOOK - Chapter 4: The Keeper of the Keys]
    Guion: [HP1 - SCRIPT], seguida de la cabecera de la escena.

    En los dos casos sus tokens se descuentan del máximo antes de trocear (ver
    trocear_titulo), de modo que añadirla después no hace pasar a ningún chunk de 450.
    """
    if chunk["source"] == "script":
        return _cabecera_guion(titulo)
    contexto = chunk["meta"].get("context", "").strip()
    if not contexto or chunk["text"].startswith(contexto):
        return ""
    return _cabecera(titulo, chunk["source"], contexto)


def _anteponer_cabeceras(chunks: list[dict], titulo: str, contar: Callable[[str], int]) -> None:
    """Añade la cabecera al principio de cada chunk y recalcula sus tokens.

    La cabecera viaja dentro de "text" para que la vean BM25, el modelo denso y el
    Cross-Encoder. Los ids y el resto de metadatos no cambian.
    """
    for chunk in chunks:
        cabecera = _cabecera_estructural(chunk, titulo)
        if not cabecera or chunk["text"].startswith(cabecera):
            continue
        chunk["text"] = f"{cabecera}\n{chunk['text']}"
        chunk["meta"]["n_tokens"] = contar(chunk["text"])


# TROCEAR UN TÍTULO (la función que hace todo el trabajo)
def trocear_titulo(config: dict, titulo: str) -> None:
    # Contador de tokens: el tokenizador real del modelo denso, para que "300 tokens" sean
    # 300 tokens de verdad para el modelo que lee los chunks
    contar = crear_contador(config["tokens"]["modelo"])
    
    # Parámetros de troceado. Cada sección del .toml es un diccionario:
    # libro  -> objetivo, maximo, solape, minimo
    # guion  -> lo mismo + corte_en_accion
    libro, guion = config["libro"], config["guion"]

    # Leer las unidades de entrada (salida de procesar.py)
    parrafos = leer_jsonl(ruta(config, "unidades", titulo, "book")) # párrafos del libro
    escenas = leer_jsonl(ruta(config, "unidades", titulo, "script")) # escenas del guion

    # Trocear. Se hacen los dos troceados y se juntan en UNA sola lista de chunks
    # (el operador + concatena listas). Cada chunk lleva "source" para saber si
    # es de libro ("book") o de guion ("script")
    chunks = trocear_libro(
        parrafos,
        objetivo=libro["objetivo"], # tokens a los que se intenta cerrar un chunk
        maximo=libro["maximo"], # tope duro: un chunk no lo supera
        solape=libro["solape"], # tokens que se repiten del chunk anterior
        minimo=libro["minimo"], # una cola con menos tokens nuevos se pega al chunk anterior
        contar=contar,
        # La cabecera que se antepone luego cuenta dentro del máximo
        cabecera=lambda contexto: _cabecera(titulo, "book", contexto),
    ) + trocear_guion(
        escenas,
        objetivo=guion["objetivo"],
        # La cabecera [HP1 - SCRIPT] (y su salto de línea) se antepone luego a cada chunk:
        # se descuenta ya del máximo para que el chunk final no lo supere
        maximo=guion["maximo"] - contar(_cabecera_guion(titulo) + "\n"),
        solape=guion["solape"],
        minimo=guion["minimo"],
        corte_en_accion=guion["corte_en_accion"], # preferencia por cortar antes de una acción
        contar=contar,
    )

    # Comprobación de seguridad: no puede haber dos chunks con el mismo chunk_id,
    # porque luego el id se usa para identificarlos al indexar
    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):  # no debería pasar: los ids salen de unit_ids únicos
        sys.exit(f"{titulo}: hay chunk_id repetidos")

    # B5-b: el texto que se indexa lleva delante título y fuente (y capítulo, en el libro).
    # Así el reranker entiende pronombres y referencias sin gastar ninguna llamada a un LLM.
    _anteponer_cabeceras(chunks, titulo, contar)

    # Guardar los chunks en datos/chunks/<titulo>_chunks.jsonl
    escribir_jsonl(ruta(config, "chunks", titulo), chunks)

    # Guardar las estadísticas
    # "parametros" = copia de las secciones [tokens], [libro] y [guion] de la configuració
    parametros = {k: config[k] for k in ("tokens", "libro", "guion")}
    est = _estadisticas(chunks, parametros)
    ruta(config, "chunks_estadisticas", titulo).write_text(
        json.dumps(est, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    # Imprimir un resumen por pantalla, una línea por fuente (libro y guion)
    for fuente, e in est.items():
        if fuente == "parametros":
            continue # "parametros" no es una fuente, no tiene nada que imprimir aquí
        t = e["tokens"]
        # Dato extra que depende de la fuente: en el guion, escenas enteras/partidas,
        # en el libro, número de capítulos
        extra = (
            f", {e['escenas_enteras']} escenas enteras y {e['escenas_partidas']} partidas"
            if fuente == "script"
            else f", {e['capitulos']} capítulos"
        )
        print(
            f"{titulo}/{fuente}: {e['chunks']} chunks{extra}; tokens "
            f"min {t['min']}, mediana {t['mediana']}, media {t['media']}, p90 {t['p90']}, max {t['max']}; "
            f"{e['chunks_con_solape']} con solape"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Divide párrafos y escenas en chunks.")
    parser.add_argument("--config", default="src/config/chunking.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos los de la configuración)")
    args = parser.parse_args()
    config = cargar_toml(args.config) # Cargamos la configuración

    titulos = [args.titulo] if args.titulo else config["titulos"]
    # Si se pasó --titulo, se procesa solo ese
    # si no, todos los de config["titulos"]
    for titulo in titulos:
        trocear_titulo(config, titulo)


if __name__ == "__main__":
    main()