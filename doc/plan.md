## 0. Hallazgos antes de planificar

- Documentos de materiales: tasks_… es un catálogo de tareas biomédicas, IberLEF y SemEval. materiales_… lista toolkits clásicos (spaCy, NLTK, Stanza…). Aportan poco al proyecto. Solo sirven para la tabla de terceros si usáis alguno.
- Entorno: no hay .git, .gitignore, pyproject.toml, uv.lock ni src/. datos/ contiene PDFs con copyright sin proteger. Crear el .gitignore tiene que ser lo primero, antes de cualquier git init. Tenéis uv 0.13.1 y Python 3.11.0.
- Tamaño de los textos: el libro tiene 226 páginas (unos 100k tokens) y el guion 121. No he comprobado que el guion llegue al final. No hay extractor de PDF instalado (ni pdftotext), así que no puedo leer los PDFs completos hasta decidir A1.
- Ruido que no mencionabais (no he corregido nada):
  - Guion:
    - La capa de texto pierde la sangría y coloca el número de página al final de la página.
    - Hay líneas en mayúsculas que no son personajes ("THUMP! THUMP!", "HARRY'S POV").
    - Hay erratas como "Dudleyrtosses", "the^glass", "as.it", "arry".
    - Se pierde el guion en saltos de línea ("PutOuter").
  - Libro:
    - Se pierde el guion en "YouKnow-Who".
    - El dialecto de Hagrid ("ter", "flyin'") es intencional: no se puede autocorregir.
    - Algún salto de párrafo se pierde.
- Diferencias libro/guion visibles ya: además de los caramelos de limón, el guion no incluye el día de Mr. Dursley ni la charla sobre nombrar a Voldemort. Tampoco incluye la moto prestada por Sirius Black.
- Enunciado y memoria:
  - Las 20 páginas excluyen portada, índices, bibliografía y apéndices, pero cuentan la tabla de terceros, el manual y el Diario. Conviene preguntar al profesor si el Diario puede ir como apéndice.
  - La evaluación valora "cooperación y trabajo en grupo". Hay que dejar rastro de ello (commits por persona, roles).

## 1. Checklist del enunciado

| ID | Requisito | Tipo | Dónde se cubre |
|-----|-----------|------|----------------|
| R1 | .zip con src/ y doc/; entrega viernes 18/12, 23:55 (quedan 53 días) | Obligatorio | M10 |
| R2 | Sistema NLP con LLM + RAG, no solo IR; evaluación automática con conjunto de test | Obligatorio | M2, M4, M5 |
| R3 | Memoria ≤20 págs (sin portada, índices, bibliografía, apéndices) en Word, OpenOffice o PDF | Obligatorio | M9 |
| R4 | Portada: nombres, login, mail, portavoz | Obligatorio | M9 |
| R5 | Arquitectura por módulos: función, interacciones, entradas y salidas | Obligatorio | M9 |
| R6 | Tabla de terceros: URL, un párrafo, licencia | Obligatorio | M9 (se va rellenando desde M0) |
| R7 | Manual de instalación y uso | Obligatorio | M10 |
| R8 | Diario de Trabajo: decisiones, técnicas probadas o solo consideradas, fuente, si funcionó | Obligatorio (muy valorado) | Continuo desde M0 |
| R9 | Bibliografía | Obligatorio | Continuo |
| R10 | Defensa el día del examen; reuniones de seguimiento | Obligatorio | M2 para la primera |
| R11 | Evaluación: investigación previa, comprensión, iniciativa probando alternativas, resultados, claridad, cooperación | Criterios | Todos |
| R12 | Estudiar Gu et al. 2025 y Samuylova 2026 (juez) | Recomendable | Hoy (leer) y M5 |
| R13 | Aclarar que "película" = guion de rodaje | Recomendable | M9 |
| R14 | Diario en apéndice, preguntando al profesor | Opcional | Hoy |

## 2. Decisiones

