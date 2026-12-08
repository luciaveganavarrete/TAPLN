# Memoria técnica del sistema RAG sobre la saga *Harry Potter*

---

## Índice

1. Introducción
2. Fase 1: extracción del texto de los PDFs
3. Fase 2: segmentación en unidades
4. Fase 3: troceado en chunks
5. Fase 4: indexado léxico y semántico
6. Fase 5: búsqueda híbrida
7. Fase 6: generación de la respuesta
8. Recorrido completo de una pregunta
9. Secciones pendientes

---

## 1. Introducción

### 1.1. Contexto y objetivo

Se desarrolló un sistema que es capaz de responder preguntas (en inglés) sobre la saga de Harry Potter utilizando exclusivamente
fuentes locales: los libros y los guiones de las películas.

Se eligieron dos versiones de la misma historia para que el sistema, además de responder preguntas sobre cada una, pueda compararlas. Las preguntas comparativas permiten observar cómo se recoge un mismo suceso en el libro y en el guión y, a la vez, sirven para comprobar que el sistema recupera y combina correctamente la información de las dos fuentes.

### 1.2. Corpus

El corpus está formado por los tres primeros títulos de la saga, cada uno con su libro y su guion:

| Título | Libro | Guion |
|---|---|---|
| hp1 | *Harry Potter and the Sorcerer's Stone*: 17 capítulos, 2.955 párrafos | 133 escenas (numeradas de la 1 a la 191) |
| hp2 | *Harry Potter and the Chamber of Secrets*: 18 capítulos, 3.186 párrafos | 119 escenas |
| hp3 | *Harry Potter and the Prisoner of Azkaban*: 22 capítulos, 4.172 párrafos | 140 escenas |

Los saltos en la numeración de las escenas también están en los guiones originales (son escenas marcadas como `OMITTED`), así que no se ha perdido texto al extraerlo.

Como las dos fuentes tienen una estructura muy distinta (el libro se divide en capítulos y párrafos y el guion tiene cabeceras de escena, acciones, nombres de personaje, acotaciones y diálogos),cada una necesita sus propias reglas al segmentar, trocear e indexar.

### 1.3. Principios de diseño

Hay una serie de criterios que se aplicaron en todo el sistema y que explican muchas de las decisiones concretas:

1. **Todo en local y sin claves.** El texto tiene copyright, así que no se envía a servicios externos. Los modelos de embeddings y de reranking se ejecutan con `sentence-transformers` y el LLM se sirve en local con Ollama.
2. **Reproducibilidad.** Toda la configuración está en archivos TOML, el LLM se llama con temperatura 0 y sus respuestas se guardan en una caché. Con la misma configuración se obtiene siempre el mismo resultado.
3. **Fases separadas que se comunican por archivos.** Cada fase lee lo que guardó la anterior y guarda su propia salida. Así se puede repetir una fase (por ejemplo, volver a trocear con otros parámetros) sin repetir las anteriores, que son más lentas.
4. **El mismo código para todos los títulos.** Las diferencias entre PDFs (márgenes, sangrías, fuentes) son parámetros de configuración, nunca condiciones del tipo `if titulo == "hp2"` en el código. Para añadir un título basta con declarar sus fuentes y revisar sus estadísticas.
5. **Identificadores estables.** Cada párrafo y cada escena tienen un id que no depende de cómo se trocee (`hp1:book:ch03:p012`, `hp1:script:sc045`). Las preguntas de evaluación apuntan a estos ids, de modo que siguen siendo válidas aunque cambie el tamaño de los chunks.
6. **Parar con un mensaje claro.** Si falta un parámetro, si un valor no es válido o si los índices no corresponden a los chunks actuales, el programa se detiene y avisa, en vez de seguir con un valor por defecto sin decir nada.

### 1.4. Arquitectura general

El sistema es una cadena de seis fases. Las cuatro primeras preparan el corpus y solo se ejecutan una vez (o cuando cambia su configuración). Las dos últimas se ejecutan con cada pregunta.

```
                         PREPARACIÓN DEL CORPUS (fuera de línea)

  PDFs ──(1) extraer.py──► palabras con coordenadas, por página
       ──(2) procesar.py─► unidades: párrafos (libro) y escenas (guion)   [contrato I1]
       ──(3) trocear.py──► chunks de libro y guion                        [contrato I2]
       ──(4) embeber_bm25.py + embeber_denso.py
                         ──► un índice BM25 y uno denso por fuente (book, script)

                          RESPUESTA A UNA PREGUNTA (en línea)

  pregunta ──(5) BuscadorHibrido.buscar_pregunta──► chunks del libro y del guion  [I3]
              filtros · reformulación opcional · BM25 + denso · RRF · rerank opcional
           ──(6) Respondedor.responder──► respuesta con citas                      [I4]
              prompt · LLM local (Ollama) · validación de citas
```

Cada fase corresponde a un paquete del código:

| Fase | Paquete y módulos | Entrada | Salida |
|---|---|---|---|
| 1. Extracción | `ingesta/extraer.py` | PDFs | Texto y palabras con coordenadas por página |
| 2. Segmentación | `ingesta/procesar.py`, `libro.py`, `guion.py`, `utilidades.py` | Texto crudo | Unidades (párrafos y escenas) |
| 3. Troceado | `chunking/trocear.py`, `segmentar.py` | Unidades | Chunks |
| 4. Indexado | `embeddings/embeber_bm25.py`, `embeber_denso.py` | Chunks | Índices BM25 y densos por fuente |
| 5. Búsqueda | `busqueda/buscar.py`, `indices.py`, `filtros.py`, `reformular.py`, `rerank.py` | Pregunta e índices | Chunks ordenados por fuente |
| 6. Generación | `generacion/responder.py`, `prompt.py`, `preguntar.py` | Pregunta y chunks | Respuesta, citas y metadatos |

El paquete `comun/` contiene lo que usan varias fases: la lectura de TOML y JSONL y la construcción de rutas (`archivos.py`), la lectura de los chunks y el cálculo de su huella (`chunks.py`) y el cliente del LLM (`llm.py`), que usan tanto la búsqueda (para reformular) como la generación.

### 1.5. Contratos entre fases

Las fases se pasan los datos con una estructura fija. Mientras se respete, se puede reescribir una fase sin tocar las demás.

| Contrato | Entre | Estructura |
|---|---|---|
| I1 | Segmentación -> troceado | `{unit_id, title, source, chapter \| scene, text, meta}` |
| I2 | Troceado -> indexado y búsqueda | `{chunk_id, source, unit_ids, text, meta}` |
| I3 | Búsqueda -> generación | `{fuente: [{chunk_id, source, text, score, rank_bm25, rank_denso, ...}]}` |
| I4 | Salida del sistema | `{question, answer, contexts, citations, invented_citations, abstained, ...}` |

### 1.6. Configuración y ejecución

La configuración está repartida en cuatro archivos TOML, uno por bloque del sistema:

| Archivo | Contenido |
|---|---|
| `ingesta.toml` | PDFs y parámetros de maquetación de cada fuente (un `[[fuente]]` por título y tipo) |
| `chunking.toml` | Títulos a trocear, tamaños de chunk, solape y estimación de tokens |
| `recuperacion.toml` | Parámetros del indexado (BM25, modelo denso) y de la búsqueda (RRF, reranker, reformulación, filtros) |
| `generacion.toml` | LLM (modelo, temperatura, contexto, caché), estrategia de respuesta y número de chunks por fuente |

