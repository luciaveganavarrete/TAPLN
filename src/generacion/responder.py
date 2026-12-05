"""Responder una pregunta con RAG: buscar chunks, montar el prompt, llamar al LLM, validar citas.

FLUJO (contrato I4 del plan: answer(question, config) -> {answer, contexts, citations})
    1. BuscadorHibrido.buscar_pregunta (busqueda/buscar.py) devuelve los mejores chunks
       del libro y del guion por separado. La reformulación de la pregunta y los filtros
       de título, capítulo o escena son cosa de la búsqueda: aquí solo se reciben los
       chunks (y, para la salida, lo que hizo la búsqueda). El LLM que responde recibe
       siempre la pregunta original.
    2. Se quedan los `por_source` primeros de cada fuente ([contexto] de generacion.toml):
       el libro y el guion se buscan y se rankean por separado, así que el LLM siempre ve
       las dos y puede responder a las comparativas.
    3. Se genera la respuesta según [estrategia] modo de generacion.toml:
         "una_llamada"  prompt.construir_prompt con las dos fuentes -> 1 llamada al LLM.
         "por_fuente"   prompt.construir_prompt_fuente con el libro (llamada 1) y con el
                        guion (llamada 2). construir_prompt_conclusion las compara SIEMPRE
                        (llamada 3), también cuando una o las dos no encontraron la respuesta:
                        es el LLM quien lo dice o quien se abstiene.
                        Excepción: si la búsqueda solo trae pasajes de una fuente (p. ej.,
                        la pregunta pide un capítulo, que solo existe en el libro), solo se
                        hace su llamada y su respuesta es la final: no hay nada que comparar.
    4. prompt.validar_citas separa las citas válidas de las inventadas, sobre la respuesta
       final (la que ve el usuario).

SALIDA (dict, serializable a JSON; las claves van en inglés porque es el contrato I4)
    question, answer, contexts, citations (válidas), invented_citations, abstained,
    empty, finish_reason, model, from_cache, prompt_tokens, completion_tokens, num_ctx
    (los tres últimos: tokens reales que cuenta Ollama y contexto configurado)
    retrieval_query (texto con el que se buscó; = question en el baseline) y rewrite
    (detalle de la reformulación, o None si no se reformuló)
    filters (prefijos de título, capítulo o escena con los que se filtró la búsqueda; [] si ninguno)
    strategy ("una_llamada" o "por_fuente") y book_answer / script_answer (lo que respondió
    cada llamada por fuente; None en "una_llamada" y en la fuente que no se llamó).
    En "por_fuente": abstained es True solo si se abstienen TODAS las llamadas, y
    prompt_tokens es el mayor de ellas (el que puede no caber en num_ctx).

PARA EVALUAR MUCHAS PREGUNTAS: crear UN Respondedor y llamar a .responder() en el bucle.
La función answer() de abajo crea un Respondedor nuevo en cada llamada (más lento).
"""

from __future__ import annotations

