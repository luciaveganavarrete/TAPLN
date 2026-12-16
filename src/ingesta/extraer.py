"""Fase 1 de la ingesta: extracción cruda de los PDFs.

Escribe datos/crudo/<titulo>_<tipo>.pages.jsonl con una línea por página:
    {page, text, words: [{text, x0, top}]}
`words` es lo que usa la segmentación: la posición de cada palabra da la sangría y los
huecos entre líneas. `text` es el texto de la página tal cual, solo para revisarlo a mano.

Uso, desde la raíz del proyecto:
    uv run python -m ingesta.extraer [--config src/config/ingesta.toml] [--titulo hp1]
"""

import argparse
import json
from pathlib import Path

import pdfplumber

from comun.archivos import cargar_toml, fuentes_por_titulo, ruta


def extraer_pdf(ruta_pdf: Path, ruta_salida: Path) -> int:
    """Escribe el JSONL de páginas de un PDF y devuelve el nº de páginas."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(ruta_pdf) as pdf, ruta_salida.open("w", encoding="utf-8") as f:
        for n, pagina in enumerate(pdf.pages, start=1):
            # Sin atributos de fuente (fontname, size): con ellos pdfplumber parte las palabras
            # donde cambia la fuente y mete espacios que no están en el PDF ("“ Oh", "mine. ”").
            palabras = pagina.extract_words()
            registro = {
                "page": n,
                "text": pagina.extract_text() or "",
                # Solo dónde empieza cada palabra: x0 (horizontal) y top (vertical), en puntos
                "words": [{"text": w["text"], "x0": round(w["x0"], 1), "top": round(w["top"], 1)} for w in palabras],
            }
            # ensure_ascii=False conserva las comillas tipográficas, que la segmentación busca
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return len(pdf.pages)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae el texto crudo de los PDFs")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    for titulo, por_tipo in fuentes_por_titulo(config, args.titulo).items():
        for tipo, fuente in por_tipo.items():
            salida = ruta(config, "crudo", titulo, tipo)
            n = extraer_pdf(Path(fuente["pdf"]), salida)
            print(f"{titulo}/{tipo}: {n} páginas -> {salida}")


if __name__ == "__main__":
    main()