Se usó TOML porque Python 3.11 ya trae `tomllib`, así que no hace falta ninguna dependencia más. `recuperacion.toml` separa los parámetros que obligan a reindexar (bloque INDEXADO) de los que solo afectan a la búsqueda (bloque BÚSQUEDA). Los segundos se pueden cambiar en los experimentos sin regenerar nada.

El proyecto se gestiona con `uv` y usa muy pocas dependencias: `pdfplumber` para la extracción, `numpy` para las matrices densas y `sentence-transformers` para el modelo denso y el reranker. El cliente de Ollama y el resto del código solo usan la biblioteca estándar. Las fases 1 a 4 se pueden lanzar seguidas con un único script, que se para en el primer error.

### 1.7. Dónde van los experimentos

Cada experimento se explica dentro del apartado de la fase que modifica, en una subsección final llamada «Experimentos». Se hizo así porque cada experimento pone a prueba una decisión concreta (tamaño de chunk, peso del RRF, estrategia de respuesta…), y leerlo junto a la explicación de esa decisión permite entender por qué se mantuvo o se cambió. Lo que comparten todos los experimentos (las preguntas, las métricas y la forma de medir) se explicará una sola vez en la sección de evaluación.

Todos los experimentos seguirán la misma plantilla:

> **Experimento X.Y: título**
> - **Objetivo:** qué decisión se pone a prueba.
> - **Configuraciones comparadas:** valores de los parámetros en cada variante.
> - **Resultados:** tabla con las métricas.
> - **Conclusión:** qué configuración se mantiene y por qué.

Los huecos reservados llevan la etiqueta **`[EXPERIMENTO PENDIENTE]`** y una lista de candidatos sacados del plan del proyecto. Son solo orientativos: los experimentos definitivos aún no están decididos.

---

## 2. Fase 1: extracción del texto de los PDFs

### 2.1. Qué se hace y por qué

La primera fase convierte cada PDF en un archivo JSONL con una línea por página. En cada línea se guarda el texto de la página y, sobre todo, cada palabra con su posición: `x0` (distancia al borde izquierdo) y `top` (distancia al borde superior). En esta fase no se limpia ni se interpreta nada.

Se guarda la posición de cada palabra porque en estos documentos la maquetación también es información, y el texto plano la pierde. En el guion, la sangría es lo único que distingue de forma fiable una cabecera de escena, una acción, un nombre de personaje, una acotación y un diálogo. En el libro, la sangría indica dónde empieza un párrafo y el texto centrado identifica membretes, carteles o versos.

Se eligió `pdfplumber` (versión 0.11.10) porque da las coordenadas de cada palabra de forma sencilla. Se descartaron otras opciones: `pypdf` no da las sangrías y habría obligado a adivinar la estructura por las mayúsculas; PyMuPDF es más rápido pero tiene licencia AGPL; `pdftotext -layout` es una herramienta externa a Python; y Docling o `unstructured` son demasiado para unos PDFs que ya traen el texto.

La extracción se separó del procesado porque es la parte lenta y solo depende de los PDFs, mientras que las reglas de segmentación cambian a menudo. Con la salida guardada en disco, cada cambio en las reglas solo obliga a repetir la fase 2.

### 2.2. Cómo se implementa

`extraer.py` recorre las fuentes de `ingesta.toml` con `fuentes_por_titulo` (`comun/archivos.py`). Esta función convierte la lista de bloques `[[fuente]]` en un diccionario `{titulo: {tipo: parámetros}}` y avisa si hay alguna fuente repetida. Para cada fuente, `extraer_pdf` abre el PDF y escribe por cada página un registro con:

- `page`, `width` y `height`;
- `text`: el texto que devuelve `extract_text()`, solo como referencia;
- `words`: las palabras de `extract_words()`, cada una con `text`, `x0` y `top` redondeados a una décima de punto.

Durante el desarrollo se vio que pedir a `extract_words` los atributos de fuente (`fontname`, `size`) daba problemas: `pdfplumber` parte las palabras donde cambia la fuente y mete espacios que no están en el PDF (por ejemplo, entre una comilla y el texto en cursiva que va detrás). Al quitar esos atributos desaparecieron entre el 80 % y el 90 % de los espacios falsos.

El nombre y el sitio de todos los archivos que genera el sistema se deciden en una única función, `ruta` (`comun/archivos.py`), así que si hay que cambiarlos se cambian solo ahí.

Se guarda un archivo con las páginas extraídas de cada libro y de cada guion.

---

## 3. Fase 2: segmentación en unidades

La segunda fase convierte las palabras con coordenadas en unidades con sentido: párrafos en el libro y escenas en el guion. La dirige `procesar.py`, que para cada título llama a la función de cada tipo de fuente (`PROCESADORES = {"book": procesar_libro, "script": procesar_guion}`) y guarda tres cosas:

- las unidades (contrato I1), que es lo que lee la fase 3;
- lo mismo en texto plano, para poder revisarlo a mano;
- unas estadísticas con recuentos para comprobar que la segmentación ha salido bien (capítulos, párrafos, uniones entre páginas, saltos de numeración…).

Las dos segmentaciones empiezan igual, con `agrupar_lineas` (`ingesta/utilidades.py`): las palabras se ordenan de arriba abajo y se juntan en la misma línea si su `top` se diferencia en 3 pt o menos. De cada línea se guarda su sangría (el `x0` de su primera palabra), su altura y su texto.

### 3.1. Libro: capítulos y párrafos

**Qué se hace.** Cada párrafo del libro es una unidad con id `<titulo>:book:chNN:pNNN`. El número de párrafo vuelve a empezar en cada capítulo.

**Por qué el párrafo.** Es la unidad natural de un texto narrado: no corta ideas, respeta la estructura del libro y da citas fáciles de leer. Partir el texto en ventanas de tamaño fijo es más sencillo, pero corta frases y escenas por la mitad. El tamaño se ajusta después, en la fase de troceado, juntando párrafos seguidos.

**Cómo se implementa** (`segmentar_libro` en `ingesta/libro.py`). Se recorren en orden las líneas de todas las páginas, con un párrafo «abierto» al que se van añadiendo líneas:

1. **Cabecera de capítulo.** Una línea que es exactamente `CHAPTER\s*\d+` (en mayúsculas o minúsculas) abre un capítulo nuevo, y la línea siguiente es su título. Los capítulos se numeran por orden de aparición, sin leer el número escrito. Una primera versión traducía `ONE`, `TWO`… con un diccionario y fallaba con formatos como `TWENTY-ONE`. La expresión acepta `Chapter12` sin espacio porque así aparece en el PDF de hp3, y no exige negrita porque hay texto normal en negrita (la carta *howler* de hp2) que no se debe descartar.
2. **Texto anterior al capítulo 1** (portada, créditos): se descarta y se cuenta.
3. **Separadores de escena** (`* * *`): se omiten, cierran el párrafo anterior y se cuentan.
4. **Inicio de párrafo.** Una línea con sangría mayor que `sangria_parrafo[0]` (90 pt) empieza un párrafo nuevo. El texto normal empieza en 72 pt y la primera línea de un párrafo en 94,5 pt. Antes se usaba el espacio vertical entre líneas, pero con los PDFs actuales los dos criterios coincidían al 100 %, así que se dejó solo la sangría.
5. **Párrafos que siguen en la página siguiente.** Si la primera línea de una página no tiene sangría, es que el párrafo anterior continúa. Estas uniones se cuentan en las estadísticas.

