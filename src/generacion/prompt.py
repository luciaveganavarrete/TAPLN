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
    - Se pide NO usar conocimiento propio. Gemini y los modelos grandes ya conocen
      Harry Potter y podrían acertar sin mirar los chunks; ver el experimento E1 (sin RAG).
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
2. After each claim, cite the passage(s) that support it with their id in square \
brackets, exactly as given, e.g. [hp1:book:ch04:c003].
3. If the passages do not contain the answer, reply exactly: "{FRASE_ABSTENCION}" \
Do not guess.
4. If the question compares the book and the film (or script), answer in two parts, \
"In the book:" and "In the script:", and state the differences. If one of the sources \
has no relevant passage, say so.
5. Be concise: 1-4 sentences, unless a comparison needs more."""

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
        usuario=f"Context:\n\n{contexto}\n\nQuestion: {pregunta.strip()}\n\nAnswer:",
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
