"""Limpieza y segmentación de libro y guion a partir del texto crudo (M1).

Para cada título de la configuración, lee datos/crudo/<titulo>_<tipo>.pages.jsonl
(salida de extraer.py) y escribe en datos/procesado/:
  - <titulo>_book.jsonl, <titulo>_script.jsonl: unidades del contrato I1
    {unit_id, title, source, chapter|scene, text, meta}
  - <titulo>_book.txt, <titulo>_script.txt: texto limpio completo, para leerlo y revisarlo
  - <titulo>_estadisticas.json: recuentos (capítulos, escenas, uniones...)
Solo aplica las correcciones del diccionario de cada fuente con estado = "aprobada".

Uso (solo librería estándar):
    python src/ingesta/procesar.py --config src/config/ingesta.toml [--titulo hp1]
"""

import argparse
import json

from comun import (
    aplicar_correcciones,
    cargar_correcciones,
    cargar_paginas,
    cargar_toml,
    escribir_jsonl,
    fuentes_por_titulo,
    numero_escena,
    ruta,
)
from guion import componer_escenas, extraer_elementos
from libro import segmentar_libro


def procesar_libro(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    titulo = fuente["titulo"]
    unidades, est = segmentar_libro(cargar_paginas(ruta(config, "crudo", titulo, "book")), fuente, titulo)
    est["correcciones_aplicadas"] = aplicar_correcciones(unidades, cargar_correcciones(fuente))
    print(f"{titulo}/book: {len(est['capitulos'])} capítulos, {len(unidades)} párrafos")
    return unidades, est


def procesar_guion(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    titulo = fuente["titulo"]
    # Las correcciones se aplican a cada elemento antes de componer la escena,
    # para que una errata en el nombre de un personaje no llegue a los metadatos
    elementos, est = extraer_elementos(cargar_paginas(ruta(config, "crudo", titulo, "script")), fuente)
    est["correcciones_aplicadas"] = aplicar_correcciones(elementos, cargar_correcciones(fuente))
    unidades, est["acotaciones_huerfanas"] = componer_escenas(elementos, titulo)
    numeros = [numero_escena(u["scene"]) for u in unidades]
    est["escenas"] = len(unidades)
    est["numeracion"] = {"primera": numeros[0], "ultima": numeros[-1]}
    est["saltos_numeracion"] = [(a, b) for a, b in zip(numeros, numeros[1:]) if b != a + 1]
    est["ultimo_elemento"] = elementos[-1]["text"][:40]
    print(f"{titulo}/script: {len(unidades)} escenas (nº {numeros[0]}-{numeros[-1]}), saltos {est['saltos_numeracion']}")
    print(f"{titulo}/script: último elemento -> {est['ultimo_elemento']!r}")
    return unidades, est


PROCESADORES = {"book": procesar_libro, "script": procesar_guion}


def main() -> None:
    parser = argparse.ArgumentParser(description="Limpia y segmenta libro y guion.")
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
            estadisticas[tipo] = {**est, "unidades": len(unidades), "guiones_unidos": len(est["guiones_unidos"])}
        ruta(config, "estadisticas", titulo).write_text(
            json.dumps(estadisticas, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
