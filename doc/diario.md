# Diario de Trabajo

Una entrada por decisión o experimento, en orden cronológico. Copiad la plantilla y rellenad todos los campos; si algo no se probó y solo se consideró, decidlo en «Resultado».

## Plantilla

### AAAA-MM-DD · Título corto

- **Fecha:** 
- **Decisión o experimento:** 
- **Alternativas consideradas:** 
- **Fuente de la idea:** (artículo, diapositivas de clase, documentación, prueba propia…)
- **Resultado:** (cifras y enlace a `resultados/<exp>/` si es un experimento)
- **Conclusión:** (¿funcionó?, ¿qué nos quedamos?, ¿qué cambia en el sistema?)

---

## Entradas

### 2026-10-26 · Extracción de los PDFs con coordenadas

- **Fecha:** 2026-10-26
- **Decisión o experimento:** guardar, por cada página, el texto crudo y **cada palabra con su posición (`x0`, `top`), su fuente y su tamaño**, usando `pdfplumber` (`extract_words`), en lugar de quedarnos solo con el texto plano. No se limpia nada en este paso (`src/ingesta/extraer.py`).
- **Alternativas consideradas:** extraer solo el texto plano de cada página (`extract_text`). Se descartó porque pierde la información visual que necesitamos: en el guion, la sangría horizontal distingue cabeceras de escena, acciones, personajes, acotaciones y diálogos; en el libro, el nombre de la fuente permite detectar las negritas (títulos de capítulo) y descartar el pie de página (fuente Segoe).
- **Fuente de la idea:** prueba propia sobre los PDFs y API de `pdfplumber`.
- **Resultado:** se genera `datos/crudo/<titulo>_<tipo>.pages.jsonl`, una línea por página. La extracción queda separada del procesado, de modo que se puede cambiar una regla de segmentación y repetir solo el procesado, sin volver a leer los PDFs.
- **Conclusión:** funcionó y es la base de las dos segmentaciones siguientes. Nos quedamos con este formato intermedio.

### 2026-10-26 · Segmentación del libro en capítulos y párrafos

- **Fecha:** 2026-10-26 (revisada el 2026-11-01)
- **Decisión o experimento:** unidad = **párrafo**, con id estable `hp1:book:chNN:pNNN` (el nº de párrafo se reinicia en cada capítulo). Las palabras se agrupan en líneas por su coordenada vertical; un hueco vertical mayor de 22 pt abre un párrafo nuevo (el interlineado normal es de unos 14-15 pt y entre párrafos de unos 29 pt). Los capítulos se detectan por la cabecera `CHAPTER ...` en negrita, y su título es la línea o líneas en negrita que la siguen. Si la última línea de una página no acaba en signo de cierre, el párrafo continúa en la página siguiente.
- **Alternativas consideradas:**
  - Convertir la palabra del número de capítulo (`ONE`, `TWO`...) a entero con un diccionario. Se descartó el 2026-11-01 porque solo llegaba hasta `TWENTY` y no reconocía `TWENTY-ONE`, así que el capítulo se numera ahora por orden de aparición.
  - Una función `cerrar_parrafo` con estado compartido (`nonlocal`). Se sustituyó por abrir el párrafo cuando se encuentra y unir sus líneas al final, que es más fácil de seguir.
- **Fuente de la idea:** prueba propia: los umbrales (22 pt de hueco) se midieron sobre el PDF.
- **Resultado:** 17 capítulos y 2957 párrafos; la suma de párrafos por capítulo coincide con el total. 31 párrafos continúan entre páginas.
- **Conclusión:** funcionó. Limitación conocida: los poemas, cartas y listas (canción del Sombrero Seleccionador, lista de material, acertijo de Snape) salen con una línea por párrafo; se resolverá agrupando párrafos al trocear (chunking).

### 2026-10-26 · Segmentación del guion en escenas

