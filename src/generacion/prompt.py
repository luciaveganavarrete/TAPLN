"""Construcción del prompt y validación de las citas (lógica pura: sin red ni archivos).

QUÉ HACE
    Convierte la pregunta y los chunks recuperados en el mensaje que se manda al LLM,
    y después comprueba qué chunks cita la respuesta.

DOS ESTRATEGIAS, UN PROMPT PARA CADA UNA
    El sistema puede responder de dos maneras. Las dos se conservan: "una_llamada" es la de
    partida y es contra la que se compara "por_fuente". Quien elige una u otra es
    generacion/responder.py.

    "una_llamada" (la original)
        construir_prompt(pregunta, chunks_libro, chunks_guion)
        UNA llamada al LLM, que ve a la vez los pasajes del libro y los del guion.

    "por_fuente" (la nueva)
        construir_prompt_fuente(pregunta, "book", chunks_libro)    -> llamada 1
        construir_prompt_fuente(pregunta, "script", chunks_guion)  -> llamada 2
        Cada llamada ve UNA sola fuente, así que no puede atribuir a una fuente un dato de
        la otra.
        construir_prompt_conclusion(pregunta, respuesta_libro, respuesta_guion) -> llamada 3
        Escribe la respuesta final a partir de las dos respuestas, sin ver los pasajes, con
        el mismo planteamiento que "una_llamada": responde a lo que pide la pregunta y solo
        compara libro y película si la pregunta los compara. Si no responde ninguna fuente,
        es ella quien tiene que responder la frase de abstención.

    Las dos comparten las reglas 1-4 (las mismas palabras), la forma de presentar los
    pasajes (formatear_bloque), el recordatorio final y la revisión de las citas.

QUÉ HAY EN ESTE ARCHIVO, EN ORDEN
    1. Piezas comunes a las dos estrategias
    2. Estrategia "una_llamada": PROMPT_SISTEMA y construir_prompt
    3. Estrategia "por_fuente": PROMPT_FUENTE, EJEMPLO_FUENTE y construir_prompt_fuente
       (llamadas 1 y 2); PROMPT_CONCLUSION y construir_prompt_conclusion (llamada 3)
    4. Revisión de la respuesta: extraer_citas, validar_citas y es_abstencion
"""

from dataclasses import dataclass

from comun.chunks import PATRON_CHUNK_ID


# =============================================================================
# 1. PIEZAS COMUNES A LAS DOS ESTRATEGIAS
# =============================================================================

FRASE_ABSTENCION = "The context does not contain the answer."

# Se repite al final del mensaje del usuario, justo antes de "Answer:".
RECORDATORIO = (
    "Remember: use only the passages above, include each item they explicitly present as "
    "an answer (but not items that are only mentioned), and cite the id of the passage in "
    "square brackets after each claim."
)


@dataclass(frozen=True)
class Prompt:
    """Mensaje para el LLM, dividido como lo esperan las APIs: sistema y usuario."""

    sistema: str
    usuario: str


def formatear_bloque(titulo: str, chunks: list[dict]) -> str:
    """Un bloque de contexto: cabecera y un fragmento por chunk, con su id delante."""
    if not chunks:
        return f"=== {titulo} passages ===\n(no relevant passages found)"

    fragmentos = [f"[{chunk['chunk_id']}]\n{chunk['text'].strip()}" for chunk in chunks]
    return f"=== {titulo} passages ===\n" + "\n\n".join(fragmentos)


# =============================================================================
# 2. ESTRATEGIA "una_llamada" (la original): libro y guion en el mismo prompt
# =============================================================================

