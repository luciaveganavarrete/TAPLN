"""Extracción cruda de los PDFs (M1, decisión A1=a: pdfplumber).

Guarda, por página, el texto tal cual lo devuelve pdfplumber y las palabras
con sus coordenadas (para detectar sangrías del guion). No limpia nada.

Uso (entorno temporal de uv; no toca pyproject.toml ni uv.lock):
    uv run --no-project --python 3.11 --with "pdfplumber==0.11.10" \
        python src/ingesta/extraer.py --config src/config/ingesta.toml [--titulo hp1]
"""

import argparse
import json
from pathlib import Path

import pdfplumber

from comun import cargar_toml, fuentes_por_titulo, ruta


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
