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
  comun/                  # paquete compartido por ingesta, chunking y embeddings
    archivos.py           # cargar_toml, ruta, fuentes_por_titulo, leer_jsonl, escribir_jsonl
    chunks.py             # chunks_por_source (lee los chunks de un source), huella_chunks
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

### Todo seguido (hasta los embeddings)

Desde la raíz del proyecto:

```bash
python3 ejecutar_hasta_embeddings.py
```

En Windows, si no existe `python3`, usa `python` o `py`. Ejecuta los pasos 1-4 seguidos y
se detiene en el primer error. Si los PDFs no han cambiado:

```bash
python3 ejecutar_hasta_embeddings.py --sin-extraer
```

Para un solo título: `python3 ejecutar_hasta_embeddings.py --sin-extraer --titulo hp1`.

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
  escena) y `context` (`Chapter 5: Diagon Alley` o la cabecera de la escena). En el libro, ese
  contexto se antepone al `text` como cabecera (`[HP1 - BOOK - Chapter 5: Diagon Alley]`) para
  que BM25, el denso y el reranker lo vean (B5-b). En el guion no se duplica: cada trozo ya
  empieza por su cabecera de escena. `characters`, `location`, `time` y `pages` son los de
  **toda la escena**, no solo del trozo.

Tests: `uv run python -m unittest discover -s tests -v` (los de corpus real se saltan si no hay `datos/`).

## Qué hace y qué no hace

- **No se corrige el texto** (erratas, OCR, palabras pegadas...): se respeta tal cual
  sale del PDF, como dijo el profe
- Solo se normalizan los **nombres de personaje en los metadatos** (`meta.characters`):
  se quitan las marcas `(O.S.)` y `(V.O.)`, la puntuación final y los ceros leídos como
  letra O (`R0N` -> `RON`, `HAGRID.` -> `HAGRID`). El texto de la escena queda intacto.


### Paso 4. Índices de embeddings (BM25 + densos)

```bash
python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
```

`embeber.py` construye el índice **BM25** (léxico) y `embeber_denso.py` los
**embeddings densos** (semánticos). Son dos buscadores distintos, no dos pasos del
mismo: BM25 acierta con nombres propios y términos raros; los densos aciertan con
sinónimos y paráfrasis. Se consultan juntos en el Paso 5.

**Granularidad: un índice por `source`, no por título.** Todos los chunks de libro
(de todos los títulos de la saga) comparten un índice `book`, y todos los de guion un
índice `script`. Motivos:

- La `idf` de BM25 debe calcularse sobre el corpus donde se busca. Mezclar libros y
  guiones diluye la `idf` de los nombres propios ("Harry", "Hogwarts"), que es la
  virtud de BM25.
- `avgdl` muy distinto: párrafos de libro vs escenas de guion
- Los términos estructurales del guion (`int`, `ext`, `cut`, `fade`, `o.s.`...) no
  existen en el libro y se filtran con una stoplist propia de `script`.

El título sigue dentro de cada `chunk_id` (`hp1:book:ch03:c004`), así que se puede
filtrar por título en la consulta (Paso 5).

Salida en `datos/embeddings/`, por cada `source` de `[sources]` en
`embeddings.toml`:

| Archivo | Contenido |
|---|---|
| `<source>_vocabulario.json` | Vocabulario, `idf` por término, `k1`, `b`, `avgdl`, `min_df` |
| `<source>_vectores.jsonl` | Un registro por chunk: `chunk_id`, `idx` (posiciones en el vocabulario), `val` (peso BM25 de cada término) |
| `<source>_densos.npy` | Matriz `n_chunks × dim` float32, filas L2 normalizadas (coseno = producto escalar) |
| `<source>_densos.json` | `modelo`, `dimension`, `n_chunks`, `chunk_ids` (orden de las filas) |

Parámetros en `src/config/embeddings.toml`:

| Bloque | Clave | Significado |
|---|---|---|
| `[bm25]` | `k1`, `b` | Saturación del `tf` y normalización por longitud (1.5 y 0.75 por defecto) |
| `[bm25]` | `min_df` | Términos que aparecen en menos chunks que esto se ignoran (ruido de OCR) |
| `[denso]` | `modelo` | Modelo de `sentence-transformers` (por defecto `BAAI/bge-base-en-v1.5`) |
| `[denso]` | `batch_size` | Tamaño de batch al codificar los chunks |
| `[denso]` | `prefijo_consulta` | Prefijo que se añade **solo** a las consultas (no a los chunks). Los `bge-*-en-v1.5` lo recomiendan; para `bge-m3`, ponlo a `""` |

