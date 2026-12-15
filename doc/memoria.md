# Memoria del sistema RAG sobre la saga *Harry Potter*

## 1. Problema y corpus

El proyecto implementa un sistema de **NLP con LLM y RAG** (Retrieval-Augmented Generation) que responde preguntas en inglés sobre la saga de Harry Potter usando exclusivamente fuentes locales: los **libros** y los **guiones de rodaje** de las películas.

**El sistema no está terminado y su alcance no es solo el primer título.** El objetivo final es incorporar **todos los libros y todos los guiones de la saga** (hp1, hp2, hp3…) a un mismo sistema, de forma que se pueda preguntar por cualquier entrega, comparar libro y guion dentro de un título y, más adelante, comparar títulos entre sí. Lo que está implementado y validado ahora mismo es la **primera entrega**, que sirve como caso piloto y prueba de que el diseño escala:

- el **libro** *Harry Potter and the Philosopher's Stone* (hp1), un PDF de 226 páginas con 17 capítulos y 2.957 párrafos;
- el **guion de rodaje** de esa misma película, un PDF de 121 páginas con 133 escenas numeradas de la 1 a la 191 (el original se salta algunos números).

La elección de dos fuentes del mismo relato es lo que da sentido al sistema: permite preguntas factuales sobre una fuente y, sobre todo, **preguntas comparativas libro–guion**. Además, las dos fuentes tienen estructuras muy distintas (prosa narrada frente a escenas con diálogo), lo que obliga a tratarlas por separado en varias fases y justifica muchas decisiones. Esa separación no es un parche para hp1: es el mecanismo que permitirá añadir hp2, hp3… sin rehacer el pipeline.

El corpus completo de la saga seguirá siendo acotado (siete libros y sus guiones, del orden de un millón de palabras), en inglés y con copyright. Por eso se prioriza un pipeline **local, reproducible y barato**, que no dependa de APIs externas ni de grandes infraestructuras, y que pueda crecer título a título sin cambiar de arquitectura.

## 2. Visión general

El sistema es una cadena de pasos, cada uno con una entrada y una salida en disco. Se puede repetir un paso sin rehacer los anteriores si sus entradas no han cambiado.

```
PDFs
  │  (1) extraer.py            texto crudo + coordenadas/fuente/tamaño por palabra
  ▼
datos/crudo/*.pages.jsonl
  │  (2) procesar.py           segmentación en unidades: párrafos (libro) y escenas (guion)
  ▼
datos/procesado/*.jsonl        contrato I1: {unit_id, title, source, chapter|scene, text, meta}
  │  (3) trocear.py            agrupación en chunks indexables
  ▼
datos/chunks/*.jsonl           contrato I2: {chunk_id, source, unit_ids, text, meta}
  │  (4) embeber_bm25.py + embeber_denso.py   dos índices por fuente
  ▼
datos/embeddings/*             vocabulario/vectores BM25 y matrices densas
  │  (5) buscar.py             rankings BM25+denso, fusión RRF y reranking opcional
  ▼
chunks recuperados
  │  (6) responder.py          prompt + LLM local (Ollama) + validación de citas
  ▼
respuesta con citas            contrato I4: {answer, contexts, citations, ...}
```

La configuración vive en cuatro archivos TOML (`src/config/ingesta.toml`, `chunking.toml`, `embeddings.toml`, `generacion.toml`). Se eligió TOML porque `tomllib` está en la biblioteca estándar de Python 3.11 y evita dependencias extra. Las rutas de los TOML son relativas a la raíz del proyecto y los scripts se ejecutan con `python -m` desde ella.

Todo el pipeline está parametrizado por **título**: cada libro o guion nuevo se declara como una fuente más en `ingesta.toml` con su `titulo` (`hp1`, `hp2`…), y las fases siguientes lo recogen con `titulos = [...]`. Por eso el mismo código que hoy procesa hp1 podrá procesar la saga completa sin duplicar módulos ni scripts: solo se añaden fuentes, se ejecuta el pipeline para los títulos nuevos y se regeneran los índices, que son compartidos por tipo de texto (`book` y `script`).

## 3. Paso 1: extracción de los PDFs