- Horas: son de una persona, estimación mía ±50%.
- Marcas: "(+simple)" señala la opción más simple, solo como dato. [B] bloquea el arranque. [M4] hay que decidirla antes de evaluar. [E] puede esperar.
- Licencias y modelos: van de memoria y los modelos pueden estar desfasados. Verifico licencias y límites de las capas gratuitas cuando elijáis.

### Bloque A: ingesta y segmentación

#### A1. Extracción del PDF [B]

| Op. | Opción | Pros | Contras | h | Impacto |
|-----|--------|------|---------|---|---------|
| a | pdfplumber (MIT) | Da coordenadas: detecta personajes por sangría y cabeceras por posición | Más lento | 4-8 | Parser de guion robusto |
| b | pypdf (BSD-3) (+simple) | Muy simple | Sin sangría: heurísticas de mayúsculas con falsos positivos | 3-6 | Parser de guion frágil |
| c | PyMuPDF (AGPL-3.0) | Rápido, con coordenadas | AGPL: citarla en la memoria | 3-6 | Igual que (a) |
| d | pdftotext -layout (Poppler, GPL) | Conserva el layout | Requiere brew install: manual más difícil | 3-5 | Dependencia fuera de uv |
| e | Docling o unstructured | Layout con ML | Excesivo: los PDFs ya tienen texto | 8-15 | Instalación pesada |

Nota: uv run --with <paquete> prueba una librería sin tocar pyproject.toml. Toda instalación necesita vuestro permiso.

#### A2. Limpieza [B]

| Op. | Opción | Pros | Contras | h | Impacto |
|-----|--------|------|---------|---|---------|
| a | Determinista mínima + informe de anomalías (+simple) | Trazable | El texto conserva erratas | 3-5 | Corpus con ruido |
| b | (a) + diccionario de correcciones que vosotras aprobáis | Arregla "eally", "YouKnow-Who"; todo queda registrado | Revisión manual | +2-4 | Corpus versionado |
| c | (a) + corrector automático (SymSpell o similar) | Automático | Rompe nombres propios y el dialecto de Hagrid | +3-5 | Riesgo para BM25 y para el juez |
| d | Limpieza con LLM | Flexible | Consume cuota; puede reescribir el texto | 4-6 | Corpus no fiable |

#### A3. Segmentación del libro [B]

| Op. | Opción | Pros | Contras | h |
|-----|--------|------|---------|---|
| a | Tamaño fijo en tokens con solape, 256-512 tokens (+simple) | Estándar; es lo que ven las diapositivas (512-1024, solape ~100) | Corta escenas y frases | 2 |
| b | Párrafos agrupados hasta N tokens, sin cruzar capítulo | Respeta la estructura | Párrafos de tamaño irregular | 3-5 |
| c | Ventana de oraciones: se busca una oración y se da contexto ±n | Mayor precisión | Más complejidad | 4-6 |
| d | Padre-hijo: se busca el trozo pequeño y se da el grande al LLM | Mejor contexto | Cambia la generación y los ids | 6-10 |
| e | Semántico (cortes por similitud) | Cortes naturales | Inestable, ganancia dudosa | 5-8 |

#### A4. Segmentación del guion [B]

| Op. | Opción | Pros | Contras | h |
|-----|--------|------|---------|---|
| a | Una escena = un chunk, partiendo las muy largas | Unidad natural, con INT./EXT. en la cabecera | Escenas de tamaño dispar | 3-5 |
| b | Ventanas de tokens fijas (+simple) | Trivial | Rompe turnos de diálogo | 2 |
| c | Grupos de réplicas dentro de la escena | Preciso | Exige parsear personajes (A1) | 5-8 |
| d | Escena como padre y ventanas hijas con cabecera | Mejor contexto | Complejo | 6-9 |

#### A5. Identificadores y metadatos [B]

| Op. | Opción | Contras | h |
|-----|--------|---------|---|
| a | book_0042 por secuencia (+simple) | Se invalida al re-trocear | 1 |
| b | Id lógico estable (book:ch03:p012, script:sc045), con cada chunk apuntando a sus unidades | Algo más de trabajo | 2-3 |
| c | Offsets de caracteres sobre el texto limpio | Frágil si cambia la limpieza | 2 |

