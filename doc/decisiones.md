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

## Bloque B: representación y recuperación

| Id | Decisión | Elegida | Por qué |
|----|----------|---------|---------|
| B0 | Orquestación | | |
| B1 | Embeddings | | |
| B2 | Almacén vectorial | | |
| B3 | Recuperación base | | |
| B4 | Reranking | | |
| B5 | Contexto en el chunk | | |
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