**Qué se hace.** `src/ingesta/extraer.py` abre cada PDF con `pdfplumber` y guarda una línea JSON por página con el texto completo y, sobre todo, **cada palabra con su posición (`x0`, `top`), su fuente y su tamaño**.

**Por qué así y no solo con texto plano.** El texto plano pierde la información de maquetación, que en estos documentos es imprescindible:

- en el **guion**, la sangría horizontal distingue cabeceras de escena, acciones, nombres de personaje, acotaciones y diálogos;
- en el **libro**, el nombre de la fuente permite detectar las negritas (cabeceras y títulos de capítulo) y descartar el pie de página, que usa la fuente `Segoe`.

Se descartaron otras alternativas: `pypdf` no da sangría y obligaría a heurísticas frágiles de mayúsculas; PyMuPDF es rápido pero tiene licencia AGPL; `pdftotext -layout` añade una dependencia externa difícil de instalar con `uv`; Docling/unstructured es excesivo porque los PDFs ya tienen texto.

La extracción se separa del procesado: extraer es lento y depende de los PDFs, mientras que segmentar es rápido y se repite cada vez que cambia una regla.

## 4. Paso 2: segmentación en unidades

`src/ingesta/procesar.py` lee el texto crudo y genera unidades con **ids lógicos estables**, que sobreviven a un re-troceado posterior. Esto es clave para que el test set pueda apuntar a la evidencia sin depender de la configuración de chunking.

### 4.1. Libro: párrafos

- Las palabras se agrupan en líneas por su coordenada vertical (`agrupar_lineas`).
- Un hueco vertical mayor de **22 pt** abre un párrafo nuevo (el interlineado normal ronda 14–15 pt y entre párrafos 29 pt). El umbral se midió sobre el PDF.
- Los capítulos se detectan por una línea en negrita `CHAPTER ...`; el título son las líneas en negrita siguientes. El capítulo se numera **por orden de aparición**, no interpretando el número escrito (`ONE`, `TWENTY-ONE`…), porque el diccionario fallaba con números compuestos.
- Si la última línea de una página no acaba en signo de cierre, el párrafo continúa en la página siguiente (31 uniones en hp1).
- Id: `<titulo>:book:ch03:p012` (por ejemplo, `hp1:book:ch03:p012`; el capítulo y el párrafo se reinician en cada libro). El prefijo identifica la entrega, así que los ids de hp1 y hp2 nunca colisionan.

**Por qué párrafos y no ventanas fijas.** El párrafo es la unidad natural del texto narrativo: respeta la estructura, produce citas legibles y evita cortar ideas a mitad. Las ventanas fijas de tokens son más simples pero rompen escenas y frases; el chunking posterior ya agrupa párrafos para llegar a tamaños útiles. Los poemas, cartas y listas salen con una línea por párrafo; como limitación conocida, se compensa agrupando párrafos al trocear.

### 4.2. Guion: escenas

- Cada línea se clasifica por su **sangría (`x0`)** en cabecera, acción, diálogo, acotación, personaje o transición. Los rangos se midieron sobre el PDF y están en `ingesta.toml` (por ejemplo, acción 105–115 pt, diálogo 175–185 pt, personaje 240–260 pt).
- La cabecera se reconoce por su formato `12 INT. ... 12` (el número repetido a ambos lados), lo que evita confundir una acción que empiece por un número.
- Se descartan la portada y los números de página.
- El texto se reconstruye como `PERSONAJE: (acotación) diálogo`, de forma que se entienda sin el layout.
- Metadatos: `heading`, `int_ext`, `location`, `time`, `characters` y `pages`.
- Id: `<titulo>:script:sc045` (por ejemplo, `hp1:script:sc045`). El número de escena es el del guion original y el prefijo de título separa las entregas.

**Por qué escena y no ventana fija.** La escena es la unidad natural del guion y su cabecera (`INT./EXT.`, lugar y momento) aporta contexto gratis. Partir por tokens rompería turnos de diálogo y perdería esa referencia.

### 4.3. Limpieza: deliberadamente mínima

El texto **no se corrige**. Se probó un sistema de 53 correcciones y un detector de anomalías, pero el profesor indicó que se ignorasen las erratas, los errores de OCR y el dialecto de Hagrid. Se retiró todo el sistema. El impacto estimado es bajo: cada error aparece una vez en un corpus grande y los embeddings toleran bien una palabra mal escrita.

