"""Responder una pregunta con RAG: buscar chunks, montar el prompt, llamar al LLM, validar citas.

FLUJO (contrato I4 del plan: answer(question, config) -> {answer, contexts, citations})
    1. BuscadorHibrido (embeddings/buscar.py) devuelve los mejores chunks del libro y del
       guion por separado.
    2. Se quedan los `por_source` primeros de cada fuente (3 + 3 por defecto) y NO el
       bloque "global": con la fusión global una sola fuente puede ocupar todo el
       contexto, y así el LLM siempre ve las dos y puede responder a las comparativas.
    3. prompt.construir_prompt monta el mensaje; llm.generar lo manda al modelo.
    4. prompt.validar_citas separa las citas válidas de las inventadas.

SALIDA (dict, serializable a JSON; las claves van en inglés porque es el contrato I4)
    question, answer, contexts, citations (válidas), invented_citations, abstained,
    empty, finish_reason, model, from_cache, prompt_tokens, completion_tokens, num_ctx
    (los tres últimos: tokens reales que cuenta Ollama y contexto configurado)

PARA EVALUAR MUCHAS PREGUNTAS: crear UN Respondedor y llamar a .responder() en el bucle.
La función answer() de abajo crea un Respondedor nuevo en cada llamada (más lento).
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
# buscar.py importa a sus vecinos (embeber_bm25, rerank) por nombre de módulo, así que
# hacen falta src/ y src/embeddings/ en el path (ver mejora 14 de doc/a-futuro.md).
sys.path.append(str(SRC))
sys.path.append(str(SRC / "embeddings"))

from buscar import BuscadorHibrido  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from generacion.llm import generar  # noqa: E402
from generacion.prompt import construir_prompt, es_abstencion, validar_citas  # noqa: E402

CONFIG_EMBEDDINGS_POR_DEFECTO = "src/config/embeddings.toml"
POR_SOURCE_POR_DEFECTO = 3

# Campos de cada chunk que se guardan en la salida (el resto no hace falta).
CAMPOS_CONTEXTO = ("chunk_id", "source", "text", "score", "rank_bm25", "rank_denso")


class Respondedor:
    """Recuperación + generación con un buscador y una configuración fijos."""

    def __init__(self, config: dict, config_embeddings: dict | None = None):
        """`config` es generacion.toml; `config_embeddings` es embeddings.toml ya cargado
        (si no se pasa, se lee la ruta de [contexto] config_embeddings)."""
        self.config = config
        seccion = config.get("contexto", {})
        self.por_source = int(seccion.get("por_source", POR_SOURCE_POR_DEFECTO))
        self.rerank = bool(seccion.get("rerank", False))

        if config_embeddings is None:
            ruta = seccion.get("config_embeddings", CONFIG_EMBEDDINGS_POR_DEFECTO)
            config_embeddings = cargar_toml(ruta)
        self.buscador = BuscadorHibrido(config_embeddings)

    def responder(self, pregunta: str) -> dict:
        """Responde una pregunta y devuelve el dict descrito en la cabecera del módulo."""
        bloques = self.buscador.buscar(
            pregunta,
            top=self.por_source,
            source="ambos",
            rerank=self.rerank,
        )
        chunks_book = bloques.get("book", [])
        chunks_script = bloques.get("script", [])

        prompt = construir_prompt(pregunta, chunks_book, chunks_script)
        respuesta = generar(prompt.sistema, prompt.usuario, self.config)

        contextos = chunks_book + chunks_script
        ids_enviados = {chunk["chunk_id"] for chunk in contextos}
        citas_validas, citas_inventadas = validar_citas(respuesta.texto, ids_enviados)

        return {
            "question": pregunta,
            "answer": respuesta.texto,
            "contexts": [
                {campo: chunk[campo] for campo in CAMPOS_CONTEXTO} for chunk in contextos
            ],
            "citations": citas_validas,
            "invented_citations": citas_inventadas,
            "abstained": es_abstencion(respuesta.texto),
            "empty": respuesta.vacia,
            "finish_reason": respuesta.motivo_fin,
            "model": respuesta.modelo,
            "from_cache": respuesta.desde_cache,
            "prompt_tokens": respuesta.tokens_prompt,
            "completion_tokens": respuesta.tokens_respuesta,
            "num_ctx": respuesta.num_ctx,
        }


def answer(question: str, config: dict) -> dict:
    """Punto de entrada del contrato I4. Crea un Respondedor en cada llamada: para
    muchas preguntas, usa un Respondedor y su método responder()."""
    return Respondedor(config).responder(question)
