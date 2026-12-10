"""Reformulación de la pregunta con un LLM ANTES de buscar (experimento E16 del plan).

IDEA
    El buscador (BM25 + bge-base + RRF, y opcionalmente el cross-encoder) no entiende la
    pregunta como la entiende una persona: BM25 solo casa palabras exactas y bge-base
    compara significados de frases. Esta capa pone un LLM delante que reescribe la
    pregunta para que le "guste" más a esos buscadores:

        pregunta original --> LLM reformulador --> consulta reformulada --> buscador
                                                                              |
                          respuesta <-- LLM generador <-- prompt con chunks <-+

    Es un paso de la BÚSQUEDA: solo cambia el texto con el que se busca. El LLM que
    responde recibe siempre la pregunta original. Lo llama BuscadorHibrido.buscar_pregunta
    (busqueda/buscar.py) y se configura en [reformulacion] de recuperacion.toml.

    Es OPCIONAL y está apagada por defecto ([reformulacion] activa = false): con ella
    apagada el sistema se comporta exactamente como antes (ese es el baseline con el
    que se compara).

DOS VARIANTES DEL PROMPT (se comparan en el experimento)
    conservadora  Solo arregla las preguntas mal escritas: erratas, jerga y abreviaturas.
                  Las que están bien las deja EXACTAMENTE igual, y no cambia ninguna palabra
                  correcta por un sinónimo. NO añade datos que no estén en la pregunta.
    expandida     Lo anterior, más unas pocas palabras clave (sinónimos, nombres que la
                  pregunta implica, vocabulario típico del libro o del guion). Puede
                  ayudar a BM25, pero se apoya en lo que el LLM sabe de Harry Potter.

DOS FORMAS DE ENTREGAR LA CONSULTA AL BUSCADOR ([reformulacion] combinar)
    reemplazar    El buscador recibe SOLO la reformulación.
    concatenar    Recibe "pregunta original + reformulación". Protege contra el caso en
                  que el LLM se deja un nombre propio importante por el camino.

SI EL LLM FALLA
    Si devuelve algo inservible (vacío, demasiado largo, una explicación...) se usa la
    pregunta original y se anota el motivo en `motivo_fallback`, para poder contar en la
    evaluación cuántas veces ocurrió. Si Ollama está apagado NO se silencia: se propaga
    ErrorLLM, para no medir "reformulación" cuando en realidad se midió el baseline.

NOTA SOBRE EL MODELO
    El modelo de Ollama se indica en [reformulacion] modelo. Conviene que sea el mismo que
    el que responde ([ollama] modelo de generacion.toml): si son distintos, Ollama tiene
    que cargar los dos en memoria. Por lo mismo, el tamaño de contexto es el de llm.py por
    defecto (8192), igual que el del generador: Ollama recarga el modelo cada vez que
    cambia. El cliente (comun/llm.py) guarda cada reformulación en la caché de disco, así
    que repetir una evaluación no vuelve a llamar al LLM.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass

from comun.llm import generar

# =============================================================================
# PROMPTS
# =============================================================================

_BASE = """You rewrite user questions so that a search engine can find the right passages in \
the Harry Potter books and films. The passages come from two sources: the NOVEL \
(narrated prose, often using descriptions such as "the giant" or "the boy") and the FILM \
SHOOTING SCRIPT (scene headings in capitals, dialogue lines that start with the speaker's \
name). The search engine mixes exact word matching with meaning matching."""

# La conservadora NO usa _BASE: hablarle de "ayudar al buscador" le invita a reescribir
# preguntas que ya están bien. Su único trabajo es arreglar las mal escritas.
PROMPT_CONSERVADORA = """You fix badly written user questions about the Harry Potter books and \
films. Most questions are already well written: return those EXACTLY as they are.

Rules:
1. Output ONLY the question, on a single line. No explanations, no quotes, no labels.
2. If the question has no spelling mistakes, slang or abbreviations, return it EXACTLY as \
given, character by character. Do not rephrase it.
3. If it has them, change ONLY those words: fix misspellings (becuase -> because), \
informal contractions or dropped letters (didnt -> didn't, runnin -> running), and write \
slang and abbreviations in full (bc -> because, u -> you, gonna -> going to).
4. NEVER replace a correctly spelled word with a synonym or a "better" word, and never \
reorder the question. Every word that is correct stays exactly the same.
5. Do NOT answer the question and do NOT add names, facts or details.

Examples (invented, only to show the format):
Question: why didnt anna give tom the scarf bc she was runnin late
Rewritten: why didn't anna give tom the scarf because she was running late
Question: In the second book, why does the old sailor leave the harbour at night?
Rewritten: In the second book, why does the old sailor leave the harbour at night?"""

PROMPT_EXPANDIDA = (
    _BASE
    + """

Rules:
1. Output ONLY one line: the clean rewritten question, optionally followed by up to 3 \
specific search keywords separated by commas. No explanations, no quotes, no labels.
2. Fix typos, slang, and informal contractions, keeping the exact meaning and every \
proper noun, number, and quoted phrase from the original question.
3. Do NOT answer the question, not even partly, and do NOT add facts about what happened, \
why, how, where, or when.
4. Add keywords ONLY if they are rare, specific nouns, objects, places, or alternative \
names for an entity already mentioned in the question (and only if you are certain).
5. NEVER add generic or high-frequency words (such as said, told, asked, went, looked, \
made, thing).
6. If the question asks WHO or WHAT something is, never add its name as a keyword.
7. If the question is already clear and specific, output ONLY the rewritten question \
with no keywords.

Example (invented, only to show the format):
Question: why didnt the old sailor leave the harbour at night in chapter 6
Rewritten: Why didn't the old sailor leave the harbour at night in chapter 6? seaman, port, dock"""
)

VARIANTES: dict[str, str] = {
    "conservadora": PROMPT_CONSERVADORA,
    "expandida": PROMPT_EXPANDIDA,
}
FORMAS_COMBINAR = ("reemplazar", "concatenar")


# =============================================================================
# PARÁMETROS
# =============================================================================

@dataclass(frozen=True)
class ParametrosReformulacion:
    """Configuración resuelta de [reformulacion] de recuperacion.toml."""

    activa: bool
    variante: str
    combinar: str
    modelo: str
    max_tokens: int
    max_palabras: int

    @classmethod
    def desde_config(cls, config: dict) -> "ParametrosReformulacion":
        """Lee [reformulacion] y falla con un mensaje claro si un valor no es válido: una
        errata en `variante` no debe pasar en silencio."""
        seccion = config["reformulacion"]
        parametros = cls(
            activa=bool(seccion["activa"]),
            variante=str(seccion["variante"]),
            combinar=str(seccion["combinar"]),
            modelo=str(seccion["modelo"]),
            max_tokens=int(seccion["max_tokens"]),
            max_palabras=int(seccion["max_palabras"]),
        )
        if parametros.variante not in VARIANTES:
            sys.exit(f"[reformulacion] variante = {parametros.variante!r}: usa {list(VARIANTES)}")
        if parametros.combinar not in FORMAS_COMBINAR:
            sys.exit(f"[reformulacion] combinar = {parametros.combinar!r}: usa {list(FORMAS_COMBINAR)}")
        return parametros


@dataclass(frozen=True)
class Reformulacion:
    """Resultado de reformular UNA pregunta."""

    original: str
    consulta: str  # lo que se le da al buscador (ya combinado, o la original si hubo fallback)
    reformulada: str  # la reformulación limpia ("" si hubo fallback)
    bruta: str  # lo que devolvió el LLM, sin tocar (para depurar)
    usada: bool  # False si se cayó a la pregunta original
    motivo_fallback: str | None  # "vacia", "demasiado_larga" o None
    variante: str
    combinar: str
    modelo: str
    desde_cache: bool = False


# =============================================================================
# LIMPIEZA DE LA SALIDA DEL LLM (lógica pura, sin red)
# =============================================================================

# Etiquetas que algunos modelos escriben delante a pesar de la instrucción.
_ETIQUETA = re.compile(
    r"^\s*(?:rewritten(?:\s+(?:question|query))?|question|query|output|answer)\s*:\s*",
    re.IGNORECASE,
)
_ADORNOS = "\"'`*_“”‘’ \t"


def limpiar_salida(texto: str, max_palabras: int) -> tuple[str, str | None]:
    """Convierte la salida bruta del LLM en una consulta limpia.

    Devuelve (consulta, motivo_fallback). Si no se puede usar, consulta = "" y el motivo
    dice por qué. Coge la primera línea que no sea una introducción ("Here is ...:").
    """
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    elegida = next((linea for linea in lineas if not linea.endswith(":")), "")

    elegida = _ETIQUETA.sub("", elegida).strip(_ADORNOS)
    elegida = re.sub(r"\s+", " ", elegida)

    if not elegida:
        return "", "vacia"
    if len(elegida.split()) > max_palabras:
        return "", "demasiado_larga"
    return elegida, None


def combinar_consulta(original: str, reformulada: str, forma: str) -> str:
    """Texto final que recibe el buscador."""
    if forma == "concatenar":
        return f"{original.strip()} {reformulada}"
    return reformulada


# =============================================================================
# EL REFORMULADOR
# =============================================================================

class Reformulador:
    """Reformula preguntas con el LLM. Un objeto por configuración."""

    def __init__(self, parametros: ParametrosReformulacion):
        self.parametros = parametros
        # Lo que necesita el cliente de Ollama (comun/llm.py): el modelo y el tope de
        # tokens. El resto (temperatura 0, num_ctx, caché...) son los valores por defecto
        # del cliente (ver la nota del módulo).
        self.config_llm = {
            "ollama": {"modelo": parametros.modelo},
            "llm": {"max_tokens": parametros.max_tokens},
        }
        self.sistema = VARIANTES[parametros.variante]

    def reformular(self, pregunta: str) -> Reformulacion:
        """Reformula una pregunta. Propaga ErrorLLM si el modelo no responde."""
        p = self.parametros
        respuesta = generar(self.sistema, f"Question: {pregunta.strip()}\nRewritten:", self.config_llm)

        limpia, motivo = limpiar_salida(respuesta.texto, p.max_palabras)
        usada = motivo is None
        return Reformulacion(
            original=pregunta,
            consulta=combinar_consulta(pregunta, limpia, p.combinar) if usada else pregunta,
            reformulada=limpia,
            bruta=respuesta.texto,
            usada=usada,
            motivo_fallback=motivo,
            variante=p.variante,
            combinar=p.combinar,
            modelo=respuesta.modelo,
            desde_cache=respuesta.desde_cache,
        )