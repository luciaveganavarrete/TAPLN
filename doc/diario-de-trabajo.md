# Diario de trabajo

Las decisiones y los experimentos del proyecto, por orden cronológico.

Cada entrada dice qué se decidió o se probó, qué alternativas se valoraron (probadas o solo consideradas), de dónde salió la idea, qué resultado dio y con qué nos quedamos. Al final hay una tabla con las alternativas que solo se consideraron.

Las entradas sin fecha exacta llevan **[fecha?]**: hay que completarlas.

---

## Semana 1 (19–25 de octubre): arranque e ingesta

### Plan inicial y entorno

- **Decisión:** se hizo un plan con tablas de opciones por bloque (ingesta, recuperación, generación y evaluación), una lista de experimentos candidatos (E1–E17), hitos y contratos entre fases (I1–I6).
  - Entorno: `uv`, porque fija las versiones en `uv.lock` y funciona igual en todos los ordenadores.
  - El `.gitignore` se creó antes que nada, para no subir los PDFs (tienen copyright).
  - Código como paquete en `src/` con scripts de línea de comandos. Los notebooks de Colab solo llaman a los scripts.
  - Configuración en TOML (`tomllib` viene con Python 3.11).
- **Alternativas:** notebooks primero (poco reproducible) y YAML (una dependencia más).
- **Fuente:** enunciado, diapositivas y una revisión propia de los PDFs.
- **Hallazgos al leer los PDFs:**
  - El guion pierde la sangría en el texto plano y tiene erratas de escaneo (`Dudleyrtosses`, `the^glass`).
  - El dialecto de Hagrid es intencionado y no se puede corregir.
  - Ya se veían diferencias entre el libro y la película (el día de Mr. Dursley y la moto de Sirius no salen en el guion).

### Extracción de los PDFs con coordenadas

- **Decisión:** guardar cada palabra con su posición (`x0`, `top`), no solo el texto plano, usando `pdfplumber`.
- **Alternativas:**
  - `pypdf`: no da coordenadas y habría que usar heurísticas de mayúsculas, con falsos positivos («THUMP! THUMP!»).
  - PyMuPDF: tiene licencia AGPL.
  - `pdftotext -layout`: es una herramienta externa a Python.
  - Docling o `unstructured`: son excesivos.
- **Fuente:** prueba propia sobre los PDFs.
- **Resultado:** la extracción queda separada del procesado, así que cambiar una regla solo obliga a repetir el procesado.
- **Conclusión:** se queda. Es la base de las dos segmentaciones.

### Segmentación del libro en capítulos y párrafos

- **Decisión:** la unidad es el párrafo, con id estable `hp1:book:chNN:pNNN`.
  - Un hueco vertical de más de 22 pt abre un párrafo (el interlineado mide 14–15 pt y el espacio entre párrafos unos 29).
  - El capítulo se reconoce por la cabecera `CHAPTER` en negrita.
- **Alternativas:**
  - Ventanas fijas de tokens: cortan frases.
  - Ventana de oraciones o padre-hijo: más complejas.
  - Cortes semánticos: inestables.
  - Para el número de capítulo, un diccionario `ONE`, `TWO`… Se descartó el 1/11 porque no reconocía `TWENTY-ONE`; ahora se numera por orden de aparición.
- **Fuente:** los umbrales se midieron sobre el PDF.
- **Resultado:** 17 capítulos y 2.957 párrafos. 31 párrafos siguen en la página siguiente.
- **Conclusión:** funciona. Limitación: las cartas, los versos y las listas salen con una línea por párrafo. Se arregló el 3/12.

### Segmentación del guion en escenas

- **Decisión:** la unidad es la escena, con id `hp1:script:scNNN` (el número original).
  - Cada línea se clasifica por su sangría, con rangos medidos y guardados en `ingesta.toml`.
  - La cabecera se reconoce por el formato `12 INT. ... 12`.
  - El texto se reconstruye como `PERSONAJE: (acotación) diálogo`.
