# Memoria (a trozos) y pendientes

Dos partes:

1. **Pendiente hasta la entrega** (viernes 18/12/2026, 23:55).
2. **Material para la memoria**, ordenado por secciones. Son datos y motivos, no texto redactado.

El cómo funciona cada pieza ya está en el código y en el README. Aquí solo queda lo que hace falta para escribir: qué se decidió, por qué y con qué cifras. El detalle de la evaluación (reglas, plan de experimentos y test set) está en `src/evaluacion/experimentos.md`. Las reglas para anotar a mano las respuestas del juez están en `src/evaluacion/guia-anotacion.md`.

---

# Parte 1. Pendiente

## 1.1 Experimentos

- [ ] **B0**: elegir `por_source` (8 o 10) con el juez y escribirlo en `[contexto] por_source` de `generacion.toml`. Con k = 10 hay que subir `num_ctx` (`generacion_k10.toml`, pendiente de ejecutar).
- [ ] **B1**: `una_llamada` frente a `por_fuente`. Mirar sobre todo las comparativas, y que `por_fuente` no empeore las preguntas de una sola fuente.
- [ ] **B2**: tamaño del modelo. La opción preferida es 14b frente a 32b, que necesita una GPU de 24 GB o más. La alternativa es 7b frente a 14b, que cabe en una T4. Se decide según la GPU disponible.
- [ ] **Fase C**: una sola pasada sobre `test` con la configuración final (`--split test --confirmo-test`), con IC 95 % y p.
- [ ] Opcional, si hay tiempo: E1 (control sin RAG, con el mismo LLM y sin pasajes). Es el control que pide el plan para el riesgo de que el LLM ya se sepa Harry Potter.

## 1.2 Juez (validación)

- Las rondas de ajuste se hicieron con 21 respuestas anotadas a mano (`resultados/juez/acuerdo_ajuste_v1.md` y `_v2.md`). El juez fue `gemma3:12b`, de otra familia que el generador, para evitar la autopreferencia (Gu et al. 2025).

  | Ronda | Correctitud | Fidelidad |
  |---|---|---|
  | v1 | acuerdo 0,67, κ 0,37 | acuerdo 0,86, κ 0,58 |
  | v2 | acuerdo 0,62, κ 0,26 | acuerdo 0,86, κ 0,58 |

- En v2, casi todos los desacuerdos de correctitud son el juez marcando «incorrecta» por omitir un detalle que la anotadora no consideró esencial. Es más estricto que la guía.
- [ ] Decidir el prompt de correctitud (v1 o un v3) **antes** de mirar la muestra de control.
- [ ] Anotar la muestra de control (`resultados/juez/validacion/muestra_control.txt`, 19 preguntas) y medir el acuerdo una sola vez. Esa es la cifra de validación que va a la memoria.
- [ ] Fijar el modelo juez en `juez.toml`. Ahora tiene `modelo = ""`, que significa el mismo modelo que genera. Si se queda así, apuntarlo como limitación.

## 1.3 Test set

- [ ] Perturbadas con evidencia solo del libro que también se responden en el guion. En la fase B, una cita correcta del guion contaría como fallo.
- [ ] t039 (¿se nombra al Barón Sanguinario?) y d068 (libro y guion dicen casi lo mismo).
- [ ] Aviso de `testset.py validar`: d077 sale «casi copiada» de su evidencia.

## 1.4 Código

- [ ] `tests/test_segmentar.py` importa `crear_contador` de `chunking.segmentar`, pero ahora está en `trocear.py` y recibe el nombre del modelo.
- [ ] `tests/test_metricas.py` importa `prueba_signos`, que ya no existe en `metricas.py`.
- [ ] `pyproject.toml`: falta `evaluacion` en `module-name`.
- [ ] README: quitar «palabras × 1,5» (ahora se usa el tokenizador real), la mención a `colab_evaluacion.ipynb` y la lista de tests, que solo nombra uno.
- [ ] `embeber_denso.py`: su docstring también habla de «palabras × 1,5».
- [ ] `libro.py`: quitar el comentario «OJO!!!!».
- [ ] Revisar las citas si la fidelidad del juez sale baja.
- [ ] Notebooks (los gestiona el compañero): citan `doc/guia-anotacion.md`, que ahora está en `src/evaluacion/guia-anotacion.md`.

