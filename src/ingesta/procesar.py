"""Fase 2 de la ingesta: segmentación del texto crudo en unidades.

Para cada título lee datos/crudo/<titulo>_<tipo>.pages.jsonl (salida de extraer.py) y
escribe en datos/procesado/:
  - <titulo>_book.jsonl y <titulo>_script.jsonl: las unidades (contrato I1), un párrafo
    del libro o una escena del guion: {unit_id, title, source, chapter|scene, text, meta};
  - <titulo>_book.txt y <titulo>_script.txt: lo mismo en texto plano, para revisarlo;
  - <titulo>_estadisticas.json: recuentos para comprobar que la segmentación salió bien.
El texto no se corrige: solo se estructura.

Uso, desde la raíz del proyecto:
    uv run python -m ingesta.procesar [--config src/config/ingesta.toml] [--titulo hp1]
"""

import argparse
import json

from comun.archivos import cargar_toml, escribir_jsonl, fuentes_por_titulo, leer_jsonl, ruta
from ingesta.guion import componer_escenas, extraer_elementos
from ingesta.libro import segmentar_libro
from ingesta.utilidades import numero_escena


def procesar_libro(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    """Libro -> una unidad por párrafo. Devuelve (unidades, estadísticas)."""
    titulo = fuente["titulo"]
    unidades, est = segmentar_libro(leer_jsonl(ruta(config, "crudo", titulo, "book")), fuente, titulo)
    print(f"{titulo}/book: {len(est['capitulos'])} capítulos, {len(unidades)} párrafos")
    return unidades, est


def procesar_guion(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    """Guion -> una unidad por escena. Devuelve (unidades, estadísticas).

    Las estadísticas comprueban que no se ha perdido nada: los saltos de numeración (el
    guion original se salta escenas OMITTED) y el principio del último elemento, que debe
    ser el final del guion ("FADE TO BLACK", "THE END").
    """
    titulo = fuente["titulo"]
    elementos, est = extraer_elementos(leer_jsonl(ruta(config, "crudo", titulo, "script")), fuente)
    unidades, est["acotaciones_huerfanas"] = componer_escenas(elementos, titulo)

    numeros = [numero_escena(u["scene"]) for u in unidades]
    est["escenas"] = len(unidades)
    est["numeracion"] = {"primera": numeros[0], "ultima": numeros[-1]}
    # Escenas seguidas con números no consecutivos (11 -> 11B no cuenta: mismo número)
    est["saltos_numeracion"] = [(a, b) for a, b in zip(numeros, numeros[1:]) if b not in (a, a + 1)]
    est["ultimo_elemento"] = elementos[-1]["text"][:40]
    print(f"{titulo}/script: {len(unidades)} escenas (nº {numeros[0]}-{numeros[-1]}), saltos {est['saltos_numeracion']}")
    print(f"{titulo}/script: último elemento -> {est['ultimo_elemento']!r}")
    return unidades, est


# Qué función procesa cada tipo de fuente ("tipo" de cada [[fuente]] en ingesta.toml)
PROCESADORES = {"book": procesar_libro, "script": procesar_guion}


def main() -> None:
    parser = argparse.ArgumentParser(description="Segmenta libro y guion en unidades.")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    for titulo, por_tipo in fuentes_por_titulo(config, args.titulo).items():
        estadisticas = {}
        for tipo, fuente in por_tipo.items():
            unidades, est = PROCESADORES[tipo](config, fuente)
            escribir_jsonl(ruta(config, "unidades", titulo, tipo), unidades)
            ruta(config, "texto", titulo, tipo).write_text(
                "\n\n".join(f"[{u['unit_id']}]\n{u['text']}" for u in unidades) + "\n", encoding="utf-8"
            )
            estadisticas[tipo] = {**est, "unidades": len(unidades)}
        ruta(config, "estadisticas", titulo).write_text(
            json.dumps(estadisticas, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
