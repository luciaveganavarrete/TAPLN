# Acuerdo del juez con los anotadores

Solo se compara lo que decidió el LLM (las reglas no son del juez).

## Correctitud · juez frente a anotar_sneshanka

n = 21 · acuerdo = 0.62 · kappa = 0.26

| filas: anotar_sneshanka \ columnas: juez | correcta | incorrecta |
|---|---|---|
| correcta | 7 | 6 |
| incorrecta | 2 | 6 |

Desacuerdos (para revisar el prompt):

- d002: anotar_sneshanka `incorrecta`, juez `correcta` — La respuesta del sistema captura la esencia de la reacción de Mr. Dursley, aunque añade detalles no presentes en la referencia.
- d020: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema menciona el hecho esencial de que Crookshanks robó las contraseñas, pero omite el detalle de que las obtuvo de la habitación de Neville.
- d037: anotar_sneshanka `correcta`, juez `incorrecta` — El sistema menciona una piedra con forma de estrella que no aparece en la referencia, lo que contradice la información proporcionada.
- d069: anotar_sneshanka `incorrecta`, juez `correcta` — La respuesta del sistema incluye todos los hechos esenciales de la referencia, como la barrera sellada y la participación de Dobby.
- d074: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la razón por la que Sirius estaba después de Peter, que es que Peter estaba listo para entregar a Harry a Voldemort.
- d111: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la información sobre el trasgo y la carta lunar, que son esenciales para la respuesta completa.
- d113: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que es Hedwig quien abre la jaula y ataca la mano de Vernon, un detalle esencial para responder a la pregunta.
- d150: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que McGonagall menciona que Black reveló el escondite de los Potter a Voldemort, un detalle esencial del texto de referencia.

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