Metadatos útiles: fuente, capítulo o escena, lugar, personajes que hablan.

### Bloque B: representación y recuperación

#### B0. Orquestación [B]

| Op. | Opción | Pros | Contras | h baseline |
|-----|--------|------|---------|------------|
| a | Desde cero con librerías pequeñas (sentence-transformers, numpy o FAISS, rank_bm25, cliente LLM) | Lo defendéis mejor; control total; pocas dependencias | Más código propio (500-800 líneas) | 8-12 |
| b | LlamaIndex (MIT) (+simple) | Baseline en pocas horas | Valores por defecto ocultos; cuesta personalizar | 3-5 |
| c | LangChain (MIT) | Mucho ecosistema | Igual que (b), API cambiante | 4-6 |
| d | Haystack (Apache-2.0) | Pipelines explícitos | Verboso | 5-8 |
| e | FlashRAG (MIT) | Muchos algoritmos de RAG | Instalación pesada, orientado a GPU | 6-10 |

#### B1. Embeddings (inglés, locales) [B]

El corpus es pequeño (unos cientos de chunks), así que el coste de cómputo no pesa y puedes comparar varios. Mirad el MTEB en inglés.

| Op. | Modelo | Notas |
|-----|--------|-------|
| a | all-MiniLM-L6-v2 (Apache-2.0) (+simple) | 384 dimensiones, corta a ~256 tokens, rápido en CPU |
| b | all-mpnet-base-v2 (Apache-2.0) | 768 dimensiones, 384 tokens |
| c | bge-small o bge-base-en-v1.5 (MIT) | 512 tokens; prefijo recomendado en las consultas |
| d | e5-base-v2 (MIT) | 512 tokens; prefijos query: y passage: |
| e | nomic-embed-text-v1.5 o gte-base-en-v1.5 (Apache-2.0) | Contexto de 8192 tokens; requiere trust_remote_code |

#### B2. Almacén vectorial [B]

| Op. | Opción | Notas | h |
|-----|--------|-------|---|
| a | numpy en disco + coseno (+simple) | Alcanza para este tamaño; filtrar por fuente es trivial | 1 |
| b | FAISS (MIT) | Es el de las diapositivas | 2 |
| c | ChromaDB (Apache-2.0) | Persistente, con filtros de metadatos | 2-3 |
| d | Qdrant local (Apache-2.0) | Más completo | 3-4 |

#### B3. Recuperación base [B]

| Op. | Opción | Notas | h |
|-----|--------|-------|---|
| a | Densa pura (+simple) | Baseline | 1 |
| b | BM25 pura (rank_bm25 Apache-2.0 o bm25s MIT) | Sirve de control; BM25 es la búsqueda léxica clásica | 1-2 |
| c | Híbrido con fusión RRF (suma 1/(k+posición) de cada ranking) | Sin pesos que ajustar | 3-4 |
| d | Híbrido con suma ponderada normalizada | Hay que ajustar el peso en dev | 3-5 |

#### B4. Reranking [E]

El reranker reordena los primeros resultados con un modelo que lee consulta y chunk juntos.

| Op. | Opción | h |
|-----|--------|---|
| a | Ninguno (+simple) | 0 |
| b | Cross-encoder ms-marco-MiniLM-L-6-v2 (Apache-2.0), rápido en CPU | 2-4 |
| c | bge-reranker-base o large (MIT, a verificar), mejor pero más lento | 3-5 |
| d | LLM como reranker, gasta cuota | 4-6 |

#### B5. Contexto en el chunk [E]

