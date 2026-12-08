# Ampliación a hp1, hp2 y hp3

Qué se hizo para pasar de un solo título (hp1) a tres, qué se corrigió por el camino y cómo repetirlo con un título nuevo. Escrito el 3/12/2026.

**Si solo tienes un minuto**

- Hay tres títulos (hp1, hp2, hp3), cada uno con libro y guion. El mismo código los procesa todos: lo que cambia de un PDF a otro son **parámetros** en `src/config/ingesta.toml`, nunca un `if titulo == "hp2"`.
- El PDF del libro de hp1 se sustituyó por uno de la misma edición que hp2 y hp3, y la ingesta del libro se rehízo para ese formato.
- Añadir títulos obligó a tocar cosas fuera de la ingesta: el testset, los prompts, el buscador y el chunking. Todo está en la sección 5.
- Para añadir un cuarto título, ve a la sección 2.

---

## 1. Qué hay ahora

| | hp1 | hp2 | hp3 |
|---|---|---|---|
| Libro: capítulos | 17 | 18 | 22 |
| Libro: párrafos (unidades) | 2955 | 3186 | 4172 |
| Guion: escenas (unidades) | 133 | 119 | 140 |
| Chunks de libro | 468 | 513 | 653 |
| Chunks de guion | 191 | 192 | 208 |

Índices (uno por tipo de texto, con los tres títulos juntos): libro con 1634 chunks y 10787 términos; guion con 591 chunks y 6785 términos.

Los ids no cambian de forma (contrato I1): `hp2:book:ch05:p012` (párrafo), `hp3:script:sc045` o `hp3:script:sc045A` (escena, con letra opcional) y, ya en el chunking, `hp2:book:ch05:c003`.

Los PDFs y todo `datos/` tienen copyright: **no se suben a git**.

---

## 2. Receta: añadir un título nuevo (hp4)

1. Deja los PDFs en `datos/libros/` y `datos/guiones/`.
2. En `src/config/ingesta.toml`, copia las dos entradas `[[fuente]]` de hp3 (libro y guion) y cambia `titulo` y `pdf`.
3. Ejecuta solo ese título y **mira `datos/procesado/hp4_estadisticas.json`** (sección 6 explica qué comprobar). Si algo no encaja, el cambio va en los parámetros de su `[[fuente]]`. Si no se puede expresar como parámetro, hay que pararse y pensar antes de tocar código.
4. En `src/config/chunking.toml` y `src/config/embeddings.toml`, añade `"hp4"` a `titulos`.
5. En `src/config/generacion.toml`, añade `[titulos.hp4]` con `nombres` y `alias` (sección 4).
6. Regenera chunks e índices (sección 7).

```
uv run python -m ingesta.extraer --titulo hp4
uv run python -m ingesta.procesar --config src/config/ingesta.toml --titulo hp4
```

Todo el flujo, de los PDFs a los índices, también lo hace `uv run python preprocesado.py` desde la raíz del proyecto.

---

## 3. Ingesta: qué cambió y por qué

La ingesta lee cada PDF con `pdfplumber` y estructura el texto usando el **maquetado** (posición de cada palabra), sin interpretar nada. Dos reglas del proyecto: *no se corrige nada en silencio* y *cada diferencia entre PDFs se expresa como parámetro*.

### 3.1 Libros

