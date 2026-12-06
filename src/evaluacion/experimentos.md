# Experimentos: estado y plan

Resumen de todo lo decidido hasta ahora sobre la evaluación del sistema, para que cualquiera del grupo pueda ponerse al día y revisarlo.

**Estado (6 de diciembre de 2026)**
- El código de la evaluación de la búsqueda está terminado y probado con datos de prueba.
- **Todavía no se ha ejecutado ningún experimento con los datos reales.**
- Antes de empezar hay que completar el test set (ver [Test set](#5-test-set-estado-y-lo-que-falta)).

---

## 1. Qué se evalúa

El sistema responde preguntas sobre los libros y los guiones de hp1, hp2 y hp3 en dos fases:

1. **Búsqueda** (`src/busqueda/`): encuentra los pasajes (chunks) que sirven para responder. Busca **por separado en el libro y en el guion**. En cada fuente combina dos buscadores, BM25 (palabras) y uno denso (significado, modelo `bge-base-en-v1.5`), con RRF. Encima se le pueden añadir tres piezas:
   - **filtros**: si la pregunta nombra una obra, un capítulo o una escena, solo se busca ahí;
   - **rerank**: un cross-encoder reordena los mejores candidatos;
   - **reformulación**: un LLM reescribe la pregunta antes de buscar. Solo afecta a la búsqueda; el LLM que responde recibe siempre la pregunta original.
2. **Generación** (`src/generacion/`): un LLM (`qwen2.5:14b`, con Ollama) responde citando los chunks. Hay dos estrategias:
   - `una_llamada`: una sola llamada con las dos fuentes;
   - `por_fuente`: una llamada por cada fuente que tiene pasajes, más una tercera que escribe la respuesta final.

La evaluación va en el mismo orden: **fase A** (búsqueda, casi sin LLM), **fase B** (generación) y **fase C** (una sola medida final sobre `test`).

---

## 2. Cómo se evalúa la búsqueda

### Métricas
Solo cuentan las preguntas que tienen evidencia. Cada pasaje correcto se busca en el ranking de **su** fuente (libro o guion).

| Métrica | Qué mide |
|---|---|
| **Hit@k** | ¿Sale algún pasaje correcto entre los k primeros? |
| **Recall@k** | ¿Qué fracción de los pasajes correctos sale entre los k primeros? |
| **MRR** | ¿En qué puesto sale el primero? (1/puesto; 0 si no sale) |

**k = 8** es el número de chunks de cada fuente que recibe el LLM. También medimos k = 1, 3, 5, 12 y 20, para dibujar la curva de Recall@k.

### Reglas para decidir
- **Las piezas se añaden, no se quitan.** El punto de partida es la búsqueda sola: BM25, denso o híbrido, sin filtros, sin rerank y sin reformulación. Cada experimento parte de lo mejor del anterior y añade **una** pieza.
- **Una pieza solo entra si mejora de verdad**, comparando pregunta a pregunta con la configuración anterior. Tienen que cumplirse las dos condiciones:
  - el intervalo de confianza al 95 % de la diferencia (bootstrap, 10 000 remuestreos) **no incluye el 0**;
  - la **prueba de los signos** da **p < 0,05**.

  Si no se cumplen, nos quedamos con la opción actual o con la más sencilla.
- **Todo se decide con `dev`** (100 preguntas, 85 con evidencia). Con ese tamaño, diferencias de menos de unos 10 puntos pueden ser ruido. **`test` se usa una sola vez**, al final.

### Herramientas
| Archivo | Para qué |
|---|---|
| `src/evaluacion/evaluar_recuperacion.py` | Mide **una** configuración y la guarda. Por defecto no añade ninguna pieza: cada una se activa con su opción (`--filtros`, `--rerank`, `--reformular`). |
| `src/evaluacion/comparar.py` | Compara dos ejecuciones ya guardadas, pregunta a pregunta: diferencia, IC 95 %, cuántas preguntas mejoran y empeoran, y prueba de los signos. |
| `src/evaluacion/figuras.py` | Saca tablas y figuras para la memoria a partir de lo guardado. |
| `src/notebooks/experimentos_busqueda.ipynb` | Ejecuta toda la fase A en orden, con una celda de decisión después de cada experimento. |

Cada ejecución guarda en `resultados/busqueda/<nombre>/`:
- `resumen.md`;
- `resultados.csv`, con las métricas en total, por fuente y por tipo de pregunta;
- `por_pregunta.csv`;
- `predictions.jsonl`;
- `meta.json`, con qué se ejecutó;
- la configuración usada.

Las figuras van a `figuras/busqueda/`.

---

## 3. Decisiones tomadas sin experimento

| Decisión | Motivo |
|---|---|
| Buscar **por separado en libro y guion**, nunca juntos | Ya se comprobó que buscar todo junto es peor. Además, BM25 funciona mejor con un índice por fuente. |
| **No filtrar por fuente** ("in the film" → buscar solo en el guion) | Si el filtro se equivoca, el pasaje correcto no llega nunca al LLM y no hay forma de arreglarlo después. No filtrar apenas cuesta nada. Ver [3.1](#31-por-qué-no-filtramos-por-fuente). |
| Las preguntas de una sola fuente siguen diciendo "in the book" / "in the film" | El LLM necesita saber de qué fuente se pregunta. En la búsqueda esas palabras casi no influyen. Ver [3.2](#32-qué-hacen-in-the-book--in-the-film-en-una-pregunta). |
| Mantener la cabecera de los chunks del libro (`[HP1 - BOOK - Chapter N: título]`) | Lo útil es el título del capítulo; "book" y "HP1" casi no pesan en BM25. |
| **No experimentar** con: el formato de la cabecera, la `k = 60` del RRF, los `k1`/`b` de BM25, el solape ni el modelo denso | Se espera poco efecto, y así no gastamos tiempo en experimentos de poco valor. |
| No probar el rerank con peso 0,05 | Con ese peso solo deshace empates. |
| No experimentar con `concatenar` en la reformulación | Solo lo probaríamos si en A5 el LLM pierde nombres importantes a menudo. |
| B3 (reformulación de principio a fin, también en la respuesta) descartado | El LLM que responde debe recibir siempre la pregunta original. |

### 3.1 Por qué no filtramos por fuente

La idea sería: si la pregunta dice "in the film", buscar solo en el guion; si dice "in the book", solo en el libro. Es tentador, pero lo descartamos por tres motivos.

**1. Un error del filtro no se puede arreglar después.** Si el filtro quita una fuente, sus pasajes no llegan nunca al LLM. En cambio, si no filtramos, el LLM recibe las dos fuentes y elige con qué responder, porque la pregunta le dice cuál quiere. Equivocarse al filtrar sale caro, y no filtrar apenas cuesta nada: se buscan las dos fuentes por separado igualmente, y el ranking del libro no estropea el del guion.

**2. Es fácil filtrar cuando no toca.** Algunos casos:
- **Comparativas que solo dicen una fuente con "in the".** *"How does Hermione get the trio out of the Devil's Snare **in the book** compared to the script?"* Un detector que busque "in the book" / "in the film" (igual que hacemos con las obras, que solo filtran detrás de una preposición) la manda solo al libro, y entonces la comparación es imposible. Lo probamos con nuestro test set: con esa regla, **28 de las 38 comparativas** se habrían quedado solo con el libro.
- **"Book" dentro de la historia.** *"What is the name of the book Lockhart signs for Harry?"* o *"Which book does Hermione keep quoting?"* hablan de libros que salen en la saga, no del libro como fuente.
- **Quien pregunta se equivoca de fuente.** *"In the film, what does Hagrid say about the Dursleys' letters?"* puede ser algo que solo está en el libro. Sin filtro, el LLM puede contestar *"en el guion no aparece; en el libro…"*. Con filtro, solo puede decir que no lo sabe.

**3. Para hacerlo bien habría que añadir mucha maquinaria:** reglas para cada forma de nombrar las fuentes, excepciones para las comparativas, para los libros dentro de la historia… Sería código frágil para ganar muy poco.

### 3.2 Qué hacen "in the book" / "in the film" en una pregunta

Las preguntas factuales del test set dicen de qué fuente preguntan: *"In the film, how does Harry kill the basilisk?"*. Esas palabras llegan a dos sitios, y en cada uno hacen algo distinto:

- **Al LLM que responde: ayudan, y hacen falta.** El LLM recibe pasajes del libro y del guion a la vez. Si la pregunta dice "in the film", responde con lo del guion. Sin esa pista podría responder con lo del libro, y como la respuesta de referencia está escrita a partir del guion, la contaríamos como mala aunque fuera correcta. Por eso decimos que la pista **hace que la respuesta de referencia sea única**: si la pregunta no dijera la fuente y libro y película contaran cosas distintas, las dos respuestas serían válidas y no habría una sola referencia contra la que comparar.
- **A la búsqueda: casi no influyen.** La búsqueda no filtra por fuente (ver 3.1), pero las palabras se quedan en el texto que se busca:
  - "film", "movie" y "script" apenas aparecen en los textos, así que BM25 casi no las tiene en cuenta;
  - "book" sí aparece (la biblioteca, los libros de Hermione o de Lockhart) y puede subir un poco algún chunk que hable de libros: es ruido, pero poco.

  Con las obras no pasa esto: "in the first book" se quita de la consulta al aplicar el filtro, porque es un alias de obra.

**Lo vigilamos en A1:** si las comparativas, que dicen "book" y "script" a la vez, recuperan claramente peor que el resto, haríamos que la búsqueda quitara también "in the book" / "in the film" de la consulta, igual que quita las obras. Esas palabras dicen *dónde* buscar, no *qué* buscar. Mientras no haya un problema, no lo tocamos.

---

## 4. Plan de experimentos

### Fase A: búsqueda (`experimentos_busqueda.ipynb`)

| Paso | Qué se prueba | Con qué se compara | Qué se decide |
|---|---|---|---|
| **A1** | `bm25`, `denso`, `hibrido`, sin nada más (chunks de 300, k = 8) | entre ellos (referencia: híbrido) | el modo. Si ninguno mejora claramente, nos quedamos con el híbrido. |
| A1 (comprobación) | el ganador con 100 candidatos por ranking en vez de 30 | el ganador con 30 | si 30 candidatos bastan |
| A1b (solo si hace falta) | el híbrido con peso 2 al buscador bueno | `a1_hibrido` | los pesos del RRF. Solo se hace si un buscador casi iguala al híbrido y el otro es mucho peor. |
| **A2** | chunks de 200, 300 y 400 tokens, con k = 12, 8 y 6 (el mismo texto por fuente) | el de 300 | el tamaño de chunk. Si empatan, nos quedamos con 300. |
| **A3** | + filtros | ganador de A2 | filtros sí o no |
| **A4** | + rerank con 30 candidatos, peso 1 y peso 1000 | ganador de A3 | rerank sí o no, y con qué peso |
| **A5** | + reformulación, conservadora y expandida | ganador de A4 | reformulación sí o no, y cuál |

Al terminar, la configuración ganadora se escribe en `src/config/recuperacion.toml`. El sistema la usará a partir de entonces.

Qué mirar además en cada paso:
- **A1**: la curva de Recall@k de cada modo.
- **A2**: que el modelo denso no avise de chunks de más de 512 tokens con el tamaño de 400.
- **A3**: el resultado por tipo de pregunta (ver el problema del test set en la sección 5).
- **A5**: las posibles **fugas**, es decir, reformulaciones que ya contienen la respuesta, y si el LLM se come nombres importantes.

### Entre la fase A y la B: cuántos chunks recibe el LLM (no es un experimento)

`por_source` (ahora 8) es cuántos chunks de cada fuente se le pasan al LLM. **No cambia la búsqueda**: el ranking es el mismo, solo se corta en un punto u otro (con rerank también, mientras no pase de los 30 candidatos). Por eso no hace falta un experimento. Antes de empezar la fase B, miramos la curva de Recall@k de la configuración final, que ya la tenemos de la fase A, y decidimos.

- El Recall solo puede subir al pasar más chunks, así que no buscamos el k con más Recall, sino **el más pequeño a partir del cual la curva se aplana**: pasar más chunks sube el Recall menos de unos 2 puntos.
- Cada chunk de más alarga el prompt y le mete ruido al LLM. Con 8 + 8 chunks, en una pregunta de prueba el prompt ya ocupó el 68 % del contexto.
- El valor elegido se escribe en `[contexto] por_source` de `src/config/generacion.toml`, y la fase B se hace con él.

La última sección del notebook de la fase A dibuja estas curvas e imprime el Recall de cada k.

### Fase B: generación (con la búsqueda ganadora y el `por_source` elegido)

Sigue la misma regla: se añade o se cambia una cosa cada vez, sobre lo mejor del paso anterior.

| Paso | Qué se prueba | Qué se decide |
|---|---|---|
| **B1** | `una_llamada` frente a `por_fuente` (con el modelo actual, `qwen2.5:14b`) | la estrategia. Miramos sobre todo las comparativas, y que `por_fuente` no empeore las preguntas de una sola fuente. |
| **B2** | el modelo actual frente a otro de distinto tamaño de la misma familia (Qwen2.5), con la estrategia ganadora. Así solo cambia el tamaño. | si el tamaño del modelo cambia la calidad de las respuestas |

- En B2 la búsqueda tiene que ser exactamente la misma en los dos brazos. Si la reformulación entró en A5, sus reformulaciones salen de la caché del modelo de A5, y solo cambia el modelo que responde.
- **Qué modelo usar en B2 (pendiente de decidir).** Las dos opciones responden a preguntas distintas:

  | Opción | Qué pregunta responde | Qué necesita |
  |---|---|---|
  | **14b frente a 32b** (uno mayor; preferida) | ¿Mejoran las respuestas con un modelo mejor, o el límite está en la búsqueda (si el pasaje no llega, ningún modelo lo arregla)? Los dos son buenos modelos. | una GPU de 24 GB o más (el 32b ocupa unos 20 GB): L4 o A100 en Colab. No cabe en una T4 ni en el Mac. |
  | **7b frente a 14b** (uno menor) | ¿Se puede usar un modelo más rápido y ligero sin perder calidad? | cabe en una T4 de Colab y en el Mac |

  Preferimos 14b frente a 32b, porque dice más sobre el sistema: si el 32b apenas mejora, el cuello de botella es la búsqueda. Si no tenemos acceso a una GPU de 24 GB, hacemos 7b frente a 14b.
- Antes de la fase B hace falta `evaluar_generacion.py` (todavía no existe) y decidir cómo medimos las respuestas: las métricas automáticas (F1 frente a la referencia, si cita el pasaje correcto, si se abstiene cuando debe) y si además usamos un LLM como juez (D4–D6 del plan).

### Fase C: medida final
La configuración final se mide **una sola vez** sobre `test` (`--split test --confirmo-test`).

---

## 5. Test set: estado y lo que falta

`evaluacion/testset/testset.jsonl`: **150 preguntas** (100 en dev y 50 en test), con hp1, hp2 y hp3 equilibrados.

| Tipo | dev | test |
|---|---|---|
| factual-libro | 25 | 12 |
| factual-guion | 20 | 10 |
| comparativa | 25 | 13 |
| perturbada | 15 | 8 |
| no-respondible | 15 | 7 |
| referencia | **0** | **0** |

**Lo que está bien**
- Pasa las reglas del validador.
- Ningún pasaje de evidencia está a la vez en dev y en test.
- Las evidencias apuntan a unidades (párrafos y escenas), no a chunks, así que el test set sirve para cualquier tamaño de chunk.
- Muchas preguntas usan otras palabras que el texto, lo que prueba de verdad al buscador denso.
- Las no-respondibles son variadas, y las perturbadas son realistas.

### ⚠️ Pendiente antes de los experimentos

**1. Faltan preguntas que filtren por capítulo o por escena** (tipo `referencia`).
- **Problema:** ahora mismo ninguna pregunta nombra un capítulo o una escena, así que A3 no puede medir esos filtros: solo mediría el de obra.
- **Qué hacer:** añadir unas **8 a dev y 4 a test**. Por ejemplo: *"In chapter 6 of the first book, …"* o *"In scene 45 of the second film, …"*.

**2. No es realista que tantas preguntas nombren la obra.**
- **Problema:**
  - Las **67 factuales** (37 de libro y 30 de guion) empiezan todas por *"In the first/second/third book/movie"*, así que el filtro de obra se activa en todas ellas y en casi ninguna más (solo en una comparativa, la d057).
  - Una persona no pregunta así.
  - Además, los resultados de las factuales salen inflados, porque la búsqueda solo mira un tercio del corpus.
  - Y en A3 no se puede ver cómo se comporta la búsqueda cuando la pregunta no da pistas.
- **Qué hacer:** dejar algunas abiertas. En **un tercio de las factuales** (unas 20 en dev y 8 en test, repartidas entre libro y guion y entre las tres obras), quitar la obra pero mantener la fuente:
  - Antes: *"In the second movie, how does Harry kill the basilisk…?"*
  - Después: *"In the film, how does Harry kill the basilisk…?"*

  Al hacerlo hay que tener en cuenta tres cosas:
  - Solo en sucesos que **pasan en una única obra**. Si pasa algo parecido en otra (partidos de Quidditch, clases de Pociones, Peeves…), hay que dejar la obra; si no, la respuesta de referencia deja de ser la única correcta.
  - **Que no quede otra pista de la obra**: *"Chamber of Secrets"*, *"Philosopher's Stone"* o *"Prisoner of Azkaban"* activan el filtro igualmente.
  - Mantener "in the book" / "in the film": así la evidencia y la referencia siguen valiendo y no hay que volver a anotar nada.

### Pendiente antes de la fase B (generación)
**3.** Las **23 perturbadas solo tienen evidencia del libro**, aunque varias se responden también en la película (por ejemplo, la d077, quién abrió la Cámara, está en `hp2:script:sc133`).
- Para la búsqueda no importa, porque se mide cada fuente por separado.
- Al evaluar las respuestas sí importa: una cita correcta del guion contaría como fallo.

**4.** Revisar dos preguntas:
- **t039**: la referencia dice que el fantasma que se sienta junto a Malfoy no se nombra, pero es el Barón Sanguinario y parece que se le nombra en el mismo capítulo. Hay que comprobarlo y, si es así, añadir esa unidad a la evidencia.
- **d068**: libro y guion dicen prácticamente lo mismo, así que mide poco como comparativa.

**Detalle, no es un error:** las perturbadas nombran la obra de forma informal (*"book 1"*, *"the 2nd one"*). El filtro no lo reconoce y busca en las tres obras, lo cual está bien así.

---

## 6. Generación: estado de los prompts

- **Respuesta final de `por_fuente`** (la llamada 3): se ha reescrito para que responda solo a lo que se pregunta.
  - Antes comparaba siempre el libro y la película, aunque la pregunta fuera de una sola fuente.
  - Ahora sigue la misma regla que `una_llamada`: solo compara si la pregunta lo pide.
  - Se está ajustando la regla de las comparativas: que diga "in both…" cuando coinciden y que no pierda las citas.
- **Abstención:** lo que se marca como abstención es lo que ve el usuario en la respuesta final, en las dos estrategias. Así no se esconden alucinaciones.
- `por_fuente` se salta la llamada de una fuente sin pasajes, así que hace **como mucho 3 llamadas**.

---

## 7. Lista de pendientes

**Test set**
- [ ] Añadir preguntas que filtren por capítulo y por escena (~8 en dev y ~4 en test).
- [ ] Quitar la obra (dejando la fuente) en ~1/3 de las factuales (~20 en dev y ~8 en test).
- [ ] Completar la evidencia del guion en las perturbadas (antes de la fase B).
- [ ] Revisar t039 y d068.
- [ ] Volver a validar: `uv run python src/evaluacion/testset.py validar`.

**Experimentos**
- [ ] Fase A completa con `experimentos_busqueda.ipynb`, apuntando cada decisión en el Diario.
- [ ] Escribir la configuración ganadora en `recuperacion.toml`.
- [ ] Antes de la fase B: elegir `por_source` con la curva de Recall@k y escribirlo en `generacion.toml`.
- [ ] Decidir el modelo de B2 según la GPU que tengamos (32b si hay una de 24 GB o más; si no, 7b).

**Código**
- [ ] Limpieza pequeña:
  - el comentario de `[contexto]` en `generacion.toml` habla de 3 chunks;
  - el guion de hp3 en `ingesta.toml` pone "Chamber of Secrets";
  - falta `.DS_Store` en `.gitignore`;
  - `testset.py` tiene un `import json` sin usar.
- [ ] `evaluar_generacion.py` (fase B).
- [ ] Decidir si se usa un LLM como juez (D4–D6).