Al final, `_unir_bloques` junta en una sola unidad los trozos que no son prosa y que el PDF separa línea a línea. Por un lado, membretes y carteles (líneas centradas seguidas, con `x0 > 100`). Por otro, listas, direcciones, firmas, cartas y versos, que se reconocen porque van entre dos espacios verticales grandes (de al menos `hueco_bloque = 40` pt). Si no hay espacio de cierre pero la primera línea abre comillas, se junta hasta la línea que las cierra. Sin este paso, la lista de material de Hogwarts o la canción del Sombrero Seleccionador darían una unidad por línea, que sola no sirve como evidencia. Se juntaron 17, 8 y 8 bloques en hp1, hp2 y hp3.

Cada unidad guarda en `meta` el título del capítulo y las páginas del PDF en las que está.

### 3.2. Guion: escenas

**Qué se hace.** Cada escena es una unidad con id `<titulo>:script:scNNN`. El número es el del guion original, con letra si la tiene (como en `sc045A`).

**Por qué la escena.** Es la unidad natural del guion, y su cabecera ya indica el lugar y el momento. Partirla por tokens cortaría los diálogos y separaría las líneas de su contexto.

**Cómo se implementa.** Se hace en dos pasos, en `ingesta/guion.py`.

*Paso 1: clasificar las líneas y juntarlas en bloques* (`extraer_elementos`). Se salta la portada (la primera página) y se recorren las líneas de cada página:

1. Se descartan las líneas que están por encima de `margen_superior` (el número de página y el título repetido arriba) y las marcas de maquetación que no son texto: `(CONTINUED)`, `(MORE)`, `4 CONTINUED: 4`, `3 OMITTED 3` y similares (expresión `_RUIDO`).
2. Cada línea se clasifica por su sangría con `_tipo_linea`, usando rangos medidos en cada PDF y guardados en `ingesta.toml`. En hp1, por ejemplo: número de escena 75–85 pt, acción 105–115, diálogo 175–185, acotación 210–220, personaje 240–260 y transición desde 380. Los guiones de hp2 y hp3 tienen otra maquetación y sus propios rangos. Si una línea no cae en ningún rango se trata como acción, para no perder texto, y se anota en las estadísticas.
3. Una línea con sangría de número de escena solo cuenta como cabecera si tiene el formato `12 INT. ... 12`, con el número repetido a los dos lados (expresión `_CABECERA`). Así no se confunde con una cabecera una acción que empiece por un número.
4. Una línea con sangría de acotación que no empieza por `(` se trata como acción: es texto centrado, como un cartel.
5. Las líneas seguidas de acción, diálogo o acotación se juntan en un mismo bloque, salvo que haya entre ellas un espacio vertical mayor que `salto_bloque` (18 pt) o que la acotación anterior ya se haya cerrado con `)`. Los nombres de personaje y las transiciones siempre empiezan bloque nuevo.

El resultado es una lista de elementos `{scene, type, text, page}` en el orden del guion.

*Paso 2: montar las escenas* (`componer_escenas`). Los elementos se agrupan por número de escena y el texto se reconstruye de forma que se entienda sin la maquetación:

```
INT. HOGWARTS - GREAT HALL - NIGHT

Acción descriptiva...

HARRY: (whispering) Diálogo de Harry...
```

La acotación se pone delante del diálogo al que acompaña. Si una acotación no va seguida de diálogo (un error de maquetación del original), se deja como línea suelta y se anota como «huérfana», para no perder texto.

Cada escena guarda en `meta` la cabecera completa, separada en `int_ext`, `location` y `time` (`_partir_cabecera`), los personajes que hablan y las páginas del PDF.

*Comprobaciones.* `procesar_guion` guarda la primera y la última escena, los saltos de numeración (escenas seguidas cuyos números no son consecutivos) y el principio del último elemento, que tiene que ser una transición final como `FADE TO BLACK`. Esto último confirma que el guion no se ha cortado. Todos los saltos de los tres guiones corresponden a escenas marcadas como `OMITTED` en el original.

### 3.3. Limpieza mínima

El texto no se corrige. Al principio se hizo un sistema de corrección con un diccionario de 53 entradas (guiones perdidos, palabras pegadas, caracteres raros, errores de OCR y erratas del propio guion) y un detector de anomalías que generaba un informe para revisarlo a mano. El profesor indicó que se ignorasen las erratas, los errores de OCR y la forma de hablar de los personajes, así que se quitó todo. El efecto es pequeño: cada error aparece una sola vez entre miles de párrafos y los embeddings soportan bien una palabra mal escrita. Solo puede afectar a una búsqueda léxica exacta de esa palabra.

Lo único que se normaliza es el campo de metadatos `meta.characters`, no el texto. La función `personajes_de` quita las marcas `(O.S.)`, `(V.O.)` y `(CONT'D)`, separa los nombres unidos con `/` cuando hablan varios personajes a la vez, quita la puntuación final (`HAGRID.` -> `HAGRID`) y cambia un cero pegado a una letra por una O (`R0N` -> `RON`). Sin esto, `RON` y `R0N` serían dos personajes distintos y un filtro por personaje no encontraría esas escenas. Como es un campo de metadatos y no texto del documento, no va en contra de la indicación de no corregir el texto.

### 3.4. Identificadores estables

Los ids se generan en `ingesta/utilidades.py` (`id_parrafo` e `id_escena`) y empiezan por el título. Así nunca coinciden ids de títulos distintos y la búsqueda puede filtrar por título mirando solo el principio del id. El capítulo se escribe siempre con dos cifras y la escena con tres, para que no se pueda confundir un prefijo de capítulo con uno de escena.

### 3.5. Experimentos

> **[EXPERIMENTO PENDIENTE]** Hueco reservado para los experimentos sobre la ingesta.
> Candidatos orientativos: efecto de limpiar el texto frente a dejarlo sin corregir (E14 del plan), efecto de juntar o no los bloques que no son prosa.

---

## 4. Fase 3: troceado en chunks

### 4.1. Qué se hace y por qué

Las unidades de la fase anterior no tienen un tamaño adecuado para indexarlas: hay párrafos de una sola línea y escenas de varias páginas. Esta fase junta o parte las unidades en chunks de un tamaño controlado. Los chunks son los fragmentos que se indexan, se recuperan y se le pasan al LLM.

Elegir el tamaño es buscar un equilibrio. Un chunk pequeño es más preciso porque lleva poco texto que no tiene que ver con la pregunta, pero puede quedarse sin el contexto necesario para entenderlo. Uno grande da más contexto, pero diluye la frase importante y ocupa más sitio en el prompt. Para empezar se eligieron chunks de unos 300 tokens, con un máximo de 450 y un solape de unos 50. Es menos que los 512–1024 habituales, porque la mayoría de preguntas previstas son factuales y buscan un dato concreto. Este valor se revisará en los experimentos.

En las dos fuentes se cumplen dos reglas: un chunk nunca mezcla capítulos ni escenas, y nunca se corta un párrafo o una intervención por la mitad, salvo que sean más largos que el máximo.

### 4.2. Organización del código

La lógica está en `segmentar.py`, que no lee ni escribe archivos: recibe unidades y devuelve chunks. Gracias a eso se puede probar con tests unitarios. `trocear.py` se encarga de leer y guardar los datos, añadir la cabecera del libro y calcular las estadísticas.

