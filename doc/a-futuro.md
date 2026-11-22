# A futuro: mejoras y experimentos pendientes

Ideas detectadas en la revisión de `src/embeddings/` que NO están hechas todavía. Cada una explica en qué consiste, por qué y cómo medirla. Cuando se haga una, pasadla al Diario (`doc/diario.md`) con su resultado y marcadla aquí como hecha.

Estados: `[ ]` pendiente · `[x]` hecha · `[-]` descartada (decid por qué).

---

## Hecho en la revisión

### [x] 1. Activar el prefijo de consulta del modelo denso
- **Qué:** bge-base-en-v1.5 espera que las consultas lleven delante `"Represent this sentence for searching relevant passages: "` (los chunks, sin prefijo). Estaba comentado en `embeddings.toml`.
- **Hecho:** descomentado y regenerado el índice denso (el prefijo se guarda en `<source>_densos.json` y `buscar.py` lo lee de ahí).
- **Pendiente de medir:** comparar con/sin prefijo con el dev set (Recall@k, MRR) y apuntarlo en el Diario. Para volver a "sin prefijo": comentar la línea y regenerar.

---

## Al ampliar la saga (más libros y películas)

### [ ] A. Añadir hp2, hp3... a los índices
- **Cómo están organizados los índices:** por tipo de texto (`book`, `script`), no por título. `book_*` contendrá los chunks de todos los libros y `script_*` los de todas las películas. El título va dentro del `chunk_id` (`hp1:book:ch03:c004`).
- **Qué hacer:**
  1. Ampliar `titulos = ["hp1", "hp2", ...]` en `embeddings.toml` (y tener antes sus chunks en `datos/chunks/`).
  2. Regenerar los dos índices: `embeber_bm25.py` y `embeber_denso.py`.
- **Buscar en un solo título:** `buscar.py ... --titulo hp2`. Filtra por el prefijo del id; no hace falta un índice por título.
- **Qué cambia al añadir títulos:**

  | Índice | Efecto |
  |---|---|
  | BM25 | La IDF y la longitud media se recalculan sobre todo el corpus. Un nombre raro en hp1 puede dejar de serlo, así que los resultados de hp1 pueden moverse algo. |
  | Denso | Nada: el vector de cada chunk no depende de los demás. |

- **Cómo medirlo:** volver a pasar el dev set de hp1 tras ampliar y comprobar que Recall@k y MRR no empeoran de forma apreciable.

### [ ] B. Si algún día se añade un tipo de texto nuevo (p. ej. reseñas)
- **Qué:** solo aquí hay que tocar código; para más libros y películas no.
- **Dónde:**
  - `sources` en `embeddings.toml`.
  - Las stopwords por `source` en `embeber_bm25.py` (`STOPWORDS`).
  - Los `choices=["book", "script"]` de las CLI (`embeber_bm25.py`, `embeber_denso.py`, `buscar.py`).
- **Nota:** está fuera de la fase 1 del plan.

### [ ] C. Velocidad de la búsqueda BM25
- **Qué:** BM25 puntúa los chunks con un bucle en Python. Con hp1 (cientos o pocos miles de chunks) va sobrado; con la saga completa será más lento, pero aceptable.
- **Cuándo mirarlo:** si una consulta tarda notablemente o el harness de evaluación se hace lento.
- **Opciones:** matriz dispersa de `scipy` (`csr_matrix`) para puntuar todos los chunks de una vez, o una librería como `bm25s`.

---

## Correcciones pequeñas

### [x] 2. Quitar "match" (y valorar "smash") de las stopwords del guion
- **Hecho:** "match" quitada de `STOPWORDS["script"]`. Revisados los chunks de hp1: "match" solo aparece como palabra real ("Quidditch match", "rugby match", "A match STRIKES") y nunca como "MATCH CUT". "smash" se deja: aparece en "SMASH CUT" y en el efecto "SMASH!", que casi nadie preguntará.
- **Comprobado:** BM25 del guion regenerado (191 chunks, 3667 términos). La consulta "Harry says Snape tried to kill him during the Quidditch match" (`--modo bm25 --source script`) devuelve en el puesto 1 `hp1:script:sc185:c001` (el diálogo con Quirrell sobre el partido) y en el 3 `sc142:c008` ("Match to Gryffindor!"), que solo entra por la palabra "match".
- **Vigilar:** si en otro título aparece "MATCH CUT", habría que quitarla solo cuando va antes de "cut".
- **Texto original de la idea:**
- **Qué:** `STOPWORDS["script"]` en `embeber_bm25.py` incluye `match` por la transición "MATCH CUT", pero también borra "match" de "Quidditch match".
- **Cómo:** quitarla de la lista, o eliminarla solo cuando va justo antes de "cut". Regenerar el índice BM25 del guion.
- **Cómo medir:** una pregunta del test set sobre el partido de Quidditch en el guion (BM25 solo, `--modo bm25 --source script`).

