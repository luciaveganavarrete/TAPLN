# Dev set / test set

`testset.jsonl`: una pregunta por línea. Campos: `qid`, `question`, `type`, `split` (dev|test), `reference_answer`, `gold_evidence` (lista de unit_id).


## Cómo añadir una pregunta
1. Inventa la pregunta leyendo el libro o el guion, sin mirar qué responde el sistema.
2. Busca la evidencia: `python src/evaluacion/testset.py buscar palabra1 palabra2 [--fuente book|script]`
3. Copia el/los unit_id que contienen la respuesta en `gold_evidence` (si la respuesta está en libro y guion, pon ambos).
4. Escribe `reference_answer` solo con lo que dice la evidencia.
5. `python3 src/evaluacion/testset.py validar`

## Tipos
factual-libro, factual-guion, comparativa (libro vs guion), parafrasis (misma evidencia, otras palabras), perturbada (con erratas), no-respondible (no está en el corpus: `gold_evidence` vacío; comprobad con `buscar` que de verdad no aparece).

## Reglas
- Dos tercios en `dev`, un tercio en `test`. El test no se toca hasta la evaluación final.
- No elijas ni quites preguntas mirando los resultados del sistema.
- Evitad copiar frases de la evidencia (el validador avisa).
- Que otra persona revise cada pregunta.
