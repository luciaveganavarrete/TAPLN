# Registro de decisiones técnicas

Opciones y pros y contras completos en `doc/plan.md`, sección 2. Aquí solo queda lo elegido y por qué.

## Bloque A: ingesta y segmentación

| Id | Decisión | Elegida | Por qué |
|----|----------|---------|---------|
| A1 | Extracción del PDF | a. pdfplumber 0.11.10 | Da coordenadas: los elementos del guion (personaje, diálogo, acción) se distinguen por su sangría, no por mayúsculas. |
| A2 | Limpieza | b. Determinista mínima + diccionario de correcciones aprobado | Arregla erratas que afectan a la búsqueda sin tocar el dialecto, y cada cambio queda registrado y es reversible. |
| A3 | Segmentación del libro | b. Párrafos agrupados hasta N tokens, sin cruzar capítulo | Respeta la estructura del texto y produce trozos citables por capítulo. |
| A4 | Segmentación del guion | a. Una escena = un chunk, partiendo las muy largas | La escena es la unidad natural del guion y su cabecera (INT./EXT., lugar, momento) va como contexto. |
| A5 | Identificadores | b. Ids lógicos estables (`book:ch03:p012`, `script:sc045`) | Sobreviven a un re-troceado, así que el test set puede apuntar a la evidencia sin rehacerse. |

## Decisiones menores

| Decisión | Elegida | Por qué |
|----------|---------|---------|
| Organización del código | Paquete en `src/` con scripts de línea de comandos | Reproducible fuera de Colab; los notebooks solo llaman a los scripts. |
| Configuración | TOML | `tomllib` es de la librería estándar de Python 3.11: sin dependencias extra. |
| Flujo de git | Ramas `feature/<tarea>` | Trabajo en paralelo de tres personas con commits atómicos. |
| Parámetros iniciales del chunking | Objetivo ~300 tokens, máximo 450, solape ~50 (libro) o 2 intervenciones (guion) | Punto de partida pequeño para preguntas factuales; las diapositivas dan 512-1024 y ~100 de solape. Se compara en E2/E3. Los tokens son una estimación (palabras x 1,5) hasta decidir B1. |
| Solape del libro | Párrafos enteros hasta ~50 tokens, tope 2x | Con tope duro de 50 tokens, el 64% de los chunks se quedaban sin solape (el último párrafo suele ser más largo). |
| Contexto de escena en el guion | La cabecera se repite dentro del `text` de cada trozo | Es lo decidido en A4. B5 añade la cabecera equivalente al libro, donde el texto no la lleva. |

## Bloque B: representación y recuperación

| Id | Decisión | Elegida | Por qué |
|----|----------|---------|---------|
| B0 | Orquestación | | |
| B1 | Embeddings | | |
| B2 | Almacén vectorial | | |
| B3 | Recuperación base | | |
| B4 | Reranking | Cross-encoder `ms-marco-MiniLM-L6-v2` combinado con RRF ponderado (`peso=0.05`) sobre los 20 mejores chunks de cada bloque | Un cross-encoder pequeño es viable en CPU; sumarlo como ranking ponderado evita que sustituya al RRF y permite desempatar sin hundir resultados con más consenso. |
| B5 | Contexto en el chunk | b. Cabecera estructural `[HP1 - BOOK - Capítulo]` al principio del `text` del libro; el guion ya repite la cabecera de escena | Aporta contexto a pronombres y referencias sin llamadas a un LLM. En el guion sería redundante y un chunk superaría los 512 tokens del modelo. |
| B6 | Preguntas comparativas | | |

## Bloque C: generación

| Id | Decisión | Elegida | Por qué |
|----|----------|---------|---------|
| C0 | Política de datos externos | | |
| C1 | LLM generador | | |
| C2 | Prompt base | | |

## Bloque D: evaluación

| Id | Decisión | Elegida | Por qué |
|----|----------|---------|---------|
| D1 | Test set | | |
| D2 | Evidencia de referencia | | |
| D3 | Métricas automáticas | | |
| D4 | Modelo juez | | |
| D5 | Formato del juez | | |
| D6 | Validación del juez | | |
| D7 | Robustez | | |
| D8 | Trazabilidad | | |
