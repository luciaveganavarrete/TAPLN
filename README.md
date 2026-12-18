# RAG de Harry Potter

Sistema de preguntas y respuestas sobre los tres primeros libros de Harry Potter y los
guiones de sus películas (hp1, hp2 y hp3). A partir de los PDF se obtienen unidades de texto
(párrafos del libro y escenas del guion), se trocean en chunks y se indexan con BM25 y con
embeddings densos. Para cada pregunta, el sistema busca los pasajes del libro y del guion y
responde con un LLM local (Ollama), citando los pasajes que usa. La evaluación mide la
búsqueda y, con un juez LLM, las respuestas.

## Estructura

```
preprocesado.py             # pasos 1-4 seguidos (de los PDF a los índices)
src/
  config/
    ingesta.toml            # PDF de cada título y tipo, y parámetros de su maquetado
    chunking.toml           # tamaños de chunk y solape
    recuperacion.toml       # indexado y búsqueda (BM25, denso, RRF, rerank, reformulación, filtros)
    generacion.toml         # LLM que responde, estrategia y chunks por fuente
    juez.toml               # LLM que juzga las respuestas
    experimentos/           # variantes de los toml que crean los notebooks
  comun/
    archivos.py             # toml, rutas de los datos y JSONL
    chunks.py               # lectura de los chunks, su huella y el patrón de sus ids
    llm.py                  # cliente de Ollama con caché en disco y reintentos
  ingesta/                  # PASOS 1-2: PDF -> unidades
    extraer.py              # PDF -> palabras con sus coordenadas
    procesar.py             # coordenadas -> unidades (párrafos y escenas)
    libro.py, guion.py      # segmentación del libro y del guion
    utilidades.py           # reconstrucción de líneas, ids y números de escena
  chunking/                 # PASO 3: unidades -> chunks
    trocear.py              # lee y escribe los archivos
    segmentar.py            # la lógica del troceado, sin E/S
  embeddings/               # PASO 4: índices
    embeber_bm25.py         # índice BM25
    embeber_denso.py        # embeddings densos
  busqueda/                 # PASO 5: qué chunks salen para una pregunta
    buscar.py               # BuscadorHibrido: rankings, fusión RRF y rerank
    indices.py              # carga de los índices y ranking en cada uno
    rerank.py               # cross-encoder opcional
    filtros.py              # filtros de título, capítulo y escena leídos en la pregunta
    reformular.py           # reformulación opcional de la pregunta con un LLM
  generacion/               # PASO 6: respuesta con los chunks de la búsqueda
    prompt.py               # prompts y revisión de las citas
    responder.py            # Respondedor: buscar -> prompt -> LLM -> citas
    preguntar.py            # preguntar desde la línea de comandos
  evaluacion/               # PASO 7
    testset.jsonl           # test set (dev y test)
    testset.py              # buscar ids de evidencia y validar el test set
    evaluar_recuperacion.py # métricas de la búsqueda sobre el test set
    comparar.py             # compara dos ejecuciones de evaluar_recuperacion.py
    figuras.py              # tablas y figuras de las ejecuciones
    juez.py                 # juez LLM: responder, muestrear, juzgar, acuerdo, comparar
    metricas.py, informes.py  # métricas, estadística y tablas compartidas
    experimentos.md         # diseño de los experimentos y regla de decisión
    guia-anotacion.md       # criterios para anotar las respuestas a mano
  notebooks/                # ejecución en Colab (GPU), con sus resultados
    experimentos_busqueda.ipynb    # fase A: modo, tamaño de chunk, filtros, rerank y reformulación
    llm_juez.ipynb                 # validación del juez LLM con anotación manual
    experimentos_generacion.ipynb  # fase B: por_source, estrategia y tamaño del modelo
    fase_c_test.ipynb              # fase C: medida única del sistema final sobre test
    colab_evaluacion.ipynb         # caso de uso: preguntas al sistema final
tests/                      # tests unitarios de cada fase
doc/
  memoria-y-pendientes.md   # lo pendiente y la memoria por partes
  diario-de-trabajo.md      # decisiones y pruebas, por semanas
datos/                      # entradas y salidas de cada paso (no se sube a git: texto con copyright)
resultados/, figuras/       # salidas de la evaluación
```