PROMPT_SISTEMA = f"""You answer questions about the Harry Potter books and films \
using ONLY the context passages provided by the user. There are two kinds of passages: \
BOOK (the novel) and SCRIPT (the film's shooting script). Passage ids start with the title \
code: hp1, hp2 and hp3 are the first, second and third book and film of the series.

Rules:
1. Use only information found in the passages. Do not use outside knowledge, even if \
you know the answer.
2. After each claim, cite the passage that supports it with its id in square brackets, \
exactly as given. Cite a passage only if it explicitly contains the specific fact you \
state (the name, number or event); do not cite passages that merely mention related \
things. Only cite ids that appear in the passages.
3. Do not stop at the first answer: if several passages state an answer to the question, \
include each of them. But include only what a passage explicitly presents as an answer; \
leave out things that are merely mentioned, used or loosely related.
4. If the passages do not contain the answer, reply exactly: "{FRASE_ABSTENCION}" \
Do not guess.
5. Only if the question explicitly compares the book and the film (or script), answer in \
two parts, "In the book:" and "In the script:", and state the differences. Otherwise \
answer directly.
6. Be concise: 1-4 sentences, unless a comparison needs more.

Example (invented, only to show the format):
=== BOOK passages ===
[hp1:book:ch99:c99]
Anna gave Tom a red scarf.

=== SCRIPT passages ===
[hp1:script:sc999:c99]
ANNA hands Tom a blue hat. ANNA: And this is for your trip.

Question: What does Anna give Tom?
Answer: Anna gives Tom a red scarf [hp1:book:ch99:c99] and a blue hat [hp1:script:sc999:c99]."""


def construir_prompt(
    pregunta: str,
    chunks_book: list[dict],
    chunks_script: list[dict],
) -> Prompt:
    """Prompt de la estrategia "una_llamada": los pasajes del libro y los del guion en un
    mismo mensaje. Cada chunk es un dict con al menos `chunk_id` y `text`."""
    contexto = (
        formatear_bloque("BOOK", chunks_book)
        + "\n\n"
        + formatear_bloque("SCRIPT", chunks_script)
    )
    return Prompt(
        sistema=PROMPT_SISTEMA,
        usuario=(
            f"Context:\n\n{contexto}\n\nQuestion: {pregunta.strip()}\n\n"
            f"{RECORDATORIO}\n\nAnswer:"
        ),
    )


# =============================================================================
# 3. ESTRATEGIA "por_fuente" (la nueva): un prompt con UNA sola fuente
# =============================================================================

# Las reglas 1-4 son las MISMAS que en PROMPT_SISTEMA, palabra por palabra: así la única
# diferencia entre las dos estrategias es que el modelo vea una fuente o las dos. No lleva
# la regla 5 de PROMPT_SISTEMA (cuándo comparar libro y guion) porque aquí solo hay una fuente.
# Los huecos {…} se rellenan en construir_prompt_fuente.
PROMPT_FUENTE = """You answer questions about the Harry Potter books and films \
using ONLY the {nombre} passages provided by the user. Passage ids start with the title \
code: hp1, hp2 and hp3 are the first, second and third book and film of the series.

Rules:
1. Use only information found in the passages. Do not use outside knowledge, even if \
you know the answer.
2. After each claim, cite the passage that supports it with its id in square brackets, \
exactly as given. Cite a passage only if it explicitly contains the specific fact you \
state (the name, number or event); do not cite passages that merely mention related \
things. Only cite ids that appear in the passages.
3. Do not stop at the first answer: if several passages state an answer to the question, \
include each of them. But include only what a passage explicitly presents as an answer; \
leave out things that are merely mentioned, used or loosely related.
4. If the passages do not contain the answer, reply exactly: "{abstencion}" \
Do not guess.
5. Be concise: 1-4 sentences.

Example (invented, only to show the format):
=== {etiqueta} passages ===
{pasajes}

Question: What does Anna give Tom?
Answer: Anna gives Tom {respuesta}."""

# El ejemplo de cada fuente tiene dos pasajes y dos respuestas, como el de PROMPT_SISTEMA,
# para enseñar la regla 3 (no quedarse en la primera respuesta). Con un solo pasaje, al
# probar, la llamada se quedaba en un regalo (el búho) y se dejaba la tarta.
# Los ids no existen en el corpus: si el modelo los copia, validar_citas los marca como
# inventados.
EJEMPLO_FUENTE = {
    "book": {
        "nombre": "BOOK (the novel)",
        "pasajes": "[hp1:book:ch99:c98]\nAnna gave Tom a red scarf.\n\n"
                   "[hp1:book:ch99:c99]\nLater, Anna gave Tom a book.",
        "respuesta": "a red scarf [hp1:book:ch99:c98] and a book [hp1:book:ch99:c99]",
    },
    "script": {
        "nombre": "SCRIPT (the film's shooting script)",
        "pasajes": "[hp1:script:sc999:c98]\nANNA hands Tom a blue hat.\n\n"
                   "[hp1:script:sc999:c99]\nANNA gives Tom a map. ANNA: And this is for your trip.",
        "respuesta": "a blue hat [hp1:script:sc999:c98] and a map [hp1:script:sc999:c99]",
    },
}