Los tamaños se miden con una función `contar(texto)` que se pasa como parámetro. La que se usa por defecto (`crear_contador`) es una estimación: número de palabras × 1,5, redondeado hacia arriba, que es el factor que dan los apuntes de la asignatura. Como se pasa como parámetro, se puede cambiar por el tokenizador real de un modelo sin tocar el resto del código. En la fase de indexado se comprueba con el tokenizador real que ningún chunk pasa del límite del modelo denso (sección 5.3).

### 4.3. Algoritmo común de empaquetado

El libro y el guion usan la misma función, `empaquetar`, que agrupa una lista de piezas en chunks. Una pieza es un trozo de texto que no se corta: un párrafo, una acción o una intervención. Cada chunk (`Grupo`) separa sus piezas propias de las piezas de solape, que se repiten del chunk anterior. Los pasos son:

1. Se empieza un chunk con el solape del chunk anterior. Si el solape más la primera pieza nueva no caben en el máximo, se renuncia al solape: es mejor un chunk sin solape que uno que pase del tope.
2. Se van añadiendo piezas mientras no se llegue al `objetivo` y la siguiente pieza no haga pasar del `maximo`. Siempre entra al menos una pieza, así que el bucle siempre avanza.
3. Si hay una función de corte preferente (solo en el guion), se le pregunta si hay un sitio mejor para cortar. Si lo hay, las piezas que sobran pasan al chunk siguiente.
4. Se calcula el solape del chunk siguiente.
5. Al final, si el último chunk aporta menos de `minimo` tokens nuevos (100) y cabe junto al anterior, se juntan, para no dejar trozos muy pequeños al final de un capítulo o escena.

El parámetro `base` son los tokens que llevan todos los chunks (la cabecera que se repite), y se restan del espacio disponible.

**Solape.** La función `_solape_por_tokens` coge piezas enteras del final del chunk, de atrás hacia delante, hasta llegar a unos 50 tokens y sin pasar de 100. Se usan piezas enteras y no exactamente 50 tokens porque, con un límite estricto, el 64 % de los chunks del libro se quedaba sin solape (el último párrafo suele tener más de 50 tokens). Si la última pieza sola ya pasa del tope, se repiten solo sus últimas frases completas. El solape sirve para que, si la respuesta está justo en el límite entre dos chunks, aparezca entera en al menos uno de ellos.

**Piezas demasiado largas.** `dividir_texto` las parte por frases (sin cortar después de `Mr.`, `Mrs.`, `Dr.`…) y, si una frase sola tampoco cabe, por palabras.

### 4.4. Libro

`trocear_libro` agrupa los párrafos por capítulo (`itertools.groupby`) y trocea cada capítulo por separado, con un párrafo por pieza. Cada chunk tiene un id como `hp1:book:ch03:c004` (capítulo y número de chunk dentro del capítulo) y guarda en `meta`:

- `unit_ids`: los párrafos que contiene, incluidos los del solape;
- `chapter`, `chapter_title`, `pages` y `context` (`Chapter 3: The Letters from No One`);
- `n_tokens`, `overlap_tokens` y `overlap_unit_ids`;
- `part` y `n_parts`: qué número de chunk es dentro del capítulo.

El número de chunk cambia si cambia la configuración, pero los `unit_ids` no. Por eso la evidencia de la evaluación se guarda con ids de unidad.

### 4.5. Guion

`trocear_guion` trata cada escena por separado:

- **Si la escena cabe en 450 tokens**, es un solo chunk con todo su texto y sin solape. Es el caso más habitual.
- **Si no cabe**, el cuerpo de la escena se divide en piezas (cada acción y cada intervención `PERSONAJE: ...`) y se empaqueta con tres diferencias respecto al libro:
  1. **Cada trozo empieza con la cabecera de la escena**, para que ningún chunk pierda el lugar y el momento. Sus tokens cuentan como `base`.
  2. **Se prefiere cortar antes de una acción** (`_cortar_antes_de_accion`). Si el corte natural cae en mitad de una conversación, se retrocede hasta la última acción que deje el chunk con al menos el 60 % del objetivo (`corte_en_accion = 0.6`). Una acción suele indicar un cambio de momento dentro de la escena, así que es mejor sitio para cortar que un diálogo.
  3. **El solape conserva el hablante.** Si solo se repite el final de una intervención larga, se le pone delante el nombre del personaje para que no quede sin hablante. Lo mismo pasa al partir una intervención que pasa del máximo.

El id es el de la escena más el número de trozo (`hp1:script:sc045:c001`), y `meta` copia los metadatos de la escena (`characters`, `location`, `time` y `pages` de toda la escena).

### 4.6. Cabecera del libro

Un chunk de libro suelto puede ser difícil de entender: «He handed it over» no dice quién ni cuándo. Para darle contexto sin coste extra, `trocear.py` pone delante del texto de cada chunk del libro una cabecera con el título, la fuente y el capítulo:

```
[HP1 - BOOK - Chapter 4: The Keeper of the Keys]
<texto del chunk>
```

La cabecera va dentro del campo `text`, así que la ven BM25, el modelo denso, el reranker y el LLM. En el guion no se pone porque cada trozo ya empieza por la cabecera de su escena, y repetirla solo gastaría tokens.

Al pasar a tres títulos se vio que, como la cabecera se añadía después de empaquetar, once chunks pasaban del máximo (hasta 467 tokens). Para arreglarlo, `trocear_libro` recibe ahora la función que genera la cabecera y cuenta sus tokens como `base` dentro del máximo, igual que la cabecera de escena del guion. Los chunks más grandes pasaron a tener 440, 438 y 446 tokens.

### 4.7. Salidas y comprobaciones

Para cada título se guardan los chunks del libro y del guion juntos (contrato I2) y unas estadísticas con los parámetros usados junto con el número de chunks, la distribución de tamaños (mínimo, mediana, media, percentil 90 y máximo), los chunks con solape, los capítulos y las escenas enteras y partidas. Al guardar los parámetros junto a las cifras se pueden comparar configuraciones distintas. Antes de escribir se comprueba que no haya ningún `chunk_id` repetido.

Con la configuración actual hay 1.634 chunks de libro y 591 de guion para los tres títulos.

### 4.8. Experimentos

> **[EXPERIMENTO PENDIENTE]** Hueco reservado para los experimentos sobre el troceado.
> Candidatos orientativos: tamaño de chunk y solape (E2), forma de segmentar —tamaño fijo, párrafo/escena, padre-hijo— (E3), efecto de la cabecera del libro (E7).

---

## 5. Fase 4: indexado léxico y semántico

### 5.1. Qué se hace y por qué

Esta fase prepara los índices que permiten buscar chunks rápido. Se hacen dos tipos de índice, porque cada uno encuentra un tipo de coincidencia distinto:

- **BM25 (léxico)** puntúa según las palabras que comparten la pregunta y el chunk, dando más peso a las palabras raras. Funciona bien con nombres propios y términos poco frecuentes («Quirrell», «forehead»), en los que un modelo semántico puede fallar.
- **Embeddings densos (semántico)** convierten cada texto en un vector que representa su significado. Dos textos que dicen lo mismo quedan cerca aunque no compartan palabras («mark on his head» y «scar»).

Los dos se complementan y se usan juntos en la búsqueda (sección 6).