## 1.5 Entrega (checklist del enunciado)

| Id | Requisito | Estado |
|---|---|---|
| R1 | `.zip` con `src/` y `doc/` | Pendiente. Sin `datos/` (copyright). Probarlo en un entorno limpio. |
| R2 | Sistema con LLM + RAG y evaluación automática con conjunto de test | Hecho, salvo las fases B y C |
| R3 | Memoria de 20 páginas como máximo, sin contar portada, índices, bibliografía ni apéndices, en Word/OpenOffice/PDF | Pendiente. Ojo: la tabla de terceros, el manual y el Diario **sí cuentan** |
| R4 | Portada: nombres, login, mail, portavoz | Pendiente |
| R5 | Arquitectura por módulos: función, interacciones, entradas y salidas | Material en la parte 2 |
| R6 | Tabla de terceros: URL, un párrafo y licencia | Borrador en 2.11 |
| R7 | Manual de instalación y uso | Partir del README |
| R8 | Diario de Trabajo: decisiones, técnicas probadas o solo consideradas, fuente de la idea y si funcionó | `doc/diario-de-trabajo.md` (muy valorado) |
| R9 | Bibliografía | Borrador en 2.12 |
| R10 | Defensa el día del examen | Preparar preguntas |
| R13 | Aclarar que «película» significa guion de rodaje, no la película estrenada | Ponerlo en la introducción |
| R14 | Preguntar al profesor si el Diario puede ir como apéndice | Pendiente |

Criterios de evaluación: investigación previa, comprensión, iniciativa probando alternativas, resultados, claridad y **cooperación**. Hay que dejar constancia del reparto de trabajo.

---

# Parte 2. Material para la memoria

## 2.1 Introducción

- Sistema que responde preguntas en inglés sobre los tres primeros títulos de Harry Potter usando solo fuentes locales: los libros y los **guiones de rodaje**. El guion de rodaje no es la película estrenada (R13).
- Se eligieron dos versiones de la misma historia para poder hacer **preguntas comparativas**. Estas preguntas comprueban además que el sistema recupera y combina las dos fuentes.
- Todo el desarrollo se hizo primero con hp1, porque cada prueba era más rápida, y después se amplió a hp2 y hp3. El código está pensado para varios títulos desde el principio: el título va en cada id.

**Corpus**

| Título | Libro | Guion |
|---|---|---|
| hp1 | *Sorcerer's Stone*: 17 capítulos, 2.955 párrafos, 468 chunks | 133 escenas (numeradas de 1 a 191), 191 chunks |
| hp2 | *Chamber of Secrets*: 18 capítulos, 3.186 párrafos, 513 chunks | 119 escenas, 192 chunks |
| hp3 | *Prisoner of Azkaban*: 22 capítulos, 4.172 párrafos, 653 chunks | 140 escenas, 208 chunks |

- Índices: libro con 1.634 chunks y 10.787 términos; guion con 591 chunks y 6.785 términos.
- Los saltos de numeración de las escenas son escenas marcadas como `OMITTED` en el original. No se ha perdido texto.

**Principios de diseño** (explican muchas decisiones concretas)

1. Todo en local y sin claves: el texto tiene copyright y no sale a servicios externos.
2. Reproducible: configuración en TOML, LLM con temperatura 0 y caché de respuestas.
3. Fases separadas que se comunican por archivos: se puede repetir una fase sin repetir las anteriores, que son más lentas.
4. El mismo código para todos los títulos: las diferencias entre PDFs son parámetros de `ingesta.toml`, nunca `if titulo == "hp2"`.
5. Ids estables por unidad (`hp1:book:ch03:p012`, `hp1:script:sc045`). El test set apunta a ellos y sigue valiendo aunque cambie el chunking.
6. Si algo no cuadra (falta un parámetro, un índice no corresponde a los chunks…), el programa se para con un mensaje claro en vez de seguir con un valor por defecto.