def construir_prompt_fuente(pregunta: str, fuente: str, chunks: list[dict]) -> Prompt:
    """Prompt de la estrategia "por_fuente": los pasajes de UNA sola fuente ("book" o
    "script"). Mismas reglas 1-4 y misma forma de mensaje que construir_prompt, pero con
    un solo bloque de pasajes."""
    etiqueta = fuente.upper()  # "BOOK" o "SCRIPT", como en construir_prompt
    sistema = PROMPT_FUENTE.format(
        etiqueta=etiqueta, abstencion=FRASE_ABSTENCION, **EJEMPLO_FUENTE[fuente]
    )
    # La llamada recibe la pregunta original, que puede comparar libro y guion, pero solo ve
    # una fuente. Al probar, con "...in the book versus the film script?" la llamada del guion
    # se abstenía teniendo el pasaje que lo responde (sin "book versus" sí respondía), y una
    # regla en el mensaje de sistema no lo arregló. Por eso va aquí, justo antes de "Answer:".
    return Prompt(
        sistema=sistema,
        usuario=(
            f"Context:\n\n{formatear_bloque(etiqueta, chunks)}\n\n"
            f"Question: {pregunta.strip()}\n\n{RECORDATORIO}\n"
            f"These are only the {etiqueta} passages; the other source is answered separately. "
            f"If the question asks about both, answer only the {etiqueta} part.\n\nAnswer:"
        ),
    )


# Llamada 3: escribe la respuesta final a partir de las respuestas de las llamadas 1 y 2.
# NO ve los pasajes: solo dos frases cortas, así es más difícil que mezcle fuentes o invente.
# Está escrita como PROMPT_SISTEMA ("una_llamada"): responder a la pregunta y comparar SOLO si
# la pregunta compara (su regla 3 es la regla 5 de PROMPT_SISTEMA). Así las dos estrategias
# responden a lo mismo y B2 las compara en igualdad de condiciones. Antes este prompt era un
# comparador (empezaba con "You compare two answers", con tres reglas y dos de tres ejemplos
# de comparación) y comparaba siempre, también con "In the film, ...".
# - Regla 4: al probar, decía que un detalle "no aparece en los pasajes recuperados" del
#   guion o del libro cuando sí estaba en ellos: solo faltaba en la respuesta de esa fuente.
# - Regla 5: cuando NINGUNA fuente encontró la respuesta, esta llamada tiene que abstenerse
#   por sí misma, sin usar lo que sabe de Harry Potter (no ve pasajes, pero conoce la saga).
# - Ejemplos 4 y 5: una fuente responde y la otra se abstiene. Sin ellos, el modelo copiaba la frase de
#   abstención de la entrada: a veces la añadía al final de una respuesta buena, y a veces era la respuesta.
# Los ejemplos son de Anna y Tom, con ids que no existen.
PROMPT_CONCLUSION = f"""You write the final answer to a question about the Harry Potter books \
and films. You get two answers to the question: one written using ONLY passages from the \
BOOK (the novel) and one written using ONLY passages from the SCRIPT (the film's shooting \
script).

Rules:
1. Use only the two answers. Do not add facts or citations that are not in them, and keep \
the citations in square brackets exactly as they appear.
2. Answer what the question asks. If it asks only about the book, use only the book answer; \
if it asks only about the film (or script), use only the script answer.
3. Only if the question explicitly compares the book and the film (or script), first say \
what both have in common, starting with "In both", and then how they differ ("In the book \
..., while in the script ..."), as in Example 3. Two facts that mean the same thing are the \
same, even if the words differ: a difference is a different action, object, person or \
outcome. If both say the same, say so and do not invent differences. If the question does \
not compare them, answer directly.
4. If one answer is "{FRASE_ABSTENCION}", that source did not find the answer: use the \
other one (in a comparison, say that only that source answers). Never say that the book or \
the script does not contain something: you only see the two answers.
5. If both answers are "{FRASE_ABSTENCION}", or the question asks only about a source whose \
answer is "{FRASE_ABSTENCION}", reply exactly: "{FRASE_ABSTENCION}" Do not use what you know.
6. Be concise: 1-4 sentences.

Example 1 (invented, only to show the format):
Question: What does Anna give Tom?
BOOK answer: Anna gives Tom a red scarf [hp1:book:ch99:c99].
SCRIPT answer: Anna gives Tom a blue hat [hp1:script:sc999:c99].

Answer: Anna gives Tom a red scarf [hp1:book:ch99:c99] and a blue hat [hp1:script:sc999:c99].

Example 2 (invented, only to show the format):
Question: In the film, what does Anna give Tom?
BOOK answer: Anna gives Tom a red scarf [hp1:book:ch99:c99].
SCRIPT answer: Anna gives Tom a blue hat [hp1:script:sc999:c99].

Answer: Anna gives Tom a blue hat [hp1:script:sc999:c99].

Example 3 (invented, only to show the format):
Question: What does Anna give Tom in the book compared to the film?
BOOK answer: Anna gives Tom a red scarf by the lake [hp1:book:ch99:c99].
SCRIPT answer: Anna gives Tom a blue scarf by the lake [hp1:script:sc999:c99].

Answer: In both, Anna gives Tom a scarf by the lake [hp1:book:ch99:c99] \
[hp1:script:sc999:c99]. In the book it is red [hp1:book:ch99:c99], while in the script it \
is blue [hp1:script:sc999:c99].

Example 4 (invented, only to show the format):
Question: Where does Anna hide the key?
BOOK answer: Anna hides the key under a flowerpot [hp1:book:ch99:c99].
SCRIPT answer: {FRASE_ABSTENCION}

Answer: Anna hides the key under a flowerpot [hp1:book:ch99:c99].

Example 5 (invented, only to show the format):
Question: What colour is Tom's coat?
BOOK answer: {FRASE_ABSTENCION}
SCRIPT answer: Tom's coat is green [hp1:script:sc999:c99].

Answer: Tom's coat is green [hp1:script:sc999:c99].

Example 6 (invented, only to show the format):
Question: What does Tom drink?
BOOK answer: {FRASE_ABSTENCION}
SCRIPT answer: {FRASE_ABSTENCION}

Answer: {FRASE_ABSTENCION}"""