### [x] 3. Comprobar que índices y chunks son coherentes
- **Hecho:** `huella_chunks()` (en `embeber_bm25.py`) calcula un SHA-256 de los ids y textos de los chunks de cada `source`. Los dos indexadores la guardan en sus metadatos (`huella_chunks` en `<source>_vocabulario.json` y `<source>_densos.json`) y `buscar.py` la recalcula al cargar cada índice (`comprobar_huella`): si no coincide, o el índice no la tiene, se detiene con un mensaje pidiendo regenerar.
- **Consecuencia:** los índices generados antes de este cambio se rechazan hasta regenerarlos una vez.
- **Texto original de la idea:**
- **Qué:** si se vuelve a trocear y no se regeneran los índices, `buscar.py` puede dar un `KeyError` o texto desalineado sin avisar.
- **Cómo:** guardar en los metadatos de cada índice un hash del `chunks.jsonl` (o `n_chunks` + lista de ids) y comprobarlo al cargar; si no coincide, `sys.exit` con "regenera los índices".

### [x] 13. Mover las utilidades compartidas a `src/comun/`
- **Hecho:** nuevo `src/comun/chunks.py` con `chunks_por_source` y `huella_chunks`; los tres archivos de `embeddings/` importan de ahí. Se eliminó de `embeber_bm25.py` su `leer_jsonl` duplicado (y los alias `leer_chunks`/`leer_vectores`): ya existía el mismo en `comun/archivos.py`. Se eligió `comun/` y no `embeddings/` porque los chunks los escribe el chunking y los leerán también la generación y la evaluación. Queda pendiente lo del `sys.path.append`.
- **Texto original de la idea:**
- **Qué:** `embeber_denso.py` y `buscar.py` importan de `embeber_bm25.py` cosas que no son de BM25: `chunks_por_source`, `leer_jsonl` (con sus alias `leer_chunks` y `leer_vectores`) y `huella_chunks`. Eso hace que el indexador denso dependa del módulo BM25 sin motivo.
- **Cómo:** crear `src/comun/chunks.py` con esas funciones y que los tres archivos importen de ahí. Lo específico de BM25 (`tokenizar`, `similitud`, `vectorizar_consulta`, `idf_bm25`) se queda en `embeber_bm25.py`.
- **Aprovechar para:** valorar quitar el `sys.path.append(...)` de cada archivo convirtiendo `src/` en un paquete instalable (`pyproject.toml`).

### [x] 4. Cachear los chunks
- **Hecho:** `BuscadorHibrido._chunks_fuente(fuente)` lee los chunks de cada fuente una sola vez por objeto; lo usan `_huella_actual` y `_cargar_chunks`. Dentro de una misma consulta se pasa de leer cada JSONL dos veces a una, y en un bucle de evaluación (mismo buscador, muchas preguntas) a una sola vez en total.
- **Limitación:** la caché vive en el objeto; si los chunks cambian en disco con el buscador ya creado, hay que crear otro. `buscar()` (la función de módulo) crea un buscador nuevo en cada llamada, así que no se beneficia: el harness de evaluación debe instanciar `BuscadorHibrido` una vez y llamar a su `.buscar()` en el bucle.
- **Texto original de la idea:** en `BuscadorHibrido`
- **Qué:** `_cargar_chunks` relee los JSONL en cada consulta. Irrelevante en la CLI, pero costoso al lanzar decenas de preguntas del test set.
- **Cómo:** guardar el diccionario en el objeto la primera vez.

### [~] 5. Limpieza de configuración
- **Hecho (pesos del RRF):** nueva sección `[rrf]` en `embeddings.toml` con `k` y `[rrf.pesos.book|script]` (`bm25`, `denso`). `buscar.py` la lee con `k_rrf_de_config` y `pesos_rrf_de_config`; si falta la sección usa 60 y 1.0. Se quitó a propósito la validación (errata en el nombre de un ranking, peso negativo) para no añadir código de más: un nombre mal escrito se ignora en silencio. El argumento `k_rrf` de `buscar()` sigue mandando sobre el toml. Con los valores por defecto el resultado es idéntico al anterior.
- **Pendiente (`min_df`):** decidido NO implementarlo por ahora; la línea está comentada en el toml con una nota. Si se implementa: descartar del vocabulario los términos con `df < min_df` en `construir_indice` y medir la longitud del chunk (`dl`) sobre lo que queda indexado. Valor sensato: 1, porque con 2 un nombre que aparezca en un solo chunk dejaría de ser buscable. Hay que regenerar el BM25 al cambiarlo.
- **Texto original de la idea:**
- **Qué:** `min_df` está en `[bm25]` pero `embeber_bm25.py` no lo lee; `PESOS_RANKINGS` (pesos del RRF) está fijo en `buscar.py`.
- **Cómo:** leer `min_df` al construir el vocabulario y mover los pesos a una sección `[rrf]` del toml. Objetivo: que cada experimento quede definido en un solo archivo.