**Un índice por fuente.** De cada tipo se hace un índice para `book` y otro para `script`, cada uno con los chunks de todos los títulos. No se hizo un índice único ni uno por título por estos motivos:

- la `idf` de BM25 depende de en cuántos chunks aparece una palabra, y mezclar narración y guion la distorsionaría para nombres como «Harry» o «Hogwarts»;
- la longitud media de los chunks (`avgdl`) es muy distinta en el libro y en el guion;
- el guion tiene palabras de formato (`INT`, `EXT`, `CUT`, `FADE`…) que necesitan su propia lista de palabras vacías;
- un índice por título tampoco tiene sentido, porque lo rara que es una palabra se tiene que medir en todo el corpus en el que se busca.

El título ya va al principio de cada `chunk_id`, así que para filtrar por título no hacen falta índices separados. Añadir un título no crea índices nuevos: solo añade filas a los que ya hay.

Los chunks de cada fuente se leen con `chunks_por_source` (`comun/chunks.py`), que recorre los títulos de la configuración y se queda con los de esa fuente.

### 5.2. Índice BM25

Está en `embeber_bm25.py` y no usa librerías externas.

**Tokenización** (`tokenizar`). El texto se pasa a minúsculas y se parte en secuencias de letras y números. El apóstrofo no forma parte de la palabra, así que `didn't` y `didn’t` (con apóstrofo recto o curvo) dan lo mismo, y `harry's` da `harry`, que coincide con `harry` en la pregunta. Los restos de las contracciones (`t`, `s`, `ll`, `ve`…) se quitan como palabras vacías. No se usó el tokenizador de NLTK o spaCy porque sería una dependencia más para algo que se resuelve con una expresión regular.

**Palabras vacías.** Se quitan las palabras funcionales del inglés. Sin hacerlo, en una pregunta como «What does Harry have on his forehead?», los chunks largos con muchos *does/have/his* sumaban puntos y quedaban por delante del que tenía *forehead*. Se mantuvieron a propósito las negaciones (`no`, `not`), los verbos de diálogo (`said`, `told`), los números y los nombres propios, porque pueden ser parte de la pregunta o de la respuesta. En el guion se quitan además palabras de formato (`int`, `ext`, `cut`, `fade`, `continued`, `cont`, y la `o` y la `v` que quedan de `O.S.` y `V.O.`). No se quitó `match`, aunque exista la transición `MATCH CUT`, porque en el corpus casi siempre es una palabra normal («Quidditch match»). Las palabras vacías se quitan igual al indexar y al buscar.

**Peso de cada palabra.** El peso de una palabra `t` en un chunk `d` es:

```
peso(t, d) = idf(t) · f(t,d) · (k1 + 1) / ( f(t,d) + k1 · (1 − b + b · |d| / avgdl) )
idf(t)     = log( 1 + (N − df(t) + 0,5) / (df(t) + 0,5) )
```

con `k1 = 1,5`, que hace que repetir una palabra no multiplique su peso, y `b = 0,75`, que compensa la longitud del chunk. Se usa la `idf` de Lucene, con el `+1` dentro del logaritmo, porque la clásica de Robertson–Spärck Jones da valores negativos para palabras que aparecen en más de la mitad de los chunks.

**Cómo se guarda.** El vocabulario se ordena alfabéticamente, así que la posición de cada palabra no cambia entre ejecuciones y los vectores de cada chunk quedan ordenados. Para cada fuente se guardan, por un lado, el vocabulario con la `idf` de cada palabra, `avgdl`, `k1`, `b` y la huella de los chunks, y por otro, para cada chunk, las posiciones de sus palabras y sus pesos (es decir, un vector disperso).

**Cómo se busca.** `vectorizar_consulta` convierte la pregunta en un vector disperso con peso 1 en cada palabra distinta (los pesos con `idf` y longitud ya están en el chunk). Después, `similitud` calcula el producto escalar: recorre las palabras de la pregunta y busca cada una en el chunk con búsqueda binaria. Una versión anterior recorría las dos listas a la vez, lo que solo funciona si las dos están ordenadas, y daba puntuaciones erróneas sin avisar. La versión actual no depende de ese orden.

### 5.3. Índice denso

Está en `embeber_denso.py` (clase `IndexadorDenso`).

**Modelo.** Se usa `BAAI/bge-base-en-v1.5` con `sentence-transformers`: da vectores de 768 dimensiones, acepta hasta 512 tokens y funciona en CPU. Este modelo recomienda poner delante de las preguntas (no de los chunks) el texto `Represent this sentence for searching relevant passages: `, que se configura en `recuperacion.toml`. El código no tiene un modelo por defecto: en una versión anterior el código usaba un modelo y el TOML otro, y se llegó a buscar con el prefijo de un modelo distinto al del índice.

**Codificación.** Los chunks se codifican por lotes con `normalize_embeddings=True`, así que todos los vectores miden 1. De esta forma la similitud coseno es un simple producto escalar y buscar es multiplicar la matriz por el vector de la pregunta.

**Control de truncado.** Antes de codificar, `_avisar_si_hay_truncado` mide cada chunk con el tokenizador real del modelo y avisa si alguno pasa del máximo. Si no se avisara, el modelo cortaría ese texto sin decir nada y parte del chunk no contaría en su vector. Esta comprobación es la que confirma que la estimación de tokens del troceado es válida.

**Cómo se guarda.** Para cada fuente se guardan la matriz de vectores (`n_chunks × 768` en `float32`) y sus datos: modelo, prefijos, dimensión, huella y la lista de `chunk_ids` en el orden de las filas. El prefijo de las preguntas se guarda dentro del índice y la búsqueda lo lee de ahí. Así, aunque el TOML cambie, la búsqueda usa siempre el mismo modelo y prefijo con los que se creó la matriz.

### 5.4. Coherencia entre chunks e índices

Si se vuelve a trocear y no se regeneran los índices, las filas de la matriz o los vectores BM25 dejan de corresponder a los chunks, y la búsqueda devolvería textos equivocados sin dar ningún error. Para evitarlo, cada índice guarda una huella SHA-256 de los ids y los textos de los chunks (`huella_chunks` en `comun/chunks.py`). Al cargar un índice, la búsqueda calcula la huella de los chunks actuales y, si no coincide, se para y avisa de que hay que regenerar los índices (`comprobar_huella` en `busqueda/indices.py`).

### 5.5. Experimentos

> **[EXPERIMENTO PENDIENTE]** Hueco reservado para los experimentos sobre el indexado.
> Candidatos orientativos: comparar dos o tres modelos de embeddings (E4), ajustar `k1` y `b` de BM25, efecto de las listas de palabras vacías.

---

## 6. Fase 5: búsqueda híbrida

La búsqueda recibe una pregunta y devuelve los chunks más relevantes del libro y del guion, por separado. Está en el paquete `busqueda` y se configura en el bloque BÚSQUEDA de `recuperacion.toml`, que se puede cambiar sin reindexar.

### 6.1. Puntos de entrada

La clase `BuscadorHibrido` (`busqueda/buscar.py`) tiene dos métodos:

- **`buscar_pregunta(pregunta)`** es el que usa el sistema. Antes de buscar, reformula la pregunta si está activado y saca de ella los filtros de título, capítulo o escena. Devuelve un `ResultadoBusqueda` con los chunks, los filtros aplicados, la consulta usada y los datos de la reformulación.
- **`buscar(consulta)`** busca con la consulta tal cual, sin interpretarla. Lo llama `buscar_pregunta` y también se puede usar desde la línea de comandos con `buscar.py`, lo que es útil para depurar.