## 2.2 Arquitectura (R5)

```
PREPARACIÓN (una vez)
PDFs ─(1) extraer ─► palabras con coordenadas por página
     ─(2) procesar ─► unidades: párrafos (libro) y escenas (guion)       [I1]
     ─(3) trocear ──► chunks                                               [I2]
     ─(4) embeber_bm25 + embeber_denso ─► un índice BM25 y uno denso por fuente

CON CADA PREGUNTA
pregunta ─(5) BuscadorHibrido ─► chunks del libro y del guion por separado [I3]
           filtros · BM25 + denso · RRF · (rerank) · (reformulación)
         ─(6) Respondedor ─► respuesta con citas                           [I4]
           prompt · LLM local (Ollama) · revisión de citas
EVALUACIÓN
         ─(7) evaluar_recuperacion / comparar / figuras (búsqueda) · juez (respuestas)
```

| Fase | Paquete | Entrada | Salida |
|---|---|---|---|
| 1. Extracción | `ingesta/extraer.py` | PDFs | Palabras con `x0` y `top` por página |
| 2. Segmentación | `ingesta/procesar.py`, `libro.py`, `guion.py` | Páginas | Unidades y estadísticas |
| 3. Troceado | `chunking/trocear.py`, `segmentar.py` | Unidades | Chunks y estadísticas |
| 4. Indexado | `embeddings/embeber_bm25.py`, `embeber_denso.py` | Chunks | Índices por fuente |
| 5. Búsqueda | `busqueda/` | Pregunta e índices | Chunks ordenados por fuente |
| 6. Generación | `generacion/` | Pregunta y chunks | Respuesta, citas y metadatos |
| 7. Evaluación | `evaluacion/` | Test set y respuestas | Métricas, juicios y figuras |
| Común | `comun/` (archivos, chunks, cliente LLM) | | |

**Contratos entre fases** (mientras se respeten, se puede reescribir una fase sin tocar las demás)

| Contrato | Entre | Campos |
|---|---|---|
| I1 | segmentación → troceado | `unit_id, title, source, chapter/scene, text, meta` |
| I2 | troceado → indexado y búsqueda | `chunk_id, source, unit_ids, text, meta` |
| I3 | búsqueda → generación | `{fuente: [{chunk_id, text, score, rank_bm25, rank_denso…}]}` |
| I4 | salida del sistema | `question, answer, contexts, citations, invented_citations, abstained…` |
| I5 | test set | `qid, question, type, split, reference_answer, gold_evidence` |

**Configuración**: cuatro TOML (`ingesta`, `chunking`, `recuperacion` y `generacion`) más `juez.toml`. Se eligió TOML porque Python 3.11 trae `tomllib` y no añade dependencias. `recuperacion.toml` separa los parámetros que obligan a reindexar (bloque INDEXADO) de los que solo afectan a la búsqueda (bloque BÚSQUEDA).

## 2.3 Fase 1: extracción

- Se guarda cada palabra con su posición, no solo el texto plano, porque la maquetación es información. En el guion, la sangría es lo único que distingue la cabecera, la acción, el personaje, la acotación y el diálogo. En el libro, la sangría marca dónde empieza un párrafo y el texto centrado marca membretes y versos.
- **pdfplumber 0.11.10** porque da las coordenadas de cada palabra. Descartados:
  - `pypdf`: no da sangría y habría que adivinar la estructura por las mayúsculas.
  - PyMuPDF: tiene licencia AGPL.
  - `pdftotext -layout`: es una herramienta externa a Python.
  - Docling y `unstructured`: son excesivos para PDFs que ya traen texto.
