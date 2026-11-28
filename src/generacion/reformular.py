"""Reformulación de la pregunta con un LLM ANTES de buscar (experimento E16 del plan).

IDEA
    El buscador (BM25 + bge-base + RRF, y opcionalmente el cross-encoder) no entiende la
    pregunta como la entiende una persona: BM25 solo casa palabras exactas y bge-base
    compara significados de frases. Esta capa pone un LLM delante que reescribe la
    pregunta para que le "guste" más a esos buscadores:

        pregunta original --> LLM reformulador --> consulta reformulada --> buscador
                                                                              |
                          respuesta <-- LLM generador <-- prompt con chunks <-+

    Es una capa OPCIONAL y está apagada por defecto ([reformulacion] activa = false en
    generacion.toml): con ella apagada el sistema se comporta exactamente como antes
    (ese es el baseline con el que se compara).

DOS VARIANTES DEL PROMPT (se comparan en el experimento)
    conservadora  Solo reescribe: arregla erratas, expande jerga, deja la pregunta
                  autocontenida y en inglés. NO añade datos que no estén en la pregunta.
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
    Por defecto usa el mismo modelo que el generador ([ollama] modelo). Ollama recarga el
    modelo cada vez que cambia el tamaño de contexto, así que aquí se respeta el num_ctx
    del generador aunque el prompt sea corto; y al evaluar muchas preguntas se reformulan
    todas primero y se genera después, para cargar cada modelo una sola vez.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from generacion.llm import generar  # noqa: E402

# =============================================================================
# PROMPTS
# =============================================================================

_BASE = """You rewrite user questions so that a search engine can find the right passages in \
"Harry Potter and the Philosopher's Stone". The passages come from two sources: the NOVEL \
(narrated prose, often using descriptions such as "the giant" or "the boy") and the FILM \
SHOOTING SCRIPT (scene headings in capitals, dialogue lines that start with the speaker's \
name). The search engine mixes exact word matching with meaning matching."""

PROMPT_CONSERVADORA = (
    _BASE
    + """

Rules:
1. Output ONLY the rewritten question, on a single line. No explanations, no quotes, no labels.
2. Keep the meaning exactly. Do NOT answer the question. Do NOT add names, facts or details \
that are not in the question.
3. Make it a clear, self-contained question in English: fix typos, slang and grammar, and \
spell out abbreviations.
4. Keep every name, number and quoted word from the original question.
5. If the question is already clear, return it unchanged.

Example (invented, only to show the format):
Question: wat colour was the scarf anna gave tom??
Rewritten: What colour was the scarf that Anna gave Tom?"""
)

PROMPT_EXPANDIDA = (
    _BASE
    + """

Rules:
1. Output ONLY one line: the rewritten question, followed by up to 6 short search keywords \
separated by commas. No explanations, no quotes, no labels.
2. Keep the meaning exactly. Do NOT answer the question: never state the answer, even if \
you know it.
3. Make the question clear, self-contained and in English: fix typos, slang and grammar.
4. Keep every name, number and quoted word from the original question.
5. Keywords may be synonyms of the important words, people, places or objects that the \
question clearly points to, and words likely to appear in the passage that answers it. \
Only add a name if you are sure about it; when in doubt, add fewer keywords.

Example (invented, only to show the format):
Question: who did anna meet at the station
Rewritten: Who did Anna meet at the station? meet, met, greeted, railway platform, train"""
)

VARIANTES: dict[str, str] = {
    "conservadora": PROMPT_CONSERVADORA,
    "expandida": PROMPT_EXPANDIDA,
}
FORMAS_COMBINAR = ("reemplazar", "concatenar")
FORMAS_PREGUNTA_PROMPT = ("original", "reformulada")


# =============================================================================
# PARÁMETROS
# =============================================================================

@dataclass(frozen=True)
class ParametrosReformulacion:
    """Configuración resuelta de [reformulacion] de generacion.toml."""

    activa: bool = False
    variante: str = "conservadora"
    combinar: str = "reemplazar"
    modelo: str = ""  # "" = el mismo que el generador
    max_tokens: int = 96
    max_palabras: int = 60
    pregunta_en_prompt: str = "original"

    @classmethod
    def desde_config(cls, config: dict) -> "ParametrosReformulacion":
        """Lee [reformulacion] (si falta, todo apagado) y falla con un mensaje claro si un
        valor no es válido: una errata en `variante` no debe pasar en silencio."""
        seccion = config.get("reformulacion", {})
        parametros = cls(
            activa=bool(seccion.get("activa", False)),
            variante=str(seccion.get("variante", "conservadora")),
            combinar=str(seccion.get("combinar", "reemplazar")),
            modelo=str(seccion.get("modelo", "")),
            max_tokens=int(seccion.get("max_tokens", 96)),
            max_palabras=int(seccion.get("max_palabras", 60)),
            pregunta_en_prompt=str(seccion.get("pregunta_en_prompt", "original")),
        )
        if parametros.variante not in VARIANTES:
            sys.exit(f"[reformulacion] variante = {parametros.variante!r}: usa {list(VARIANTES)}")
        if parametros.combinar not in FORMAS_COMBINAR:
            sys.exit(f"[reformulacion] combinar = {parametros.combinar!r}: usa {list(FORMAS_COMBINAR)}")
        if parametros.pregunta_en_prompt not in FORMAS_PREGUNTA_PROMPT:
            sys.exit(
                f"[reformulacion] pregunta_en_prompt = {parametros.pregunta_en_prompt!r}: "
                f"usa {list(FORMAS_PREGUNTA_PROMPT)}"
            )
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

    def __init__(self, config: dict):
        self.parametros = ParametrosReformulacion.desde_config(config)
        self.config_llm = self._config_para_llm(config, self.parametros)
        self.sistema = VARIANTES[self.parametros.variante]

    @staticmethod
    def _config_para_llm(config: dict, parametros: ParametrosReformulacion) -> dict:
        """generacion.toml con el modelo y max_tokens propios del reformulador. Se mantiene
        la temperatura (0) y el num_ctx del generador (ver nota del módulo)."""
        llm = {**config.get("llm", {}), "max_tokens": parametros.max_tokens}
        ollama = dict(config.get("ollama", {}))
        if parametros.modelo:
            ollama["modelo"] = parametros.modelo
        return {**config, "llm": llm, "ollama": ollama}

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


class ReformuladorPrecalculado:
    """Hace lo mismo que Reformulador pero leyendo las reformulaciones de un diccionario
    {pregunta: Reformulacion}. Sirve para (1) reutilizar reformulaciones hechas en Colab
    sin volver a llamar al LLM y (2) probar con reformulaciones escritas a mano."""

    def __init__(self, reformulaciones: dict[str, Reformulacion]):
        self.reformulaciones = reformulaciones

    def reformular(self, pregunta: str) -> Reformulacion:
        if pregunta not in self.reformulaciones:
            raise KeyError(f"No hay reformulación guardada para: {pregunta!r}")
        return self.reformulaciones[pregunta]
