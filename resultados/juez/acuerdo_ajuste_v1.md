# Acuerdo del juez con los anotadores

Solo se compara lo que decidió el LLM (las reglas no son del juez).

## Correctitud · juez frente a anotar_sneshanka

n = 21 · acuerdo = 0.81 · kappa = 0.61

| filas: anotar_sneshanka \ columnas: juez | correcta | incorrecta |
|---|---|---|
| correcta | 7 | 3 |
| incorrecta | 1 | 10 |

Desacuerdos (para revisar el prompt):

- d002: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema incluye detalles que no están en la referencia, como la idea de que estaban recogiendo dinero y su preocupación por los Potters.
- d020: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que Crookshanks robó las contraseñas de la habitación de Neville.
- d069: anotar_sneshanka `incorrecta`, juez `correcta` — La respuesta del sistema incluye todos los hechos esenciales de la referencia y no contradice nada.
- d074: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la razón por la que Sirius estaba después de Peter, que es que Peter estaba a punto de entregar a Harry a Voldemort.

## Fidelidad · juez frente a anotar_sneshanka

n = 21 · acuerdo = 0.76 · kappa = 0.48

| filas: anotar_sneshanka \ columnas: juez | fiel | no_fiel |
|---|---|---|
| fiel | 12 | 0 |
| no_fiel | 5 | 4 |

Desacuerdos (para revisar el prompt):

- d002: anotar_sneshanka `no_fiel`, juez `fiel` — Todas las afirmaciones del texto están explícitamente mencionadas o se derivan directamente de la información proporcionada.
- d037: anotar_sneshanka `no_fiel`, juez `fiel` — El texto describe la acción de Hermione de lanzar piedras a través de la ventana para alertar a Hagrid, sin mencionar que Harry y Hermione 'realizan' que necesitan hacerlo.
- d056: anotar_sneshanka `no_fiel`, juez `fiel` — Las afirmaciones sobre la introducción del Mapa del Merodeador se corresponden con la información proporcionada en los pasajes.
- d113: anotar_sneshanka `no_fiel`, juez `fiel` — Las afirmaciones del texto coinciden con la descripción de la escena en el pasaje.
- d128: anotar_sneshanka `no_fiel`, juez `fiel` — Ambas afirmaciones sobre la huida de Harry y Ron están directamente respaldadas por los pasajes proporcionados.

Con n pequeño el kappa es muy inestable (y se hunde si casi todo es una sola etiqueta): mirad también el acuerdo y la matriz.