- **Alternativas:** ventanas fijas (rompen los turnos de diálogo), grupos de réplicas y escena padre con ventanas hijas (más complejas).
- **Resultado:** 133 escenas, numeradas de la 1 a la 191. Los saltos de numeración también están en el original. El guion termina en `FADE TO BLACK`, así que no está cortado.
- **Conclusión:** funciona. Hay una acotación huérfana en sc71 por un fallo de maquetación del original.

### Diccionario de correcciones y detector de anomalías

- **Decisión:** se hizo un diccionario de 53 correcciones (13 del libro y 40 del guion) y un detector de palabras raras con informe.
  - Las correcciones cubrían compuestos sin guion, palabras pegadas, caracteres sueltos y OCR (`Roh`, `yqur`), además de erratas del guionista (`Elixer`).
  - Cada corrección llevaba un estado (propuesta, aprobada o rechazada) y solo se aplicaban las aprobadas.
  - Se distinguió entre error de OCR y errata original.
- **Alternativas:** corrección automática (SymSpell), descartada porque rompe nombres propios y el dialecto; limpieza con LLM, descartada porque puede reescribir el texto.
- **Resultado:** ninguna corrección llegó a aprobarse.
- **Conclusión:** se retiró la semana siguiente.

---

## Semana 2 (26 de octubre – 1 de noviembre): limpieza y troceado

### Retirada del sistema de correcciones (1/11)

- **Decisión:** se eliminaron el diccionario, el detector, el informe y el código que los aplicaba. El texto se respeta tal como sale del PDF.
- **Alternativa:** dejar el sistema sin usar. Se descartó porque era código muerto.
- **Fuente:** indicación del profesor.
- **Resultado:** menos código y ningún paso manual. Impacto estimado bajo: cada error sale una vez y los embeddings toleran erratas. Puede afectar a una búsqueda léxica exacta.

### Normalización solo de los nombres de personaje (1/11)

- **Decisión:** normalizar solo `meta.characters`:
  - quitar `(O.S.)` y `(V.O.)`;
  - separar los nombres unidos con `/`;
  - quitar la puntuación final;
  - cambiar un 0 pegado a letras por una O.
- **Alternativas:** no tocar nada (`R0N`, `RON.` y `RON` serían tres personajes distintos) o mantener entradas del diccionario (cambiaban el texto).
- **Resultado:** `RON` en 47 escenas, `HAGRID` en 26 y `OLLIVANDER` en 2, sin variantes. `MRS. WEASLEY` conserva su punto. No se corrigen `SCHOOLCOURTYARD` (sc156) ni `DAHN` (sc59), porque no se filtra por esos campos.
- **Conclusión:** es la única corrección que se mantiene. No contradice al profesor porque es un campo de metadatos, no texto.

### Troceado (chunking)

- **Decisión:**
  - Libro: párrafos seguidos hasta unos 300 tokens (máximo 450), sin cruzar capítulos.
  - Guion: una escena por chunk si cabe; si no, se parte entre intervenciones y cada trozo repite la cabecera.
  - Se solapan unos 50 tokens.
- **Alternativas:** los 512–1024 tokens de las diapositivas. Se eligió un tamaño menor porque se esperan preguntas concretas; quedó pendiente compararlo (se hizo en A2).
- **Fuente:** diapositivas y prueba propia.
- **Resultado:** el solape con un tope fijo de palabras dejaba al **64 %** de los chunks sin solape, porque el último párrafo suele ser largo. Se cambió a repetir párrafos completos (unos 50 tokens, con un tope del doble). Se corrigió también un fallo por el que a veces dos chunks seguidos no compartían texto.
- **Conclusión:** se queda. Los tokens se estimaban como palabras × 1,5; más tarde se pasó al tokenizador real del modelo denso.

---

## Semana 3 (2–8 de noviembre): primera búsqueda y modelo denso