- **Fecha:** 2026-10-26 (revisada el 2026-11-01)
- **Decisión o experimento:** unidad = **escena**, con id estable `hp1:script:scNNN` (nº de escena original). Cada línea se clasifica por su sangría (cabecera, acción, personaje, acotación, diálogo o transición), con rangos de `x0` medidos sobre el PDF y guardados en `ingesta.toml`. La cabecera se reconoce por su formato (`12 INT. ... 12`, con el número repetido a ambos lados), lo que evita confundirla con una acción que empiece por un número. Se descartan la portada y los números de página. El texto de la escena se reconstruye como `PERSONAJE: (acotación) diálogo`, y los metadatos son `heading`, `int_ext`, `location`, `time`, `characters` y `pages`.
- **Alternativas consideradas:** una función `cerrar_bloque` con estado compartido. Se sustituyó el 2026-11-01 por añadir el bloque al abrirlo y unir sus líneas al final, con el mismo patrón que en el libro.
- **Fuente de la idea:** prueba propia: el formato estándar de guion pone cada tipo de línea a una sangría fija.
- **Resultado:** 133 escenas, numeradas de la 1 a la 191, con saltos de numeración 27->44 y 90->133. Los saltos también existen en el guion original, así que no son un error de extracción. El último elemento es `FADE TO BLACK`, lo que confirma que el guion no se corta antes de tiempo. `lineas_otro` (líneas con sangría inesperada) queda vacío.
- **Conclusión:** funcionó. Limitación conocida: una acotación huérfana en la escena 71 (`(consulting her list)`), cuyo diálogo siguiente tiene sangría de acción, probablemente por un fallo de maquetación del original. No se pierde texto: queda como línea suelta de la escena.

### 2026-10-26 · Diccionario de correcciones y detector de anomalías

- **Fecha:** 2026-10-26 (semana de inicio del proyecto)
- **Decisión o experimento:** construir un sistema para detectar y corregir errores del texto extraído:
  - un **diccionario de 53 correcciones** propuestas (13 del libro y 40 del guion): guiones de compuestos perdidos en el PDF (`YouKnow-Who`), palabras pegadas (`Sowhat`), caracteres espurios (`the^glass`), letras perdidas (`umbledore`), errores de OCR (`Roh`, `sunl`, `yqur`) y erratas del propio guion (`Elixer`, `huricane`);
  - un **detector de anomalías** (mayúsculas internas, letra y dígito, caracteres raros, puntos internos y palabras fuera de un diccionario de inglés) que generaba un informe para revisarlas a mano.
- **Alternativas consideradas:** aplicar las correcciones de forma automática. Se descartó: cada entrada llevaba un estado (`propuesta`, `aprobada`, `rechazada`) y solo se aplicaban las aprobadas, para que nada cambiara sin revisión humana. También se distinguió entre errores de **OCR** (los introduce la digitalización y no están en el texto original) y **erratas originales** (las escribió el guionista).
- **Fuente de la idea:** prueba propia, a partir de leer el texto extraído.
- **Resultado:** las 53 entradas se quedaron en estado `propuesta`; ninguna llegó a aprobarse ni a aplicarse a los datos.
- **Conclusión:** no se llegó a usar. Se retiró el 2026-11-01 (ver entrada siguiente).

### 2026-11-01 · Retirada del sistema de correcciones

- **Fecha:** 2026-11-01
- **Decisión o experimento:** el profesor indicó que ignoráramos las correcciones del texto (faltas, errores de OCR, etc.), así que se **eliminó todo el sistema**: el diccionario, el detector de anomalías, el informe, el registro de guiones unidos y el código que los aplicaba. El texto se respeta tal como sale del PDF, y la ingesta queda en «extraer -> segmentar -> guardar».
- **Alternativas consideradas:** dejar el sistema sin usar (con todas las entradas en `propuesta`). Se descartó porque añadía código y configuración que ya no aportaban nada.
- **Fuente de la idea:** indicación del profesor.
- **Resultado:** menos código y sin pasos de revisión manual. Impacto estimado en la calidad: bajo, porque cada error aparece una sola vez en un corpus de unos 3000 párrafos y 133 escenas, y los *embeddings* toleran bien una palabra mal escrita. Puede afectar a una búsqueda léxica exacta de la palabra afectada.
- **Conclusión:** nos quedamos con el texto sin corregir. Queda documentado que se analizaron los errores, que se distinguió entre OCR y erratas originales, y que se decidió no corregirlos por indicación del profesor.