- La extracción (lenta, solo depende del PDF) se separa de la segmentación (rápida, cambia a menudo).
- Hallazgo: al pedir los atributos de fuente (`fontname`, `size`), pdfplumber parte las palabras donde cambia la fuente y mete espacios falsos. Al quitarlos desapareció entre el 80 % y el 90 % de esos espacios.

## 2.4 Fase 2: segmentación

**Libro: el párrafo como unidad.** Es la unidad natural de un texto narrado, no corta ideas y da citas legibles. Las ventanas fijas cortan frases.

- El capítulo se detecta con la regex `CHAPTER\s*\d+`, porque hp3 trae `Chapter12`. No se exige negrita, porque el *howler* de hp2 está en negrita y no es una cabecera.
- Los capítulos se numeran por orden de aparición. Una primera versión traducía `ONE`, `TWO`… con un diccionario y fallaba con `TWENTY-ONE`.
- Un párrafo nuevo se detecta por la sangría (`x0 > 90`; el texto normal empieza en 72 pt y la primera línea del párrafo en 94,5 pt). Antes se usaba un hueco vertical de más de 22 pt, pero con el PDF nuevo los dos criterios coincidían al 100 %.
- Listas, cartas, versos y carteles se juntan en una sola unidad, reconocida por la maquetación. Así se pueden citar enteros: una línea suelta no sirve como evidencia. Se juntaron 17, 8 y 8 bloques en hp1, hp2 y hp3.
- El separador `* * *` se omite y se cuenta en las estadísticas.
- El PDF del libro de hp1 se cambió por uno de la misma edición (estadounidense) que hp2 y hp3. El PDF viejo no tenía sangría y unía diálogos.

**Guion: la escena como unidad.** Es la unidad natural del guion, y su cabecera ya da el lugar y el momento.

- Cada línea se clasifica por su sangría, con rangos medidos en cada PDF. hp1 tiene una maquetación y hp2 y hp3 comparten otra (Courier 12). Ejemplo de hp1: acción 105–115 pt, diálogo 175–185 pt, personaje 240–260 pt.
- La cabecera se reconoce por su formato `12 INT. ... 12`, con el número a los dos lados. Así no se confunde con una acción que empiece por un número. Se admiten escenas con letra (`45A`).
- Se descartan las marcas de maquetación (`(CONTINUED)`, `(MORE)`, `OMITTED`…) y el margen superior (número de página).
- El texto se reconstruye como `PERSONAJE: (acotación) diálogo`, para que se entienda sin la maquetación.
- Comprobaciones: el último elemento es `FADE TO BLACK` o `THE END`, así que el guion no está cortado. Todos los saltos de numeración son escenas `OMITTED`.

**No se corrige el texto.**

- Primero se construyó un diccionario de 53 correcciones (OCR y erratas del original) y un detector de anomalías.
- El profesor indicó que se ignorasen las erratas, el OCR y el dialecto, y se quitó todo.
- Impacto bajo: cada error aparece pocas veces y los embeddings toleran una palabra mal escrita. Solo afecta a una búsqueda léxica exacta de esa palabra.
- La única normalización está en `meta.characters`, no en el texto: `R0N`→`RON`, `HAGRID.`→`HAGRID`, y se quitan `(O.S.)`, `(V.O.)` y `(CONT'D)`. Sin ella, un filtro por personaje fallaría. Es un campo de metadatos, así que no contradice al profesor.

**Limitaciones conocidas**

- Lista del capítulo 4 de hp2 partida en unas 11 unidades.
- Texto corrupto en el propio PDF en hp3 sc117.
- Una acotación huérfana en hp1 sc71.
- Un espacio de menos en hp1 sc139.
- Erratas del guion que afectan a BM25 («eally goodbye», «Hagrid hods»).

**Experimentos.** Ninguno. Candidatos que solo se consideraron: con y sin limpieza (E14) y con y sin juntar bloques.