### Búsqueda híbrida BM25 + denso con RRF

- **Decisión:** programar la búsqueda con librerías pequeñas.
  - BM25 encuentra nombres propios («Quirrell», «Hedwig») y el denso encuentra paráfrasis («forehead mark» ≈ «scar»).
  - Se combinan con RRF.
  - Hay un índice para el libro y otro para el guion.
- **Alternativas:**
  - Orquestación: LangChain, LlamaIndex, Haystack y FlashRAG. Se descartaron por sus valores por defecto ocultos y porque cuesta defenderlas.
  - Almacén: FAISS, ChromaDB y Qdrant. Se descartaron porque numpy basta para este tamaño.
  - Fusión por suma ponderada: exige normalizar y ajustar pesos.
  - Índice único: mezclar narración y guion distorsiona BM25.
- **Fuente:** diapositivas 25–26 y plan (B0–B3).
- **Conclusión:** se queda. En la fase A se midió que el híbrido gana a cada buscador por separado.

### Modelo denso: de `all-mpnet-base-v2` a `bge-base-en-v1.5`

- **Decisión:** `BAAI/bge-base-en-v1.5`, que admite 512 tokens (los chunks no se recortan) y está entre los mejores en inglés según MTEB.
- **Alternativas consideradas:** `all-MiniLM-L6-v2` (corta a unos 256 tokens), `e5-base-v2`, `bge-m3` y `nomic-embed`.
- **Fuente:** MTEB y la documentación de los modelos.
- **Conclusión:** se queda. La comparación de modelos no se hizo: se esperaba poco efecto y no había tiempo.

### Orden en el código

- **Decisión:** módulos sin importaciones cruzadas. Las utilidades compartidas (lectura de JSONL, lectura de chunks y huella) pasan a `src/comun/`.
- **Motivo:** el indexador denso dependía del módulo BM25 sin necesidad.

---

## Semana 4 (9–15 de noviembre): reranker y contexto en los chunks

### Reranker cross-encoder

- **Decisión:** usar `ms-marco-MiniLM-L6-v2` (va en CPU) y **sumarlo al RRF con poco peso** (0,05), en vez de dejar que sustituya al orden.
- **Alternativas:** no usar reranker, `bge-reranker` (más lento) o un LLM como reranker (caro).
- **Fuente:** diapositiva 29.
- **Resultado:** en la pregunta de los regalos de Hagrid, puntuó la tarta (la respuesta correcta) como la peor del bloque. Está entrenado con búsquedas web, no con novela.
- **Conclusión:** se quedó desactivado hasta poder medirlo. En A4 empató y se quedó fuera.

### Cabecera de capítulo en los chunks del libro (13/11)

- **Decisión:** anteponer `[HP1 - BOOK - Chapter 4: The Keeper of the Keys]` al texto de cada chunk del libro.
- **Motivo:** el libro habla de «he» o «the giant» sin dar el nombre. En el guion no hace falta, porque cada trozo ya empieza por la cabecera de su escena.
- **Alternativas:** un resumen de la escena hecho por un LLM, o *contextual retrieval* completo (diapositiva 27). Se descartaron porque obligan a muchas llamadas; mandar el libro entero por chunk no cabe.
- **Conclusión:** se queda. Más tarde se vio que hacía pasar del máximo a 11 chunks (ver 3/12).

### Script de preprocesado

- `preprocesado.py` ejecuta del PDF a los índices en un solo paso y se para en el primer error.

---

## Semana 5 (16–22 de noviembre): revisión de la búsqueda y primera generación

### Correcciones en la búsqueda

