# RAG de Harry Potter

Estado actual: **ingesta, chunking, índices, búsqueda híbrida y generación** funcionando
para hp1, hp2 y hp3 (libro y guion de cada uno). A partir de los PDFs se generan las
unidades de texto (párrafos del libro y escenas del guion), los chunks, los índices BM25 y
densos, y con ellos el sistema busca los pasajes y responde con un LLM local (Ollama).
La evaluación mide la búsqueda (`evaluar_recuperacion.py`) y las respuestas (`juez.py`).

## Estructura

```
src/
  config/
    ingesta.toml          # rutas y parámetros de cada fuente (libro, guion) y título
    chunking.toml         # tamaños de chunk, solape y rutas del chunking
    recuperacion.toml     # indexado y búsqueda (BM25, denso, RRF, rerank, reformulación, filtros)
    generacion.toml       # LLM que responde (Ollama), estrategia y nº de chunks por fuente
  comun/                  # herramientas compartidas por todas las fases
    archivos.py           # cargar_toml, ruta, fuentes_por_titulo, leer_jsonl, escribir_jsonl
    chunks.py             # chunks_por_source (lee los chunks de un source), huella_chunks
    llm.py                # cliente de Ollama (caché en disco, reintentos); lo usan la búsqueda y la generación
  ingesta/
    extraer.py            # PDF -> texto crudo con coordenadas
    procesar.py           # texto crudo -> unidades (párrafos / escenas)
    libro.py              # segmentación del libro en capítulos y párrafos
    guion.py              # segmentación del guion en escenas
    utilidades.py         # ids estables y reconstrucción de líneas del PDF
  chunking/
    trocear.py            # unidades -> chunks (lee/escribe archivos)
    segmentar.py          # lógica del chunking, sin E/S
  embeddings/             # INDEXAR (se ejecuta una vez, cuando cambian los chunks)
    embeber_bm25.py       # índice BM25 (léxico)
    embeber_denso.py      # embeddings densos (semánticos)
  busqueda/               # BUSCAR (todo lo que decide qué chunks salen)
    buscar.py             # BuscadorHibrido: rankings, fusión RRF, rerank; buscar_pregunta()
    indices.py            # carga de los índices BM25 y densos y ranking en cada uno
    rerank.py             # cross-encoder opcional
    filtros.py            # filtros de título, capítulo y escena que se leen en la pregunta
    reformular.py         # reformulación opcional de la pregunta con un LLM antes de buscar
  generacion/             # RESPONDER con los chunks que da la búsqueda
    prompt.py             # construcción del prompt y validación de las citas
    responder.py          # Respondedor: buscar -> prompt -> LLM -> citas
    preguntar.py          # preguntar al sistema desde la línea de comandos
  evaluacion/
    metricas.py           # Hit@k, Recall@k, MRR, F1, bootstrap, prueba de los signos
    testset.py            # ayuda para anotar el test set y validarlo
  notebooks/
    colab_evaluacion.ipynb  # ejecutar los scripts en una GPU de Colab con Ollama
tests/
  test_segmentar.py       # tests del chunking
datos/
  libros/                 # PDFs de los libros (entrada)
  guiones/                # PDFs de los guiones (entrada)
  crudo/                  # salida de extraer.py
  procesado/              # salida de procesar.py
  chunks/                 # salida de trocear.py
  embeddings/             # salida de embeber_bm25.py y embeber_denso.py
  llm_cache/              # caché de las respuestas del LLM (respuestas y reformulaciones)
```

`datos/` no se sube a git: lleva texto con copyright.

## Requisitos

