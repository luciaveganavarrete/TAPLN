# RAG de Harry Potter

Estado actual: **ingesta y chunking**. A partir de los PDFs del libro y del guion se
generan las unidades de texto (párrafos del libro y escenas del guion) y, con ellas,
los chunks que usarán las fases siguientes del RAG (embeddings, índice...).

## Estructura

```
src/
  config/ingesta.toml     # rutas y parámetros de cada fuente (libro, guion)
  config/chunking.toml    # tamaños de chunk, solape y rutas del chunking
  ingesta/
    extraer.py            # PDF -> texto crudo con coordenadas
    procesar.py           # texto crudo -> unidades (párrafos / escenas)
    libro.py              # segmentación del libro en capítulos y párrafos
    guion.py              # segmentación del guion en escenas
    utilidades.py         # ids estables y reconstrucción de líneas del PDF
  comun/                  # paquete compartido por ingesta y chunking
    archivos.py           # cargar_toml, ruta, fuentes_por_titulo, leer_jsonl, escribir_jsonl
  chunking/
    trocear.py            # unidades -> chunks (lee/escribe archivos)
    segmentar.py          # lógica del chunking, sin E/S
tests/
  test_segmentar.py       # tests del chunking
datos/
  libros/                 # PDF del libro (entrada)
  guiones/                # PDF del guion (entrada)
  crudo/                  # salida de extraer.py
  procesado/              # salida de procesar.py
  chunks/                 # salida de trocear.py
```

## Requisitos

- Python 3.11 o superior (`procesar.py` usa `tomllib`).
- [`uv`](https://docs.astral.sh/uv/) para el paso 1, que necesita `pdfplumber`.
- Los dos PDFs en las rutas que indica `src/config/ingesta.toml`.

## Ejecución

Siempre desde la **raíz del proyecto** (las rutas del `.toml` son relativas) y con `python -m`.
`pyproject.toml` declara `comun`, `ingesta` y `chunking` como módulos de `src/`, así que `uv run` los deja importables (`uv sync` los instala en modo editable).

### Paso 1. Extraer el texto crudo de los PDFs

```bash
uv run python -m ingesta.extraer
```

Crea `datos/crudo/hp1_book.pages.jsonl` y `datos/crudo/hp1_script.pages.jsonl`.
Solo hay que repetirlo si cambian los PDFs.

### Paso 2. Limpiar y segmentar

```bash
uv run python -m ingesta.procesar --config src/config/ingesta.toml
```

Repetirlo cada vez que se cambie `libro.py`, `guion.py`, `utilidades.py`.
Con `--titulo hp1` se procesa solo ese título.

Salida en `datos/procesado/`:

| Archivo | Contenido |
|---|---|
| `hp1_book.jsonl` | Una unidad por párrafo (`hp1:book:ch03:p012`) |
| `hp1_script.jsonl` | Una unidad por escena (`hp1:script:sc045`) con metadatos |
| `hp1_book.txt`, `hp1_script.txt` | El mismo contenido en texto plano, para revisarlo |
| `hp1_estadisticas.json` | Recuentos para comprobar la segmentación |

### Paso 3. Trocear en chunks

```bash
uv run python -m chunking.trocear --config src/config/chunking.toml
```

Lee `datos/procesado/hp1_book.jsonl` y `hp1_script.jsonl` y escribe en `datos/chunks/`
(`--titulo hp1` para uno solo). Hay que repetirlo si cambia la ingesta o `chunking.toml`.

| Archivo | Contenido |
|---|---|
| `hp1_chunks.jsonl` | Chunks de libro y guion (contrato I2): `chunk_id`, `source`, `unit_ids`, `text`, `meta` |
| `hp1_chunks_estadisticas.json` | Parámetros usados y tamaños, para comparar configuraciones |

Cómo se trocea (parámetros en `chunking.toml`; tamaños en tokens estimados, palabras x 1,5):

- **Libro** (A3-b): párrafos consecutivos hasta ~300 tokens (máximo 450), sin cruzar capítulo
  y sin cortar nunca dentro de un párrafo. El final de cada chunk (~50 tokens, párrafos
  enteros) se repite al empezar el siguiente. Un párrafo que no cabe solo se parte por frases.
- **Guion** (A4-a): una escena que cabe en 450 tokens es un chunk con su texto íntegro. Si no,
  se parte entre acciones e intervenciones (nunca por dentro de una) y **cada trozo repite la
  cabecera** (`INT. ... - DAY`). Se prefiere cortar justo antes de una acción; si hay que
  cortar en mitad de una conversación, las 2 últimas intervenciones se repiten.
- **Ids**: `hp1:book:ch03:c004`, `hp1:script:sc045:c001`. El nº de chunk cambia al cambiar la
  configuración; los `unit_ids` (`hp1:book:ch03:p012`, `hp1:script:sc045`) no, así que la
  evidencia del test set debe apuntar a unidades, no a chunks.
- `meta` lleva `n_tokens`, `overlap_tokens`, `part`/`n_parts` (posición dentro del capítulo o
  escena) y `context` (`Chapter 5: Diagon Alley` o la cabecera de la escena) por si se decide
  anteponerlo al embeber (B5). En el guion, `characters`, `location`, `time` y `pages` son los
  de **toda la escena**, no solo del trozo.

Tests: `uv run python -m unittest discover -s tests -v` (los de corpus real se saltan si no hay `datos/`).

## Qué hace y qué no hace

- **No se corrige el texto** (erratas, OCR, palabras pegadas...): se respeta tal cual
  sale del PDF, como dijo el profe
- Solo se normalizan los **nombres de personaje en los metadatos** (`meta.characters`):
  se quitan las marcas `(O.S.)` y `(V.O.)`, la puntuación final y los ceros leídos como
  letra O (`R0N` -> `RON`, `HAGRID.` -> `HAGRID`). El texto de la escena queda intacto.