## 2.5 Fase 3: troceado

- Objetivo de 300 tokens, máximo 450, solape de unos 50 y mínimo de cola 100. Es menos que los 512–1024 de las diapositivas, porque se esperan sobre todo preguntas factuales. Se comparó en A2 (ver 2.9).
- Los tokens se cuentan con el **tokenizador real** de `bge-base-en-v1.5`. Al principio se estimaban como palabras × 1,5.
- Un chunk nunca mezcla capítulos ni escenas, y no se corta un párrafo ni una intervención salvo que pasen del máximo.
- **Solape con piezas enteras**: con un tope estricto de 50 tokens, el 64 % de los chunks del libro se quedaba sin solape, porque el último párrafo suele ser largo.
- **Guion**:
  - Una escena que cabe es un solo chunk (el caso habitual).
  - Si no cabe, cada trozo repite la cabecera de la escena.
  - Se prefiere cortar antes de una acción (cambio de momento) si el trozo conserva al menos el 60 % del objetivo.
  - El solape conserva el nombre del personaje que habla.
- **Cabecera del libro** `[HP1 - BOOK - Chapter 4: The Keeper of the Keys]`. Da contexto a «he» o «the giant» sin llamar a un LLM. Al ampliar a tres títulos se vio que se añadía después de empaquetar y que 11 chunks pasaban del máximo (hasta 467 tokens). Ahora cuenta dentro del máximo: los mayores quedan en 440, 438 y 446, con un 6 % más de chunks.
- Descartado por ahora: añadir a cada chunk un resumen del capítulo o la escena hecho con un LLM (*contextual retrieval*, B5-c/d). Obliga a hacer muchas llamadas.

## 2.6 Fase 4: indexado

- **Dos buscadores complementarios**:
  - BM25 encuentra coincidencias de palabras y va bien con nombres propios («Quirrell», «Hedwig»).
  - El denso encuentra paráfrasis («mark on his head» ≈ «scar»).
- **Un índice por fuente** (book y script), con los tres títulos juntos. Mezclar narración y guion distorsiona la `idf` y el `avgdl`, y el guion necesita sus propias palabras vacías (`int`, `ext`, `cut`…). Un índice por título no tiene sentido, porque la rareza de una palabra se mide sobre todo lo que se busca. Para filtrar por título basta el prefijo del id.
- **BM25 propio**, sin librerías: tokenizar es una regex.
  - Usa la `idf` de Lucene (con +1 dentro del log), porque la clásica da valores negativos para palabras que salen en más de la mitad de los chunks. `k1 = 1,5` y `b = 0,75`.
  - Se quitan las palabras vacías, pero se mantienen las negaciones, `said`/`told` y los números.
  - Se quitó `match` de las palabras vacías del guion: se había puesto por «MATCH CUT», pero borraba «Quidditch match».
- **Denso**: `BAAI/bge-base-en-v1.5` (768 dimensiones, 512 tokens, va en CPU) con el prefijo de consulta que recomienda el modelo.
  - Antes se usaba `all-mpnet-base-v2`.
  - Descartados sin probar: `all-MiniLM-L6-v2` (corta a unos 256 tokens), `e5-base-v2` y `bge-m3`.
  - Antes de codificar se avisa si algún chunk no cabe en el modelo.
- **Huella SHA-256** de los chunks guardada en cada índice. Si alguien vuelve a trocear y no reindexa, la búsqueda se para en vez de devolver textos desalineados.
- Bug encontrado: una versión de la similitud BM25 recorría las dos listas a la vez, suponiendo que estaban ordenadas, y daba puntuaciones erróneas sin avisar.

## 2.7 Fase 5: búsqueda

