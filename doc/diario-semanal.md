# Diario de trabajo semanal

Proyecto: sistema de preguntas y respuestas (RAG) sobre la saga de Harry Potter, que trabaja con los tres primeros libros y los guiones de sus tres primeras películas para responder preguntas y comparar libro y película.

Todo el desarrollo se ha hecho primero sobre el primer título (Philosopher's Stone, libro y guion). Así cada prueba de troceado, indexado y búsqueda tardaba menos, y podíamos comparar bien las distintas opciones antes de escalar el sistema a los otros dos títulos. Por eso el código está preparado desde el principio para trabajar con varios títulos (cada trozo lleva el título en su identificador, como `hp1`, `hp2` o `hp3`), aunque las pruebas de este diario se hicieron con el primero.

Este diario resume, semana a semana, lo que hicimos, cómo lo hicimos y qué alternativas valoramos antes de decidirnos. 

---

## Semana 1 (19 - 25 de octubre)

Arranque del proyecto y primera versión de la lectura de los PDFs.

### Qué hicimos

- Creamos el repositorio.
- Configuramos el entorno con uv, que gestiona Python y las librerías del proyecto. Lo elegimos porque deja el entorno fijado en un archivo (`uv.lock`) y así nos funciona igual.
- Preparamos el `.gitignore` antes que nada, para no subir por error los PDFs.
- Escribimos la primera versión de la ingesta: el código que abre los PDFs del libro y del guion y los convierte en texto organizado.

### Cómo lo hicimos

En lugar de sacar solo el texto plano de cada página, decidimos guardar también la posición de cada palabra, su fuente y su tamaño. Para leer el PDF elegimos `pdfplumber` porque da las coordenadas de cada palabra. `pypdf` no las da, PyMuPDF tiene una licencia más restrictiva y otras herramientas eran demasiado pesadas para PDFs que ya traen texto. Al leer los PDFs vimos que la maquetación lleva información que el texto solo pierde:

- En el guion, lo único que distingue un nombre de personaje, un diálogo, una acotación o una descripción de acción es la sangría (lo lejos que está del margen).
- En el libro, las negritas marcan los títulos de capítulo, y el pie de página usa otra fuente, así que podemos descartarlo.

Con eso dividimos el libro en capítulos y párrafos (un hueco vertical grande entre líneas indica un párrafo nuevo) y el guion en escenas. A cada trozo le dimos un identificador fijo, por ejemplo `hp1:book:ch03:p012` o `hp1:script:sc045`, para poder referirnos a él más adelante aunque cambiemos otras partes del sistema.

Reorganizamos el código para que cada título y cada tipo de documento tuviera su propio archivo y se pudiera procesar un solo título con `--titulo`. Lo hicimos pensando en añadir más películas de la saga en el futuro sin rehacer nada.

Nos dimos cuenta de que el texto del guion viene con errores de escaneo (palabras pegadas, letras cambiadas como `R0N` en vez de `RON`). Montamos un diccionario con 53 correcciones y un detector de palabras raras, con la idea de revisar cada corrección a mano antes de aplicarla. Distinguimos entre errores del escaneo y erratas que ya estaban en el guion original. Al final no llegamos a aplicar ninguna.

---

## Semana 2 (26 de octubre - 1 de noviembre)

Plan general, limpieza de la ingesta y troceado del texto (chunking).

### Qué hicimos

- Comentamos todo el código de la ingesta y eliminamos el sistema de correcciones.
- Empezamos el chunking: agrupar párrafos y escenas en trozos de un tamaño adecuado para buscarlos.
- Corregimos un fallo del chunking por el que a veces dos trozos seguidos no compartían nada de texto.

### Cómo lo hicimos

Retirada de las correcciones. Se nos indicó que no corrigiéramos el texto (erratas, errores de escaneo), así que quitamos el diccionario, el detector y el código que los aplicaba. Pensamos que el impacto es pequeño porque cada error aparece pocas veces y los modelos de búsqueda por significado toleran bien una palabra mal escrita. Solo mantuvimos una normalización en los nombres de personaje de los datos auxiliares de cada escena (no en el texto): sin ella, `RON`, `RON.` y `R0N` contaban como tres personajes distintos.

Chunking.
- En el libro, juntamos párrafos seguidos hasta unos 300 tokens (máximo 450), sin mezclar capítulos y sin cortar nunca un párrafo por la mitad.
- En el guion, cada escena es un trozo si cabe; si es muy larga se parte entre intervenciones, y cada parte repite la cabecera de la escena (lugar y momento del día).
- Entre trozos seguidos se repite un poco de texto (solape) para que una respuesta que caiga justo en el corte no se pierda. Al principio el solape se medía con un tope fijo de palabras y el 64 % de los trozos se quedaba sin él, porque el último párrafo suele ser largo. Lo cambiamos para repetir párrafos completos.

### Alternativas que valoramos

- **Tamaño de los trozos: en clase se habló de 512–1024 tokens, pero empezamos con trozos más pequeños (~300) porque esperamos sobre todo preguntas concretas. Queda pendiente compararlo.**

---

## Semana 3 (2 - 8 de noviembre)

Primera búsqueda, orden en el código y elección del modelo de búsqueda por significado.

### Qué hicimos

- Añadimos la primera versión de la búsqueda.
- Reorganizamos el código para que los módulos no se importaran unos a otros de forma cruzada, y juntamos en `src/comun/` las funciones repetidas para leer y escribir archivos.
- Cambiamos el modelo de búsqueda por significado y añadimos las librerías que necesitaba.

### Cómo lo hicimos

Búsqueda. Valoramos usar librerías completas como LangChain o LlamaIndex, pero decidimos programarlo nosotras con librerías pequeñas. Montamos dos buscadores que se complementan:
- BM25, que busca por coincidencia de palabras y funciona muy bien con nombres propios ("Quirrell", "Hedwig").
- Búsqueda por significado (embeddings), que encuentra pasajes aunque usen otras palabras ("forehead mark" ~ "scar").

Los resultados de los dos se combinan con RRF, un método que solo tiene en cuenta en qué puesto queda cada trozo en cada lista. Hicimos un índice para el libro y otro para el guion, porque son textos muy distintos y mezclarlos distorsiona BM25. Sumar las puntuaciones exigía ajustar pesos, porque BM25 y la búsqueda por significado usan escalas distintas. RRF no necesita ajustes, por eso lo preferimos.

Modelo de búsqueda por significado. El primer modelo que usamos fue `all-mpnet-base-v2` y lo cambiamos por `BAAI/bge-base-en-v1.5`. Lo elegimos porque admite trozos de hasta 512 tokens, de forma que los nuestros nunca se recortan, y porque es de los que mejor funcionan en inglés según las comparativas públicas. Valoramos usar otros modelos de búsqueda por significado, como `all-MiniLM-L6-v2` (más rápido, pero corta a unos 256 tokens), `e5-base-v2` o `bge-m3` (multilingüe). Los dejamos anotados para compararlos más adelante con el conjunto de preguntas de prueba.

---

## Semana 4 (9 - 15 de noviembre)

Reordenación de resultados (reranker), contexto en los trozos y script de preprocesado.

### Qué hicimos

- Mejoramos la búsqueda y probamos un reranker: un segundo modelo que vuelve a ordenar los mejores resultados leyendo la pregunta y cada trozo a la vez.
- Añadimos a cada trozo del libro una cabecera con el capítulo (por ejemplo `[HP1 - BOOK - Chapter 4: The Keeper of the Keys]`).
- Hicimos un script, `preprocesado.py`, que ejecuta de una vez todos los pasos, desde los PDFs hasta los índices.

### Cómo lo hicimos

Reranker. Usamos un modelo pequeño (`ms-marco-MiniLM-L6-v2`) que funciona en un ordenador normal sin tarjeta gráfica. No dejamos que sustituya al orden que ya teníamos: su opinión se suma con poco peso, de forma que solo sirve para desempatar resultados muy parecidos. Valoramos no usar ninguno, usar un modelo mayor (`bge-reranker`, más lento) o usar el propio LLM para reordenar (más caro). Elegimos el pequeño para empezar.

Cabecera del capítulo. En el libro muchas frases hablan de "he" o "the giant" sin decir el nombre, y así el buscador no sabe de qué parte de la historia se trata. Añadir el título del capítulo le da contexto sin coste. En el guion no hizo falta, porque cada trozo ya empieza con la cabecera de su escena. Además, valoramos añadir un resumen de cada escena o capítulo generado con un modelo de lenguaje (contextual retrieval ). Lo descartamos de momento porque obliga a hacer muchas llamadas al modelo.

---

## Semana 5 (16 - 22 de noviembre)

Revisión de la búsqueda y primera versión de la generación de respuestas.

### Qué hicimos

- Revisamos la parte de búsqueda y corregimos varios detalles:
  - Activamos la frase fija que el modelo de búsqueda por significado recomienda delante de las preguntas.
  - Quitamos la palabra "match" de la lista de palabras ignoradas del guion. La habíamos puesto por la transición de cine "MATCH CUT", pero borraba "Quidditch match", que sí es importante.
  - Cada índice guarda ahora una "huella" de los trozos con los que se creó. Si alguien vuelve a trocear el texto y olvida rehacer los índices, el programa avisa en lugar de devolver resultados que no corresponden.
  - Los trozos se leen del disco una sola vez, para que evaluar muchas preguntas seguidas sea más rápido.
  - Los pesos de la combinación RRF pasaron al archivo de configuración.
- Empezamos la generación: el modelo de lenguaje recibe los trozos encontrados y redacta la respuesta citando de dónde sale cada dato. Hicimos también los comandos `preguntar.py` y `responder.py`, y tests para el prompt y la respuesta.

### Cómo lo hicimos

Modelo de lenguaje. Empezamos preparando dos opciones: Gemini (por internet) y Ollama (un modelo que se ejecuta en nuestro propio ordenador) y nos quedamos con Ollama. Así no dependemos de claves ni de límites de uso, los resultados se pueden repetir y no enviamos fragmentos con copyright a servicios externos. Usamos modelos Qwen2.5, con temperatura 0 para que la respuesta sea siempre la misma, y guardamos las respuestas en caché para no repetir llamadas.

El prompt obliga al modelo a usar solo los pasajes recibidos, a citar cada dato con el identificador del trozo y a responder con una frase fija ("The context does not contain the answer.") si la respuesta no está.

Con cuatro preguntas elegidas a mano comparamos tres tamaños de modelo (0,5B, 7B y 14B), tres versiones del prompt y cuántos trozos de cada fuente le pasamos (3 u 8). Lo que vimos:

- El sistema funciona de principio a fin y se abstiene bien cuando la respuesta no está, por ejemplo al preguntar por el gato de Hermione.
- Pasar 8 trozos por fuente en vez de 3 hizo que encontrara el nombre de la lechuza (Hedwig), que con 3 se quedaba fuera.
- El modelo de 14B fue el único que respondió bien a "¿qué le regala Hagrid a Harry por su cumpleaños?" (la tarta y la lechuza) sin añadir el paraguas, que solo aparece en la escena. Como el prompt era el mismo, la mejora vino del modelo y no del prompt.
- Las preguntas del tipo "¿cuándo aparece Hagrid por primera vez?" fallan: el buscador ordena por parecido, no por orden en la historia.

### Alternativas que valoramos

- Comprobar las citas con frases literales: pedimos al modelo que copiara la frase exacta que justifica cada cita y comprobábamos que estuviera en el trozo. Lo descartamos porque dio un resultado bueno que no servía para nada (una frase real pero sin relación con la pregunta) y rechazó una cita correcta por ser demasiado corta.
- Separar siempre las respuestas por fuente dentro del mismo prompt ("en el libro…", "en el guion…"): lo descartamos porque, con toda la información delante, el modelo inventaba diferencias entre libro y película que no existían.
- Qwen3-8B: lo consideramos pero no lo probamos, porque por defecto "razona" en voz alta antes de responder y alarga mucho las respuestas.

---

## Semana 6 (23 - 29 de noviembre)

Cierre de la generación, conjunto de preguntas de prueba, reformulación de preguntas y respuesta por fuente.

### Qué hicimos

- Dejamos estable la generación: simplificamos el prompt y mejoramos lo que muestra `preguntar.py`.
- Preparamos un cuaderno de Colab para lanzar la evaluación y la generación con la GPU de Google, y pasamos a limpio en el diario las pruebas de la semana anterior.
- Creamos un conjunto inicial de preguntas de prueba : 60 preguntas, con una guía para añadir más y un script que las valida.
- Añadimos una capa opcional de reformulación de preguntas .
- Desarrollamos la respuesta por fuente y separamos las funciones de cálculo de métricas en `metricas.py`, con sus tests.

### Cómo lo hicimos

Conjunto de preguntas. Cada pregunta tiene su tipo, la respuesta esperada y los identificadores de los párrafos o escenas donde está la respuesta. Hay seis tipos: datos del libro (25), datos del guion (11), comparativas libro–guion (3), preguntas reformuladas con otras palabras (6), preguntas con erratas a propósito (6) y preguntas sin respuesta en el texto (9). Las dividimos en dev (42), para ajustar el sistema, y test (18), que no tocaremos hasta el final para que el resultado sea honesto. Las referencias apuntan a párrafos y escenas, no a trozos, para que sigan siendo válidas aunque cambiemos el chunking.

Reformulación. Antes de buscar, el modelo de lenguaje reescribe la pregunta para que los buscadores la entiendan mejor. Tiene dos variantes: una conservadora, que solo corrige y aclara, y otra expandida, que además añade palabras clave. También hay dos formas de usarla: sustituir la pregunta original o juntar las dos. Está apagada por defecto, y el script `comparar_reformulacion.py` compara el sistema con y sin ella usando métricas de búsqueda (si el trozo correcto aparece entre los primeros y en qué puesto).

Respuesta por fuente. En lugar de una sola llamada con el libro y el guion juntos, se hacen tres:
1. una con los pasajes del libro;
2. otra con los del guion;
3. una tercera que compara las dos respuestas: primero lo que tienen en común y después en qué se diferencian.

Así cada respuesta solo puede usar los datos de su fuente y no se atribuyen datos del libro a la película o al revés. La opción se elige en la configuración (`una_llamada` o `por_fuente`), para poder comparar las dos.

### Alternativas que valoramos

- Cómo crear las preguntas: hacerlas todas a mano (más calidad, pero lento) o generarlas con un modelo de lenguaje y filtrarlas (más rápido, pero salen preguntas demasiado fáciles). Elegimos hacerlas a mano leyendo el libro y el guion, sin mirar lo que respondía el sistema, para no hacernos trampas.
- Para las comparativas, además de la respuesta por fuente valoramos dividir la pregunta en subpreguntas con un modelo, o clasificar el tipo de pregunta y usar una estrategia distinta para cada tipo. Lo dejamos para más adelante porque necesitan más llamadas al modelo y más trabajo.

---