### 2026-11-01 · Normalización de los nombres de personaje en los metadatos

- **Fecha:** 2026-11-01
- **Decisión o experimento:** normalizar **solo el campo `meta.characters`** con una regla genérica: se quitan las marcas `(O.S.)` y `(V.O.)`, se separan los nombres unidos con `/`, se elimina la puntuación final y se cambia un cero pegado a una letra por una O. El texto de la escena queda intacto.
- **Alternativas consideradas:**
  - No tocar nada. Se descartó porque `R0N` (un cero leído en vez de la O), `RON.`, `HAGRID.` y `OLLIVANDER.` habrían contado como personajes distintos y un filtro por personaje no encontraría esas escenas.
  - Mantener las entradas del diccionario para esos cuatro nombres. Se descartó porque cambiaban el texto y porque una regla genérica cubre también casos futuros.
- **Fuente de la idea:** prueba propia. Se justifica porque `characters` es un campo estructural y no texto del documento, de modo que no contradice la indicación del profesor; además es la misma clase de normalización que ya se hacía con `(O.S.)`.
- **Resultado:** el recuento de personajes sale sin variantes: `RON` en 47 escenas, `HAGRID` en 26 y `OLLIVANDER` en 2, y ninguna forma con cero o punto final. `MRS. WEASLEY` conserva su punto, porque la regla solo actúa al final del nombre. Se dejaron sin corregir el lugar de la escena 156 (`SCHOOLCOURTYARD`) y la hora de la escena 59 (`DAHN`), porque no está previsto filtrar por esos campos.
- **Conclusión:** funcionó y es la única corrección que mantenemos, limitada a metadatos. Los alias que sí aparecen como etiquetas genéricas (`VOICE`, `STUDENT`, `SCHOOL SINGING`...) se dejan como vienen en el guion.

### 2026-11-23 · Primeras pruebas de generación: prompt, chunks por fuente y tamaño del modelo

- **Fecha:** 2026-11-23
- **Decisión o experimento:** primeras pruebas del flujo completo (recuperación híbrida, prompt, LLM local con Ollama) con 4 preguntas elegidas a mano, variando el **prompt**, el **número de chunks por fuente** enviados al modelo (`por_source`) y el **tamaño del modelo** (Qwen2.5 de 0,5B, 7B y 14B). El prompt pide usar solo el contexto, citar con `[chunk_id]` y abstenerse con una frase fija.
- **Alternativas consideradas:**
  - *Prompt:* v1 (instrucciones básicas); v2 (cita repetida al final, ejemplo con ids inventados, comparación libro/guion solo si la pregunta lo pide, regla de cubrir todas las respuestas); v3 (la regla de cobertura matizada: incluir solo lo que el texto presenta como respuesta).
  - *Chunks por fuente:* 3 y 8 (el 5 no se probó).
  - *Modelo:* 0,5B, 7B y 14B. Qwen3-8B se consideró y no se probó (razona por defecto).
  - *Reranker:* desactivado; en una prueba anterior situó peor el pasaje correcto.
  - *LLM dentro de la búsqueda* (reescribir la consulta, clasificar la pregunta, enriquecer chunks): considerado, no implementado.
