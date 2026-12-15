# Experimentos: estado y plan

Resumen de lo decidido sobre la evaluación del sistema, para que cualquiera del grupo se ponga al día.

**Estado (14 de diciembre de 2026)**
- La fase A (búsqueda) se ejecuta con `src/notebooks/experimentos_busqueda_colab.ipynb`. A1 está hecha; A2–A5 y las curvas de `por_source` están por cerrar.
- Para la fase B ya existe `src/evaluacion/juez.py` (responder, juzgar y comparar con un LLM como juez).
- Test set: 200 preguntas (150 dev, 50 test), 132 de dev con evidencia. Ver [sección 5](#5-test-set).

---

## 1. Qué se evalúa

El sistema responde preguntas sobre los libros y los guiones de hp1, hp2 y hp3 en dos fases:

1. **Búsqueda** (`src/busqueda/`): encuentra los chunks que sirven para responder. Busca **por separado en el libro y en el guion**; en cada fuente combina BM25 (palabras) y un buscador denso (`bge-base-en-v1.5`) con RRF. Se le pueden añadir tres piezas:
   - **filtros**: si la pregunta nombra una obra, un capítulo o una escena, solo se busca ahí;
   - **rerank**: un cross-encoder reordena los mejores candidatos;
   - **reformulación**: un LLM reescribe la pregunta antes de buscar. El LLM que responde recibe siempre la original.
2. **Generación** (`src/generacion/`): un LLM (`qwen2.5:14b`, con Ollama) responde citando los chunks.
   - `una_llamada`: una llamada con las dos fuentes;
   - `por_fuente`: una llamada por fuente con pasajes, más una tercera que escribe la respuesta final.

Orden de la evaluación: **fase A** (búsqueda), **fase B** (generación) y **fase C** (una sola medida final sobre `test`).

---

## 2. Cómo se evalúa la búsqueda

**Métricas** (solo preguntas con evidencia; cada pasaje se busca en el ranking de su fuente):

| Métrica | Qué mide |
|---|---|
| **Hit@k** | ¿Sale algún pasaje correcto entre los k primeros? |
| **Recall@k** | ¿Qué fracción de los pasajes correctos sale entre los k primeros? |
| **MRR** | ¿En qué puesto sale el primero? (1/puesto; 0 si no sale) |

k = 8 es el número de chunks de cada fuente que recibe el LLM; también se mide k = 1, 2, 3, 4, 5, 6, 10, 12, 15 y 20 para dibujar la curva de Recall@k. La métrica principal es **Recall@8**.

**Reglas para decidir**
- **Las piezas se añaden, no se quitan.** Se parte de la búsqueda sola y cada experimento añade **una** pieza a lo mejor del anterior.
- **En `dev` se decide con criterio, sin p ni intervalos** (con 132 preguntas, diferencias de unos 10 puntos pueden ser ruido). Se mira todo junto: las cuatro métricas en total y por tipo, cuántas preguntas mejoran o empeoran, el tiempo y la complejidad que añade la pieza. Si no hay una mejora clara, se queda lo más sencillo.
- **Vale igual en la fase B** (`juez.py comparar`): en dev solo hay medias, diferencia y cuántas preguntas mejoran, empeoran y empatan. Como los veredictos del juez son binarios, se fija un umbral antes de mirar: un brazo solo **mejora** si el balance neto (mejoran − empeoran) llega a **+umbral**, y solo **empeora** si llega a −umbral; entre medias es un **empate**. El neto tiene que ser de **al menos 5 preguntas** y además **superar 1,5 veces la raíz de las preguntas que cambian de veredicto** (con 10 que cambian, el umbral es 5; con 24, 8; con 50, 11). Si mejora, además tiene que compensar su coste; si empata, gana el más simple o barato. `juez.py comparar` enseña el neto, el umbral y esta lectura (`--margen` cambia el mínimo de 5, pero solo antes de mirar).
- **`test` se usa una sola vez**, al final, con la configuración ya elegida. Ahí sí hay IC 95 % (bootstrap pareado) y p (prueba de aleatorización pareada, bilateral), en `comparar.py` en la fase A y en `juez.py comparar` en la B. Es el único sitio donde se presenta como prueba.

**Por qué no hay p ni IC en dev.** En dev se prueban muchas configuraciones con las mismas preguntas, una detrás de otra, y cada paso parte del ganador del anterior. Un intervalo o una p calculados después de elegir al mejor exageran la mejora, porque se ha elegido justo el brazo al que el azar favoreció. Además, con 150 preguntas solo unas 20-25 cambian de veredicto entre dos brazos, así que el IC 95 % de la diferencia ronda ±5-7 puntos: si se exigiera que no incluyera el 0, casi siempre ganaría el brazo más simple por desempate, no por los datos. En dev la tarea es elegir; la prueba es la medida única en `test`.

**De dónde sale el umbral.** Si dos brazos fueran iguales, cada pregunta que cambia de veredicto tendría la misma probabilidad de mejorar que de empeorar, y el balance neto variaría solo por azar con una desviación típica igual a la raíz de las preguntas que cambian (con 25 que cambian, ±5). El umbral pide 1,5 veces esa desviación, y nunca menos de 5 preguntas. Entre dos brazos iguales, uno lo pasa por azar más o menos 1 de cada 15 veces en cada sentido; por eso, si el que mejora es más caro, además tiene que compensar su coste. Es un criterio para elegir, no una prueba (la prueba de los signos al 5 % pediría unas 2 veces la raíz), y sirve igual con menos preguntas (por ejemplo, B0 con 40-50), porque lo que cuenta es cuántas cambian, no el total.

**Cómo se calibró.** Con las 14 comparaciones de la fase A, ejecutadas con k = 8 y con k = 10 (`alternativas/k10/`). Entre las dos el ranking es idéntico y solo cambia dónde se corta, así que una regla razonable debería dar el mismo veredicto (mejora, empate o empeora) con las dos. En Recall@k:

| Regla | Comparaciones cuyo veredicto cambia con k | Veredictos que no son empate |
|---|---|---|
| neto ≥ 5 | 3 (A2 400, A5 expandida y A5 concatenar) | 13 |
| neto ≥ max(5, √d) | 3 (las mismas) | 13 |
| neto ≥ 7 | 1 (A3 filtros) | 7 |
| neto ≥ 2·√d (como la prueba de los signos) | 2 (A1b y A3 filtros) | 6 |
| **neto ≥ 5 y neto > 1,5·√d** | **0** | 8 |

(d = preguntas que cambian.) Con la regla elegida, todas las decisiones de la fase A salen igual que las que se tomaron: el híbrido gana a BM25 y al denso, los filtros mejoran, y A1b, A2, el rerank y la reformulación empatan, así que se queda lo más sencillo. La regla se ha calibrado con resultados de la fase A ya vistos, pero se fija **antes** de ejecutar la fase B, que es donde se aplica.

**Herramientas**

| Archivo | Para qué |
|---|---|
| `src/evaluacion/evaluar_recuperacion.py` | Mide **una** configuración (`--filtros`, `--rerank`, `--reformular` añaden piezas) y la guarda en `resultados/busqueda/<nombre>/`. |
| `src/evaluacion/comparar.py` | Compara dos ejecuciones guardadas pregunta a pregunta. |
| `src/evaluacion/figuras.py` | Tablas y figuras para la memoria (`figuras/busqueda/`). |
| `src/evaluacion/juez.py` | Fase B: responde el test set, lo juzga (correctitud y fidelidad) y compara configuraciones. |
| `src/notebooks/experimentos_busqueda_colab.ipynb` | Fase A completa, con una celda de decisión tras cada experimento. |

---

## 3. Decisiones tomadas sin experimento

| Decisión | Motivo |
|---|---|
| Buscar **por separado en libro y guion**, nunca juntos | Buscar todo junto es peor y BM25 funciona mejor con un índice por fuente. |
| **No filtrar por fuente** ("in the film" → solo guion) | Si el filtro se equivoca, el pasaje correcto no llega nunca al LLM. Ver [3.1](#31-por-qué-no-filtramos-por-fuente). |
| Las preguntas de una fuente siguen diciendo "in the book" / "in the film" | El LLM necesita saber de qué fuente se pregunta. En la búsqueda casi no influyen. Ver [3.2](#32-qué-hacen-in-the-book--in-the-film-en-una-pregunta). |
| Mantener la cabecera de los chunks (`[HP1 - BOOK - Chapter N: título]`; en el guion, `[HP1 - SCRIPT]`) | Lo útil es el título del capítulo; "book" y "HP1" casi no pesan en BM25. |
| **No experimentar** con el formato de la cabecera, la `k = 60` del RRF, `k1`/`b` de BM25, el solape ni el modelo denso | Se espera poco efecto. |
| No probar el rerank con peso 0,05 | Con ese peso solo deshace empates. |
| No probar `concatenar` en la reformulación | Solo si en A5 el LLM pierde nombres importantes a menudo. |
| B3 (reformulación también en la respuesta) descartado | El LLM que responde debe recibir siempre la pregunta original. |

### 3.1 Por qué no filtramos por fuente

1. **Un error del filtro no se arregla después.** Si quita una fuente, sus pasajes no llegan al LLM. Sin filtro, el LLM recibe las dos y elige según lo que pide la pregunta; no filtrar apenas cuesta nada.
2. **Es fácil filtrar cuando no toca.**
   - Comparativas que solo dicen una fuente: *"How does Hermione get the trio out of the Devil's Snare **in the book** compared to the script?"*. Con una regla "in the book → libro", **28 de las 38 comparativas** (de una versión anterior del test set) se habrían quedado solo con el libro.
   - "Book" dentro de la historia: *"What is the name of the book Lockhart signs for Harry?"*.
   - Quien pregunta se equivoca de fuente: *"In the film, what does Hagrid say about the letters?"* puede estar solo en el libro; sin filtro, el LLM puede decirlo.
3. **Hacerlo bien exigiría mucha maquinaria** (reglas por cada forma de nombrar las fuentes y sus excepciones) para ganar muy poco.

### 3.2 Qué hacen "in the book" / "in the film" en una pregunta

- **Al LLM que responde: ayudan y hacen falta.** Sin esa pista podría responder con el libro cuando la referencia está escrita con el guion, y la contaríamos como mala. La pista hace que la referencia sea única.
- **A la búsqueda: casi no influyen.** "film", "movie" y "script" apenas aparecen en los textos; "book" sí (libros dentro de la historia) y puede subir algún chunk, pero es ruido pequeño. Las obras ("in the first book") sí se quitan de la consulta al aplicar el filtro.

**Se vigila en A1:** si las comparativas recuperan claramente peor que el resto, se quitaría también "in the book / film" de la consulta. Mientras no haya problema, no se toca.

---

## 4. Plan de experimentos

### Fase A: búsqueda

| Paso | Qué se prueba | Se compara con | Qué se decide |
|---|---|---|---|
| **A1** | `bm25`, `denso`, `hibrido` (chunks de 300, k = 8) | entre ellos | el modo (por defecto, híbrido) |
| A1 (comprobación) | el ganador con 100 candidatos por ranking en vez de 30 | el ganador con 30 | si 30 bastan |
| A1b (si hace falta) | híbrido con peso 2 al buscador bueno | `a1_hibrido` | los pesos del RRF; solo si un buscador casi iguala al híbrido y el otro es mucho peor |
| **A2** | chunks de 200, 300 y 400 tokens con k = 12, 8 y 6 (**mismo texto por fuente**, unos 2.400 tokens) | el de 300 | el tamaño de chunk; si empatan, 300 |
| **A3** | + filtros | ganador de A2 | filtros sí o no |
| **A4** | + rerank (30 candidatos, peso 1 y 1000) | ganador de A3 | rerank sí o no, y con qué peso |
| **A5** | + reformulación (conservadora y expandida) | ganador de A4 | reformulación sí o no, y cuál |

La configuración ganadora se escribe en `src/config/recuperacion.toml`.

Qué mirar además: en **A1**, la curva de Recall@k; en **A2**, que el modelo denso no avise de chunks de más de 512 tokens; en **A3**, el resultado por tipo de pregunta; en **A5**, **fugas** (reformulaciones que ya contienen la respuesta) y si el LLM pierde nombres importantes.

### Fase B: generación

Sigue la misma regla: se cambia una cosa cada vez, sobre lo mejor del paso anterior. La búsqueda es **la misma en todos los brazos**.

| Paso | Qué se prueba | Qué se decide |
|---|---|---|
| **B0** | `por_source` (k) con los candidatos que deje la curva (8 y 10), con `una_llamada` y `qwen2.5:14b` | el menor k que no pierda calidad (se parte de 8) |
| **B1** | `una_llamada` frente a `por_fuente` (modelo actual) | la estrategia; se miran sobre todo las comparativas y que `por_fuente` no empeore las de una sola fuente |
| **B2** | el modelo actual frente a otro de distinto tamaño de la misma familia (Qwen2.5), con la estrategia ganadora | si el tamaño del modelo cambia la calidad |

En la fase A, el codo de la curva con la configuración final cae en 8 (a partir de ahí cada paso sube el Recall menos de 2 puntos). Los experimentos de A1 a A5 también se ejecutaron con k = 10 como k principal (A2 con 15, 10 y 8) y las decisiones salieron iguales; esa rama está en `alternativas/k10/`. En las pruebas sueltas de generación k = 10 respondió mejor que k = 8, así que lo comprobamos en B0.

**B0: `por_source` (cuántos chunks recibe el LLM de cada fuente).** Aquí la curva se queda corta: el Recall solo puede subir al pasar más chunks, así que no mide el motivo para no subir k, que es que cada chunk de más alarga el prompt y mete ruido al LLM. Por eso son dos pasos:
1. **Candidatos con la curva (fase A):** se prefiere el k más pequeño a partir del cual pasar más chunks sube el Recall menos de unos 2 puntos, y se toma ese k y sus vecinos.
2. **Confirmar con el juez (B0):** se responde `dev` con cada candidato, todo lo demás fijo, y se comparan correctitud y fidelidad con `juez.py comparar`. Se elige **el menor k que no pierda calidad** y se escribe en `[contexto] por_source` de `generacion.toml`.

Si el tiempo aprieta, B0 se puede hacer con 40–50 preguntas de dev. Ojo con `num_ctx` en `generacion.toml`: con k = 10 hay que subirlo (por ejemplo, a 12288) para que Ollama no recorte el prompt en silencio. Cambiar k no cambia la búsqueda, pero en A2 sí cambia la comparación: cada tamaño de chunk lleva su propio k.

**B2: qué modelo comparar** (pendiente de decidir):

| Opción | Qué pregunta responde | Qué necesita |
|---|---|---|
| **14b frente a 32b** (preferida) | ¿Mejoran las respuestas con un modelo mejor, o el límite está en la búsqueda? | GPU de 24 GB o más (L4 o A100 en Colab); no cabe en una T4 ni en el Mac |
| **7b frente a 14b** | ¿Se puede usar un modelo más ligero sin perder calidad? | cabe en una T4 y en el Mac |

En B2, si la reformulación entró en A5, sus reformulaciones salen de la caché, y solo cambia el modelo que responde.

**Qué se mide en B** (`juez.py`): correctitud (¿dice lo mismo que la referencia?) y fidelidad (¿lo que afirma lo dicen los pasajes que cita?). La fidelidad es la que detecta citas mal puestas; si sale baja, se arregla el prompt o se añade una comprobación de citas después de generar. Las no-respondibles se miran aparte.

### Fase C: medida final
La configuración final se mide **una sola vez** sobre `test` (`--split test --confirmo-test`).

---

## 5. Test set

`evaluacion/testset/testset.jsonl`: **200 preguntas** (150 dev, 50 test), hp1, hp2 y hp3 equilibrados.

| Tipo | dev | test |
|---|---|---|
| comparativa | 34 | 12 |
| factual-libro | 35 | 11 |
| factual-guion | 26 | 9 |
| perturbada | 22 | 7 |
| no-respondible | 18 | 7 |
| referencia (capítulo y escena) | 15 | 4 |

**Pendiente de comprobar** (venía de una versión anterior; revisar si ya se hizo):
- [ ] **Obra en las factuales.** Si casi todas empiezan por "In the first/second/third book/movie", el filtro de obra se activa en todas y los resultados salen inflados. Dejar un tercio sin obra (manteniendo "in the book/film"), solo en sucesos que pasan en una única obra y sin otra pista del título.
- [ ] **Perturbadas** con evidencia solo del libro, aunque se respondan también en el guion (por ejemplo, d077 en `hp2:script:sc133`). Importa en la fase B: una cita correcta del guion contaría como fallo.
- [ ] **t039** (el fantasma junto a Malfoy: ¿se nombra al Barón Sanguinario?) y **d068** (libro y guion dicen casi lo mismo).
- [ ] Volver a validar: `uv run python src/evaluacion/testset.py validar`.

---

## 6. Generación: estado de los prompts

- La respuesta final de `por_fuente` solo compara si la pregunta lo pide, igual que `una_llamada`. Sigue ajustándose la regla de las comparativas (decir "in both…" cuando coinciden y no perder citas).
- **Abstención:** es lo que ve el usuario en la respuesta final, en las dos estrategias, así no se esconden alucinaciones.
- `por_fuente` se salta una fuente sin pasajes: hace **como mucho 3 llamadas**.
- Las reglas de `una_llamada` (usar solo los pasajes, citar solo si el pasaje contiene el dato, incluir todas las respuestas, abstenerse, comparar solo si se pide, ser conciso) no han cambiado desde noviembre. Ahora el prompt cubre los tres títulos, así que una pregunta sin título compite con hp1, hp2 y hp3 a la vez.

---

## 7. Pendientes

**Experimentos**
- [ ] Cerrar la fase A (A2–A5) y escribir la configuración ganadora en `recuperacion.toml`.
- [ ] B0: elegir `por_source` (curva + juez) y escribirlo en `generacion.toml`.
- [ ] B1 y B2 con `juez.py`; decidir el modelo de B2 según la GPU.
- [ ] Fase C sobre `test`.

**Test set:** lo de la [sección 5](#5-test-set).

**Código**
- [ ] Limpieza pequeña: el comentario de `[contexto]` en `generacion.toml` habla de 3 chunks; el guion de hp3 en `ingesta.toml` pone "Chamber of Secrets"; falta `.DS_Store` en `.gitignore`; `testset.py` tiene un `import json` sin usar.
- [ ] Revisar las citas si la fidelidad del juez sale baja.