El buscador carga cada índice y los chunks de cada fuente una sola vez y los guarda en memoria. Así, cuando se hacen muchas preguntas seguidas (en el modo interactivo o en la evaluación), solo la primera tarda en cargar.

`buscar_pregunta` sigue estos pasos:

1. Si la reformulación está activada, un LLM reescribe la pregunta y esa versión es la que se usa para buscar (sección 6.3).
2. Los filtros se sacan de la pregunta original y no de la reformulada, porque la reformulación podría cambiarlos.
3. Si hay filtros, se quitan de la consulta las palabras que solo sirven para filtrar.
4. Se llama a `buscar` con los prefijos de los filtros.

### 6.2. Filtros en la pregunta

Una pregunta como «In chapter 1, where do the Dursleys live?» solo debe buscar en el capítulo 1. Sin filtro, podría devolver pasajes de otros capítulos que también hablan de los Dursley. `busqueda/filtros.py` reconoce estas referencias con expresiones regulares, sin usar un LLM:

- **Capítulo**: `chapter 1` o `Chapter One`, hasta `twenty-two` (el capítulo más alto de los tres libros). Se convierte en el prefijo `hp1:book:ch01`.
- **Escena**: `scene 45` o `scene 45A`, que se convierte en `hp1:script:sc045A`.
- **Título**: por su nombre oficial (`chamber of secrets`) o por un alias (`second book`, `hp2`), definidos en la sección `[filtros]` de `recuperacion.toml`.

`extraer_prefijos` junta estas referencias. Si la pregunta nombra un título, solo se usan prefijos de ese título. Si nombra un capítulo sin decir el título, se crea un prefijo por cada título (el capítulo 1 de los tres libros). Si nombra un título sin capítulo ni escena, el prefijo es el título entero (`hp2:`). El prefijo de escena no lleva `:` al final para que `sc045` incluya también `sc045A`.

Para evitar filtrar cuando no toca, se tomaron varias decisiones:

- Un alias de varias palabras solo cuenta si va detrás de una preposición (`in the first book`), porque en `the first book Lockhart signs` no se está hablando del título.
- De la consulta se quitan los alias y las referencias a capítulo o escena, que con el filtro ya puesto solo serían ruido. Los nombres oficiales no se quitan: «Chamber of Secrets» también es un lugar de la historia, y en «What is the Chamber of Secrets?» es justo lo que se busca.
- Nombrar una fuente («in the film») no filtra por fuente, porque las preguntas comparativas nombran las dos.
- Un capítulo o una escena que no existen filtran igual: no se encuentra ningún pasaje y el sistema se abstiene.

El LLM que escribe la respuesta recibe siempre la pregunta original.

### 6.3. Reformulación de la pregunta (opcional)

`busqueda/reformular.py` añade un paso opcional, desactivado por defecto, en el que un LLM reescribe la pregunta antes de buscar. La idea es adaptar la pregunta a lo que necesitan los buscadores: BM25 solo encuentra palabras exactas y el modelo denso compara el significado de frases. Solo cambia el texto con el que se busca.

Hay dos versiones del prompt. La **conservadora** corrige erratas, desarrolla abreviaturas y deja la pregunta clara por sí sola, sin añadir nada. La **expandida** además añade hasta seis palabras clave (sinónimos, nombres que la pregunta da por supuestos), pero para eso se apoya en lo que el LLM sabe de la saga. La reformulación puede **sustituir** a la pregunta o **añadirse** a ella; la segunda opción evita perder un nombre propio importante si el LLM se lo deja.

`limpiar_salida` coge la primera línea útil de lo que devuelve el LLM y le quita etiquetas (`Rewritten:`), comillas y adornos. Si queda vacía o pasa de 60 palabras (señal de que el modelo está respondiendo en vez de reformular), se usa la pregunta original y se anota el motivo. En cambio, si Ollama no responde, se lanza el error: si no, se daría por reformulada una búsqueda que en realidad usó la pregunta original. Las reformulaciones se guardan en la caché del LLM (sección 7.2).

### 6.4. Rankings por separado

`buscar` calcula dos rankings para cada fuente (`_construir_rankings`), cada uno con hasta 30 candidatos (`CANDIDATOS_POR_RANKING`). La carga de los índices y los rankings están en `busqueda/indices.py`:

- `IndiceBM25.rankear` convierte la consulta en vector, puntúa todos los chunks de la fuente y se queda con los mejores con `heapq.nlargest`. Descarta los que tienen puntuación 0, porque no comparten ninguna palabra con la consulta.
- `IndiceDenso.rankear` codifica la consulta con el prefijo del índice y ordena los chunks por el producto `matriz @ vector`. El vector de la consulta se guarda en memoria (`lru_cache`) porque se pide dos veces, una por fuente. El modelo también se carga una sola vez.

Si hay filtros, se aplican antes de hacer el ranking: solo compiten los chunks cuyo id empieza por alguno de los prefijos. Si se filtrara después, se gastarían candidatos en chunks que luego se descartarían. Con un filtro de capítulo, el ranking del guion queda vacío, porque ningún chunk del guion empieza por `hp1:book:`.

### 6.5. Fusión con Reciprocal Rank Fusion

Los dos rankings de cada fuente se juntan con Reciprocal Rank Fusion (RRF, función `rrf`):

```
score_RRF(chunk) = Σ_rankings  peso(ranking) / (k + posición del chunk en ese ranking)
```

con `k = 60`, el valor habitual, que reduce la ventaja del primer puesto sobre los siguientes.

Se usó RRF porque las puntuaciones de los dos buscadores no se pueden comparar: BM25 no tiene límite y el coseno va de −1 a 1. Para sumarlas habría que normalizarlas y elegir un peso, y la normalización dependería de los valores extremos de cada pregunta. RRF solo mira la posición: un chunk que sale arriba en los dos rankings sube, y uno que solo destaca en uno queda por debajo. Los pesos de cada ranking están en `[rrf.pesos.book]` y `[rrf.pesos.script]` (ahora todos a 1,0, que es el RRF clásico). Si falta un peso o tiene el nombre mal escrito, la búsqueda se para (`pesos_rrf_de_config`). Los empates se deshacen por `chunk_id` para que el orden sea siempre el mismo.

El libro y el guion nunca se mezclan en el mismo ranking. La salida tiene un bloque `book` y otro `script`, cada uno con su propia fusión. Así el LLM recibe siempre pasajes de las dos fuentes, algo necesario para responder preguntas comparativas. Con un único ranking, una fuente podría ocupar todo el contexto.

### 6.6. Reranking (opcional)

Después de la fusión se puede aplicar un cross-encoder (`cross-encoder/ms-marco-MiniLM-L6-v2`, en `busqueda/rerank.py`). BM25 y el modelo denso procesan la pregunta y el chunk por separado; el cross-encoder los lee juntos y estima lo relevante que es el chunk para la pregunta, lo que permite afinar el orden de los primeros candidatos. Se eligió un modelo pequeño que funciona en CPU, porque un LLM sería mucho más caro para solo ordenar.

El reranker no sustituye al RRF, sino que se suma como una opinión más, con un peso (`combinar_con_rrf`):

```
score_final = score_RRF + peso / (k + posición en el orden del reranker)
```