- Se activó el prefijo de consulta que recomienda bge («Represent this sentence for searching relevant passages: »).
- Se quitó `match` de las palabras vacías del guion. Se había puesto por «MATCH CUT», pero borraba «Quidditch match». Comprobado: la consulta sobre el partido devuelve en el puesto 3 un chunk que solo entra por «match». `smash` se dejó.
- **Huella SHA-256** de los chunks en cada índice. Si alguien vuelve a trocear y no reindexa, la búsqueda se para en vez de devolver textos desalineados.
- Los chunks se leen una vez por buscador (caché), para que la evaluación de muchas preguntas sea rápida.
- Los pesos del RRF pasaron al TOML. `min_df` se decidió **no** implementarlo: con 2, un nombre que salga en un solo chunk dejaría de poder buscarse.

### LLM local con Ollama

- **Decisión:** Ollama con Qwen2.5, temperatura 0, caché en disco y `num_ctx` fijo.
- **Alternativas:** Gemini por API (se llegó a preparar), Groq u OpenRouter, o una mezcla local y API. Se descartaron por las claves, las cuotas, la reproducibilidad y el copyright.
- **Fuente:** plan (C0 y C1).

### Primeras pruebas de generación: prompt, chunks por fuente y modelo (23/11)

- **Experimento:** 4 preguntas elegidas a mano. Se variaron el prompt (v1, v2 y v3), los chunks por fuente (3 u 8) y el modelo (Qwen2.5 0,5B, 7B y 14B).
- **Resultados:**

  | Pregunta | Configuración | Respuesta |
  |---|---|---|
  | Regalos de Hagrid (correctos: tarta y lechuza) | 0,5B, v1, k = 3 | Solo la tarta, sin citas |
  | | 7B, v2, k = 3 | Tarta, lechuza y un álbum que no es de cumpleaños |
  | | 7B, v3, k = 8 | Tarta (con cita equivocada), paraguas y lechuza |
  | | **14B, v3, k = 8** | Tarta y lechuza, con citas correctas |
  | Nombre de la lechuza | 7B, k = 3 | Se abstiene: «Hedwig» estaba en el puesto 7 |
  | | 7B, k = 8 | Hedwig |
  | Gato de Hermione (sin respuesta) | todas | Se abstiene (correcto) |
  | Primera aparición de Hagrid | 14B, k = 8 | Incorrecto |

- **Conclusión:**
  - El paraguas desaparece con el 14B y no con el 7B, **con el mismo prompt**: la mejora vino del modelo.
  - Pasar de k = 3 a k = 8 resolvió lo de Hedwig sin romper la abstención. El prompt pasa de unos 2.000 a unos 5.200 tokens.
  - Las preguntas de «primera aparición» fallan porque la búsqueda ordena por parecido, no por orden en la historia.
  - Estas 4 preguntas sirvieron para ajustar, así que no valen como test.

### Citas con frase literal verificada (23/11, descartado)

- **Experimento:** pedir `[chunk_id: "frase"]` y comprobar por código que la frase está en el chunk.
- **Alternativas:** comprobar que los nombres propios aparecen en el chunk citado, usar un modelo NLI, o un LLM juez de fidelidad (este último se dejó para la evaluación).
- **Resultado:** con la pregunta de la lechuza:
  - un **falso positivo**: «Harry runs outside.» es real pero no respalda nada;
  - un **falso negativo**: «That's Hedwig.» se rechazó por el mínimo de 3 palabras;
  - las citas siguieron siendo 3 y la respuesta se alargó.
- **Conclusión:** descartado. Comprobar texto dice que una cita existe, no que sirva. Se queda la comprobación del id, y la fidelidad la mide el juez.

### Atribuir siempre cada dato a su fuente (23/11, descartado)

- **Experimento:** una regla que obliga a decir de qué fuente sale cada dato («In the book: … / In the script: …»).
- **Resultado:** en los regalos de Hagrid, con los 4 pasajes necesarios en el contexto:
  - el 7B dijo «libro: la lechuza; guion: la tarta y un paraguas»;
  - el 14B dijo «solo en el libro: la lechuza; solo en el guion: el paraguas»;
  - los dos inventaron diferencias. Sin la regla, el 14B acertaba.
