"""Prompts de la generación y revisión de la respuesta (sin red ni archivos).

Dos estrategias, que elige responder.py con [estrategia] modo de generacion.toml:

    una_llamada  construir_prompt: una llamada que ve los pasajes del libro y del guion.
    por_fuente   construir_prompt_fuente: una llamada por fuente, que solo ve sus pasajes
                 y no puede atribuir a una fuente un dato de la otra.
                 construir_prompt_conclusion: una tercera llamada que escribe la respuesta
                 final con las dos respuestas, sin ver los pasajes.

Las dos comparten las reglas 1-4 palabra por palabra, la forma de presentar los pasajes y
el recordatorio final, para que lo único que cambie entre ellas sea lo que ve el modelo.
Los ejemplos usan personajes e ids inventados (Anna, Tom, hp1:book:ch99:c99): si el
modelo copia un id, validar_citas lo marca como inventado.

OJO: el texto de los prompts forma parte de la clave de la caché del LLM. Cambiar una
coma invalida las respuestas guardadas y los experimentos ya hechos con él.
"""

from dataclasses import dataclass

from comun.chunks import PATRON_CHUNK_ID


# --- Piezas comunes ----------------------------------------------------------------------

FRASE_ABSTENCION = "The context does not contain the answer."

# Va al final del mensaje del usuario, justo antes de "Answer:": en las pruebas, las reglas
# que solo estaban en el mensaje de sistema no siempre se cumplían.
RECORDATORIO = (
    "Remember: use only the passages above, include each item they explicitly present as "
    "an answer (but not items that are only mentioned), and cite the id of the passage in "
    "square brackets after each claim."
)


@dataclass(frozen=True)
class Prompt:
    """Mensaje de sistema y mensaje de usuario."""

    sistema: str
    usuario: str


def formatear_bloque(titulo: str, chunks: list[dict]):
    """Bloque de pasajes de una fuente, cada uno con su id delante."""
    if not chunks:
        return f"=== {titulo} passages ===\n(no relevant passages found)"

    fragmentos = [f"[{chunk['chunk_id']}]\n{chunk['text'].strip()}" for chunk in chunks]
    return f"=== {titulo} passages ===\n" + "\n\n".join(fragmentos)


# --- Estrategia una_llamada --------------------------------------------------------------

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


def construir_prompt(pregunta: str, chunks_book: list[dict], chunks_script: list[dict]):
    """Prompt de una_llamada. Cada chunk necesita `chunk_id` y `text`."""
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


# --- Estrategia por_fuente: llamadas 1 y 2 -----------------------------------------------

# Reglas 1-4 iguales a PROMPT_SISTEMA. No lleva la de comparar libro y guion porque solo ve
# una fuente. Los huecos {…} se rellenan en construir_prompt_fuente.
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

# Dos pasajes y dos respuestas por ejemplo, para enseñar la regla 3: con uno solo, la
# llamada se quedaba en el primer regalo (el búho) y se dejaba la tarta.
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


def construir_prompt_fuente(pregunta: str, fuente: str, chunks: list[dict]):
    """Prompt de una llamada de por_fuente, con los pasajes de `fuente` ("book" o "script")."""
    etiqueta = fuente.upper()
    sistema = PROMPT_FUENTE.format(
        etiqueta=etiqueta, abstencion=FRASE_ABSTENCION, **EJEMPLO_FUENTE[fuente]
    )
    # Aviso de que solo ve una fuente: sin él, ante una pregunta comparativa la llamada del
    # guion se abstenía aunque tenía el pasaje con la respuesta.
    return Prompt(
        sistema=sistema,
        usuario=(
            f"Context:\n\n{formatear_bloque(etiqueta, chunks)}\n\n"
            f"Question: {pregunta.strip()}\n\n{RECORDATORIO}\n"
            f"These are only the {etiqueta} passages; the other source is answered separately. "
            f"If the question asks about both, answer only the {etiqueta} part.\n\nAnswer:"
        ),
    )


# --- Estrategia por_fuente: llamada 3 -------------------------------------------------------

# No ve los pasajes, solo las dos respuestas. Responde como una_llamada: compara solo si la
# pregunta compara (regla 3, la 5 de PROMPT_SISTEMA).
# - Regla 4: decía que un dato "no aparece" en el guion o el libro cuando solo faltaba en
#   la respuesta de esa fuente, no en sus pasajes.
# - Regla 5: si ninguna fuente responde, se abstiene ella misma, sin usar lo que sabe de
#   la saga.
# - Ejemplos 4 y 5: una fuente responde y la otra se abstiene. Sin ellos, el modelo copiaba
#   la frase de abstención: a veces la añadía al final de una respuesta buena.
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


def construir_prompt_conclusion(pregunta: str, respuesta_libro: str, respuesta_guion: str):
    """Prompt de la llamada 3: la pregunta y las dos respuestas (la de una fuente que no
    encontró nada es la frase de abstención), con un recordatorio de cuándo comparar."""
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


# --- Revisión de la respuesta -------------------------------------------------------------

def extraer_citas(respuesta: str):
    """Chunk ids que aparecen en la respuesta, sin repetir y en orden de aparición."""
    return list(dict.fromkeys(PATRON_CHUNK_ID.findall(respuesta)))


def validar_citas(respuesta: str, ids_enviados: set[str]):
    """(válidas, inventadas). Una cita inventada es un id que no estaba entre los pasajes
    enviados. Solo se comprueba que el id exista, no que el pasaje respalde lo que se dice:
    eso lo mide el juez (fidelidad)."""
    citas = extraer_citas(respuesta)
    validas = [cita for cita in citas if cita in ids_enviados]
    inventadas = [cita for cita in citas if cita not in ids_enviados]
    return validas, inventadas


def es_abstencion(respuesta: str):
    """True si la respuesta ES la abstención: empieza por la frase. Si contesta y añade la
    frase al final (por la fuente que no encontró nada), no es abstención."""
    return respuesta.strip().lower().startswith(FRASE_ABSTENCION.lower())
