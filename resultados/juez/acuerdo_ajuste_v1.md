# Acuerdo del juez con los anotadores

Solo se compara lo que decidió el LLM (las reglas no son del juez).

## Correctitud · juez frente a anotar_sneshanka

n = 21 · acuerdo = 0.67 · kappa = 0.37

| filas: anotar_sneshanka \ columnas: juez | correcta | incorrecta |
|---|---|---|
| correcta | 7 | 6 |
| incorrecta | 1 | 7 |

Desacuerdos (para revisar el prompt):

- d020: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que Crookshanks robó las contraseñas de la habitación de Neville.
- d037: anotar_sneshanka `correcta`, juez `incorrecta` — El sistema menciona una piedra con forma de estrella que no aparece en la referencia, lo que contradice la información proporcionada.
- d069: anotar_sneshanka `incorrecta`, juez `correcta` — La respuesta del sistema incluye todos los hechos esenciales de la referencia y no contradice nada.
- d074: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la razón por la que Sirius estaba después de Peter, que es que Peter estaba a punto de entregar a Harry a Voldemort.
- d111: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la información sobre el boggart y el mapa lunar, que son esenciales para la referencia.
- d113: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que es Hedwig quien abre la jaula y ataca la mano de Vernon, un detalle esencial del texto de referencia.
- d150: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que McGonagall menciona que Black era uno de los pocos que sabían dónde estaban los Potter y que les reveló su paradero a You-Know-Who.

## Fidelidad · juez frente a anotar_sneshanka

n = 21 · acuerdo = 0.86 · kappa = 0.58

| filas: anotar_sneshanka \ columnas: juez | fiel | no_fiel |
|---|---|---|
| fiel | 15 | 1 |
| no_fiel | 2 | 3 |

Desacuerdos (para revisar el prompt):

- d056: anotar_sneshanka `no_fiel`, juez `fiel` — Las afirmaciones sobre la introducción del Mapa del Merodeador se corresponden con la información proporcionada en los pasajes.
- d091: anotar_sneshanka `fiel`, juez `no_fiel` — El pasaje no menciona que Marcus Flint bloqueó intencionalmente a Harry, solo que Flint estaba gritando después del partido.
- d128: anotar_sneshanka `no_fiel`, juez `fiel` — Ambas afirmaciones sobre la huida de Harry y Ron están directamente respaldadas por los pasajes proporcionados.

Con n pequeño el kappa es muy inestable (y se hunde si casi todo es una sola etiqueta): mirad también el acuerdo y la matriz.