Con `peso = 0` queda el RRF solo; con `peso = 1`, el reranker vale lo mismo que BM25 o el denso. Con el valor configurado, `0,05`, solo sirve para deshacer empates y reordenar un poco, sin poder hundir un chunk en el que BM25 y el denso coinciden. Se puntúan los 10 mejores candidatos de cada fuente. Ahora mismo el reranker está desactivado en la generación (`rerank = false` en `generacion.toml`), porque en las primeras pruebas colocó peor el pasaje correcto. Se decidirá con el conjunto de desarrollo.

### 6.7. Resultado de la búsqueda

Cada resultado es un diccionario (`_anotar_resultado`) con el `chunk_id`, la fuente, el texto, la puntuación RRF, la del reranker (si se ha usado) y la posición del chunk en cada ranking (`rank_bm25`, `rank_denso`). Las posiciones permiten ver de qué buscador viene cada chunk, lo que es útil para depurar y para los experimentos.

Desde la línea de comandos, `buscar.py` no enseña el principio de cada chunk, sino el trozo más relevante: `trozo_relevante` busca las frases seguidas que contienen más palabras de la consulta sin pasar de 300 caracteres.

### 6.8. Experimentos

> **[EXPERIMENTO PENDIENTE]** Hueco reservado para los experimentos sobre la búsqueda.
> Candidatos orientativos: BM25 frente a denso frente a híbrido (E5), pesos del RRF, número de candidatos por ranking, reranker y su peso (E6), reformulación conservadora o expandida y sustituir o añadir (E16), qué aportan los filtros por título, capítulo y escena.

---

## 7. Fase 6: generación de la respuesta

### 7.1. Flujo general

La clase `Respondedor` (`responder.py`) junta la búsqueda y el LLM. Se crea una vez con la configuración de `generacion.toml` (que indica dónde está `recuperacion.toml`) y crea a su vez un `BuscadorHibrido`. Su método `responder(pregunta)` hace todo el proceso:

1. **Búsqueda.** Llama a `buscar_pregunta` y pide los `por_source` mejores chunks de cada fuente (ahora 8) y, si está activado, el reranker.
2. **Generación.** Monta el prompt y llama al LLM según la estrategia de `[estrategia] modo`: `una_llamada` (la que se usa por defecto) o `por_fuente`.
3. **Revisión.** Separa las citas válidas de las inventadas y mira si el modelo se ha abstenido.
4. **Salida.** Devuelve un diccionario que se puede guardar como JSON (contrato I4).

El número de chunks por fuente es un equilibrio entre información y ruido. En las primeras pruebas, con 3 chunks por fuente el modelo no sabía responder el nombre de la lechuza de Harry, porque el pasaje con «Hedwig» estaba en el séptimo puesto del libro. Con 8 respondía bien y seguía absteniéndose en las preguntas sin respuesta. Con 8 chunks por fuente, el prompt tiene unos 5.000 tokens.

### 7.2. Cliente del LLM

El LLM es Qwen2.5 de 14B parámetros (`qwen2.5:14b`), ejecutado en local con Ollama. En las primeras pruebas se compararon los tamaños 0,5B, 7B y 14B. El de 0,5B no citaba. El de 7B metía cosas que el texto solo menciona (un paraguas que Hagrid saca del abrigo, como si fuera uno de los regalos de cumpleaños) y citaba pasajes equivocados. Con el de 14B y el mismo prompt, estos fallos desaparecían.

`comun/llm.py` es el cliente. Solo usa la biblioteca estándar (`urllib`) y tiene una única función, `generar(sistema, usuario, config)`, que envía un mensaje de sistema y uno de usuario a `/api/chat` de Ollama. Además de hacer la llamada, se encarga de tres cosas:

- **Caché en disco.** La clave es el hash SHA-256 de todo lo que puede cambiar la respuesta: modelo, temperatura, máximo de tokens, tamaño de contexto y los dos mensajes. Cada respuesta se guarda junto con el prompt, para poder revisarla a mano. Si se repite una pregunta o una evaluación, no se vuelve a llamar al modelo. Las respuestas vacías no se guardan.
- **Reintentos.** Los errores temporales (códigos 5xx, fallos de red, tiempo agotado) se reintentan hasta dos veces, esperando cada vez el doble (2 s y 4 s). Si la conexión se rechaza no se reintenta, porque significa que Ollama no está en marcha.
- **Tamaño de contexto fijo.** Se fija `num_ctx = 8192`. Si no se fija, Ollama usa el suyo por defecto (4.096 en el ordenador de desarrollo) y, cuando el prompt no cabe, lo recorta sin avisar, con lo que el modelo perdería parte de los pasajes.

La temperatura es 0 para que las respuestas se puedan repetir y comparar entre experimentos, y las respuestas tienen un máximo de 1.024 tokens. La función devuelve un `RespuestaLLM` con el texto, el motivo por el que terminó (`stop`, o `length` si se cortó), si viene de la caché y los tokens reales del prompt y de la respuesta según Ollama.

### 7.3. Estrategia `una_llamada`

Es la estrategia con la que se empezó. `construir_prompt` (`generacion/prompt.py`) monta un solo mensaje con los pasajes de las dos fuentes, cada uno con su id delante (el ejemplo es ilustrativo; los ids reales dependen de cómo se trocee):

```
Context:

=== BOOK passages ===
[hp1:book:ch04:c003]
[HP1 - BOOK - Chapter 4: The Keeper of the Keys]
...

=== SCRIPT passages ===
[hp1:script:sc027:c001]
INT. HUT-ON-THE-ROCK - NIGHT
...

Question: <pregunta>

Remember: use only the passages above, ... cite the id of the passage in square brackets
after each claim.

Answer:
```

Si una fuente no tiene pasajes (por ejemplo, por un filtro de capítulo), su bloque dice `(no relevant passages found)`.

El mensaje de sistema tiene seis reglas:

1. Usar solo la información de los pasajes, aunque el modelo sepa la respuesta.
2. Después de cada afirmación, citar el id del pasaje que la respalda, solo si ese pasaje contiene el dato de forma explícita.
3. No quedarse en la primera respuesta: incluir todas las que los pasajes den como respuesta, pero no lo que solo se menciona.
4. Si los pasajes no contienen la respuesta, contestar exactamente *«The context does not contain the answer.»*, sin adivinar.
5. Solo si la pregunta compara libro y película, responder en dos partes («In the book:», «In the script:»). Si no, responder directamente.
6. Ser breve: de una a cuatro frases.

El prompt incluye un ejemplo con personajes e ids inventados (Anna, Tom, `hp1:book:ch99:c99`) que enseña cómo citar sin dar pistas sobre el corpus. Si el modelo copiara esos ids, la validación de citas los marcaría como inventados. Las reglas de las citas y de incluir todas las respuestas se repiten en un recordatorio justo antes de `Answer:`, porque en las pruebas el modelo no siempre cumplía las que solo estaban en el mensaje de sistema.

Las reglas se ajustaron en varias pruebas. La regla 3 se añadió porque el modelo se quedaba en el primer regalo de cumpleaños y se olvidaba del segundo, y luego se matizó porque empezó a incluir objetos que solo aparecían en la escena. También se probó una regla que obligaba a decir de qué fuente salía cada dato en todas las respuestas, pero se quitó porque el modelo se inventaba diferencias entre el libro y la película aunque tenía delante toda la información necesaria.

### 7.4. Estrategia `por_fuente`

