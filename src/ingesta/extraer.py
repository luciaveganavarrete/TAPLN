"""Extracción cruda de los PDFs

Guarda, por página, el texto tal cual lo devuelve pdfplumber y las palabras
con sus coordenadas (para detectar sangrías del guion). No limpia nada

Uso (entorno temporal de uv; no toca pyproject.toml ni uv.lock):
    uv run --no-project --python 3.11 --with "pdfplumber==0.11.10" \
        python src/ingesta/extraer.py --config src/config/ingesta.toml [--titulo hp1]

SI YA TENEMOS EL ENTORNO CON UV
    uv run python src/ingesta/extraer.py --titulo hp1
"""

# Abre cada PDF, recorre sus páginas una a una y guarda, por cada página, el texto y la posición exacta de cada palabra

import argparse
import json
from pathlib import Path

import pdfplumber

from comun import cargar_toml, fuentes_por_titulo, ruta


def extraer_pdf(ruta_pdf: Path, ruta_salida: Path) -> int:
    """Escribe un JSONL con una línea por página y devuelve el nº de páginas."""
    ruta_salida.parent.mkdir(parents=True, exist_ok=True) # crea la carpeta datos/crudo/ si no existe
    # abre el PDF para leer y el JSONL para escribir
    with pdfplumber.open(ruta_pdf) as pdf, ruta_salida.open("w", encoding="utf-8") as f:
        # recorrer las páginas
        for n, pagina in enumerate(pdf.pages, start=1):
            # sacar las palabras con sus atributos 
            # extract_words devuelve una lista de palabras
            # Cada una trae por defecto su texto y coordenadas (x0, x1, top, bottom)
            # Con extra_attrs le pedimos también el nombre de la fuente y el tamaño
            # Esto es lo que permite detectar negritas ("Bold" en el nombre) o el pie de página ("Segoe")
            palabras = pagina.extract_words(extra_attrs=["fontname", "size"])
            # construir el registro de la página
            registro = {
                "page": n, # número de página (desde 1)
                # Tamaño de la página en puntos
                "width": pagina.width,
                "height": pagina.height,
                # Texto de la página tal como lo devuelve pdfplumber 
                # (or "" evita None si la página está vacía)
                "text": pagina.extract_text() or "",
                # Lista de palabras con su información
                "words": [
                    {
                        "text": w["text"],
                        "x0": round(w["x0"], 1), # posición horizontal (borde izquierdo)
                        "top": round(w["top"], 1), # posición vertical (desde arriba)
                        # no se guardan x1 ni bottom, solo necesitamos dónde EMPIEZA cada palabra
                        "fontname": w["fontname"],
                        "size": round(w["size"], 1),
                    }
                    for w in palabras
                ],
            }
            # escribir una línea JSON por página
            # ensure_ascii=False conserva caracteres como ’, “, tal cual
            # Esto importa porque luego se buscan comillas tipográficas en el texto
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
        return len(pdf.pages) # devolver el número de páginas


def main() -> None:
    parser = argparse.ArgumentParser(description="Extrae el texto crudo de los PDFs")
    # argumentos opcionales:
    parser.add_argument("--config", default="src/config/ingesta.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    # para cada TITULO lee cada FUENTE (libro y guion)
    for titulo, por_tipo in fuentes_por_titulo(config, args.titulo).items():
        for tipo, fuente in por_tipo.items():
            salida = ruta(config, "crudo", titulo, tipo)
            n = extraer_pdf(Path(fuente["pdf"]), salida)
            print(f"{titulo}/{tipo}: {n} páginas -> {salida}")

if __name__ == "__main__":
    main()
