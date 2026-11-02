# RAG de Harry Potter

Estado actual: **fase de ingesta**. A partir de los PDFs del libro y del guion se
generan las unidades de texto (párrafos del libro y escenas del guion) que usarán las
fases siguientes del RAG.

La siguiente es chunking <3

## Estructura

```
src/
  config/ingesta.toml     # rutas y parámetros de cada fuente (libro, guion)
  ingesta/
    extraer.py            # PDF -> texto crudo con coordenadas
    procesar.py           # texto crudo -> unidades (párrafos / escenas)
    libro.py              # segmentación del libro en capítulos y párrafos
    guion.py              # segmentación del guion en escenas
    comun.py              # utilidades compartidas
datos/
  libros/                 # PDF del libro (entrada)
  guiones/                # PDF del guion (entrada)
  crudo/                  # salida de extraer.py
  procesado/              # salida de procesar.py
```

## Requisitos

- Python 3.11 o superior (`procesar.py` usa `tomllib`).
- [`uv`](https://docs.astral.sh/uv/) para el paso 1, que necesita `pdfplumber`.
- Los dos PDFs en las rutas que indica `src/config/ingesta.toml`.

## Ejecución

Siempre desde la **raíz del proyecto** (las rutas del `.toml` son relativas).

### Paso 1. Extraer el texto crudo de los PDFs

```bash
uv run python src/ingesta/extraer.py
```

Crea `datos/crudo/hp1_book.pages.jsonl` y `datos/crudo/hp1_script.pages.jsonl`.
Solo hay que repetirlo si cambian los PDFs.

### Paso 2. Limpiar y segmentar

```bash
python3 src/ingesta/procesar.py --config src/config/ingesta.toml
```

Repetirlo cada vez que se cambie `libro.py`, `guion.py` o `comun.py`.
Con `--titulo hp1` se procesa solo ese título.

Salida en `datos/procesado/`:

| Archivo | Contenido |
|---|---|
| `hp1_book.jsonl` | Una unidad por párrafo (`hp1:book:ch03:p012`) |
| `hp1_script.jsonl` | Una unidad por escena (`hp1:script:sc045`) con metadatos |
| `hp1_book.txt`, `hp1_script.txt` | El mismo contenido en texto plano, para revisarlo |
| `hp1_estadisticas.json` | Recuentos para comprobar la segmentación |

## Qué hace y qué no hace

- **No se corrige el texto** (erratas, OCR, palabras pegadas...): se respeta tal cual
  sale del PDF, como dijo el profe
- Solo se normalizan los **nombres de personaje en los metadatos** (`meta.characters`):
  se quitan las marcas `(O.S.)` y `(V.O.)`, la puntuación final y los ceros leídos como
  letra O (`R0N` -> `RON`, `HAGRID.` -> `HAGRID`). El texto de la escena queda intacto.