- Python 3.11 o superior (se usa `tomllib`).
- [`uv`](https://docs.astral.sh/uv/) (instala `pdfplumber`, `numpy`, `sentence-transformers`...).
- Los PDFs en las rutas que indica `src/config/ingesta.toml`.
- Para responder (paso 6) o reformular: [Ollama](https://ollama.com) en marcha y el modelo
  de `generacion.toml` descargado (`ollama pull qwen2.5:14b`).

## Ejecución

Siempre desde la **raíz del proyecto** (las rutas de los `.toml` son relativas).
`pyproject.toml` declara `comun`, `ingesta` y `chunking` como módulos de `src/`, así que
`uv run python -m ...` los deja importables (`uv sync` los instala en modo editable). Los
scripts de `embeddings/`, `busqueda/`, `generacion/` y `evaluacion/` añaden `src/` al path
ellos mismos y se ejecutan con `python src/<carpeta>/<script>.py`.

### Todo seguido (hasta los índices)

```bash
python3 preprocesado.py
```

En Windows, si no existe `python3`, usa `python` o `py`. Ejecuta los pasos 1-4 seguidos
(extraer, procesar, trocear, BM25 y denso) para todos los títulos y se detiene en el primer
error. Cada paso se lanza con `uv run`. Si solo quieres repetir una parte (por ejemplo,
volver a trocear e indexar sin extraer los PDFs), lanza esos pasos a mano como se explica
abajo.

### Paso 1. Extraer el texto crudo de los PDFs

```bash
uv run python -m ingesta.extraer
```

Crea `datos/crudo/<titulo>_book.pages.jsonl` y `datos/crudo/<titulo>_script.pages.jsonl`
para cada título de `ingesta.toml` (`--titulo hp1` para uno solo). Solo hay que repetirlo
si cambian los PDFs.

### Paso 2. Limpiar y segmentar

```bash
uv run python -m ingesta.procesar --config src/config/ingesta.toml
```

Repetirlo cada vez que se cambie `libro.py`, `guion.py`, `utilidades.py`.
Con `--titulo hp1` se procesa solo ese título.

Salida en `datos/procesado/`, por título:

| Archivo | Contenido |
|---|---|
| `<titulo>_book.jsonl` | Una unidad por párrafo (`hp1:book:ch03:p012`) |
| `<titulo>_script.jsonl` | Una unidad por escena (`hp1:script:sc045`) con metadatos |
| `<titulo>_book.txt`, `<titulo>_script.txt` | El mismo contenido en texto plano, para revisarlo |
| `<titulo>_estadisticas.json` | Recuentos para comprobar la segmentación |

### Paso 3. Trocear en chunks

```bash
uv run python -m chunking.trocear --config src/config/chunking.toml
```

Lee `datos/procesado/<titulo>_book.jsonl` y `<titulo>_script.jsonl` y escribe en
`datos/chunks/` (`--titulo hp1` para uno solo). Hay que repetirlo si cambia la ingesta o
`chunking.toml`, y **después hay que repetir el paso 4** (si no, la búsqueda se para
avisando de que los chunks han cambiado desde que se generaron los índices).

| Archivo | Contenido |
|---|---|
| `<titulo>_chunks.jsonl` | Chunks de libro y guion (contrato I2): `chunk_id`, `source`, `unit_ids`, `text`, `meta` |
| `<titulo>_chunks_estadisticas.json` | Parámetros usados y tamaños, para comparar configuraciones |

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

### Paso 4. Índices (BM25 + densos)

```bash
uv run python src/embeddings/embeber_bm25.py --config src/config/recuperacion.toml
uv run python src/embeddings/embeber_denso.py --config src/config/recuperacion.toml
```

`embeber_bm25.py` construye el índice **BM25** (léxico) y `embeber_denso.py` los
**embeddings densos** (semánticos). Son dos buscadores distintos, no dos pasos del
mismo: BM25 acierta con nombres propios y términos raros; los densos aciertan con
sinónimos y paráfrasis. Se consultan juntos en el paso 5. El denso tarda alrededor de un
minuto en un Mac sin GPU; la primera vez descarga el modelo (~440 MB). Si algún chunk
supera los 512 tokens del modelo, `embeber_denso.py` lo avisa (`AVISO ... se truncarán`).

**Granularidad: un índice por `source`, no por título.** Todos los chunks de libro
(de todos los títulos de la saga) comparten un índice `book`, y todos los de guion un
índice `script`. Motivos:

- La `idf` de BM25 debe calcularse sobre el corpus donde se busca. Mezclar libros y
  guiones diluye la `idf` de los nombres propios ("Harry", "Hogwarts"), que es la
  virtud de BM25.
- `avgdl` muy distinto: párrafos de libro vs escenas de guion.
- Los términos estructurales del guion (`int`, `ext`, `cut`, `fade`, `o.s.`...) no
  existen en el libro y se filtran con una stoplist propia de `script`.

El título sigue dentro de cada `chunk_id` (`hp1:book:ch03:c004`), así que se puede
filtrar por título al buscar (paso 5).

Salida en `datos/embeddings/`, por cada `source` de `sources` en `recuperacion.toml`:

| Archivo | Contenido |
|---|---|
| `<source>_vocabulario.json` | Vocabulario, `idf` por término, `k1`, `b`, `avgdl` |
| `<source>_vectores.jsonl` | Un registro por chunk: `chunk_id`, `idx` (posiciones en el vocabulario), `val` (peso BM25 de cada término) |
| `<source>_densos.npy` | Matriz `n_chunks × dim` float32, filas L2 normalizadas (coseno = producto escalar) |
| `<source>_densos.json` | `modelo`, `prefijo_consulta`, `dimension`, `n_chunks`, `chunk_ids` (orden de las filas) |

Parámetros en el bloque **INDEXADO** de `src/config/recuperacion.toml` (cambiarlos obliga
a repetir este paso):

| Bloque | Clave | Significado |
|---|---|---|
| `[bm25]` | `k1`, `b` | Saturación del `tf` y normalización por longitud (1.5 y 0.75) |
| `[denso]` | `modelo` | Modelo de `sentence-transformers` (`BAAI/bge-base-en-v1.5`) |
| `[denso]` | `batch_size` | Tamaño de batch al codificar los chunks |
| `[denso]` | `prefijo_consulta` | Prefijo que se añade **solo** a las consultas (no a los chunks). Se guarda dentro del índice y la búsqueda lo lee de ahí. Los `bge-*-en-v1.5` lo recomiendan; para `bge-m3`, ponlo a `""` |

Con `--source book` o `--source script` se regenera solo uno. Al cambiar de modelo denso,
**borra antes los `<source>_densos.*`** para no mezclar un `.npy` viejo con un `.json` nuevo.

### Paso 5. Búsqueda

La búsqueda vive en `src/busqueda/` y se configura en el bloque **BÚSQUEDA** de
`recuperacion.toml` (cambiarlo **no** obliga a reindexar). Tiene dos formas de uso:

- **`BuscadorHibrido.buscar_pregunta(pregunta)`**: la que usa el sistema (paso 6) y la
  evaluación. Antes de buscar, (1) reformula la pregunta con un LLM si está activado y
  (2) lee en la pregunta los filtros de título, capítulo o escena.
- **`buscar.py` desde la terminal**: la búsqueda "a mano", con la consulta tal cual
  (sin reformular ni leer filtros; los filtros se ponen con `--prefijo`). Útil para depurar.

```bash
uv run python src/busqueda/buscar.py "What does Hagrid give Harry for his birthday?"
```

**Rankings y fusión.** Para cada fuente se calculan dos rankings (BM25 y denso) y se
fusionan con **Reciprocal Rank Fusion**:

```
puntuación_RRF(chunk) = suma sobre rankings de  peso / (60 + posición)
```

RRF ignora las puntuaciones (BM25 y coseno no son comparables) y mira solo la posición. Un
chunk que queda alto en los dos rankings sube; uno que solo destaca en uno queda más abajo.
**El libro y el guion nunca se mezclan**: la salida tiene un bloque `[book]` y otro
`[script]`, cada uno con su propio ranking, y el LLM recibe siempre pasajes de los dos. Los
pesos de cada ranking están en `[rrf.pesos]` (todos a 1.0); si falta uno o hay un nombre
mal escrito, la búsqueda se para con un aviso.

Cada resultado lleva `score` (RRF), `score_rerank` y `score_final` (solo con rerank),
`rank_bm25` y `rank_denso` (la posición en cada ranking, o `-` si no aparece), para ver de
dónde viene.

| Opción de `buscar.py` | Efecto |
|---|---|
| `--modo {hibrido,bm25,denso}` | `hibrido` (por defecto), solo BM25 o solo denso |
| `--source {book,script,ambos}` | Restringe a un tipo de texto. Se aplica **antes** de rankear |
| `--prefijo P` | Solo chunks cuyo id empieza por `P` (`hp1:`, `hp1:book:ch01`...). Se puede repetir |
| `--top N` | Resultados por bloque (por defecto 3) |
| `--candidatos-por-ranking N` | Chunks que aporta cada ranking antes de fusionar (por defecto 30) |
| `--rerank` | Inclina cada bloque con el cross-encoder de `[rerank]` |
| `--rerank-candidatos N` | Chunks de cada fuente que puntúa el reranker (por defecto, el de `[rerank]`) |
| `--rerank-modelo NOMBRE` | Sobrescribe el modelo de `[rerank]` |
| `--rerank-peso N` | Peso del reranker (por defecto, el de `[rerank]`) |
| `--config RUTA` | Otro toml (por defecto `src/config/recuperacion.toml`) |

**Rerank (opcional).** Un cross-encoder (`ms-marco-MiniLM-L6-v2`, viable en CPU) puntúa los
mejores candidatos de cada fuente. No sustituye al RRF: se suma como una opinión más.

```
score_final = score_rrf + peso / (60 + posición_rerank)
```

Con `peso = 0` queda el RRF puro; con `peso = 1` el reranker cuenta como un ranking más,
igual que BM25 o el denso; con un peso muy alto (p. ej. 1000) manda solo el reranker. El
valor actual del toml (`0.05`) solo desempata. En el sistema se activa con `rerank = true`
en `[contexto]` de `generacion.toml`.

**Filtros (automáticos en `buscar_pregunta`).** Si la pregunta nombra un capítulo
(`"In chapter 1, ..."`, también `"Chapter One"`), una escena (`"scene 45A"`) o un título,
solo se busca ahí:

- Los títulos se reconocen por su nombre oficial (`"Chamber of Secrets"`) o por un alias
  (`"second book"`, `"hp2"`), definidos en `[filtros]` de `recuperacion.toml`. Un alias de
  varias palabras solo cuenta detrás de una preposición (`"in the first book"`): `"the
  first book Lockhart signs"` no filtra.
- El capítulo, la escena y los alias se quitan de la consulta (con el filtro puesto solo
  serían ruido); el nombre oficial se queda, porque también es algo de la historia.

**Reformulación (opcional, apagada).** Un LLM reescribe la pregunta antes de buscar para que
BM25 y el denso encuentren mejor los pasajes. Es parte de la búsqueda: solo cambia el texto
con el que se busca, y **el LLM que responde recibe siempre la pregunta original**. Se
configura en `[reformulacion]` de `recuperacion.toml`:

| Clave | Significado |
|---|---|
| `activa` | `true` = el sistema reformula antes de buscar; `false` = no (por defecto) |
| `variante` | `conservadora` (solo reescribe) o `expandida` (añade palabras clave) |
| `combinar` | `reemplazar` (se busca solo con la reformulación) o `concatenar` (original + reformulación) |
| `modelo` | Modelo de Ollama que reformula. Conviene que sea el mismo que el de `generacion.toml` |

Las reformulaciones se guardan en `datos/llm_cache`, así que repetir una evaluación no
vuelve a llamar al LLM.

Ejemplos:

```bash
# comparar buscadores en una pregunta concreta
uv run python src/busqueda/buscar.py "the gamekeeper's gift" --modo bm25
uv run python src/busqueda/buscar.py "the gamekeeper's gift" --modo denso

# acotar a un libro y a un tipo de texto
uv run python src/busqueda/buscar.py "Hagrid" --source book --prefijo hp1: --top 5

# rerank como un ranking más
uv run python src/busqueda/buscar.py "the gamekeeper's gift" --rerank --rerank-peso 1
```

### Paso 6. Generación con LLM

```bash
uv run python src/generacion/preguntar.py "What is the name of Harry's pet owl?"
```

Busca los chunks con `buscar_pregunta` (paso 5), monta el prompt y responde con Ollama. La
respuesta cita los pasajes por su id y se comprueba qué citas son válidas y cuáles
inventadas. Sin pregunta entra en **modo interactivo** (los índices se cargan una sola vez).

| Opción de `preguntar.py` | Efecto |
|---|---|
| `--contextos` | Enseña los chunks enteros que recibió el modelo |
| `--guardar RUTA` | Añade el resultado a un JSONL |
| `--config RUTA` | Otro toml (por defecto `src/config/generacion.toml`) |

Parámetros en `src/config/generacion.toml`:

| Bloque | Clave | Significado |
|---|---|---|
| `[ollama]` | `modelo`, `url` | Modelo de Ollama (tal como sale en `ollama list`) |
| `[llm]` | `temperatura`, `max_tokens`, `num_ctx`... | Parámetros de la llamada. `num_ctx` evita que Ollama recorte el prompt en silencio |
| `[llm]` | `cache` | Carpeta de la caché de respuestas (borrarla fuerza llamadas nuevas) |
| `[estrategia]` | `modo` | `una_llamada` (el LLM ve libro y guion a la vez) o `por_fuente` (una llamada por fuente y una tercera que compara) |
| `[contexto]` | `por_source` | Chunks de cada fuente que se mandan al LLM |
| `[contexto]` | `rerank` | Usar el reranker al buscar |
| `[contexto]` | `config_recuperacion` | Ruta de `recuperacion.toml` |

Para ejecutarlo en una GPU: `src/notebooks/colab_evaluacion.ipynb`.

### Paso 7. Evaluación

- **Test set**: `src/evaluacion/testset.py buscar <palabras>` encuentra el id de unidad de un
  pasaje (lo que va en `gold_evidence`); `testset.py validar` comprueba el formato y que
  cada evidencia existe.
- **Recuperación**: `evaluar_recuperacion.py` mide Hit@k, Recall@k, MRR y nDCG@k sobre el
  test set usando `buscar_pregunta`, sin LLM salvo para reformular. `comparar.py` compara dos
  ejecuciones y `figuras.py` genera las tablas y figuras.
- **Respuestas**: `juez.py` responde el test set y lo juzga con un LLM (correctitud y
  fidelidad).

## Qué hace y qué no hace

- **No se corrige el texto** (erratas, OCR, palabras pegadas...): se respeta tal cual
  sale del PDF, como dijo el profe.
- Solo se normalizan los **nombres de personaje en los metadatos** (`meta.characters`):
  se quitan las marcas `(O.S.)` y `(V.O.)`, la puntuación final y los ceros leídos como
  letra O (`R0N` -> `RON`, `HAGRID.` -> `HAGRID`). El texto de la escena queda intacto.