La única normalización que se mantiene afecta **solo a `meta.characters`**: se quitan `(O.S.)`/`(V.O.)`, se separan nombres unidos por `/`, se elimina la puntuación final y se corrige un cero leído como O (`R0N` -> `RON`). Es un campo estructural, no texto del documento, y evita que un filtro por personaje falle. El texto de la escena queda intacto.

## 5. Paso 3: chunking

`src/chunking/segmentar.py` contiene la lógica pura y `trocear.py` hace la lectura/escritura. Los tamaños se miden en **tokens estimados** como `palabras × 1,5`; es una aproximación que se sustituirá por el tokenizador real si algún día se necesita precisión.

Parámetros: objetivo ~300 tokens, máximo 450, solape ~50, mínimo de cola 100.

### 5.1. Libro

- Se agrupan **párrafos consecutivos** hasta llegar al objetivo, sin cruzar capítulo.
- **Nunca se corta dentro de un párrafo**, salvo que un solo párrafo supere el máximo; entonces se parte por frases.
- El final de cada chunk (párrafos enteros hasta ~50 tokens, tope 2×) se repite al principio del siguiente.
- La cola de un capítulo que aporte menos de 100 tokens nuevos se pega al chunk anterior si cabe.

**Por qué.** Mantiene la coherencia narrativa y produce chunks citables por capítulo. El solape mitiga que la respuesta quede justo en la frontera. Se eligió repetir **párrafos enteros** y no fragmentos de 50 tokens exactos porque con un tope duro el 64 % de los chunks se quedaba sin solape (el último párrafo suele ser más largo).

### 5.2. Guion

- Una escena que cabe en 450 tokens es **un único chunk** con su texto íntegro.
- Si no cabe, se parte **entre piezas** (acciones o intervenciones completas), nunca por dentro de una.
- Cada trozo **repite la cabecera de la escena**, para no perder lugar y momento.
- Se prefiere cortar justo antes de una acción (cambio de momento) siempre que el chunk conserve al menos el 60 % del objetivo.
- En los cortes se repiten las últimas piezas hasta ~50 tokens; si la última es una intervención larga, se repiten sus últimas frases con el nombre del personaje delante.

Resultado en la primera entrega (hp1): **442 chunks de libro** (mediana 335,5 tokens estimados) y **191 chunks de guion** (mediana 234; 113 escenas enteras y 20 partidas). Al añadir el resto de la saga, el proceso se repite para cada título y los nuevos chunks se suman a los de hp1; el chunking no mezcla títulos, igual que no mezcla capítulos dentro de un libro.

### 5.3. Ids y contexto

- Id de chunk: `<titulo>:book:ch03:c004` o `<titulo>:script:sc045:c001` (por ejemplo, `hp1:book:ch03:c004`). El número de chunk cambia si cambia la configuración, pero los `unit_ids` no. El prefijo de título permite filtrar por entrega sin separar los índices.
- Cada chunk guarda `unit_ids`, `n_tokens`, `overlap_tokens`, `part`/`n_parts`, `context` y metadatos de la escena. Los chunks de todos los títulos se escriben en el mismo `<titulo>_chunks.jsonl` por título y luego se leen juntos por `source`.
- Al libro se le antepone una cabecera estructural (`[HP1 - BOOK - Chapter 4: The Keeper of the Keys]`) dentro del `text`, para que BM25, el denso y el reranker entiendan pronombres y referencias sin llamar a un LLM. En el guion no se duplica porque cada trozo ya empieza por su cabecera.

## 6. Paso 4: índices de recuperación

Se construyen **dos tipos de índice y, dentro de cada tipo, uno por `source`** (`book` y `script`), no uno por título ni uno global. Hoy los índices contienen solo hp1 porque es la única entrega procesada, pero **el objetivo es que `book` contenga los chunks de todos los libros de la saga y `script` los de todos los guiones**. El título va dentro del `chunk_id`, así que se puede filtrar por entrega en la consulta sin crear un índice nuevo por película o libro.

Al añadir hp2, hp3… el procedimiento es siempre el mismo: declarar las fuentes en `ingesta.toml`, ejecutar extracción, procesado y chunking para el título nuevo y **regenerar los dos índices**. Las consecuencias son distintas en cada buscador:

- **BM25**: la `idf` y la longitud media se recalculan sobre todo el corpus de la saga, así que los resultados de hp1 pueden moverse ligeramente al añadir títulos. Es el comportamiento correcto: la importancia de un término debe medirse sobre todo el corpus donde se busca.
- **Denso**: el vector de cada chunk no depende de los demás, así que añadir títulos solo añade filas a la matriz; no altera los vectores existentes.
- **Evaluación**: hay que ampliar el test set para cubrir la saga y volver a medir; no basta con que hp1 siga funcionando.

**Por qué un índice por fuente y no por título.**

- La `idf` de BM25 depende de en cuántos chunks aparece un término. Mezclar novela y guion distorsiona la `idf` de nombres propios como “Harry” o “Hogwarts”, que es precisamente la virtud de BM25.
- La longitud media (`avgdl`) es muy distinta: párrafos narrados frente a escenas con diálogo.
- El guion tiene términos estructurales (`int`, `ext`, `cut`, `fade`, `o.s.`…) que no existen en el libro y se filtran con una stoplist propia.
- Al tener índices separados, se pueden fusionar rankings heterogéneos sin normalizar puntuaciones incompatibles.

### 6.1. BM25 (léxico)

`src/embeddings/embeber_bm25.py` tokeniza el texto en minúsculas, con tokens de letras/dígitos y **partiendo por el apóstrofo** (`didn't` -> `didn` + `t`; los restos se eliminan con stopwords). Se usa la variante de IDF de Lucene, siempre positiva:

```
idf(t) = log(1 + (N - df(t) + 0,5) / (df(t) + 0,5))
peso(t,d) = idf(t) · f(t,d)·(k1+1) / (f(t,d) + k1·(1 - b + b·dl/avgdl))
```

con `k1 = 1,5` y `b = 0,75`. Se guarda un vocabulario ordenado y, por chunk, los índices y pesos de sus términos. La consulta se convierte en un vector disperso de peso 1 y se compara por producto escalar con búsqueda binaria.

**Por qué BM25.** Acierta con nombres propios y términos raros (“Quirrell”, “forehead”), donde el denso puede fallar. Es la línea base léxica clásica y barata.

### 6.2. Embeddings densos (semánticos)

`src/embeddings/embeber_denso.py` usa `BAAI/bge-base-en-v1.5` (768 dimensiones, hasta 512 tokens). Los vectores se normalizan en L2, de modo que la similitud coseno es un simple producto escalar. Las consultas llevan el prefijo recomendado por el modelo (`Represent this sentence for searching relevant passages: `); los chunks, no.

**Por qué denso.** Acierta con sinónimos y paráfrasis (“mark on his head” ~ “scar”), donde BM25 no llega. Los dos buscadores son complementarios, no pasos del mismo método.

Se avisa si algún texto supera el máximo del tokenizador real, para no truncar chunks en silencio. Si se cambia de modelo o de prefijo hay que borrar y regenerar los `.npy`/`.json`.

### 6.3. Coherencia entre chunks e índices

Cada índice guarda una **huella SHA-256** de los ids y textos de los chunks. Al cargar, `buscar.py` la recalcula y aborta si no coincide: así no se devuelven resultados desalineados si se re-troceó y no se regeneraron los índices.

## 7. Paso 5: búsqueda híbrida

`src/embeddings/buscar.py` lanza una consulta contra hasta **cuatro rankings**:

1. BM25 `book`
2. BM25 `script`
3. denso `book`
4. denso `script`

y los fusiona con **Reciprocal Rank Fusion (RRF)**:

```
score_RRF(chunk) = Σ_rankings  peso(ranking) / (k + posición)
```

con `k = 60` por defecto (suaviza la ventaja del primer puesto).

**Por qué RRF y no sumar puntuaciones.** Las puntuaciones de BM25 (sin tope) y del coseno (−1 a 1) no son comparables. Normalizar y sumar con pesos obliga a ajustar pesos y depende de los extremos de cada consulta. RRF solo usa la **posición**: un chunk alto en varios rankings sube; uno que solo destaca en uno queda más abajo. El RRF admite pesos por ranking en `embeddings.toml`, pero por defecto todos valen 1.