| Op. | Opción | Pros | Contras | h |
|-----|--------|------|---------|---|
| a | Ninguno (+simple) | | | 0 |
| b | Cabecera estructural gratis ("Chapter 7 / INT. GREAT HALL - NIGHT") | Gratis | Necesita metadatos de A5 | 1-2 |
| c | Resumen de capítulo o escena que se antepone al chunk (una llamada por unidad) | Barato en cuota | Depende del LLM | 3-5 |
| d | Contextual Retrieval completo (diapositiva 27: documento entero + chunk, 50-100 tokens por chunk) | Es la técnica de la clase | Mandar el libro (~100k tokens) por chunk no cabe en capa gratuita; solo viable con modelo local de contexto largo o usando el capítulo como "documento" | 6-10 |

#### B6. Preguntas comparativas libro<->guion [M4]

Aunque la solución llegue más tarde, el índice necesita desde el principio el metadato source.

| Op. | Opción | Contras | h |
|-----|--------|---------|---|
| a | Índice único sin tratamiento (+simple) | Un solo origen puede copar el top-k | 0 |
| b | Recuperar top-k por fuente con la misma consulta y etiquetar [BOOK] y [SCRIPT] | Los dos top-k pueden ser poco relevantes | 3-5 |
| c | Un LLM descompone la pregunta en subconsultas por fuente y luego sintetiza | Más llamadas al LLM | 6-10 |
| d | Clasificar el tipo de pregunta y usar una estrategia por tipo | Clasificar mal rompe el flujo | 5-8 |
| e | Alineación escena<->capítulo precomputada | Mucha investigación | 10-20 |

### Bloque C: generación

#### C0. Política de datos externos [B]

¿Podéis mandar fragmentos con copyright a una API externa? Las capas gratuitas suelen permitir que el proveedor use los datos; hay que verificarlo.

| Op. | Opción |
|-----|--------|
| a | No: todo local, o en Colab propio |
| b | Sí con APIs gratuitas, solo con fragmentos recuperados (nunca el libro entero) |
| c | Mixto: generación local y juez por API |

#### C1. LLM generador [B]

| Op. | Opción | Pros | Contras | h |
|-----|--------|------|---------|---|
| a | Local pequeño por Ollama o llama.cpp: Llama-3.2-3B (licencia Llama), Phi-3.5-mini (MIT) | Reproducible y gratis | Lento en CPU; poca calidad | 2-4 |
| b | Local 7-9B en la GPU de la compañera o Colab Pro: Qwen2.5-7B (Apache-2.0), Mistral-7B (Apache-2.0), Llama-3.1-8B | Buena calidad | Depende de GPU o sesión de Colab | 3-6 |
| c | API gratuita: Gemini, Groq, OpenRouter :free, Mistral | Mejor calidad sin GPU | Límites de peticiones, los datos salen | 2-4 |
| d | Mixto: local en desarrollo y API en las pasadas finales | | | 4-6 |
| e | API de pago (opcional) | | | 2-4 |

- Mitigación de límites en (c): caché en disco de cada respuesta, reintentos con espera, cola con tasa limitada, checkpoints, y un modelo local de reserva.
- Coste de (e): no doy precio sin verificar tarifas. Una ronda completa de evaluación son unos 3-5M de tokens, que calculo cuando decidáis.

#### C2. Prompt base [B]

| Op. | Opción | h |
|-----|--------|---|
| a | "Responde solo con el contexto" + citas [id] (+simple) | 1 |
| b | (a) + abstención explícita ("si el contexto no lo contiene, dilo") | 1 |
| c | Plantilla por tipo de pregunta (comparativa: "En el libro / En el guion / Diferencias") | 3-4 |
| d | Salida JSON (answer, citations) | 3-5 |

### Bloque D: evaluación

#### D1. Test set [B, empieza hoy]

| Op. | Opción | Pros | Contras | h |
|-----|--------|------|---------|---|
| a | 100% manual | Máxima calidad | Lento | 12-20 |
| b | LLM genera candidatas desde chunks y vosotras filtráis (+simple) | 2-3× más rápido | Preguntas triviales que favorecen BM25; las comparativas necesitan un par de chunks | 6-10 |
| c | Híbrido: manual para comparativas y difíciles, asistida para las factuales | Mejor cobertura | | 10-16 |