- Se hace **por separado en el libro y en el guion**, y el LLM recibe siempre pasajes de las dos fuentes. Con un único ranking, una fuente podría ocupar todo el contexto.
- **RRF** (k = 60) en vez de sumar puntuaciones: BM25 no tiene tope y el coseno va de −1 a 1, así que sumarlas obligaría a normalizar y a ajustar pesos. Los empates se deshacen por `chunk_id`.
- Cada ranking aporta 50 candidatos.
- **Filtros por título, capítulo y escena** sacados de la pregunta con regex, sin LLM:
  - Los alias («second book», «hp2») se quitan de la consulta, pero los nombres oficiales no: «Chamber of Secrets» también es un lugar de la historia.
  - Un alias de varias palabras solo cuenta si va detrás de una preposición.
  - Nombrar una fuente («in the film») **no** filtra por fuente: un error quitaría pasajes que el LLM ya no recuperaría. Con la regla «in the book → libro», 28 de 38 comparativas de una versión anterior del test set se habrían quedado solo con el libro.
- **Rerank** (opcional): cross-encoder `ms-marco-MiniLM-L6-v2` sumado al RRF con un peso. Anécdota: en la pregunta de los regalos de Hagrid puntuó la tarta (la respuesta correcta) como la peor del bloque. Es un modelo entrenado con búsquedas web, no con novela.
- **Reformulación** (opcional): un LLM reescribe la pregunta, en versión conservadora o expandida. El LLM que responde recibe siempre la pregunta original.
- Descartado: LangChain y LlamaIndex. Se programó con librerías pequeñas para controlar y poder defender cada paso.

## 2.8 Fase 6: generación

- **LLM**: Qwen2.5 14B en local con Ollama, temperatura 0, caché en disco y `num_ctx = 8192`. Si no se fija `num_ctx`, Ollama usa 4.096 y recorta el prompt sin avisar.
  - Se probó Gemini por API y se descartó por las claves, las cuotas y el copyright.
  - Qwen3-8B se consideró, pero no se probó porque razona en voz alta.
- **Prompt**: usar solo los pasajes, citar `[chunk_id]` solo si el pasaje contiene el dato, incluir todas las respuestas, abstenerse con la frase fija y comparar solo si la pregunta lo pide.
  - El ejemplo usa ids inventados (`hp1:book:ch99:c99`): si el modelo los copia, se detectan como inventados.
  - Las reglas clave se repiten antes de `Answer:`, porque en las pruebas el modelo no siempre cumplía las que solo estaban en el mensaje de sistema.
- **Pruebas iniciales con 4 preguntas** (no valen como test):
  - 0,5B no cita.
  - 7B mete el paraguas como regalo de cumpleaños y cita mal.
  - 14B lo hace bien con **el mismo prompt**, así que la mejora vino del modelo.
  - Con k = 3 no llegaba «Hedwig» (estaba en el puesto 7) y con k = 8 sí. La abstención funcionó en todas las configuraciones (el gato de Hermione).
- **`por_fuente`**: una llamada por fuente más una final que compara. Nació porque, con las dos fuentes delante, el modelo inventaba diferencias entre el libro y la película.
- **Revisión de citas**: solo se comprueba que el id estaba entre los pasajes enviados. Si la cita respalda lo que se afirma lo mide el juez (fidelidad).
- **Descartados**:
  - Cita con frase literal verificada por código: dio un falso positivo (una frase real pero irrelevante) y un falso negativo (por el mínimo de 3 palabras).
  - Regla de atribuir siempre cada dato a su fuente: el modelo inventaba diferencias.

## 2.9 Evaluación

**Test set**: 200 preguntas (150 dev y 50 test) de hp1, hp2 y hp3, escritas a mano leyendo el libro y el guion sin mirar al sistema. Generarlas con un LLM da preguntas demasiado fáciles.

| Tipo | dev | test |
|---|---|---|
| comparativa | 34 | 12 |
| factual-libro | 35 | 11 |
| factual-guion | 26 | 9 |
| perturbada (erratas) | 22 | 7 |
| no-respondible | 18 | 7 |
| referencia (capítulo y escena) | 15 | 4 |

