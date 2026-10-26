"""Extracción cruda de los PDFs (M1, decisión A1=a: pdfplumber).

Guarda, por página, el texto tal cual lo devuelve pdfplumber y las palabras
con sus coordenadas (para detectar sangrías del guion). No limpia nada.

Uso (entorno temporal de uv; no toca pyproject.toml ni uv.lock):
    uv run --no-project --python 3.11 --with "pdfplumber==0.11.10" \
        python src/ingesta/extraer.py --config src/config/ingesta.toml
"""

import argparse
import json
import tomllib
from pathlib import Path

import pdfplumber


def extraer_pdf(ruta_pdf: Path, ruta_salida: Path) -> int:
    """Escribe un JSONL con una línea por página y devuelve el nº de páginas."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    with pdfplumber.open(ruta_pdf) as pdf, ruta_salida.open("w", encoding="utf-8") as f:
        for n, pagina in enumerate(pdf.pages, start=1):
            palabras = pagina.extract_words(extra_attrs=["fontname", "size"])
            registro = {
                "page": n,
                "width": pagina.width,
                "height": pagina.height,
                "text": pagina.extract_text() or "",
                "words": [
                    {
                        "text": w["text"],
                        "x0": round(w["x0"], 1),
                        "top": round(w["top"], 1),
                        "fontname": w["fontname"],
                        "size": round(w["size"], 1),
                    }
                    for w in palabras
                ],
            }
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return len(pdf.pages)


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae el texto crudo de los PDFs.")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    args = parser.parse_args()

    with open(args.config, "rb") as f:
        config = tomllib.load(f)

    dir_crudo = Path(config["salidas"]["crudo"])
    for fuente, conf in config["fuentes"].items():
        salida = dir_crudo / f"{fuente}.pages.jsonl"
        n = extraer_pdf(Path(conf["pdf"]), salida)
        print(f"{fuente}: {n} páginas -> {salida}")


if __name__ == "__main__":
    main()