Opciones útiles:

- `--modo {hibrido,bm25,denso}` para comparar buscadores;
- `--source {book,script,ambos}` y `--titulo hp1`, que filtran **antes** de rankear para no gastar candidatos;
- `--candidatos N`, chunks que aporta cada ranking antes de fusionar;
- `--rerank`, que aplica un **cross-encoder** (`cross-encoder/ms-marco-MiniLM-L6-v2`) sobre los mejores chunks.

El reranker no sustituye al RRF: se suma como una opinión ponderada:

```
score_final = score_RRF + peso / (k + posición_rerank)
```

Con `peso = 0,05` solo desempata e inclina; no puede hundir un chunk con mucho consenso. Se eligió un cross-encoder pequeño y no un LLM porque lee consulta y chunk juntos y es viable en CPU.

La salida muestra tres bloques: `[book]`, `[script]` y `[global]`. Los dos primeros sirven para depurar y evaluar; el global es la fusión de los cuatro rankings. Cada resultado conserva `rank_bm25` y `rank_denso` para ver de dónde viene.

## 8. Paso 6: generación y citas

`src/generacion/responder.py` implementa el flujo completo:

1. (Opcional, apagado por defecto) un LLM **reformula la pregunta** antes de buscar (experimento E16).
2. `BuscadorHibrido` recupera chunks por separado para **cada tipo de fuente**: todos los libros por un lado y todos los guiones por otro (hoy solo hay hp1 en cada índice).
3. Se toman los `por_source` mejores de **cada tipo de fuente** (8 por defecto), no del bloque global. Así el LLM siempre ve la novela y el guion y puede responder comparativas; con la fusión global una sola fuente podría copar el contexto. En la saga completa, cuando haya varios títulos, este top-k por fuente podrá mezclar entregas; el `chunk_id` ya permite filtrar por título, y esa será la vía para preguntar por un título concreto o para evitar que hp7 desplace a hp1 sin querer.
4. `prompt.py` monta el mensaje; `llm.py` llama a **Ollama** (modelo `qwen2.5:14b` por defecto).
5. Se validan las citas.

El prompt impone reglas estrictas: usar **solo** el contexto, citar cada afirmación con el `[chunk_id]`, incluir todas las respuestas que el texto presente explícitamente, abstenerse con una frase fija si no está la respuesta y responder en dos partes solo si la pregunta compara libro y guion. Hoy la comparación prevista es libro–guion de un mismo título; las comparaciones **entre títulos de la saga** son una extensión natural del mismo esquema, pero requieren ampliar las reglas del prompt y el test set.

El LLM es **local** (Ollama), sin claves ni cuotas, por la política de datos y el copyright. `llm.py` añade caché en disco por combinación modelo+parámetros+prompt, reintentos con espera exponencial y fija `num_ctx` (8192) para que Ollama no recorte el prompt en silencio. Temperatura 0 para reproducibilidad.

La verificación de citas comprueba que el id citado estuviera realmente en el contexto; si no, se marca como **cita inventada**. También se marca la abstención. Se probó una verificación más estricta (frase literal por cita) y se descartó: confundía citas reales irrelevantes con falsos positivos y no reducía el exceso de citas.

**Reformulación opcional.** La capa E16 reescribe la pregunta antes de buscar. Tiene dos variantes (conservadora, que solo corrige y aclara; expandida, que añade palabras clave) y dos formas de combinarla con la original (reemplazar o concatenar). Está **apagada por defecto**: el sistema sin ella es el baseline. Se compara con `--comparar` y con `comparar_reformulacion.py`.

## 9. Evaluación

El test set actual, `evaluacion/testset/testset.jsonl`, evalúa **solo hp1**: tiene **60 preguntas** (42 en `dev`, 18 en `test`) y seis tipos: `factual-libro` (25), `factual-guion` (11), `comparativa` (3), `parafrasis` (6), `perturbada` (6) y `no-respondible` (9). Es la base de la evaluación, no el test set final de la práctica: **al incorporar el resto de la saga habrá que añadir preguntas de cada título** (factuales de libro, factuales de guion, comparativas libro–guion y no respondibles), mantener la proporción `dev`/`test` y volver a validar las evidencias.

Cada pregunta guarda:

- `qid`, `question`, `type`, `split`;
- `reference_answer`;
- `gold_evidence`, una lista de **ids de unidad** (`hp1:book:ch06:p002`, `hp1:script:sc057`), no de chunk. Esto es deliberado: los ids de unidad son estables y no se invalidan al cambiar el chunking.

`src/evaluacion/testset.py` ayuda a construir el test set (`buscar` localiza la unidad por palabras clave) y a validarlo (campos, splits, evidencias existentes, qids repetidos, preguntas casi copiadas de la evidencia, tamaño mínimo).

`src/evaluacion/comparar_reformulacion.py` mide:

- recuperación: **Hit@k, Recall@k y MRR** sobre las unidades de evidencia, mirando el ranking de cada fuente por separado (que es lo que ve el generador);
- generación (opcional, con Ollama): F1 y recall de tokens, si cita la evidencia y cuánto se abstiene;
- comparación pareada: diferencia por pregunta y cuántas mejoran/empeoran/empatan. En `dev` se decide solo con eso y con un margen fijado antes de mirar, sin p ni intervalos: se comparan muchas configuraciones con las mismas preguntas y se elige la mejor, así que un intervalo calculado después exageraría la mejora. El intervalo de confianza al 95 % (bootstrap pareado) y la p (prueba de aleatorización pareada) solo se calculan en `test`, que se mide una sola vez con la configuración ya elegida.

Las reglas son: dos tercios en `dev`, un tercio en `test`; el test no se toca hasta el final y se guarda su hash; no se eligen preguntas mirando los resultados del sistema. Con 30 preguntas el intervalo de confianza de una proporción ronda ±16 puntos, así que las cifras se leen con el tamaño de muestra delante.

## 10. Cómo se combina todo

La clave es que **cada fase tiene un contrato claro** y se comunica por archivos:

- **I1** (`datos/procesado/`): unidades con `{unit_id, title, source, chapter|scene, text, meta}`.
- **I2** (`datos/chunks/`): chunks con `{chunk_id, source, unit_ids, text, meta}`.
- **I3**: `retrieve(query, k, filtros) -> [{chunk_id, score}]`.
- **I4**: `answer(question, config) -> {answer, contexts, citations}`.
- **I5** (`testset.jsonl`): `{qid, question, type, split, reference_answer, gold_evidence}`.
- **I6** (`resultados/<exp>/`): `config.toml`, `predictions.jsonl`, `metrics.json`.

**Cómo se añade un título de la saga.** El diseño ya está preparado para ello; no hay que reescribir código:

1. Colocar el PDF del libro en `datos/libros/` y el del guion en `datos/guiones/`.
2. Añadir una entrada `[[fuente]]` en `src/config/ingesta.toml` por cada tipo (`book` y `script`) con su `titulo` (`hp2`, `hp3`…), su PDF y sus parámetros de segmentación.
3. Añadir el título a `titulos = [...]` en `chunking.toml` y `embeddings.toml`.
4. Ejecutar extracción, procesado y chunking para ese título (o todos con `preprocesado.py`).
5. Regenerar los índices BM25 y densos: al ser índices por `source`, se reindexan conjuntamente los chunks de todos los títulos.
6. Ampliar el test set y evaluar de nuevo, comprobando que las métricas de hp1 no se degradan.

La ejecución completa del preprocesado es:

```bash
python preprocesado.py
# o, paso a paso:
uv run python -m ingesta.extraer
uv run python -m ingesta.procesar --config src/config/ingesta.toml
uv run python -m chunking.trocear --config src/config/chunking.toml
python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
```

Y una consulta completa:

```bash
uv run python src/generacion/preguntar.py "What does Hagrid give Harry for his birthday?"
```

El flujo real de una pregunta es: **reformulación opcional -> cuatro rankings -> RRF -> selección de los mejores de cada fuente -> prompt con cabeceras y citas -> LLM local -> respuesta con citas válidas e inventadas separadas**. Con la saga cargada, `--titulo hp2` restringe la búsqueda a una entrega filtrando por el prefijo del `chunk_id`; sin filtro se busca en toda la saga, que es el comportamiento deseado para preguntas globales.

Los cuatro rankings son siempre dos por tipo de fuente (`book` y `script`), no dos por título. Añadir un libro o un guion **no añade rankings**: añade chunks a un índice existente. Eso mantiene el coste y la lógica de fusión constantes aunque la saga crezca.