- **Conclusión:** descartado. El fallo es de razonamiento entre fuentes, no de recuperación. De aquí salió la estrategia `por_fuente`.
- **Observación:** 3 de los 8 chunks del guion eran de la misma escena, por el solape.

---

## Semana 6 (23–29 de noviembre): test set, reformulación y respuesta por fuente

### Primer test set (60 preguntas)

- **Decisión:** escribir las preguntas a mano leyendo el libro y el guion, sin mirar al sistema.
  - Hay 6 tipos (factual-libro, factual-guion, comparativa, paráfrasis, perturbada y no-respondible), repartidos en dev (42) y test (18).
  - La evidencia se guarda como **ids de unidad**, no de chunk, para que no se invalide al cambiar el chunking.
- **Alternativas:**
  - Generar las preguntas con un LLM y filtrarlas: salen demasiado fáciles y favorecen a BM25.
  - Un modelo híbrido.
  - Para la evidencia: ids de chunk (se invalidan), frase ancla, o no tener evidencia y usar solo un juez (entonces no hay Recall@k).
- **Fuente:** plan (D1 y D2). Con 30 preguntas, el IC 95 % de un 70 % de acierto es ±16 puntos.

### Reformulación de la pregunta (opcional)

- **Decisión:** un LLM reescribe la pregunta antes de buscar.
  - Hay una versión conservadora (corrige y aclara) y una expandida (añade palabras clave).
  - La reescritura puede sustituir a la pregunta o añadirse a ella.
  - El LLM que responde recibe siempre la pregunta original.
- **Alternativas:** HyDE y multi-query (E16).
- **Conclusión:** desactivada por defecto. Se midió en A5 y empató.

### Estrategia `por_fuente`

- **Decisión:** una llamada con los pasajes del libro, otra con los del guion y una tercera que escribe la respuesta final con las dos respuestas, sin los pasajes. Así un dato del libro no se puede atribuir a la película.
- **Alternativas:** descomponer la pregunta en subpreguntas con un LLM, o clasificar el tipo de pregunta y usar una estrategia por tipo. Necesitan más llamadas y más trabajo; se dejaron para el futuro.
- **Ajustes:**
  - El ejemplo del prompt de cada fuente tiene dos respuestas, porque con una el modelo volvía a quedarse en el primer regalo.
  - Se añadió un aviso de que solo ve una fuente: sin él, la llamada del guion se abstenía en las comparativas aunque tenía el pasaje.
- **Conclusión:** se mantienen las dos estrategias para compararlas en B1.

---

## Semana 7 (30 de noviembre – 6 de diciembre): ampliación a hp2 y hp3

### Ingesta de hp1 (PDF nuevo), hp2 y hp3 (3/12)

- **Decisión:** el mismo código para los tres títulos. Las diferencias entre PDFs son parámetros de cada `[[fuente]]` de `ingesta.toml`. El PDF del libro de hp1 se cambió por uno de la misma edición que hp2 y hp3.
- **Alternativas:** ramas por título en el código (`if titulo == "hp2"`), descartadas por el requisito de un solo código; dejar los bloques que no son prosa con una unidad por línea, descartado porque se quieren citar enteros.
- **Cambios:**
  - El párrafo se detecta por la sangría (`x0 > 90`) y no por el hueco vertical, porque coincidían al 100 %.
  - El capítulo se detecta con una regex sin negrita, porque hp3 trae `Chapter12` y el *howler* de hp2 está en negrita.
  - Las listas, cartas y versos se juntan por la maquetación (17, 8 y 8 bloques).
  - Se omite `* * *`.
  - Quitar los atributos de fuente de `extract_words` eliminó entre el 80 % y el 90 % de los espacios falsos.
  - En los guiones: margen superior, descarte de las marcas de maquetación, escenas con letra y `(CONT'D)` fuera de `meta.characters`.