def construir_prompt_conclusion(pregunta: str, respuesta_libro: str, respuesta_guion: str) -> Prompt:
    """Prompt de la llamada 3 de "por_fuente": la pregunta y las dos respuestas, sin pasajes.
    Si una fuente no encontró la respuesta, su "respuesta" es la frase de abstención.
    El mensaje del usuario tiene la misma forma que la entrada de los ejemplos y termina en
    "Answer:", como los demás prompts, para que el modelo escriba solo la respuesta. Justo
    antes lleva un recordatorio corto de la regla 3, como hacen las llamadas 1 y 2: al probar,
    las reglas puestas solo en el mensaje de sistema no siempre se cumplían."""
    return Prompt(
        sistema=PROMPT_CONCLUSION,
        usuario=(
            f"Question: {pregunta.strip()}\n"
            f"BOOK answer: {respuesta_libro.strip()}\n"
            f"SCRIPT answer: {respuesta_guion.strip()}\n\n"
            "Remember: answer only what the question asks, compare the book and the film "
            "only if the question asks for a comparison, and keep the citations in square "
            "brackets after each fact.\n\n"
            "Answer:"
        ),
    )


# =============================================================================
# 4. REVISIÓN DE LA RESPUESTA (común a las dos estrategias)
# =============================================================================

def extraer_citas(respuesta: str) -> list[str]:
    """Chunk ids que aparecen en la respuesta, sin repetir y en orden de aparición."""
    return list(dict.fromkeys(PATRON_CHUNK_ID.findall(respuesta)))


def validar_citas(respuesta: str, ids_enviados: set[str]) -> tuple[list[str], list[str]]:
    """Separa las citas en (válidas, inventadas).

    Una cita inventada es un id que el modelo escribió pero que NO estaba en el contexto
    que se le envió: señal de que alucina fuentes.
    """
    citas = extraer_citas(respuesta)
    validas = [cita for cita in citas if cita in ids_enviados]
    inventadas = [cita for cita in citas if cita not in ids_enviados]
    return validas, inventadas


def es_abstencion(respuesta: str) -> bool:
    """True si la respuesta ES la abstención: empieza por la frase de abstención.

    Una respuesta que contesta y al final añade la frase (por ejemplo, para la fuente que no
    encontró nada) NO es una abstención: contesta."""
    return respuesta.strip().lower().startswith(FRASE_ABSTENCION.lower())