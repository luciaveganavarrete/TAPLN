"""Limpieza y segmentación de libro y guion a partir del texto crudo (M1).

Lee datos/crudo/*.pages.jsonl (salida de extraer.py) y escribe en datos/procesado/:
  - book.jsonl, script.jsonl: unidades del contrato I1 {unit_id, title, source, chapter|scene, text, meta}
  - book.txt, script.txt: texto limpio completo, para leerlo y revisarlo
  - estadisticas.json: recuentos (capítulos, escenas, uniones...)
Solo aplica las correcciones del diccionario con estado = "aprobada".

Uso (solo librería estándar):
    python src/ingesta/procesar.py --config src/config/ingesta.toml
"""

import argparse
import json
from pathlib import Path

from comun import (
    aplicar_correcciones,
    cargar_correcciones,
    cargar_paginas,
    cargar_toml,
    escribir_jsonl,
    numero_escena,
)
from guion import componer_escenas, extraer_elementos
from libro import segmentar_libro


def main() -> None:
    parser = argparse.ArgumentParser(description="Limpia y segmenta libro y guion.")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    args = parser.parse_args()
    config = cargar_toml(args.config)
    crudo, procesado = Path(config["salidas"]["crudo"]), Path(config["salidas"]["procesado"])
    ruta_corr = config["limpieza"]["correcciones"]

    # Libro
    titulos = {fuente: conf["title"] for fuente, conf in config["fuentes"].items()}
    unidades_libro, est_libro = segmentar_libro(
        cargar_paginas(crudo / "book.pages.jsonl"), config["libro"], titulos["book"]
    )
    est_libro["correcciones_aplicadas"] = aplicar_correcciones(unidades_libro, cargar_correcciones(ruta_corr, "book"))

    # Guion: las correcciones se aplican a cada elemento antes de componer la escena,
    # para que una errata en el nombre de un personaje no llegue a los metadatos
    elementos, est_guion = extraer_elementos(cargar_paginas(crudo / "script.pages.jsonl"), config["guion"])
    est_guion["correcciones_aplicadas"] = aplicar_correcciones(elementos, cargar_correcciones(ruta_corr, "script"))
    unidades_guion, est_guion["acotaciones_huerfanas"] = componer_escenas(elementos, titulos["script"])
    numeros = [numero_escena(u["scene"]) for u in unidades_guion]
    est_guion["escenas"] = len(unidades_guion)
    est_guion["numeracion"] = {"primera": numeros[0], "ultima": numeros[-1]}
    est_guion["saltos_numeracion"] = [(a, b) for a, b in zip(numeros, numeros[1:]) if b != a + 1]
    est_guion["ultimo_elemento"] = elementos[-1]["text"][:40]

    escribir_jsonl(procesado / "book.jsonl", unidades_libro)
    escribir_jsonl(procesado / "script.jsonl", unidades_guion)
    for nombre, unidades in (("book", unidades_libro), ("script", unidades_guion)):
        (procesado / f"{nombre}.txt").write_text(
            "\n\n".join(f"[{u['unit_id']}]\n{u['text']}" for u in unidades) + "\n", encoding="utf-8"
        )
    estadisticas = {
        "book": {**est_libro, "unidades": len(unidades_libro), "guiones_unidos": len(est_libro["guiones_unidos"])},
        "script": {**est_guion, "unidades": len(unidades_guion), "guiones_unidos": len(est_guion["guiones_unidos"])},
    }
    (procesado / "estadisticas.json").write_text(json.dumps(estadisticas, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"book: {len(est_libro['capitulos'])} capítulos, {len(unidades_libro)} párrafos")
    print(f"script: {len(unidades_guion)} escenas (nº {numeros[0]}-{numeros[-1]}), saltos {est_guion['saltos_numeracion']}")
    print(f"script: último elemento -> {est_guion['ultimo_elemento']!r}")


if __name__ == "__main__":
    main()