- Tipos: factual-libro, factual-guion, comparativa, no respondible, paráfrasis.
- Tamaño: con 30 preguntas de test, el intervalo de confianza al 95% de un 70% de acierto es de ±16 puntos. Con 60 baja a ±12 y con 100 a ±9.
- Separación: dev y test, con el test congelado y su hash guardado.

#### D2. Evidencia de referencia [B antes de anotar]

| Op. | Opción | Contras |
|-----|--------|---------|
| a | Ids de chunk (+simple) | Se invalidan al cambiar el chunking |
| b | Ids de unidad lógica (capítulo+párrafo o escena) | Requiere A5-b |
| c | Frase ancla corta + capítulo o escena, emparejada por solapamiento | Más trabajo de anotación |
| d | Sin gold de recuperación, solo relevancia juzgada por LLM | No hay Recall@k |

#### D3. Métricas automáticas [M4]

| Op. | Opción |
|-----|--------|
| a | Recuperación (Hit@k, Recall@k, MRR, nDCG) + EM/F1 de tokens + ROUGE-L (+simple, implementación propia o ranx/rouge-score) |
| b | (a) + BERTScore (MIT) |
| c | (a) + RAGAs (Apache-2.0: faithfulness, answer relevancy, context precision y recall), que necesita LLM |
| d | (a) + faithfulness y correctitud con vuestro propio juez |

EM/F1 penalizan las respuestas largas.

#### D4. Modelo juez [M4]

| Op. | Opción | Contras |
|-----|--------|---------|
| a | El mismo que genera (+simple) | Sesgo de auto-preferencia (Gu et al.) |
| b | Otro modelo local de otra familia | Juez pequeño poco fiable |
| c | Modelo grande por API gratuita | Cuota: llamadas = preguntas × sistemas × criterios |
| d | Panel de 2-3 jueces | Coste ×2-3 |
| e | Juez de pago (opcional) | Coste |

#### D5. Formato del juez [M4]

| Op. | Opción |
|-----|--------|
| a | Binario correcto/incorrecto frente a referencia (+simple) |
| b | Puntuación 1-5 por rúbrica (correctitud, fidelidad al contexto, completitud; en comparativas, cobertura de ambas fuentes) con razonamiento previo |
| c | Pairwise entre variantes, con intercambio de posición |
| d | Sin referencia, para fidelidad al contexto |

Mitigación de sesgos: orden aleatorio, controlar la longitud, temperatura 0, salida en JSON.

#### D6. Validación del juez [M4, obligatorio por vuestro CLAUDE.md]

| Op. | Opción | h |
|-----|--------|---|
| a | Anotar a mano 30-50 respuestas y medir acuerdo (accuracy y kappa de Cohen) (+simple) | 5-8 |
| b | (a) + doble anotación humana en 10-20 para estimar el techo de acuerdo | +3-4 |
| c | (a) + comparar prompts de juez alternativos usando solo dev | +4-6 |

#### D7. Robustez [E], se pueden elegir varias

| Op. | Prueba | h |
|-----|--------|---|
| i | Consultas perturbadas: typos, informal, errores gramaticales (Cao et al. 2025, diapositiva 42) | 4-8 |
| ii | No respondibles y contexto insuficiente (Joren et al. 2025, diapositiva 44): tasa de abstención y quitar el chunk correcto | 4-6 |
| iii | Premisas falsas libro/película | 2-3 |
| iv | Con y sin limpieza del corpus | 2-3 |
| v | Varianza entre ejecuciones (3 repeticiones) | 3-5 |
| vi | Medir sesgos del juez (posición y longitud) | 3-4 |
| vii | Ablación de corpus: solo libro, solo guion, ambos | 2-3 |

#### D8. Trazabilidad [M4]

| Op. | Opción |
|-----|--------|
| a | Un config.toml por experimento + resultados/<id>/ con predicciones y métricas, semillas fijas (+simple) |
| b | MLflow (Apache-2.0) o W&B |
| c | Notebooks de Colab como experimentos (poco reproducible) |

