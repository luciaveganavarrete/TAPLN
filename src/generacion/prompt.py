"""Construcción del prompt y validación de las citas (lógica pura: sin red ni archivos).

QUÉ HACE
    Convierte la pregunta y los chunks recuperados en el mensaje que se manda al LLM,
    y después comprueba qué chunks cita la respuesta.

DOS ESTRATEGIAS, UN PROMPT PARA CADA UNA
    El sistema puede responder de dos maneras. Las dos se conservan: "una_llamada" es la de
    partida y es contra la que se compara "por_fuente" (ver doc/plan-respuesta-por-fuente.md).
    Quien elige una u otra es generacion/responder.py.

    "una_llamada" (la original)
        construir_prompt(pregunta, chunks_libro, chunks_guion)
        UNA llamada al LLM, que ve a la vez los pasajes del libro y los del guion.

    "por_fuente" (la nueva)
        construir_prompt_fuente(pregunta, "book", chunks_libro)    -> llamada 1
        construir_prompt_fuente(pregunta, "script", chunks_guion)  -> llamada 2
        Cada llamada ve UNA sola fuente, así que no puede atribuir a una fuente un dato de
        la otra.
        construir_prompt_conclusion(pregunta, respuesta_libro, respuesta_guion) -> llamada 3
        Junta las dos respuestas en tres líneas (In the book / In the script / Comparison)
        sin ver los pasajes. Solo se usa si responden las dos fuentes.

    Las dos comparten las reglas 1-4 (las mismas palabras), la forma de presentar los
    pasajes (formatear_bloque), el recordatorio final y la revisión de las citas.

QUÉ HAY EN ESTE ARCHIVO, EN ORDEN
    1. Piezas comunes a las dos estrategias
    2. Estrategia "una_llamada": PROMPT_SISTEMA y construir_prompt
    3. Estrategia "por_fuente": PROMPT_FUENTE, EJEMPLO_FUENTE y construir_prompt_fuente
       (llamadas 1 y 2); PROMPT_CONCLUSION y construir_prompt_conclusion (llamada 3)
    4. Revisión de la respuesta: extraer_citas, validar_citas y es_abstencion
"""

import re
from dataclasses import dataclass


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

# Un chunk_id tiene la forma hp1:book:ch04:c003 o hp1:script:sc057:c001. La expresión
# busca ids sin exigir corchetes, porque a veces el modelo escribe [id1, id2] en un
# solo par de corchetes.
PATRON_CHUNK_ID = re.compile(r"[A-Za-z0-9_]+:(?:book|script):[A-Za-z0-9_]+:[A-Za-z0-9_]+")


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

PROMPT_SISTEMA = f"""You answer questions about "Harry Potter and the Philosopher's Stone" \
using ONLY the context passages provided by the user. There are two kinds of passages: \
BOOK (the novel) and SCRIPT (the film's shooting script).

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
PROMPT_FUENTE = """You answer questions about "Harry Potter and the Philosopher's Stone" \
using ONLY the {nombre} passages provided by the user.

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
[{id}]
{texto}

Question: What does Anna give Tom?
Answer: Anna gives Tom {respuesta} [{id}]."""

# Para cada fuente, su mitad del ejemplo de PROMPT_SISTEMA (los ids no existen en el corpus:
# si el modelo los copia, validar_citas los marca como inventados).
EJEMPLO_FUENTE = {
    "book": {
        "nombre": "BOOK (the novel)",
        "id": "hp1:book:ch99:c99",
        "texto": "Anna gave Tom a red scarf.",
        "respuesta": "a red scarf",
    },
    "script": {
        "nombre": "SCRIPT (the film's shooting script)",
        "id": "hp1:script:sc999:c99",
        "texto": "ANNA hands Tom a blue hat. ANNA: And this is for your trip.",
        "respuesta": "a blue hat",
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
    return Prompt(
        sistema=sistema,
        usuario=(
            f"Context:\n\n{formatear_bloque(etiqueta, chunks)}\n\n"
            f"Question: {pregunta.strip()}\n\n{RECORDATORIO}\n\nAnswer:"
        ),
    )


# Llamada 3: junta las respuestas de las llamadas 1 y 2. NO ve los pasajes: solo compara dos
# frases cortas, así es más difícil que mezcle fuentes o invente. La regla 4 corrige un fallo
# visto al probar: decir que el libro "no menciona" algo que sí está en el libro, solo porque
# la respuesta del libro no lo incluía. El ejemplo es el mismo de Anna y Tom.
PROMPT_CONCLUSION = """You combine two answers to the same question about "Harry Potter and \
the Philosopher's Stone": one written using ONLY passages from the BOOK (the novel) and one \
written using ONLY passages from the SCRIPT (the film's shooting script).

Write exactly these three lines:
In the book: <the book answer, with its citations>
In the script: <the script answer, with its citations>
Comparison: <one sentence: what both answers have in common and how they differ, if they do>

Rules:
1. Use only the two answers. Do not add facts or citations that are not in them.
2. Keep the citations in square brackets exactly as they appear.
3. If both answers say the same thing, say so. Do not invent differences.
4. If one answer gives a detail that the other does not mention, say that it does not \
appear in the retrieved book (or script) passages. Do not say that the book or the script \
does not contain it: only some passages were retrieved.

Example (invented, only to show the format):
Question: What does Anna give Tom?
BOOK answer: Anna gives Tom a red scarf [hp1:book:ch99:c99].
SCRIPT answer: Anna gives Tom a blue hat [hp1:script:sc999:c99].

In the book: Anna gives Tom a red scarf [hp1:book:ch99:c99].
In the script: Anna gives Tom a blue hat [hp1:script:sc999:c99].
Comparison: In both Anna gives Tom a present, but in the book it is a red scarf and in \
the script a blue hat."""


def construir_prompt_conclusion(pregunta: str, respuesta_libro: str, respuesta_guion: str) -> Prompt:
    """Prompt de la llamada 3 de "por_fuente": la pregunta y las dos respuestas, sin pasajes.
    El mensaje del usuario tiene la misma forma que la entrada del ejemplo."""
    return Prompt(
        sistema=PROMPT_CONCLUSION,
        usuario=(
            f"Question: {pregunta.strip()}\n"
            f"BOOK answer: {respuesta_libro.strip()}\n"
            f"SCRIPT answer: {respuesta_guion.strip()}"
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
    """True si el modelo dice que el contexto no contiene la respuesta."""
    return FRASE_ABSTENCION.lower() in respuesta.lower()