- **Fuente de la idea:** `doc/plan.md` (C2, E8, E11) y prueba propia.
- **Resultado (preliminar: 4 preguntas, sin dev set):**

  | Pregunta | Configuración | Respuesta |
  |---|---|---|
  | Regalos de Hagrid (dos correctos: tarta y búho) | 0,5B, v1, k=3 | Solo la tarta, sin citas |
  | | 7B, v1, k=3 | Tarta (libro y guion), sin citas, sin el búho |
  | | 7B, v2, k=3 | Tarta, búho y un álbum que no es regalo de cumpleaños; citas válidas |
  | | 7B, v2, k=8 | Tarta (cita equivocada), un paraguas que Hagrid solo saca del abrigo, y búho |
  | | 7B, v3, k=8 | Igual: tarta (cita equivocada), paraguas y búho |
  | | 14B, v3, k=8 | Tarta y búho, con las citas correctas y sin paraguas |
  | Nombre del búho | 7B, v2, k=3 | **Se abstiene**: "Hedwig" estaba en el puesto 7 del libro y no llegó |
  | | 7B, v2, k=8 | Hedwig, correcto |
  | | 14B, v3, k=8 | Hedwig correcto, con 3 citas de las que 2 no mencionan el nombre |
  | Gato de Hermione (sin respuesta en el corpus) | 7B k=3, 7B k=8, 14B k=8 | Se abstiene siempre, correcto |
  | Primera aparición de Hagrid | 14B, v2, k=8 | **Incorrecto**: cita pasajes que no son su primera aparición |

  - El prompt pasa de ~2.000 tokens (k=3) a ~5.100-5.300 (k=8), de 8.192 de contexto.
  - Los chunks correctos de "regalos" y de "primera aparición" existen y la búsqueda los pone en el puesto 1 cuando la consulta describe su contenido.
- **Conclusión:**
  - El flujo funciona de principio a fin y la abstención es robusta en todas las configuraciones.
  - Subir de 3 a 8 chunks resolvió el caso de Hedwig sin romper la abstención.
  - **El paraguas desaparece con el 14B y no con el 7B, usando el mismo prompt v3**, así que la mejora se debe al modelo y no al ajuste del prompt (con una pregunta, no concluyente). El 7B además cita chunks equivocados para la tarta en dos ejecuciones.
  - Con el 14B aparecen citas válidas que no respaldan la afirmación: nuestra comprobación solo verifica que el id estuviera en el contexto. Lo medirá el juez.
  - Las preguntas de "primera aparición" fallan por diseño de la pregunta (no tiene contenido que buscar); se anota como mejora 17 de `doc/a-futuro.md`.
  - Los valores definitivos de prompt, `por_source` y modelo se decidirán con el dev set. Estas cuatro preguntas ya se usaron para ajustar y no valen como test.

### 2026-11-23 · Citas con frase literal verificable (experimento descartado)

- **Fecha:** 2026-11-23
- **Decisión o experimento:** hasta ahora la comprobación de citas solo verificaba que el `chunk_id` citado estuviera entre los chunks enviados, así que no detectaba citas reales que no respaldan la afirmación (el 14B citó dos chunks sobre búhos que no nombran a Hedwig). Se probó pedir al modelo una frase literal por cita, `[chunk_id: "frase"]`, y comprobar por código que esa frase aparece en el chunk (módulo `citas.py`, con cuatro estados: `verified`, `unsupported`, `invented`, `unquoted`). La comparación ignoraba mayúsculas, puntuación y tipo de comillas, admitía `...` entre trozos y exigía un mínimo de 3 palabras.
- **Alternativas consideradas:** (B) comprobar que los nombres propios de la afirmación aparecen en el chunk citado, sin cambiar el prompt; (C) un modelo de entailment (NLI) que diga si el chunk implica la afirmación; (D) un LLM como juez de fidelidad. Se eligió A porque es exacta, barata y sin otro modelo; D queda para la evaluación.
- **Fuente de la idea:** prueba propia, a partir de las citas erróneas observadas en la pregunta del nombre del búho.
- **Resultado:** probado con "What is the name of Harry's pet owl?" (qwen2.5:14b, `por_source = 8`). El modelo dio tres citas, y la comprobación se equivocó en dos de ellas:
  - `hp1:book:ch06:c001` ("He had decided to call her Hedwig"): verificada, y respalda el nombre. Correcta.
  - `hp1:script:sc056:c001` ("Harry runs outside."): verificada, pero no respalda nada. **Falso positivo**: la frase es real pero irrelevante.
  - `hp1:script:sc141:c001` ("That's Hedwig."): marcada como no respaldada, aunque el chunk contiene literalmente `HARRY: That's Hedwig.` y es la mejor evidencia del guion. **Falso negativo** por el mínimo de 3 palabras, una regla nuestra.
  - Además el formato no redujo el exceso de citas (siguieron siendo tres) y alargó la respuesta.
