# Diario de trabajo

## Fase 1. Ingesta de datos (M1)

Registrado el 1/11/2026. Cada entrada recoge la decisión tomada, el motivo y el resultado.

### 1. Extracción de los PDFs

- **Decisión:** guardar, por cada página, el texto crudo y **cada palabra con sus coordenadas, fuente y tamaño** (`pdfplumber`, `extract_words`), en lugar de quedarnos solo con el texto plano.
- **Motivo:** el texto plano pierde la información visual que necesitamos para estructurar los documentos. En el guion, la sangría horizontal (`x0`) distingue cabeceras de escena, acciones, personajes, acotaciones y diálogos. En el libro, el nombre de la fuente permite detectar las negritas (títulos de capítulo) y descartar el pie de página (fuente Segoe).
- **Resultado:** `extraer.py` genera `datos/crudo/<titulo>_<tipo>.pages.jsonl`, una línea por página y sin limpiar nada. Se separa así la extracción (lenta, depende del PDF) del procesado (rápido, se repite al cambiar las reglas).

### 2. Segmentación del libro

- **Decisión:** unidad = **párrafo**, con id estable `hp1:book:chNN:pNNN` (el nº de párrafo se reinicia en cada capítulo).
- **Cómo:**
  - Las palabras se agrupan en líneas por su coordenada vertical.
  - Un hueco vertical mayor de 22 pt entre líneas abre un párrafo nuevo (el interlineado normal es de unos 14-15 pt y entre párrafos de unos 29 pt).
  - Los capítulos se detectan por la cabecera `CHAPTER ...` en negrita, y el título es la línea o líneas en negrita que la siguen.
  - Si la última línea de una página no acaba en signo de cierre, el párrafo continúa en la página siguiente (31 uniones).
- **Alternativas consideradas y descartadas:**
  - Convertir la palabra del número de capítulo (`ONE`, `TWO`...) a entero mediante un diccionario. Falla con libros de más de 20 capítulos y con formatos como `TWENTY-ONE`, así que el capítulo se numera por orden de aparición.
  - Una función `cerrar_parrafo` con estado compartido (`nonlocal`). Se sustituyó por abrir el párrafo en el momento de encontrarlo y unir sus líneas al final, que es más fácil de seguir.
- **Resultado:** 17 capítulos y 2957 párrafos. La suma de párrafos por capítulo coincide con el total.
- **Limitación conocida:** los poemas, cartas y listas salen con una línea por párrafo. Se resolverá agrupando párrafos al trocear (chunking).

### 3. Segmentación del guion

- **Decisión:** unidad = **escena**, con id estable `hp1:script:scNNN` (nº de escena original del guion).
- **Cómo:**
  - Cada línea se clasifica por su sangría en cabecera, acción, personaje, acotación, diálogo o transición. Los rangos de `x0` se midieron sobre el PDF y se guardan en `ingesta.toml`.
  - La cabecera de escena se reconoce por su formato (`12 INT. ... 12`, con el número repetido a ambos lados), lo que evita confundirla con una acción que empiece por un número.
  - Se descartan la portada y los números de página.
  - El texto de la escena se reconstruye como `PERSONAJE: (acotación) diálogo`, de modo que se entiende sin el layout.
  - Los metadatos de cada escena son `heading`, `int_ext`, `location`, `time`, `characters` y `pages`.
- **Resultado:** 133 escenas, numeradas de la 1 a la 191, con saltos de numeración 27->44 y 90->133. Esos saltos también están en el guion original, así que no son un error de extracción. El último elemento es `FADE TO BLACK`, lo que confirma que el guion no se corta antes de tiempo.
- **Limitación conocida:** una acotación huérfana en la escena 71 (`(consulting her list)`), cuyo diálogo siguiente tiene sangría de acción, probablemente por un fallo de maquetación del original. No se pierde texto: queda como línea suelta de la escena.

### 4. Decisión de no corregir el texto

- **Qué se construyó primero:** un sistema para corregir errores del texto, con
  - un **diccionario de 53 correcciones** propuestas: guiones de compuestos perdidos en el PDF (`YouKnow-Who`), palabras pegadas (`Sowhat`), caracteres espurios (`the^glass`), letras perdidas (`umbledore`), errores de OCR (`Roh`, `sunl`, `yqur`) y erratas del propio guion (`Elixer`, `huricane`);
  - un **detector de anomalías** (mayúsculas internas, letra y dígito, caracteres raros, puntos internos y palabras fuera de un diccionario de inglés) y un informe para revisarlas a mano.
- **Distinción que se hizo:** un error de **OCR** lo introduce la digitalización del documento y no está en el texto original, mientras que una **errata original** la escribió el guionista. Cada entrada del diccionario llevaba su tipo.
- **Decisión:** el profesor indicó que se ignorasen las correcciones del texto, así que se **eliminó todo el sistema** (diccionario, detector, informe y el código que lo aplicaba). El texto se respeta tal como sale del PDF.
- **Impacto estimado:** bajo. Cada error aparece una sola vez en un corpus de unos 3000 párrafos y 133 escenas, y los *embeddings* toleran bien una palabra mal escrita. Puede afectar a una búsqueda léxica exacta de la palabra afectada.
- **Resultado:** la ingesta queda en "extraer -> trocear -> guardar", con menos código y sin pasos de revisión manual.

### 5. Única normalización mantenida: nombres de personaje en los metadatos

- **Problema:** los nombres de personaje del guion traen errores que afectan a `meta.characters`: `R0N` (un cero leído en vez de la O), `RON.`, `HAGRID.` y `OLLIVANDER.` (punto final espurio). Sin corregirlos, `RON` y `R0N` serían personajes distintos y un filtro por personaje no encontraría esas escenas.
- **Decisión:** normalizar **solo el campo de metadatos**, con una regla genérica y no con un diccionario: se quitan las marcas `(O.S.)` y `(V.O.)`, se separan los nombres unidos con `/`, se elimina la puntuación final y se cambia un cero pegado a una letra por una O. El **texto de la escena queda intacto**, así que se respeta la indicación del profesor.
- **Por qué no contradice esa indicación:** `characters` es un campo estructural y no texto del documento, y la normalización es del mismo tipo que la que ya se hacía con `(O.S.)`.
- **Comprobación:** el recuento de personajes sale sin variantes, con `RON` en 47 escenas, `HAGRID` en 26 y `OLLIVANDER` en 2, y sin ninguna forma con cero o punto final. `MRS. WEASLEY` conserva su punto, porque la regla solo actúa al final del nombre.
- **Se dejó sin corregir** el lugar de la escena 156 (`SCHOOLCOURTYARD`) y la hora de la escena 59 (`DAHN`), porque no está previsto filtrar por esos campos.