## Requisitos

- Python 3.11 o superior y [`uv`](https://docs.astral.sh/uv/) (`uv sync` instala las dependencias).
- Los PDF en las rutas de `src/config/ingesta.toml`.
- Para responder, reformular o juzgar: [Ollama](https://ollama.com) en marcha con el modelo
  descargado (`ollama pull qwen2.5:14b`).

## Ejecución

Siempre desde la raíz del proyecto: las rutas de los toml son relativas a ella. Todos los
scripts leen por defecto su toml de `src/config/`; `--config` permite usar otro.

### Pasos 1-4 seguidos

```bash
uv run python preprocesado.py
```

Extrae, segmenta, trocea e indexa todos los títulos, y se para en el primer error. Para
repetir solo una parte, se lanzan esos pasos a mano.

### Paso 1. Extraer el texto de los PDF

```bash
uv run python -m ingesta.extraer
```

Escribe `datos/crudo/<titulo>_<tipo>.pages.jsonl`: las palabras de cada página con su
posición. Con `--titulo hp1`, solo ese título. Solo hace falta repetirlo si cambian los PDF.

### Paso 2. Segmentar en unidades

```bash
uv run python -m ingesta.procesar
```

Reconstruye las líneas y las agrupa en unidades según su posición en la página. Hay que
repetirlo si cambian `libro.py`, `guion.py`, `utilidades.py` o `ingesta.toml`. Salida en
`datos/procesado/`, por título:

| Archivo | Contenido |
|---|---|
| `<titulo>_book.jsonl` | Una unidad por párrafo (`hp1:book:ch03:p012`) |
| `<titulo>_script.jsonl` | Una unidad por escena (`hp1:script:sc045`), con personajes, lugar, momento y páginas |
| `<titulo>_book.txt`, `<titulo>_script.txt` | Lo mismo en texto plano, para revisarlo |
| `<titulo>_estadisticas.json` | Recuentos para comprobar la segmentación |

El texto no se corrige (erratas, palabras pegadas…): queda tal cual sale del PDF. Solo se
normalizan los nombres de personaje de los metadatos: se quitan `(O.S.)`, `(V.O.)` y la
puntuación final, y los ceros leídos como O (`R0N` -> `RON`).

### Paso 3. Trocear en chunks

```bash
uv run python -m chunking.trocear
```

Escribe `datos/chunks/<titulo>_chunks.jsonl` (libro y guion juntos) y unas estadísticas de
tamaños. Después hay que repetir el paso 4: si no, la búsqueda se para porque los índices
no corresponden a los chunks.

Los tamaños se cuentan con el tokenizador del modelo denso (`chunking.toml`):

- **Libro**: párrafos seguidos de un capítulo hasta ~300 tokens (máximo 450), sin cortar
  dentro de un párrafo salvo que él solo pase del máximo (entonces, por frases). Cada chunk
  empieza repitiendo ~50 tokens del final del anterior, en párrafos enteros.
- **Guion**: una escena que cabe en 450 tokens es un chunk. Si no, se parte entre acciones e
  intervenciones, preferiblemente antes de una acción, y cada trozo repite la cabecera de la
  escena (`INT. ... - DAY`) y ~50 tokens del trozo anterior.
- Cada chunk lleva delante una cabecera para que la búsqueda sepa de dónde es:
  `[HP1 - BOOK - Chapter 5: Diagon Alley]` o `[HP1 - SCRIPT]`.
- Ids: `hp1:book:ch03:c004`, `hp1:script:sc045:c001`. Cambian si cambia el troceado; los
  `unit_ids` de cada chunk no, y por eso la evidencia del test set apunta a unidades.

### Paso 4. Índices

```bash
uv run python src/embeddings/embeber_bm25.py
uv run python src/embeddings/embeber_denso.py
```

BM25 acierta con nombres propios y palabras poco frecuentes; los embeddings densos
(`BAAI/bge-base-en-v1.5`), con sinónimos y paráfrasis. La búsqueda usa los dos. El denso
descarga el modelo la primera vez (~440 MB) y avisa si algún chunk pasa de 512 tokens.

Hay un índice por fuente (`book` y `script`), con los tres títulos juntos: el libro y el
guion tienen vocabulario y longitudes muy distintos, y mezclarlos estropearía la idf. El
título se filtra por el prefijo del `chunk_id`. Con `--source book` se regenera solo uno.

Salida en `datos/embeddings/`, por fuente: `<source>_vocabulario.json` y
`<source>_vectores.jsonl` (BM25), y `<source>_densos.npy` y `<source>_densos.json` (denso).
Cada índice guarda una huella de los chunks con los que se hizo.

### Paso 5. Búsqueda

```bash
uv run python src/busqueda/buscar.py "What does Hagrid give Harry for his birthday?"
```

Para cada fuente se calculan dos rankings (BM25 y denso) y se fusionan con Reciprocal Rank
Fusion, que solo mira el puesto en cada ranking:

```
puntuación(chunk) = suma de  peso / (60 + puesto)
```

El libro y el guion se buscan por separado y el LLM recibe siempre pasajes de los dos.
Lo que hace el sistema al buscar se configura en `recuperacion.toml`:

- **Filtros** (`[filtros]`, activos): si la pregunta nombra un capítulo (`"In chapter 1"`),
  una escena (`"scene 45A"`) o un título (`"Chamber of Secrets"`, `"the second book"`), solo
  se busca ahí.
- **Rerank** (`[rerank]`, apagado): un cross-encoder (`ms-marco-MiniLM-L6-v2`) puntúa los
  mejores candidatos y se suma a la fusión como un ranking más, con el peso de `peso`.
- **Reformulación** (`[reformulacion]`, apagada): un LLM reescribe la pregunta antes de
  buscar. Solo cambia el texto con el que se busca; el LLM que responde recibe la pregunta
  original.

`buscar.py` busca la consulta tal cual, sin reformular ni leer filtros:

| Opción | Efecto |
|---|---|
| `--modo {hibrido,bm25,denso}` | Los dos rankings o solo uno |
| `--source {book,script,ambos}` | Solo una fuente |
| `--prefijo P` | Solo chunks cuyo id empieza por `P` (`hp1:`, `hp1:book:ch01`); se puede repetir |
| `--top N` | Resultados por fuente (3) |
| `--candidatos-por-ranking N` | Chunks de cada ranking que entran en la fusión (50) |
| `--rerank`, `--rerank-candidatos`, `--rerank-modelo`, `--rerank-peso` | Rerank y sus parámetros |

### Paso 6. Respuesta

```bash
uv run python src/generacion/preguntar.py "What is the name of Harry's pet owl?"
```

Busca con la configuración del paso 5, manda al LLM los `por_source` primeros chunks de
cada fuente y comprueba qué citas de la respuesta son válidas y cuáles inventadas. Sin
pregunta entra en modo interactivo. `--contextos` enseña los chunks enviados y
`--guardar RUTA` añade el resultado a un JSONL.

En `generacion.toml`, `[estrategia] modo` elige entre `una_llamada` (el LLM ve libro y guion
a la vez) y `por_fuente` (una llamada por fuente y una tercera que junta las respuestas).

### Paso 7. Evaluación

```bash
uv run python src/evaluacion/testset.py validar
uv run python src/evaluacion/evaluar_recuperacion.py --modo hibrido --salida resultados/busqueda/a1_hibrido
uv run python src/evaluacion/juez.py responder --salida resultados/juez/respuestas.jsonl
```

- **Test set**: `testset.py buscar <palabras>` da el id de la unidad que contiene un pasaje
  (lo que va en `gold_evidence`); `validar` comprueba el formato y las evidencias.
- **Búsqueda**: `evaluar_recuperacion.py` mide Hit@k, Recall@k, MRR y nDCG@k, `comparar.py`
  compara dos ejecuciones y `figuras.py` hace las tablas y figuras.
- **Respuestas**: `juez.py` responde el test set y lo juzga con un LLM (correctitud y
  fidelidad), y se valida contra anotaciones a mano.

Los experimentos y la regla de decisión están en `src/evaluacion/experimentos.md`.

### Tests

```bash
uv run python -m unittest discover -s tests
```

Los que usan el corpus real se saltan si no hay `datos/`.