Con `--source book` o `--source script` se regenera solo uno. Hay que repetir este
paso si cambian los chunks, `embeddings.toml` o el modelo denso. Al cambiar de modelo
denso, **borra antes los `<source>_densos.*`** para no mezclar un `.npy` viejo con un
`.json` nuevo.

### Paso 5. Búsqueda híbrida

```bash
python src/embeddings/buscar.py "What does Hagrid give Harry for his birthday?"
```

Lanza la consulta a los cuatro rankings (BM25 `book`, BM25 `script`, denso `book`,
denso `script`) y los fusiona con **Reciprocal Rank Fusion**:

```
puntuación_RRF(chunk) = suma sobre rankings de  1 / (60 + posición)
```

RRF ignora las puntuaciones (BM25 y coseno no son comparables) y mira solo la
posición. Un chunk que queda alto en varios rankings sube; uno que solo destaca en uno
queda más abajo. Es el motivo de tener índices separados por `source`: se fusionan
cuatro rankings heterogéneos sin tener que normalizar sus puntuaciones.

| Opción | Efecto |
|---|---|
| `--modo {hibrido,bm25,denso}` | `hibrido` (por defecto), solo BM25 o solo denso. Útil para evaluar cuál recupera mejor |
| `--source {book,script,ambos}` | Restringe a un tipo de texto. Se aplica **antes** de rankear, no se gastan candidatos en chunks descartados |
| `--titulo hp1` | Restringe a un título (filtra por el prefijo del `chunk_id`) |
| `--top N` | Resultados por bloque de salida (por defecto 3) |
| `--candidatos N` | Chunks que aporta cada ranking antes de fusionar (por defecto 30) |
| `--rerank` | Inclina cada bloque con el cross-encoder de `[rerank]` (por defecto, `ms-marco-MiniLM-L6-v2`) |
| `--rerank-candidatos N` | Chunks que se puntúan por bloque antes de cortar a `--top` (por defecto 20) |
| `--rerank-modelo NOMBRE` | Sobrescribe el modelo de `[rerank]` |
| `--rerank-peso N` | Peso del reranker como fracción de un ranking (por defecto 0.05) |

La salida imprime tres bloques: `[book]`, `[script]` (cada buscador por separado, para
depurar y evaluar) y `[global]` (la fusión de los cuatro rankings, que es la que se usa
para responder). Cada resultado lleva `score` (RRF), `score_rerank` y `score_final`
(solo con `--rerank`), `rank_bm25` y `rank_denso` (la posición en cada ranking, o `-` si
no aparece), para ver de dónde viene.

El reranking es opcional y se aplica sobre los 20 mejores chunks de cada bloque. No
sustituye al RRF: se suma como una opinión ponderada.

```
score_final = score_rrf + peso / (60 + posición_rerank)
```

Con `peso=0` queda el RRF puro; con `peso=1` el reranker pesa como un ranking
BM25/denso completo. El valor por defecto `0.05` solo desempata e inclina, así que no
puede hundir un resultado con mucho RRF.

Ejemplos:

```bash
# comparar buscadores en una pregunta concreta
python src/embeddings/buscar.py "the gamekeeper's gift" --modo bm25
python src/embeddings/buscar.py "the gamekeeper's gift" --modo denso

# acotar a un libro y a un tipo de texto
python src/embeddings/buscar.py "Hagrid" --source book --titulo hp1 --top 5

# inclinar los tres bloques con el cross-encoder
python src/embeddings/buscar.py "the gamekeeper's gift" --rerank

# darle más peso al reranker (0 = RRF puro, 1 = un ranking más)
python src/embeddings/buscar.py "the gamekeeper's gift" --rerank --rerank-peso 0.25

# prueba rápida del reranking (descarga el modelo la primera vez)
python src/embeddings/probar_rerank.py
```



Se puede hacer

```bash
powershell -ExecutionPolicy Bypass -File .\preprocesado.ps1
```

y te ejecuta todo el preprocesado de golpe.


### Paso 6. Generación con LLM y reformulación opcional de la pregunta

```bash
uv run python src/generacion/preguntar.py "What is the name of Harry's pet owl?"
```

Busca los chunks (paso 5), monta el prompt y responde con Ollama (modelo en `src/config/generacion.toml`).

Hay una capa **opcional**, apagada por defecto, que usa un LLM para reescribir la pregunta antes de buscar
(experimento E16). El sistema sin ella es el baseline y no ha cambiado:

```bash
uv run python src/generacion/preguntar.py "..." --comparar    # baseline y reformulación, una tras otra
uv run python src/evaluacion/comparar_reformulacion.py --testset RUTA --salida resultados/e16_a
```

Cómo funciona, qué experimentos hacer y cómo leer los resultados: `doc/reformulacion.md`.
