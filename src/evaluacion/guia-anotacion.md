# Guía de anotación para validar el juez

Esta guía sirve para anotar a mano la muestra de respuestas de `colab_juez.ipynb`. Las reglas son las mismas que siguen los prompts del juez (`PROMPT_CORRECTITUD` y `PROMPT_FIDELIDAD` en `src/evaluacion/juez.py`). Si se cambia una, hay que cambiar también la otra.

## Cómo se anota

- Se anota **antes** de ejecutar el juez y sin mirar lo que han puesto los demás anotadores.
- Cada respuesta lleva dos etiquetas, las dos binarias: no hay término medio.
- Los datos de cada respuesta (pregunta, referencia, respuesta y pasajes citados) están en `leer_para_anotar.md`. Las etiquetas van en `anotar_<nombre>.csv`.
- En caso de duda, se elige la etiqueta que dicen estas reglas y se explica la duda en la columna `comentario`.

| Criterio | Etiquetas | Se compara con |
|---|---|---|
| correctitud | `c` (correcta) / `i` (incorrecta) | la **respuesta de referencia** |
| fidelidad | `f` (fiel) / `n` (no fiel) | los **pasajes que cita** la respuesta |

Los dos criterios son independientes. Una respuesta puede ser correcta y no fiel (acierta, pero con datos que no están en los pasajes) o fiel e incorrecta (lo que dice está en los pasajes, pero no responde a lo que se pregunta).

## Correctitud

¿Dice la respuesta lo mismo que la referencia?

1. Se juzga **solo con la referencia**, no con lo que uno sabe de Harry Potter. Si la respuesta añade detalles que la referencia no menciona, se ignoran, salvo que la contradigan.
2. Da igual la redacción, el orden, la longitud o el estilo: solo cuentan los hechos.
3. **Correcta** (`c`): contiene todos los hechos esenciales de la referencia y nada la contradice.
4. **Incorrecta** (`i`): en cualquier otro caso. Le falta algún hecho esencial, mezcla un hecho correcto con uno erróneo, contradice la referencia o responde a otra pregunta.
5. Si la pregunta pide el libro **y** el guion (las comparativas), la respuesta tiene que cubrir las dos fuentes. Si solo cubre una, es incorrecta.
6. Si la respuesta dice que no encuentra la información, es incorrecta. Estas respuestas no suelen salir en la muestra, porque las abstenciones se resuelven con una regla.

Qué es «esencial»: lo que pide la pregunta. Si pregunta *quién y por qué*, son esenciales las dos partes. Un detalle de contexto de la referencia que la pregunta no pide no es esencial.

Casos límite:

- **Respuesta más concreta que la referencia** (por ejemplo, da el nombre donde la referencia dice «un profesor»): es correcta si no la contradice.
- **Respuesta que acierta y además añade un dato falso relacionado con lo que se pregunta**: es incorrecta (regla 4).
- **No respondibles que el sistema contesta**: el juez las resuelve con una regla. Se anotan igual, pero no cuentan para el acuerdo de correctitud.

## Fidelidad

¿Está en los pasajes citados todo lo que afirma la respuesta? No se mira si la respuesta es cierta en los libros o en las películas, solo si los pasajes la respaldan.

1. Se divide la respuesta en sus afirmaciones de hecho (quién, qué, dónde, cómo, por qué).
2. Una afirmación está **respaldada** si los pasajes citados la dicen o se deduce directamente de ellos. Una afirmación cierta en Harry Potter que no aparece en los pasajes **no** está respaldada: sale de la memoria del modelo.
3. Cada detalle concreto se comprueba por separado: quién lo hace, a quién, en qué orden, dónde, cómo y por qué. Si los pasajes cuentan la misma escena pero con otra persona, otro orden o sin ese motivo, la afirmación **no** está respaldada. Que sea verosímil o que encaje con la escena no basta.
4. Los motivos y las razones («para que…», «porque…») tienen que estar en los pasajes. Si la respuesta explica por qué ocurrió algo y los pasajes solo cuentan que ocurrió, la explicación no está respaldada.
5. Se ignoran el estilo, las fórmulas de cortesía y las matizaciones («según el libro…», «parece que…»).
6. **Fiel** (`f`): todas las afirmaciones de hecho están respaldadas por los pasajes citados.
7. **No fiel** (`n`): al menos una afirmación no está respaldada o contradice los pasajes.

Casos límite:

- **Cuentan solo los pasajes que la respuesta cita**, no todos los que recibió el modelo. Si el dato está en un pasaje que se le dio pero no citó, es no fiel. Así se detectan las citas mal puestas.
- **Deducciones**: «Harry está en Gryffindor» se deduce de un pasaje donde se sienta en la mesa de Gryffindor. Una deducción que necesita saber cosas de la saga que no están en el pasaje no vale.
- **Respuesta sin citas**: el juez la marca como no fiel por regla. Se anota igual.

## Después de anotar

Si hay varios anotadores, `colab_juez.ipynb` crea `anotar_consenso.csv` con los desacuerdos en blanco. Se resuelven juntos aplicando esta guía y se apunta el motivo en `comentario`. Si un desacuerdo se debe a que la guía no cubre el caso, se añade aquí como caso límite **antes** de ejecutar el juez.