- **Conclusión:** descartado y revertido. Verificar por coincidencia de texto comprueba que una cita existe, no que sirva, y un umbral de longitud ajustado a ojo ya produjo un error en la primera prueba real. Nos quedamos con la comprobación del id, que detecta ids inventados, y la calidad de las citas (fidelidad al contexto) se medirá con el juez de la evaluación. Se probaron además dos reglas de prompt (una cita por afirmación, y citar solo pasajes que contengan explícitamente el dato) con qwen2.5:14b: el modelo siguió dando tres citas, una de ellas sin el dato, y se quitaron para no dejar reglas que no se cumplen; después el equipo restauró la regla de contenido para medirla en el dev set. Las vías pendientes son reducir el ruido del contexto (reranker, deduplicar, ajustar `por_source`) y medir la precisión de citas en el harness de evaluación.

### 2026-11-23 · Política de atribución por fuente en el prompt (experimento descartado)

- **Fecha:** 2026-11-23
- **Decisión o experimento:** el prompt respondía de forma directa salvo que la pregunta comparase libro y guion, de modo que mezclaba las dos fuentes en una sola respuesta. Eso puede fabricar un compuesto que ninguna fuente afirma (si el libro dice A y la película B, "le regala A y B"). Se probó una regla 5 nueva: indicar siempre de qué fuente sale cada dato; si coinciden, decirlo en una frase ("In both the book and the script, ..."); si difieren, responder en dos partes ("In the book:" / "In the script:"); y si solo una fuente trata el tema, decirlo sin deducir una diferencia. El prompt llevaba dos ejemplos, uno en que las fuentes difieren y otro en que coinciden.
- **Alternativas consideradas:** (A) la regla anterior (respuesta directa salvo comparación explícita); (B) una llamada al LLM por fuente, cada una con los chunks de una sola fuente, presentando las dos partes (opción B6-b del plan), no probada todavía; (C) formato siempre en dos partes, descartado por verboso cuando no hay diferencias.
- **Fuente de la idea:** duda del equipo sobre qué debe responder el sistema cuando libro y película difieren, y B6 de `doc/plan.md`.
- **Resultado:** probado con "What does Hagrid give Harry for his birthday?" y `por_source = 8` (16 chunks, 5.461 tokens de 8.192). Los cuatro pasajes necesarios estaban en el contexto (tarta del libro `ch04:c003`, búho del libro `ch05:c029`, búho del guion `sc057:c001` y tarta del guion `sc027:c003`), y las dos fuentes coinciden en la tarta y el búho. Aun así:
  - **qwen2.5:7b:** "En el libro: el búho. En el guion: la tarta y un paraguas." Inventa una diferencia entre fuentes y cuela el paraguas, que Hagrid solo saca del abrigo.
  - **qwen2.5:14b:** "En ambos: la tarta. Solo en el libro: el búho. Solo en el guion: el paraguas." También inventa una diferencia con el búho, incluye el paraguas y cita la tarta del libro con `ch05:c029` (el pasaje del búho) en lugar de `ch04:c003`.
  - Con el prompt anterior, el 14B había dado "tarta `[ch04:c003]` y búho `[ch05:c029]`", que es correcto.
  - Observación: de los 8 chunks del guion que llegaron, 3 eran de la misma escena (`sc027:c003`, `c006` y `c007`), un efecto del solape del chunking (mejora 15 de `doc/a-futuro.md`).
- **Conclusión:** descartado y restaurada la regla anterior. Pedir al modelo que compare fuentes dentro de una sola llamada hace que reparta mal la información aun teniendo toda la evidencia delante: el fallo es de razonamiento entre fuentes, no de recuperación. Queda pendiente probar una llamada por fuente (cada modelo razona con una sola fuente, y la atribución sale correcta por construcción) y reducir el ruido del contexto deduplicando el solape. Es una sola pregunta: hay que confirmarlo con el dev set.