- `gold_evidence` son ids de unidad, no de chunk, para que sigan valiendo aunque cambie el chunking.
- Las factuales nombran la obra de tres formas, a tercios (`q_variant`: título, ordinal o ninguna), para que el filtro de obra no infle los resultados.
- 132 preguntas de dev tienen evidencia.

**Métricas de búsqueda**: Hit@k, Recall@k, MRR y nDCG, cada pasaje en el ranking de su fuente. La principal es Recall@8, porque 8 es lo que recibe el LLM por fuente.

**Respuestas**: juez LLM binario de correctitud (frente a la referencia) y fidelidad (frente a los pasajes citados). Las abstenciones y las respuestas sin citas se resuelven con reglas, sin juez. Se valida con anotación humana y κ de Cohen (ver 1.2).

**Regla de decisión en dev**:

- Las piezas se añaden de una en una sobre el ganador anterior.
- No se calculan p ni IC: tras elegir al mejor de muchos brazos, exagerarían la mejora.
- Una pieza gana si el neto (preguntas que mejoran − empeoran) es ≥ 5 y > 1,5·√d, donde d es el número de preguntas que cambian. Si no, gana la más simple.
- Se calibró con las 14 comparaciones de la fase A con k = 8 y k = 10. Es la única regla probada que no cambia ningún veredicto entre los dos k.
- `test` se usa una sola vez al final, con IC 95 % por bootstrap pareado y p por aleatorización pareada.

**Resultados de la fase A** (dev, 132 preguntas con evidencia, k = 8). Figuras en `figuras/busqueda/`.

| Paso | Configuración | MRR | Hit@8 | Recall@8 | nDCG@8 | Decisión |
|---|---|---|---|---|---|---|
| A1 | BM25 | 0,620 | 0,826 | 0,711 | 0,571 | |
| A1 | denso | 0,605 | 0,841 | 0,721 | 0,562 | |
| A1 | **híbrido** | 0,703 | 0,879 | 0,769 | 0,644 | gana |
| A1b | híbrido, peso 2 al denso | 0,666 | 0,864 | 0,761 | 0,624 | empate → se queda peso 1 |
| A2 | chunks de 200 (k = 12) | 0,659 | 0,894 | 0,767 | 0,618 | empate |
| A2 | chunks de 400 (k = 6) | 0,688 | 0,902 | 0,775 | 0,642 | empate → se queda 300 |
| A3 | **+ filtros** | 0,758 | 0,902 | 0,811 | 0,700 | gana |
| A4 | + rerank MiniLM, peso 1 | 0,751 | 0,902 | 0,815 | 0,707 | empate |
| A4 | + rerank MiniLM, peso 1000 | 0,699 | 0,902 | 0,786 | 0,659 | empeora |
| A4b | + rerank bge-reranker | 0,777 | 0,902 | 0,816 | 0,722 | empate → sin rerank |
| A5 | + reformulación conservadora | 0,759 | 0,902 | 0,811 | 0,702 | empate (128 de 132 sin cambios) |
| A5 | + reformulación expandida | 0,743 | 0,902 | 0,796 | 0,681 | empate; 25 posibles fugas de la respuesta |

- **Configuración final**: híbrido, chunks de 300, con filtros, sin rerank y sin reformulación.
- **Recall@8 por tipo, sin y con filtros**:

  | Tipo | Sin filtros | Con filtros |
  |---|---|---|
  | referencia | 0,786 | 1,000 |
  | factual-guion | 0,910 | 0,962 |
  | perturbada | 0,629 | 0,674 |
  | comparativa | 0,785 | 0,785 |
  | factual-libro | 0,729 | 0,729 |

- El guion se recupera mejor que el libro (Recall@8 de 0,908 frente a 0,731).
- Las comparativas no recuperan peor que el resto (0,785 frente a 0,769), así que «in the book / in the film» se deja en la consulta.
- El codo de la curva Recall@k está en k = 8. Toda la fase A se repitió con k = 10 y las decisiones salieron iguales (`alternativas/k10/`).