import sys
from dataclasses import asdict
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from busqueda.buscar import BuscadorHibrido  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from comun.llm import RespuestaLLM, generar  # noqa: E402
from generacion.prompt import (  # noqa: E402
    construir_prompt,
    construir_prompt_conclusion,
    construir_prompt_fuente,
    es_abstencion,
    validar_citas,
)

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

        # Estrategia de generación ([estrategia] modo). Sin la sección, la original.
        self.modo = config.get("estrategia", {}).get("modo", "una_llamada")

        if config_embeddings is None:
            ruta = seccion.get("config_embeddings", CONFIG_EMBEDDINGS_POR_DEFECTO)
            config_embeddings = cargar_toml(ruta)
        self.buscador = BuscadorHibrido(config_embeddings)

    def responder(self, pregunta: str, reformular: bool | None = None) -> dict:
        """Responde una pregunta y devuelve el dict descrito en la cabecera del módulo.

        `reformular` se pasa tal cual a la búsqueda: None (por defecto) obedece a
        [reformulacion] activa de embeddings.toml; True/False lo fuerza. Así un mismo
        Respondedor sirve para comparar con y sin reformulación sin recargar los índices."""
        # Si una fuente se queda sin pasajes (p. ej. por un filtro de capítulo), su bloque
        # llega vacío al prompt y es el LLM quien se abstiene, igual en las dos estrategias.
        busqueda = self.buscador.buscar_pregunta(
            pregunta,
            reformular=reformular,
            top=self.por_source,
            source="ambos",
            rerank=self.rerank,
        )
        chunks_book = busqueda.bloques.get("book", [])
        chunks_script = busqueda.bloques.get("script", [])

        if self.modo == "por_fuente":
            # Se pregunta a las fuentes que trajeron pasajes: con un filtro de capítulo solo
            # llega el libro, con uno de escena solo el guion. Si no llega ninguna (capítulo
            # o escena que no existen), a las dos, y la llamada 3 se abstiene.
            chunks = {"book": chunks_book, "script": chunks_script}
            fuentes = {fuente for fuente, lista in chunks.items() if lista} or {"book", "script"}
            texto, por_fuente, llamadas = self._generar_por_fuente(
                pregunta, {fuente: chunks[fuente] for fuente in chunks if fuente in fuentes}
            )
            # Se abstiene si se abstienen todas; si la 3 se inventa algo, no cuenta.
            abstuvo = all(es_abstencion(t) for t in (*por_fuente.values(), texto))
        else:  # "una_llamada": la original, sin cambios
            prompt = construir_prompt(pregunta, chunks_book, chunks_script)
            llamadas = [generar(prompt.sistema, prompt.usuario, self.config)]
            texto, por_fuente = llamadas[0].texto, {}
            abstuvo = es_abstencion(texto)

        contextos = chunks_book + chunks_script
        ids_enviados = {chunk["chunk_id"] for chunk in contextos}
        citas_validas, citas_inventadas = validar_citas(texto, ids_enviados)

        return {
            "question": pregunta,
            "answer": texto,
            "contexts": [
                {campo: chunk[campo] for campo in CAMPOS_CONTEXTO} for chunk in contextos
            ],
            "citations": citas_validas,
            "invented_citations": citas_inventadas,
            "abstained": abstuvo,
            "empty": not texto.strip(),
            **_resumen_llamadas(llamadas),
            "retrieval_query": busqueda.consulta,
            "filters": list(busqueda.filtros),
            "rewrite": asdict(busqueda.reformulacion) if busqueda.reformulacion else None,
            "strategy": self.modo,
            "book_answer": por_fuente.get("book"),
            "script_answer": por_fuente.get("script"),
        }

    def _generar_por_fuente(
        self, pregunta: str, chunks_por_fuente: dict[str, list[dict]]
    ) -> tuple[str, dict[str, str], list[RespuestaLLM]]:
        """Estrategia "por_fuente". `chunks_por_fuente` lleva las fuentes que pide la
        pregunta. Devuelve (respuesta final, {fuente: lo que respondió su llamada}, llamadas
        hechas al LLM)."""
        llamadas: list[RespuestaLLM] = []
        por_fuente: dict[str, str] = {}

        # Llamadas 1 y 2 (o solo una): cada una ve SOLO los pasajes de su fuente.
        for fuente, chunks in chunks_por_fuente.items():
            prompt = construir_prompt_fuente(pregunta, fuente, chunks)
            llamada = generar(prompt.sistema, prompt.usuario, self.config)
            llamadas.append(llamada)
            por_fuente[fuente] = llamada.texto

        # La pregunta solo pide una fuente (filtro de capítulo o escena): no hay nada que
        # comparar y su respuesta es la final.
        if len(por_fuente) == 1:
            return llamada.texto, por_fuente, llamadas

        # Llamada 3, siempre: compara las dos respuestas (o se abstiene si no hay ninguna).
        prompt = construir_prompt_conclusion(pregunta, por_fuente["book"], por_fuente["script"])
        llamada = generar(prompt.sistema, prompt.usuario, self.config)
        llamadas.append(llamada)
        return llamada.texto, por_fuente, llamadas


def _resumen_llamadas(llamadas: list[RespuestaLLM]) -> dict:
    """Las claves de la salida que vienen del LLM. Con varias llamadas, prompt_tokens es el
    mayor (el que puede no caber en num_ctx), completion_tokens la suma y el resto, de la
    última llamada. Con una sola llamada ("una_llamada") dan lo mismo que antes."""
    ultima = llamadas[-1]
    prompts = [r.tokens_prompt for r in llamadas if r.tokens_prompt is not None]
    respuestas = [r.tokens_respuesta for r in llamadas if r.tokens_respuesta is not None]
    return {
        "finish_reason": ultima.motivo_fin,
        "model": ultima.modelo,
        "from_cache": ultima.desde_cache,
        "prompt_tokens": max(prompts, default=None),
        "completion_tokens": sum(respuestas) if respuestas else None,
        "num_ctx": ultima.num_ctx,
    }


def answer(question: str, config: dict) -> dict:
    """Punto de entrada del contrato I4. Crea un Respondedor en cada llamada: para
    muchas preguntas, usa un Respondedor y su método responder()."""
    return Respondedor(config).responder(question)