### 2026-12-03 · Ingesta de hp1 (PDF nuevo), hp2 y hp3

- **Fecha:** 2026-12-03
- **Decisión o experimento:** sustituir el PDF del libro de hp1 por uno de la misma edición que hp2 y hp3, añadir libro y guion de hp2 y hp3, y hacer que el mismo código procese los tres títulos. Las diferencias entre PDFs se expresan solo como parámetros de cada `[[fuente]]` en `ingesta.toml`.
- **Alternativas consideradas:** ramas por título en el código (`if titulo == "hp2"`), descartadas por el requisito de código único. Para los bloques que no son prosa (listas, cartas, versos), dejar una unidad por línea, descartado porque se querían citar enteros.
- **Fuente de la idea:** prueba propia sobre los PDFs; no se asume ningún formato que no se haya medido.
- **Resultado:** libros con 17, 18 y 22 capítulos y 2955, 3186 y 4172 párrafos; guiones con 133, 119 y 140 escenas, y todos los saltos de numeración explicados por marcadores `OMITTED` (ninguna escena perdida). El libro se segmenta por sangría (`x0 > 90`) en vez de por hueco vertical (`salto_parrafo` desaparece: coincidían al 100 %); la cabecera de capítulo se detecta por regex (`Chapter12` en hp3), sin exigir negrita; los bloques no prosa se unen por maquetado (17, 8 y 8); `* * *` se omite. `extract_words` sin atributos de fuente eliminó el 80-90 % de los espacios falsos. En los guiones: `margen_superior`, marcas de maquetación descartadas, `(CONT'D)` fuera de `meta.characters` y escenas con letra.
- **Conclusión:** funcionó. Limitaciones aceptadas: lista del cap. 4 de hp2 en unas 11 unidades, texto corrupto del propio PDF en hp3 sc117 y un espacio menos en hp1 sc139. Detalle completo, receta para un título nuevo y comprobaciones en `doc/ampliacion-hp2-hp3.md`.

### 2026-12-03 · Consecuencias de ampliar a tres títulos: ids, filtro por título, prompts y chunking

- **Fecha:** 2026-12-03
- **Decisión o experimento:** resolver lo que la ampliación rompía fuera de la ingesta. (1) 24 ids de libro de hp1 con evidencia en el testset cambiaron de número: se migraron 32 ids en 32 preguntas con un script puntual que comprobaba el texto además del id. (2) Filtro por título en la pregunta (`[titulos]` de `generacion.toml`, con `nombres` y `alias`); los alias se quitan de la consulta y los nombres oficiales no. (3) Prompts sin "Philosopher's Stone". (4) Stopword `cont` en el guion. (5) La cabecera de capítulo pasa a contar dentro de `maximo` al trocear.
- **Alternativas consideradas:** quitar de la consulta también el nombre oficial del título (descartado: "Chamber of Secrets" es también un lugar, y "What is the Chamber of Secrets?" quedaría vacía); escribir los títulos en los prompts (descartado por ahora, hay que medirlo); dejar `titulos = ["hp1"]` (descartado: se quería la saga indexada).
- **Fuente de la idea:** consecuencias detectadas al revisar qué dependía de que solo existiera hp1.
- **Resultado:** el testset sigue siendo de hp1, con 3 preguntas de evidencia no idéntica (q028, q030, q031) a revisar. 11 chunks de libro pasaban de 450 tokens (hasta 467) porque la cabecera se añadía tras el empaquetado; ahora el máximo es 440, 438 y 446, con un 6 % más de chunks. Índices regenerados: libro 1634 chunks y guion 591. 100 tests pasan. No se ha vuelto a ejecutar la evaluación.
- **Conclusión:** el código y la configuración ya soportan tres títulos. Queda la evaluación: preguntas de hp2 y hp3, resolver cuatro unidades que son evidencia en dev y en test a la vez, y que `comparar_reformulacion.py` use los filtros. Las métricas con el corpus de tres títulos no son comparables con las de solo hp1. Detalle en `doc/ampliacion-hp2-hp3.md`.