## 11. Decisiones clave y su porqué

| Decisión | Elección | Motivo |
|---|---|---|
| Extracción | `pdfplumber` con coordenadas | La sangría del guion y las negritas/pies del libro no se pueden recuperar del texto plano |
| Limpieza | Mínima; solo metadatos de personajes | Indicación del profesor; el ruido es escaso y los embeddings lo toleran |
| Unidad del libro | Párrafo | Unidad natural y citable; no corta ideas |
| Unidad del guion | Escena | Unidad natural y su cabecera da contexto |
| Chunking | Párrafos/escenas agrupados hasta ~300 tokens, máx. 450, solape ~50 | Equilibrio entre contexto y precisión para preguntas factuales; se comparará en E2/E3 |
| Ids | Lógicos y estables por unidad | El test set no se invalida al re-trocear |
| Índices | Uno por `source`, no por título | `idf` y `avgdl` homogéneos y stoplists propias; añadir títulos no crea índices nuevos |
| Recuperación | BM25 + denso fusionados con RRF | Se complementan y RRF evita normalizar puntuaciones incompatibles |
| Reranking | Cross-encoder pequeño sumado al RRF con peso 0,05 | Mejora el desempate sin sustituir al consenso; viable en CPU |
| Generación | Ollama local, temperatura 0, caché | Sin claves, sin cuotas, reproducible y sin enviar copyright fuera |
| Contexto | Top-k por fuente, no global | Garantiza que el LLM vea libro y guion en comparativas |
| Evaluación | Test set con evidencia por unidad + métricas automáticas | Permite medir recuperación sin depender del chunking |
| Alcance | hp1 como primer caso; pipeline parametrizado por `titulo` | El objetivo es incorporar todos los libros y guiones de la saga sin rehacer la arquitectura |

## 12. Estado, limitaciones y siguientes pasos

**Estado actual.** Lo implementado y funcionando cubre ingesta, segmentación, chunking, índices BM25 y densos, búsqueda híbrida, reranking opcional, generación con LLM local, validación de citas, reformulación opcional y una base de evaluación. Todo ello está probado sobre **hp1** (libro y guion), que es el primer caso del proyecto.

**Objetivo pendiente.** El sistema **no está terminado**: el objetivo es incorporar **todos los libros y todos los guiones de la saga**. El diseño ya lo permite (ids con prefijo de título, configuración por fuente, índices por `source` y filtro `--titulo`), pero quedan tareas concretas:

- añadir los PDFs y las entradas `[[fuente]]` de los títulos restantes en `ingesta.toml`;
- ejecutar extracción, procesado y chunking para cada título y revisar sus estadísticas (capítulos, escenas, saltos de numeración, uniones entre páginas);
- regenerar los índices BM25 y densos con la saga completa y comprobar que no se truncan chunks;
- ampliar el test set con preguntas de todos los títulos y de comparación entre títulos, y volver a evaluar;
- decidir si el top-k por fuente debe filtrarse por título o repartirse entre entregas para que un título largo no ahogue a los demás.

**Limitaciones conocidas de lo ya construido:**

- La evaluación actual (60 preguntas) cubre solo hp1; todavía no mide la saga completa.
- El texto conserva erratas y errores de OCR; afectan sobre todo a búsquedas léxicas exactas.
- Las preguntas temporales (“primera aparición”, “última vez”) fallan porque la búsqueda ordena por parecido, no por orden narrativo.
- El solape puede introducir chunks casi duplicados en el top-k.
- Los chunks largos diluyen la frase que responde; una solución “small-to-big” está pendiente.
- El reranker genérico rinde regular con prosa narrativa; hay que decidirlo con el dev set.
- La reformulación E16 está en fase experimental y sus resultados no son concluyentes con pocas preguntas.
- El test set (60 preguntas) es pequeño para diferencias finas; conviene ampliarlo y validar el juez LLM a mano.

Los experimentos pendientes (tamaño de chunk, modelos de embeddings, pesos del RRF, reranker, reformulación, robustez) están en `doc/plan.md` y `doc/a-futuro.md`, y cada resultado debe registrarse en `doc/diario.md`.
