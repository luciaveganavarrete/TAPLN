# Acuerdo del juez con los anotadores

Solo se compara lo que decidió el LLM (las reglas no son del juez).

## Correctitud · juez frente a anotar_sneshanka

n = 19 · acuerdo = 0.79 · kappa = 0.57

| filas: anotar_sneshanka \ columnas: juez | correcta | incorrecta |
|---|---|---|
| correcta | 9 | 3 |
| incorrecta | 1 | 6 |

Desacuerdos (para revisar el prompt):

- d035: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite que Harry cae a través de las nubes pasando por los Dementores, un detalle esencial del texto de referencia.
- d050: anotar_sneshanka `incorrecta`, juez `correcta` — La respuesta del sistema cubre los puntos esenciales de la referencia, tanto en el libro como en el guion.
- d076: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema incluye detalles adicionales que no están presentes en la referencia, aunque no contradicen la información principal.
- d114: anotar_sneshanka `correcta`, juez `incorrecta` — La respuesta del sistema omite la información sobre el trabajo del padre de Ron y su amor por los Muggles, que son esenciales según la referencia.

## Fidelidad · juez frente a anotar_sneshanka

n = 18 · acuerdo = 0.67 · kappa = 0.33

| filas: anotar_sneshanka \ columnas: juez | fiel | no_fiel |
|---|---|---|
| fiel | 7 | 2 |
| no_fiel | 4 | 5 |

Desacuerdos (para revisar el prompt):

- d030: anotar_sneshanka `no_fiel`, juez `fiel` — La respuesta resume correctamente los eventos descritos en los pasajes.
- d050: anotar_sneshanka `no_fiel`, juez `fiel` — Ambas fuentes describen la introducción de la poción y sus efectos de manera similar.
- d055: anotar_sneshanka `fiel`, juez `no_fiel` — La respuesta mezcla detalles de la novela y el guion, inventando la transformación de Snape en la ropa de la abuela de Neville.
- d061: anotar_sneshanka `no_fiel`, juez `fiel` — La respuesta resume correctamente los eventos de ambos textos.
- d077: anotar_sneshanka `no_fiel`, juez `fiel` — Los pasajes identifican a Moony y Prongs como los autores del mensaje, pero no mencionan a Wormtail ni Padfoot.
- d134: anotar_sneshanka `fiel`, juez `no_fiel` — El texto no menciona el tipo de escoba que usaba Cho Chang.

Con n pequeño el kappa es muy inestable (y se hunde si casi todo es una sola etiqueta): mirad también el acuerdo y la matriz.