---

## Experimentos (necesitan el dev set)

### [ ] 6. Stemming o lematización en BM25
- **Qué:** ahora "give", "gives" y "gave" son tokens distintos. Un stemmer (Porter, p. ej. `nltk` o `snowballstemmer`) los uniría.
- **Cómo:** aplicar el stemmer en `tokenizar` (igual al indexar y consultar), regenerar BM25 y comparar `--modo bm25` con y sin.
- **Riesgo:** los nombres propios y el dialecto de Hagrid podrían deformarse; mirar el vocabulario resultante.

### [ ] 7. Ajustar el peso del reranker
- **Qué:** `peso = 0.05` solo desempata casi-empates (el reranker aporta ~0.0002 de diferencia entre posiciones cercanas).
- **Cómo:** probar 0, 0.05, 0.25, 0.5, 1.0 y `candidatos` 10/20/30; elegir con el dev set, nunca con el test.

### [ ] 8. Ajustar el RRF
- **Qué:** `k=60` y todos los pesos a 1.0 son valores estándar, no medidos.
- **Cómo:** probar k = 10/30/60, y pesos distintos (p. ej. más al denso, o más al libro que al guion en preguntas del libro).

### [ ] 9. Ajustar `k1`, `b` y `candidatos`
- **Qué:** BM25 con `k1=1.5`, `b=0.75` (valores por defecto) y 30 candidatos por ranking.
- **Cómo:** cuadrícula pequeña (k1 1.2-2.0, b 0.5-0.9; candidatos 20/30/50) y medir Recall@k.

### [ ] 10. Comparar modelos de embeddings
- **Qué:** bge-base es una elección razonable, no comparada. Alternativas del plan (B1): all-MiniLM-L6-v2, all-mpnet-base-v2, e5-base-v2 (prefijos `query:`/`passage:`), bge-small.
- **Cómo:** cambiar `modelo` y los prefijos en `[denso]`, borrar y regenerar `*_densos.*`, medir. Ojo: un `.npy` de un modelo con el `.json` de otro da resultados sin sentido sin avisar.

### [ ] 11. Probar otro modelo de reranker
- **Qué:** con la pregunta "What does Hagrid give Harry for his birthday?" el cross-encoder `ms-marco-MiniLM-L6-v2` puntuó la tarta (la respuesta correcta, `hp1:book:ch04:c003`) con -2.37, la peor del bloque, y subió chunks que solo mencionan "Hagrid" y "Harry" (ingredientes de pociones: 5.27). Este modelo está entrenado con preguntas de buscador web, no con novela.
- **Cómo:** probar `BAAI/bge-reranker-base` (o `-large`) cambiando `[rerank] modelo`, o con `--rerank-modelo`. Es más lento. Comparar con y sin rerank en todo el dev set: una sola pregunta no demuestra nada.
- **Si ninguno ayuda:** dejarlo desactivado y documentarlo como resultado negativo en el Diario (también cuenta).

### [ ] 12. Chunks que no nombran al personaje ("the giant", "he")
- **Qué:** el chunk de la tarta dice "Harry looked up at the giant", sin la palabra "Hagrid". Eso perjudica a BM25 y al reranker, que no pueden saber quién es "the giant".
- **Cómo:** (a) ya se antepone el título del capítulo a los chunks; probar a añadir también los personajes presentes en el capítulo o la escena, o un resumen corto de la escena (técnica B5-c/d del plan, *contextual retrieval*); (b) expansión de consulta (HyDE o multi-query, E16 del plan).
- **Dónde afecta más:** sobre todo al **libro**, que narra con pronombres y descripciones ("the giant", "he", "the old man"). En el **guion** es mucho más leve: las intervenciones llevan el nombre delante (`HAGRID: ...`) y los trozos partidos de una intervención lo repiten. Solo puede aparecer en las acciones ("He hands him a book"). Por eso se prioriza el libro y el guion queda como secundario.

  | Solución | Libro | Guion |
  |---|---|---|
  | Añadir personajes del capítulo o la escena al chunk | Donde más ayuda | Ayuda poco |
  | Resumen corto de la escena | Útil | Útil, menos necesario |
  | Ampliar la consulta (HyDE, multi-query) | Sirve | Sirve |

- **Cómo medir:** Recall@k en preguntas que nombran al personaje cuando el chunk no lo hace.
