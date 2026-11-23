"""Construcción del prompt y validación de las citas (lógica pura: sin red ni archivos).

QUÉ HACE
    Convierte la pregunta y los chunks recuperados en el mensaje que se manda al LLM,
    y después comprueba qué chunks cita la respuesta.

DECISIONES (opción C2-b del plan: "responde solo con el contexto" + citas + abstención)
    - Instrucciones en inglés: el corpus y las preguntas están en inglés.
    - Los chunks van en dos bloques, BOOK y SCRIPT. Así el modelo sabe de qué fuente es
      cada fragmento y puede responder a las preguntas comparativas libro/guion.
    - Cada fragmento lleva su chunk_id entre corchetes, y se le pide citar con él.
    - Si el contexto no contiene la respuesta, debe decir una frase fija
      (FRASE_ABSTENCION): así se detecta con una comparación de texto, sin otro LLM.
    - Se pide NO usar conocimiento propio. Los modelos grandes ya conocen Harry Potter
      y podrían acertar sin mirar los chunks; ver el experimento E1 (sin RAG).

AJUSTES TRAS LA PRIMERA PRUEBA CON QWEN2.5-7B (una sola pregunta: no es una medición)
    El modelo respondió sin citar ningún chunk, dio solo uno de los dos regalos que había
    en el contexto y usó el formato "In the book / In the script" sin que la pregunta
    comparase nada. Por eso:
    - La instrucción de citar se REPITE al final del mensaje del usuario (los modelos
      pequeños atienden más a lo último que leen).
    - Hay un ejemplo corto con ids INVENTADOS (ch99 / sc999), que no existen en el corpus:
      si el modelo los copia, validar_citas los marca como inventados en lugar de darlos
      por buenos.
    - Se pide cubrir todos los elementos relevantes, no parar en el primero.
    - El formato en dos partes solo se usa si la pregunta compara libro y guion.
    Hay que medir si esto mejora algo con el dev set, y ajustarlo solo con el dev.

SOBRE LA COMPROBACIÓN DE CITAS
    validar_citas solo comprueba que el id citado estuviera en el contexto enviado: detecta
    ids inventados, no citas reales que no respaldan la afirmación. Se probó pedir una frase
    literal por cita y verificarla en el chunk (2026-11-23) y se descartó: daba un falso
    negativo (rechazó una cita correcta por ser corta) y un falso positivo (aceptó una frase
    verdadera e irrelevante). La calidad de las citas la medirá el juez de la evaluación.
    También se probó la instrucción "una cita por afirmación, la del pasaje que la dice más
    directamente" (2026-11-23, qwen2.5:14b): el modelo siguió poniendo tres citas a una
    misma afirmación, así que se quitó en lugar de dejar una regla que no se cumple.
    La regla 2 incluye además una regla de CONTENIDO (no de cantidad): citar un pasaje solo
    si contiene explícitamente el dato afirmado (nombre, número o evento). Se mantiene por
    decisión del equipo aunque en una prueba (2026-11-23, qwen2.5:14b, una sola pregunta) el
    modelo devolvió las mismas tres citas, una de ellas sin el dato: hay que medir su efecto
    con el dev set y quitarla si no aporta nada. Para reducir las citas de relleno queda por
    probar el ruido del contexto (reranker, deduplicar, menos chunks) y medir la precisión
    de citas en el harness.
"""

import re
from dataclasses import dataclass

FRASE_ABSTENCION = "The context does not contain the answer."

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


def construir_prompt(
    pregunta: str,
    chunks_book: list[dict],
    chunks_script: list[dict],
) -> Prompt:
    """Monta el prompt. Cada chunk es un dict con al menos `chunk_id` y `text`."""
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