Con Python 3.11, tomllib lee TOML sin dependencias extra.

### Bloque E: experimentos candidatos para el Diario

Marcad cuáles son obligatorios y cuáles opcionales. Incluso los solo "considerados" cuentan en el Diario.

| ID | Experimento | Origen | h |
|-----|-------------|--------|---|
| E1 | Control sin RAG frente a RAG | Diap. 47-50 | 1-2 |
| E2 | Tamaño de chunk y solape (p. ej. 128/256/512/1024) | Diap. 21 | 3-5 |
| E3 | Estrategia de segmentación (fijo, párrafo/escena, padre-hijo) | Diap. 21 | 4-8 |
| E4 | 2-3 modelos de embeddings | Diap. 20, 63 | 2-4 |
| E5 | BM25 frente a densa frente a híbrido | Diap. 25-26 | 3-4 |
| E6 | Reranker | Diap. 29 | 2-4 |
| E7 | Cabecera, resumen o contextual retrieval | Diap. 27-30 | 3-10 |
| E8 | k y presupuesto de contexto (3/5/8/12) | | 1-2 |
| E9 | Variantes de prompt (abstención, citas, plantilla comparativa) | | 2-4 |
| E10 | Estrategias comparativas (B6) | | 4-10 |
| E11 | LLM pequeño frente a grande, local frente a API | | 3-5 |
| E12 | Juez: modelos, prompts y validación | Gu, Samuylova | 6-12 |
| E13 | Robustez (D7) | Diap. 42-45 | 6-12 |
| E14 | Con y sin limpieza; con diccionario | | 2-3 |
| E15 | Self-RAG y RAG agéntico: descartado y justificado, porque exige entrenar (diap. 37) | Diap. 35-37, 57 | 0,5 |
| E16 | Reescritura de consulta, HyDE o multi-query | | 3-5 |
| E17 | Libro completo en contexto frente a RAG (libro ≈ 100k tokens) | Diap. 49 | 3-6 |

### Decisiones menores (pueden esperar, pero conviene fijarlas)

- Flujo de git: rama develop con feature/<tarea>, o ramas cortas sobre main. Os doy los comandos y vosotras los ejecutáis.
- Código: paquete en src/ con scripts de línea de comandos y notebooks de Colab que solo los llaman, o notebooks primero.
- Config: TOML (+simple, sin dependencias extra) o YAML.

### Cómo contestar

Mandadme el código en una línea, por ejemplo A1=a, A2=b, A3=a, …. Si dudáis en alguna, decid "dudo en X" y os amplío esa tabla.

## 3. Plan provisional por hitos

Se ajusta cuando contestéis. Leyenda:

- Ag = lo hace el agente, con vuestro permiso en cada paso.
- V = lo hacéis vosotras.
- Hrs = horas totales del hito.

### Reparto de roles y puntos de integración

| Rol | Responsabilidad |
|-----|-----------------|
| 1. Datos | Extracción, limpieza, parser del guion, chunking, ids |
| 2. Recuperación y generación | Embeddings, índice, BM25, reranking, prompts, LLM |
| 3. Evaluación y memoria | Test set, métricas, juez, validación, Diario, memoria |

Contratos de integración. Si alguien cambia uno, avisa antes y lo versionáis:

- I1. datos/procesado/{book,script}.jsonl: {unit_id, source, chapter|scene, text, meta}.
- I2. chunks.jsonl: {chunk_id, source, unit_ids, text, meta}.
- I3. retrieve(query, k, filters) -> [{chunk_id, score}].
- I4. answer(question, config) -> {answer, contexts, citations}.
- I5. testset.jsonl: {qid, question, type, split, reference_answer, gold_evidence}.
- I6. resultados/<exp>/{config.toml, predictions.jsonl, metrics.json}.

### Hitos