El PDF nuevo de hp1 es de la edición estadounidense (Sorcerer's Stone), igual que hp2 y hp3. El PDF viejo no tenía sangría en los párrafos y tenía huecos de 14,4 pt entre algunos, así que los diálogos salían unidos en un solo párrafo. Por eso el nuevo tiene más párrafos en algunos sitios.

Cómo se segmenta ahora ([libro.py](../src/ingesta/libro.py)):

| Qué | Cómo se detecta | Antes |
|---|---|---|
| Capítulo | La línea completa es `CHAPTER <número>` (mayúsculas o minúsculas, con o sin espacio: hp3 trae `Chapter12`) | Exigía negrita |
| Título del capítulo | La línea siguiente a la cabecera | Líneas en negrita |
| Párrafo nuevo | La línea empieza sangrada: `x0 > 90` (sangría de 94,5 frente a 72 del resto) | Hueco vertical de más de 22 pt (`salto_parrafo`) |
| Línea centrada | `x0 > 100`: membretes, carteles | No existía |
| Continuación entre páginas | La primera línea de una página sin sangría continúa el párrafo anterior (se cuenta en `uniones_entre_paginas`) | Igual |
| Separador de escena | La línea es solo `* * *`: se omite (se cuenta en `separadores_omitidos`) | Salía como texto |
| Pie de página | Ya no hay filtro: el PDF nuevo no lo tiene | Filtro por fuente (Segoe) |

Se eliminó `salto_parrafo`: con sangría, el criterio de sangría y el de hueco coincidían al 100 % en el cuerpo del texto, así que el segundo sobraba.

Parámetros por libro (los mismos en hp1, hp2 y hp3):

```toml
sangria_parrafo = [90, 100]   # x0: empieza párrafo / va centrado
hueco_bloque = 40             # hueco vertical que delimita listas, cartas y versos
```

### 3.2 Bloques que no son prosa: listas, cartas, versos, carteles

Pediste que se mantuvieran como **una sola unidad** y no una por línea. Cada línea de estos bloques se leía como un párrafo de una línea, así que `_unir_bloques` los reconoce y los une por su maquetado. Se unen, siempre que sean párrafos de una sola línea:

- las líneas centradas consecutivas (membretes, carteles);
- las que empiezan tras un hueco vertical `>= hueco_bloque` y terminan justo antes de otro hueco igual (listas, direcciones, firmas, cartas, versos);
- un verso entre comillas sin hueco de cierre, hasta la línea que cierra la comilla.

Resultado: 17 bloques en hp1, 8 en hp2 y 8 en hp3. Se cuentan en `bloques_unidos`.

### 3.3 Espacios sobrantes

`extract_words` con los atributos de fuente (`fontname`, `size`) parte las palabras en cada cambio de fuente y mete espacios falsos (`“ I`, `mine. ”`). Quitar esos atributos eliminó entre el 80 y el 90 % de ellos. Los atributos tampoco los usaba nadie, así que dejaron de guardarse en `datos/crudo`.

Los que quedan (`…` con espacio) están **literalmente así en el PDF** y no se tocan, por la regla de no corregir. Un efecto colateral aceptado: en la escena 139 del guion de hp1, `and— ■ SMASH!` pasó a `and—■ SMASH!`.

### 3.4 Guiones

Los de hp2 y hp3 comparten maquetado (Courier 12) y por eso comparten parámetros; hp1 tiene otro:

| Parámetro (x0 en pt) | hp1 | hp2 y hp3 |
|---|---|---|
| `numero_escena` | 75–85 | 60–75 |
| `accion` | 105–115 | 110–120 |
| `dialogo` | 175–185 | 184–195 |
| `acotacion` | 210–220 | 243–254 |
| `personaje` | 240–260 | 285–290 |
| `transicion_min` | 380 | 370 |
| `salto_bloque` | 18 | 18 |
| `margen_superior` | 40 | 40 |

Cambios en [guion.py](../src/ingesta/guion.py), todos genéricos:

- **`margen_superior`:** lo que queda por encima de esa altura (número de página, título corrido) se descarta.
- **Marcas de maquetación (`_RUIDO`):** `(CONTINUED)`, `(MORE)`, `3 OMITTED 3`, `4 CONTINUED: 4` y los rangos omitidos (`thru thru`, `5 5`, `& &`) no son texto y se descartan.
- **Cabecera de escena (`_CABECERA`):** admite escenas con letra (`13B`), sin `INT./EXT.` y con o sin el número repetido al final.
- **`(CONT'D)`:** se quita de `meta.characters` como ya se hacía con `(O.S.)` y `(V.O.)`, pero el texto de la escena queda tal cual.
- **Acotación:** solo cuenta como tal si empieza por `(` o continúa una abierta; si no, es un cartel y se trata como acción.
- **`saltos_numeracion`:** ya no marca como salto las escenas con letra (`45` -> `45A` -> `46`).
- Un diálogo de hp3 caía en x0 193,9 y se clasificaba mal: el rango de diálogo se ensanchó a 184–195.

### 3.5 Código que se quitó

`_es_negrita`, `_FIN_PARRAFO`, el filtro del pie de página y `_NUM_PAGINA`. Dejaron de hacer falta y no se mantuvo nada "por si acaso".

---

## 4. Búsqueda y generación: qué se añadió

### 4.1 Filtro por título

Si la pregunta nombra un título, solo se busca en él ([filtros.py](../src/generacion/filtros.py)). Las formas de nombrar cada título están en `generacion.toml`:

```toml
[titulos.hp2]
nombres = ["chamber of secrets"]                                # el título oficial
alias = ["hp2", "second book", "second film", "second movie"]   # formas que solo sirven para filtrar
```

| Pregunta | Qué filtra | Consulta que llega al buscador |
|---|---|---|
| "Who is Dobby in the second book?" | `hp2:` (libro y guion) | `Who is Dobby in the ?` |
| "What happens in chapter one of the Chamber of Secrets?" | `hp2:book:ch01` | `What happens in of the Chamber of Secrets?` |
| "In scene 9 of the first film, who speaks?" | `hp1:script:sc009` | `In of the , who speaks?` |
| "What happens in chapter one?" | capítulo 1 de **cada** título | `What happens in ?` |
| "What is the Chamber of Secrets?" | `hp2:` | sin cambios |

Decisiones:

- **"second book" y "second film" filtran igual**: el título entero, libro y guion.
- **Los alias se quitan de la consulta y los nombres oficiales no.** "Chamber of Secrets" es también un lugar de la historia; si se quitara, "What is the Chamber of Secrets?" quedaría en "What is the ?".
- **Sin título ni sección `[titulos]`, nada cambia.** Un capítulo o escena sin título lleva un prefijo por cada título indexado.
- **Límite conocido:** "What is the Chamber of Secrets?" filtra a hp2, así que no vería menciones en otros libros.

### 4.2 Prompts

[prompt.py](../src/generacion/prompt.py) y [reformular.py](../src/generacion/reformular.py) decían "Harry Potter and the Philosopher's Stone". Ahora dicen "the Harry Potter books and films", y los prompts de respuesta añaden que los ids empiezan por el código del título (`hp1`, `hp2`, `hp3` = primer, segundo y tercer libro y película). No se escribieron los nombres de los títulos en el prompt: haría falta pasarlos desde la configuración y no hay evidencia de que mejore las respuestas. Se reconsidera si la evaluación muestra confusión entre títulos.

### 4.3 Índice léxico

Se añadió `cont` a las stopwords del guion: `(CONT'D)` se separa en `cont` y `d`, y `d` ya estaba, pero el `contd` que había nunca podía coincidir.

---

## 5. Consecuencias en cascada (y cómo quedó cada una)

| Consecuencia | Qué pasó | Cómo se resolvió |
|---|---|---|
| Los ids del libro de hp1 cambiaron | 24 párrafos con evidencia en el testset pasaron a otro número (3 ids no cambiaron; los 13 de guion tampoco) | Script puntual que reescribió 32 ids en 32 preguntas, verificando que cada id nuevo contiene el texto del viejo. Commit `4f2659d`. Script ya borrado |
| `testset.py validar` no lo habría detectado | Solo comprueba que el id exista | Por eso la migración comprobó el texto, no solo el id |
| Mezclar tres títulos sin distinguirlos | Los filtros de capítulo y escena se multiplicaban por título y las preguntas de un título competían con los otros | Filtro por título (sección 4.1) |
| Prompts de un solo título | Nombraban solo el primer libro | Sección 4.2 |
| Los chunks de hp1 eran del PDF viejo | `datos/chunks` y los índices estaban desactualizados | Regenerados los tres títulos y los dos índices |
| Chunks de libro por encima del tope | 11 chunks de 452–467 tokens con `maximo = 450` | La cabecera de capítulo (`[HP1 - BOOK - Chapter 6: …]`, 14–20 tokens) se añadía después del empaquetado. Ahora cuenta como `base` en `empaquetar`, igual que la cabecera de escena. Máximos: 440, 438 y 446 |
| Más chunks | Ese cambio sube un 6 % el número de chunks de libro (la cabecera también cuenta para el objetivo) | Aceptado; es coherente con el guion |
| Caché del LLM (`datos/llm_cache`) | Los prompts cambiaron | No hace falta tocarla: se indexa por el contenido del prompt y las entradas viejas simplemente no se usan |

El problema del tope ya existía desde que se añadió la cabecera (13/11) y no se había visto porque no se volvió a trocear hasta esta ampliación.

---

## 6. Cómo comprobar que un título salió bien

Abre `datos/procesado/<titulo>_estadisticas.json`:

**Libro**
- `capitulos` tiene el número esperado, con su título y su cantidad de párrafos.
- `lineas_descartadas_previas` es pequeño (portada y créditos).
- `uniones_entre_paginas`, `separadores_omitidos` y `bloques_unidos` son plausibles.

**Guion**
- El número de escenas y que la numeración no tenga saltos sin explicar. En hp2 hay 23 y en hp3 17, **todos explicados por marcadores `OMITTED`**: no se perdió ninguna escena.
- El último elemento es el final del guion (`THE END` en hp2 y hp3; `FADE TO BLACK` en hp1).
- `lineas_otro` (líneas con sangría que no encaja en ningún rango): 3 en cada guion de hp2 y hp3, todas legítimas.
- La lista de acotaciones huérfanas (sin diálogo detrás) es corta y cada una tiene sentido al mirarla.

Y los tests, sin PDFs:

```
uv run python -m unittest discover tests
```

---

## 7. Regenerar todo tras un cambio

```
uv run python preprocesado.py
```

O paso a paso, desde la raíz del proyecto:

```
uv run python -m ingesta.procesar --config src/config/ingesta.toml
PYTHONPATH=src uv run python -m chunking.trocear --config src/config/chunking.toml
uv run python src/embeddings/embeber_bm25.py --config src/config/embeddings.toml
uv run python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
```

El denso tarda unos minutos (carga `bge-base-en-v1.5`).

---

## 8. Limitaciones conocidas

- **hp2, capítulo 4:** la lista `SECOND-YEAR STUDENTS WILL REQUIRE:` se queda en unas 11 unidades pequeñas: su maquetado no da ninguna señal para unirla.
- **hp3, escena 117:** conserva texto corrupto que ya viene así en el PDF (`SIRIUS BLACK (CONT'Dpounding Lupin's…`). Solo afecta al texto, no a `meta.characters`, porque los caracteres `(` y `)` faltan en el PDF.
- **hp1, escena 139:** un espacio menos que antes (sección 3.3).
- **Tres preguntas del testset** cuya evidencia ya no es idéntica al texto viejo y conviene revisar: q028 (perdió el prefijo "Dear Mr. Potter,"), q030 (ahora es el bloque de lista entero) y q031 ("You-Know- Who" con espacio).
- **Los PDFs mandan:** si el texto del PDF tiene erratas, la ingesta las conserva. Estructurar no es corregir.

---

## 9. Pendiente

Todo lo de aquí es evaluación y no se ha hecho:

1. **El testset solo tiene preguntas de hp1** y ninguna nombra el título. Con el corpus de tres títulos, las métricas de recuperación serán más bajas que antes sin que el sistema falle. Hacen falta preguntas de hp2 y hp3, y algunas que nombren título, capítulo o escena.
2. **Cuatro unidades son evidencia en dev y en test a la vez** (`ch01:p002`, `ch05:p195`, `ch11:p135`, `sc081`). Ya ocurría antes de migrar los ids. `testset.py validar` da error hasta que cada una quede en un solo split.
3. **[comparar_reformulacion.py](../src/evaluacion/comparar_reformulacion.py) busca sin filtros** de título, capítulo ni escena, así que no mide lo mismo que el sistema real cuando una pregunta los nombra.
4. **Volver a ejecutar la evaluación** con el corpus nuevo. No hay resultados previos con los que comparar. Dos pasadas útiles: el corpus completo, y un índice solo de hp1 para medir cuánto cuesta añadir hp2 y hp3.
5. **El README está desactualizado** (cita `ejecutar_hasta_embeddings.py`, que no existe, y `--titulo` en `buscar.py`, que ahora es `--prefijo`).
