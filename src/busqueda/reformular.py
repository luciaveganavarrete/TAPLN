"""Reformulación opcional de la pregunta con un LLM, ANTES de buscar.

BM25 solo encuentra palabras exactas y el denso compara el significado de frases. Un LLM
reescribe la pregunta para esos buscadores; solo cambia el texto con el que se busca, y
el LLM que responde recibe siempre la pregunta original. Está desactivada por defecto
([reformulacion] activa de recuperacion.toml) y la llama BuscadorHibrido.buscar_pregunta.

Variantes del prompt ([reformulacion] variante):
    conservadora  solo arregla erratas, jerga y abreviaturas; si la pregunta está bien
                  escrita la deja exactamente igual, y no añade nada.
    expandida     además añade unas pocas palabras clave (sinónimos, nombres que la
                  pregunta da por supuestos), apoyándose en lo que el LLM sabe de la saga.
Cómo se entrega al buscador ([reformulacion] combinar):
    reemplazar    solo la reformulación.
    concatenar    pregunta original + reformulación, por si el LLM pierde un nombre propio.

Si la salida del LLM no sirve (vacía o demasiado larga, señal de que está respondiendo),
se busca con la pregunta original y se anota el motivo. Si Ollama no responde, el error
se propaga: si no, se mediría como «reformulación» una búsqueda con la pregunta original.

Conviene usar el mismo modelo que responde ([ollama] modelo de generacion.toml) y el
contexto por defecto del cliente: si no, Ollama tiene que cargar otro modelo o recargarlo.
Cada reformulación se guarda en la caché del LLM (comun/llm.py).
"""

import re
import sys
from dataclasses import dataclass

from comun.llm import generar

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


@dataclass(frozen=True)
class ParametrosReformulacion:
    """[reformulacion] de recuperacion.toml, ya validada."""

    activa: bool
    variante: str
    combinar: str
    modelo: str
    max_tokens: int
    max_palabras: int

    @classmethod
    def desde_config(cls, config: dict):
        """Para con un mensaje claro si `variante` o `combinar` no son válidos."""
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


# Etiquetas que algunos modelos escriben delante a pesar de la instrucción.
_ETIQUETA = re.compile(
    r"^\s*(?:rewritten(?:\s+(?:question|query))?|question|query|output|answer)\s*:\s*",
    re.IGNORECASE,
)
_ADORNOS = "\"'`*_“”‘’ \t"


def limpiar_salida(texto: str, max_palabras: int):
    """Salida del LLM -> (consulta, motivo). Coge la primera línea que no sea una
    introducción ("Here is ...:") y le quita etiquetas y comillas. Si no sirve, la
    consulta es "" y el motivo dice por qué ("vacia" o "demasiado_larga")."""
    lineas = [linea.strip() for linea in texto.splitlines() if linea.strip()]
    elegida = next((linea for linea in lineas if not linea.endswith(":")), "")

    elegida = _ETIQUETA.sub("", elegida).strip(_ADORNOS)
    elegida = re.sub(r"\s+", " ", elegida)

    if not elegida:
        return "", "vacia"
    if len(elegida.split()) > max_palabras:
        return "", "demasiado_larga"
    return elegida, None


def combinar_consulta(original: str, reformulada: str, forma: str):
    """Texto final que recibe el buscador."""
    if forma == "concatenar":
        return f"{original.strip()} {reformulada}"
    return reformulada


class Reformulador:
    """Reformula preguntas con el LLM, con unos parámetros fijos."""

    def __init__(self, parametros: ParametrosReformulacion):
        self.parametros = parametros
        # Solo el modelo y el tope de tokens: el resto, los valores por defecto del cliente
        self.config_llm = {
            "ollama": {"modelo": parametros.modelo},
            "llm": {"max_tokens": parametros.max_tokens},
        }
        self.sistema = VARIANTES[parametros.variante]

    def reformular(self, pregunta: str):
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