| Hito | Objetivo y tareas | Quién | Hrs | Paralelo con | Depende de | "Hecho" cuando | Aporta a la memoria |
|------|-------------------|-------|-----|--------------|------------|----------------|---------------------|
| M0 Arranque | .gitignore (con datos/, .env), estructura src/ doc/ resultados/, pyproject si lo aprobáis, plantilla del Diario, doc/decisiones.md | Ag + V | 3-5 | M3 | Decisiones | Repo limpio; datos fuera de git | Diario, bibliografía |
| M1 Corpus limpio | Libro (4-6 h), guion con escenas y personajes (6-10 h), informe de anomalías para vuestra revisión (sin correcciones silenciosas) | Ag (rol 1) + V revisa | 10-16 | M2 skeleton, M3 | A1, A2, A5 | 17 capítulos y N escenas detectados; guion hasta el final; informe aprobado | Arquitectura (ingesta), caveat del guion |
| M2 Baseline e2e | Chunking base, embeddings, índice, recuperación densa, prompt, LLM, comando ask. Se puede empezar un esqueleto sobre datos/muestras/ mientras M1 avanza | Ag (rol 2) | 10-14 | M1, M3 | B0-B3, C0-C2 | 5 preguntas respondidas con fuentes citadas | Arquitectura, manual |
| M3 Test set v1 | Taxonomía y guía de anotación; 20 preguntas dev primero, luego 40-60; evidencia con ids de A5 | V (rol 3) | 10-20 | Todo | D1, D2; ids finales tras M1 | Split congelado; hash del test guardado | Evaluación |
| M4 Harness y métricas | Pasar todas las preguntas por el sistema, guardar predicciones, calcular métricas de recuperación y EM/F1/ROUGE-L; informe del baseline | Ag (rol 3) | 10-16 | M5 | M2, M3 dev, D3, D8 | Cifras del baseline reproducibles | Resultados |
| M5 Juez y validación | Prompt del juez, ejecutarlo sobre el baseline, anotar 30-50 a mano, medir acuerdo | Ag (juez) + V (anotar, 6-8 h) | 10-16 | M6 | M4, D4-D6 | Acuerdo juez-humano documentado | Evaluación, Diario |
| M6 Iteración de recuperación | Hybrid, reranking, cuadrícula de chunking, comparar embeddings; cada experimento genera una entrada del Diario | Ag (roles 1 y 2) | 16-30 | M7 | M4 | Experimentos E2-E7 con tablas | Diario, resultados |
| M7 Comparativas, robustez, control sin RAG | Estrategia comparativa, E1, D7 | Ag | 12-22 | M6 | M4, B6 | Resultados por tipo de pregunta | Diario, resultados |
| M8 Congelación y test final | Elegir config con dev; una única pasada sobre test; juez; análisis cualitativo de ~10 fallos | Ag + V | 6-10 | M9 | M5-M7 | Tablas finales y análisis | Resultados, análisis |
| M9 Memoria y Diario | Se escribe de forma continua desde M2: arquitectura, tabla de terceros, manual, Diario | V (rol 3) + Ag redacta borradores con vuestro permiso | 25-35 | Todos | M0 | Borrador completo con ≤20 págs | Todo |
| M10 Entrega y defensa | .zip con src/ y doc/; probar en entorno limpio; ensayo de preguntas | V + Ag | 6-10 | | M8, M9 | Se instala y ejecuta desde cero | Manual |

Total: unas 125-195 h, es decir 42-65 h por persona.

### Camino crítico

M0 -> M1 (o esqueleto sobre muestras) -> M2 -> M4 (necesita el dev de M3) -> M6 -> M8 -> M9/M10. M3 está en el camino crítico por el dev set. M5 está fuera, pero M8 la necesita.

### Qué se puede empezar hoy sin decidir nada