**Decisiones tomadas sin experimento**: no experimentar con la `k` del RRF, `k1`/`b`, el solape, el formato de la cabecera ni el modelo denso, porque se espera poco efecto y no hay tiempo.

## 2.10 Limitaciones y trabajo futuro

- **Preguntas temporales** («first appears»): la búsqueda ordena por parecido, no por orden en la historia. Los chunks correctos existen y salen primeros si la consulta describe el pasaje. Posible solución: un filtro por capítulo o escena en orden ascendente, activado por un clasificador del tipo de pregunta.
- **Frase decisiva diluida en un chunk largo** («Hedwig» en el puesto 7): indexar unidades pequeñas y pasar al LLM la ventana de alrededor (*small-to-big*, A3-c/d del plan).
- **Casi duplicados por el solape** en el top-k (3 chunks de la misma escena entre 8): deduplicar o usar MMR.
- **Chunks que no nombran al personaje** («the giant»): añadir los personajes del capítulo o un resumen al chunk, o ampliar la consulta (HyDE, multi-query). Afecta sobre todo al libro.
- **Stemming en BM25**: «give», «gives» y «gave» son tokens distintos.
- **Velocidad de BM25**: la puntuación se hace con un bucle en Python. Va sobrado con tres títulos, pero con la saga entera convendría `scipy.sparse` o `bm25s`.
- **Filtro de título**: «What is the Chamber of Secrets?» filtra a hp2 y no ve las menciones en otros libros.
- **Fuera de alcance**: el resto de la saga, reseñas, GraphRAG y RAG agéntico, fine-tuning y Self-RAG (exigen entrenar), consultas en español e interfaz web.
- **Pruebas de robustez consideradas y no hechas**: varianza entre ejecuciones, sesgos del juez (posición y longitud), ablación solo libro / solo guion y libro entero en contexto frente a RAG (E17).

## 2.11 Herramientas de terceros (R6, verificar URL y licencia antes de entregar)

| Herramienta | Uso | Licencia |
|---|---|---|
| pdfplumber 0.11.10 | Extracción con coordenadas | MIT |
| NumPy | Matrices densas | BSD-3 |
| sentence-transformers | Modelo denso y cross-encoder | Apache-2.0 |
| Hugging Face transformers | Tokenizador real para contar tokens | Apache-2.0 |
| matplotlib | Figuras | Licencia PSF/matplotlib |
| BAAI/bge-base-en-v1.5 | Embeddings | MIT |
| cross-encoder/ms-marco-MiniLM-L6-v2 | Rerank (probado en A4) | Apache-2.0 |
| BAAI/bge-reranker-base | Rerank (probado en A4b) | MIT |
| Ollama | Servidor local del LLM | MIT |
| Qwen2.5 14B | LLM generador | Apache-2.0 (comprobar por tamaño) |
| Gemma 3 12B | LLM juez | Gemma Terms of Use |
| uv | Entorno y dependencias | MIT / Apache-2.0 |
| Google Colab | GPU para los experimentos | Servicio, no es software |

## 2.12 Bibliografía (completar)

- Diapositivas de la asignatura (chunking, *contextual retrieval*, reranking, robustez y evaluación de RAG).
- Gu et al. 2025, survey sobre LLM-as-a-judge (autopreferencia).
- Samuylova 2026, evaluación con LLM como juez.
- Cao et al. 2025, robustez ante consultas perturbadas.
- Joren et al. 2025, contexto insuficiente y abstención.
- Lewis et al. 2020, Retrieval-Augmented Generation.
- Robertson y Zaragoza 2009, BM25.
- Cormack, Clarke y Büttcher 2009, Reciprocal Rank Fusion.
- Xiao et al. 2023, C-Pack / BGE embeddings.
- Cohen 1960, coeficiente kappa.