Ese último problema llevó a probar otra estrategia en la que el modelo nunca ve las dos fuentes a la vez, así que no puede atribuir a una fuente un dato de la otra. Se hacen hasta tres llamadas (`_generar_por_fuente`):

1. **Llamada del libro** y 2. **llamada del guion** (`construir_prompt_fuente`). Cada una recibe solo los pasajes de su fuente, con las mismas reglas 1–4 que en `una_llamada`, palabra por palabra, para que lo único que cambie entre las dos estrategias sea lo que ve el modelo. El ejemplo tiene dos pasajes y dos respuestas, porque con uno solo el modelo volvía a quedarse en el primer regalo. Al final del mensaje se le recuerda que solo está viendo los pasajes de esa fuente y que, si la pregunta habla de las dos, responda solo su parte. Sin este aviso, ante una pregunta comparativa, la llamada del guion se abstenía aunque tenía el pasaje con la respuesta.
3. **Llamada final** (`construir_prompt_conclusion`). Recibe la pregunta y las dos respuestas anteriores, sin los pasajes, y escribe la respuesta final con el mismo criterio que la regla 5 de `una_llamada`: responde a lo que se pregunta, usa solo la respuesta del libro o la del guion si la pregunta habla solo de una fuente, y compara solo si la pregunta lo pide. Si una fuente se abstuvo, usa la otra sin decir que la primera «no contiene» el dato (porque solo ve las respuestas, no los pasajes). Si se abstuvieron las dos, se abstiene también, sin usar lo que sabe de la saga. Tiene cuatro ejemplos inventados: respuesta directa, pregunta sobre una sola fuente, comparación y abstención.

Si la búsqueda solo trae pasajes de una fuente (por ejemplo, con un filtro de capítulo, que solo existe en el libro), solo se hace la llamada de esa fuente y su respuesta es la final. Si no trae pasajes de ninguna, se llama a las dos y la llamada final se abstiene.

Esta estrategia hace tres llamadas en vez de una, pero cada prompt es más corto. Se mantienen las dos para poder compararlas; por defecto se sigue usando `una_llamada`.

### 7.5. Revisión de la respuesta

Sobre la respuesta final, que es la que ve el usuario, se hacen dos comprobaciones:

- **Citas** (`validar_citas`). Se buscan todos los ids con formato de `chunk_id` con una expresión regular que no exige corchetes, porque a veces el modelo pone varias citas dentro del mismo par (`[id1, id2]`). Las citas cuyo id estaba entre los chunks enviados son **válidas**; el resto son **inventadas**, y significan que el modelo atribuye información a pasajes que no ha recibido.
- **Abstención** (`es_abstencion`). Se mira si la respuesta contiene la frase de abstención.

Esta comprobación solo verifica que la cita existe, no que respalde lo que se afirma. Se probó una versión más estricta, en la que el modelo tenía que acompañar cada cita de una frase literal del pasaje y el código comprobaba que estaba. Se descartó porque aceptaba frases reales pero que no venían al caso, rechazaba citas correctas por un límite de longitud y no reducía el exceso de citas. Si las citas respaldan o no lo que se dice se medirá en la evaluación.

### 7.6. Salida e interfaz de línea de comandos

`responder` devuelve un diccionario con las claves en inglés, porque es el contrato I4:

| Clave | Contenido |
|---|---|
| `question`, `answer` | Pregunta original y respuesta final |
| `contexts` | Chunks enviados al modelo, con sus puntuaciones y posiciones en cada ranking |
| `citations`, `invented_citations` | Citas válidas e inventadas |
| `abstained`, `empty` | Si la respuesta es la abstención o si el modelo no devolvió texto |
| `finish_reason`, `model`, `from_cache` | Datos de la última llamada al LLM |
| `prompt_tokens`, `completion_tokens`, `num_ctx` | Tokens reales; con varias llamadas, el prompt más largo y la suma de las respuestas |
| `retrieval_query`, `filters`, `rewrite` | Consulta con la que se buscó, filtros aplicados y datos de la reformulación |
| `strategy`, `book_answer`, `script_answer` | Estrategia y, en `por_fuente`, la respuesta de cada fuente |

`preguntar.py` es la interfaz para el usuario. Se le puede pasar una pregunta o, si no se le pasa, entra en un modo interactivo en el que el buscador y los modelos se cargan una sola vez. Muestra la respuesta, las respuestas de cada fuente si se usa `por_fuente`, los filtros y la consulta usada, las citas válidas y varios avisos: respuesta cortada por longitud, abstención, respuesta sin citas, citas inventadas y prompt que ocupa el 80 % o más del contexto (al llegar al 100 %, Ollama lo recortaría). Con `--contextos` enseña los chunks enteros que recibió el modelo y con `--guardar` guarda el resultado.

### 7.7. Experimentos

> **[EXPERIMENTO PENDIENTE]** Hueco reservado para los experimentos sobre la generación.
> Candidatos orientativos: sin RAG frente a con RAG (E1), número de chunks por fuente `por_source` (E8), variantes del prompt (E9), estrategia `una_llamada` frente a `por_fuente` (E10), tamaño del modelo (E11).

---

## 8. Recorrido completo de una pregunta

Para terminar, se resume qué funciones se ejecutan al hacer la pregunta «In the second book, who opens the Chamber of Secrets?» con la configuración por defecto:

1. `preguntar.main` carga `generacion.toml` y crea un `Respondedor`, que carga `recuperacion.toml` y crea un `BuscadorHibrido`.
2. `Respondedor.responder` llama a `BuscadorHibrido.buscar_pregunta` con `top = 8`.
3. La reformulación está desactivada, así que se busca con la pregunta original.
4. `filtros.extraer_prefijos` reconoce el alias `in the second book` y el nombre oficial `chamber of secrets`, los dos de hp2, y devuelve el prefijo `("hp2:",)`. `quitar_filtros` quita el alias (con su preposición) y deja el nombre oficial, así que la consulta queda como `, who opens the Chamber of Secrets?`. La coma que sobra no afecta a BM25, que ignora la puntuación.
5. `buscar` carga (solo la primera vez) los índices BM25 y densos de `book` y `script`, comprueba su huella y calcula cuatro rankings de hasta 30 candidatos, solo con chunks cuyo id empieza por `hp2:`.
6. `rrf` junta BM25 y denso del libro por un lado y BM25 y denso del guion por otro, y se quedan los 8 primeros de cada fuente.
7. `construir_prompt` monta el mensaje con los 8 + 8 pasajes y `generar` lo envía a Ollama (o devuelve la respuesta guardada en la caché).
8. `validar_citas` y `es_abstencion` revisan la respuesta, y `responder` monta el diccionario de salida.
9. `preguntar.imprimir` muestra la respuesta, el filtro aplicado, la consulta usada, cuánto contexto se ha usado y las citas.

---

## 9. Secciones pendientes

> **[SECCIÓN PENDIENTE]** Evaluación: conjunto de preguntas (tipos, división en desarrollo y prueba, evidencia por id de unidad), métricas de recuperación (Hit@k, Recall@k, MRR) y de generación, y forma de medir común a todos los experimentos.

> **[SECCIÓN PENDIENTE]** Resultados globales, limitaciones y trabajo futuro.

> **[SECCIÓN PENDIENTE]** Herramientas de terceros (URL, descripción y licencia), manual de instalación y uso, y bibliografía, que pide el enunciado de la práctica.