- V: redactar 10-15 preguntas candidatas.
- V: leer Gu et al. y Samuylova (1-2 h).
- V: crear cuentas y claves de las APIs que valoréis, y comprobar el acceso a Colab Pro con GPU. Las claves van solo en variables de entorno; no me las mandéis.
- V: escribir al profesor para preguntar si el Diario puede ir en apéndice y confirmar la fecha de la primera reunión.
- Ag (con permiso): el .gitignore y la estructura de carpetas.

### Producto mínimo entregable y recortes

El producto mínimo cubre:

- ingesta de las dos fuentes con ids estables;
- chunking, embeddings, recuperación densa y generación con LLM;
- un test set de al menos 40 preguntas (dev/test);
- métricas de recuperación y EM/F1;
- un juez validado a mano;
- 4 o más experimentos documentados, entre ellos E1 (sin RAG), E2 (chunking) y E5 (híbrido);
- la memoria completa.

Si el tiempo aprieta, recortad en este orden:

1. El contextual retrieval con LLM (B5-d).
2. El reranker.
3. La robustez más allá de la abstención.
4. El test set de 60 a 40.
5. El panel de jueces.
6. BERTScore y RAGAs.

### Qué conviene enseñar en la primera reunión

- Corpus antes y después de la limpieza, con el informe de anomalías.
- Estadísticas de chunks.
- El baseline respondiendo 5 preguntas con las fuentes citadas.
- La taxonomía del test set y 10 ejemplos.
- Esta tabla de decisiones ya resuelta.

## 4. Riesgos y ampliaciones

| Riesgo | Mitigación |
|--------|------------|
| Cuotas de las APIs gratuitas | Caché de respuestas, reintentos con espera, checkpoints, modelo local de reserva |
| Copyright: datos/ en git o en el zip, términos de las APIs | .gitignore antes de git init; el código reconstruye el corpus desde archivos locales; solo citas muy breves en la memoria |
| El LLM ya sabe Harry Potter y acierta sin contexto | E1 (control sin RAG); preguntas sobre detalles menores y sobre diferencias libro/guion |
| Juez sesgado o poco fiable | Validación D6, juez de otra familia, intercambio de posición |
| Calidad del corpus: OCR del guion, copia no oficial del libro, guion de rodaje ≠ película estrenada | Informe de anomalías, muestreo, aclararlo en la memoria |
| Test set pequeño | Intervalos de confianza y bootstrap; más preguntas si hay tiempo |
| Contaminar la evaluación ajustando con el test | Separar dev/test; congelar y guardar el hash; no mirar el test hasta M8 |
| Un cambio de formato rompe el trabajo de las compañeras | Contratos I1-I6 versionados y avisar antes de cambiarlos |
| Conflictos en uv.lock | Una sola persona lo regenera |
| Colab se desconecta o la GPU de una persona no está disponible | Cachear embeddings; nada crítico depende de esa GPU; lo básico funciona en CPU |
| Reproducibilidad de los LLM por API | Guardar las salidas crudas y fijar la versión del modelo |
| Memoria de 20 páginas | Escribirla por partes desde M2 |

Fuera de la fase 1:

- Libros y guiones posteriores.
- Reseñas (Letterboxd, YouTube), con sus problemas de términos de servicio y ruido.
- GraphRAG y RAG agéntico multi-salto.
- Fine-tuning y Self-RAG.
- Consultas en español.
- Interfaz web.
- Servicios gestionados (Gemini File Search y OpenAI File Search), porque no los implementáis vosotras.

## 5. Lo que necesito de vosotras

Cuatro preguntas, además de las decisiones:

1. ¿Cuál de los tres roles es el tuyo? Así no toco lo de las demás.
2. ¿Qué fecha tiene la primera reunión de seguimiento?
3. ¿Cuánta RAM tiene tu Mac (es Apple Silicon) y qué GPU, con cuánta VRAM, tiene tu compañera? Con eso decido si un modelo de 7-8B va en local.
4. ¿Tenéis ya cuentas de alguna API gratuita (Gemini, Groq, Hugging Face)?

Cuando el plan esté cerrado puedo publicarlo como una página compartible para las tres. Os pregunto antes de hacerlo.