- **Resultado:**
  - Libros: 17, 18 y 22 capítulos, con 2.955, 3.186 y 4.172 párrafos.
  - Guiones: 133, 119 y 140 escenas. Todos los saltos de numeración son `OMITTED`.
- **Limitaciones aceptadas:** la lista del capítulo 4 de hp2 queda en unas 11 unidades; hp3 sc117 tiene texto corrupto en el propio PDF; hp1 sc139 tiene un espacio de menos.

### Consecuencias de pasar a tres títulos (3/12)

- **Ids del test set:** 24 ids de libro de hp1 cambiaron. Se migraron 32 ids en 32 preguntas con un script que comprobaba también el texto, porque `testset.py validar` solo mira que el id exista.
- **Filtro por título:** sale de la pregunta.
  - Los alias («second book», «hp2») se quitan de la consulta.
  - Los nombres oficiales se dejan: «What is the Chamber of Secrets?» quedaría vacía.
- **Prompts:** ya no dicen «Philosopher's Stone». No se escribieron los nombres de los títulos, porque no hay pruebas de que ayude.
- **Palabra vacía `cont`** en el guion.
- **Cabecera y máximo:** la cabecera del capítulo se añadía después de empaquetar y 11 chunks pasaban de 450 tokens (hasta 467). Ahora cuenta dentro del máximo: los mayores quedan en 440, 438 y 446, con un 6 % más de chunks. El fallo existía desde el 13/11 y no se vio porque no se había vuelto a trocear.
- **Índices:** libro con 1.634 chunks y guion con 591.

---

## Diciembre: evaluación [fechas?]

### Test set de 200 preguntas [fecha?]

- **Decisión:** ampliar a 200 preguntas (150 dev y 50 test) con hp1, hp2 y hp3 equilibrados.
  - Se añadió el tipo «referencia» (capítulo y escena).
  - Las factuales nombran la obra de tres formas, a tercios (título, ordinal o ninguna), para que el filtro no infle los resultados.
  - Se resolvieron las 4 unidades que eran evidencia en dev y en test a la vez.
- **Motivo:** el test set de 60 solo tenía hp1 y ninguna pregunta nombraba el título.

### Fase A: experimentos de búsqueda [fecha?]

- **Método:** 132 preguntas de dev con evidencia y Recall@8 como métrica principal. Las piezas se añaden de una en una. Las ejecuciones están en `resultados/busqueda/` y las figuras en `figuras/busqueda/`.
- **Resultados y decisiones:**
  - **A1** (modo): el híbrido gana a BM25 y al denso (Recall@8 de 0,769 frente a 0,711 y 0,721; MRR de 0,703 frente a 0,620 y 0,605).
  - **A1b** (peso 2 al denso): empate, se queda el peso 1.
  - **A2** (tamaño de chunk, con el mismo texto por fuente): 200 con k = 12 da 0,767, 300 con k = 8 da 0,769 y 400 con k = 6 da 0,775. Empate, se queda 300.
  - **A3** (filtros): mejora, Recall@8 de 0,811 y MRR de 0,758. Las preguntas de referencia pasan de 0,786 a 1,000.
  - **A4** (rerank):
    - MiniLM con peso 1: empate.
    - MiniLM con peso 1000 (el reranker manda): empeora a 0,786.
    - `bge-reranker-base`: MRR 0,777, también empate.
    - Sin rerank.
  - **A5** (reformulación):
    - Conservadora: casi no cambia nada (128 de 132 consultas iguales).
    - Expandida: 0,796, con 25 posibles fugas de la respuesta en la consulta.
    - Sin reformulación.
- **Comprobaciones:**
  - Las comparativas no recuperan peor que el resto (0,785 frente a 0,769), así que «in the book / film» se deja en la consulta.
  - Toda la fase A se repitió con k = 10 y las decisiones salieron iguales.
- **Conclusión:** híbrido, chunks de 300 y filtros, sin rerank ni reformulación. Está escrito en `recuperacion.toml`.

