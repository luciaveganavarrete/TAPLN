# Acuerdo del juez con la anotación

Solo se compara lo que decidió el LLM (las reglas no son del juez).

## Correctitud · juez frente a la anotación

n = 21 · acuerdo = 0.86 · kappa = 0.71

| filas: anotación \ columnas: juez | correcta | incorrecta |
|---|---|---|
| correcta | 8 | 2 |
| incorrecta | 1 | 10 |

Desacuerdos (para revisar el prompt):

- d020: anotación `correcta`, juez `incorrecta` — La respuesta del sistema menciona el hecho esencial de que Crookshanks robó las contraseñas, pero omite el detalle de que las obtuvo de la habitación de Neville.
- d069: anotación `incorrecta`, juez `correcta` — La respuesta del sistema menciona la razón y el agente de la acción, tal como se indica en la respuesta de referencia.
- d074: anotación `correcta`, juez `incorrecta` — La respuesta del sistema omite la razón por la que Sirius estaba después de Peter, que es que Peter estaba a punto de entregar a Harry a Voldemort.

## Fidelidad · juez frente a la anotación

n = 21 · acuerdo = 0.90 · kappa = 0.81

| filas: anotación \ columnas: juez | fiel | no_fiel |
|---|---|---|
| fiel | 10 | 2 |
| no_fiel | 0 | 9 |

Desacuerdos (para revisar el prompt):

- d043: anotación `fiel`, juez `no_fiel` — El guion difiere en quién entrega el paquete y omite la mención de una carta.
- d046: anotación `fiel`, juez `no_fiel` — Se mezclan detalles de la versión escrita y la versión del guion, y se cambia la frase que dice Malfoy.

Con n pequeño el kappa es muy inestable (y se hunde si casi todo es una sola etiqueta): mirad también el acuerdo y la matriz.