### Regla de decisión en dev [fecha?]

- **Decisión:** en dev no se calculan p ni IC. Una pieza gana si el neto (mejoran − empeoran) es ≥ 5 y > 1,5·√d, donde d son las preguntas que cambian. El test se usa una sola vez.
- **Alternativas comparadas** con las 14 comparaciones de la fase A, con k = 8 y k = 10:

  | Regla | Veredictos que cambian entre k = 8 y k = 10 |
  |---|---|
  | neto ≥ 5 | 3 |
  | neto ≥ máx(5, √d) | 3 |
  | neto ≥ 7 | 1 |
  | neto ≥ 2·√d (como la prueba de los signos) | 2 |
  | **neto ≥ 5 y > 1,5·√d** | **0** |

- **Motivo:** tras elegir al mejor de muchos brazos, un IC exagera la mejora. Exigir que el IC no incluya el 0 haría ganar casi siempre al brazo más simple por desempate.
- **Conclusión:** la regla se fijó antes de ejecutar la fase B.

### Juez LLM: diseño y primeras rondas de ajuste [fecha?]

- **Decisión:**
  - Juez binario de correctitud (frente a la referencia) y fidelidad (frente a los pasajes **citados**).
  - Las abstenciones y las respuestas sin citas se resuelven con reglas.
  - Se valida contra anotación humana con κ de Cohen, siguiendo una guía de anotación con las mismas reglas que el prompt.
- **Alternativas** (plan D3–D6):
  - Métricas EM/F1 y ROUGE: penalizan las respuestas largas.
  - BERTScore y RAGAs.
  - Rúbrica de 1 a 5, comparación por pares o panel de jueces (cuestan más).
  - Juez del mismo modelo que genera: autopreferencia (Gu et al. 2025).
- **Fuente:** Gu et al. 2025 y Samuylova 2026.
- **Resultado** con 21 respuestas y `gemma3:12b` como juez:
  - Ronda v1: correctitud κ = 0,37 y fidelidad κ = 0,58.
  - Ronda v2: correctitud κ = 0,26 y fidelidad κ = 0,58.
  - En correctitud, el juez es más estricto que la anotadora con los detalles omitidos.
- **Conclusión:** pendiente. Hay que cerrar el prompt y medir una vez sobre la muestra de control.

---

## Alternativas que solo se consideraron

| Bloque | Alternativa | Por qué no se hizo |
|---|---|---|
| Ingesta | Corrector automático (SymSpell), limpieza con LLM | Rompen nombres propios y el dialecto; el LLM puede reescribir el texto |
| Chunking | Ventana de oraciones, padre-hijo (*small-to-big*), cortes semánticos | Más complejos y cambian los ids. *Small-to-big* queda como trabajo futuro |
| Contexto | *Contextual retrieval* con resumen por LLM | Demasiadas llamadas |
| Embeddings | MiniLM, e5, bge-m3, nomic | No había tiempo y se esperaba poco efecto |
| Búsqueda | Stemming en BM25; ajustar `k1`, `b` y la `k` del RRF | Se esperaba poco efecto |
| Búsqueda | Deduplicar chunks solapados o MMR | Trabajo futuro |
| Búsqueda | Filtrar por fuente («in the film» → solo guion) | Un error del filtro no se recupera después |
| Generación | Qwen3-8B | Razona en voz alta y alarga la respuesta |
| Generación | Salida en JSON, plantilla por tipo de pregunta | No hacía falta |
| Comparativas | Descomponer la pregunta, clasificar el tipo, alinear escenas y capítulos | Coste alto |
| Arquitectura | Self-RAG y RAG agéntico | Exigen entrenar (diapositiva 37) |
| Arquitectura | Libro entero en contexto (unos 100k tokens) | No cabe en el contexto del modelo local |
| Evaluación | MLflow o W&B para la trazabilidad | Basta con una carpeta por experimento con su configuración y resultados |
