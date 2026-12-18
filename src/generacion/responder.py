"""Fase 6: responder una pregunta con RAG. Busca, monta el prompt, llama al LLM y revisa las citas.

1. BuscadorHibrido.buscar_pregunta trae los `por_source` mejores chunks de cada fuente
   ([contexto] de generacion.toml). Cómo se busca (modo, filtros, rerank, reformulación) lo
   decide recuperacion.toml; el LLM recibe siempre la pregunta original.
2. Se genera según [estrategia] modo:
     una_llamada  una llamada con los pasajes de las dos fuentes.
     por_fuente   una llamada por fuente y una tercera que junta las dos respuestas. Si la
                  búsqueda solo trae pasajes de una fuente (un filtro de capítulo solo
                  existe en el libro), solo se llama a esa y su respuesta es la final.
3. Sobre la respuesta final, la que ve el usuario, se separan las citas válidas de las
   inventadas y se mira si es la frase de abstención.

Salida de responder() (contrato I4; claves en inglés):
    question, answer
    contexts                          chunks enviados al LLM, con sus posiciones en los rankings
    citations, invented_citations     citas válidas e inventadas
    abstained, empty                  respuesta de abstención / el modelo no devolvió texto
    finish_reason, model, from_cache  de la última llamada al LLM
    prompt_tokens, completion_tokens  tokens según Ollama: con varias llamadas, el prompt más
    num_ctx                           largo (el que podría no caber) y la suma de las respuestas
    retrieval_query, filters, rewrite consulta con la que se buscó, filtros y reformulación
    strategy, book_answer, script_answer  estrategia y, en por_fuente, la respuesta de cada fuente

Para muchas preguntas, crear un solo Respondedor y llamar a responder() en un bucle: el
buscador y los índices se cargan una vez.
"""

import sys
from dataclasses import asdict
from pathlib import Path

# Se importa desde scripts que se ejecutan por ruta: añade src/ para poder importar el resto
sys.path.append(str(Path(__file__).resolve().parent.parent))

from busqueda.buscar import BuscadorHibrido  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from comun.llm import generar  # noqa: E402
from generacion.prompt import (  # noqa: E402
    construir_prompt,
    construir_prompt_conclusion,
    construir_prompt_fuente,
    es_abstencion,
    validar_citas,
)

ESTRATEGIAS = ("una_llamada", "por_fuente")
CAMPOS_CONTEXTO = ("chunk_id", "source", "text", "score", "rank_bm25", "rank_denso")


class Respondedor:
    """Búsqueda + generación con una configuración fija."""

    def __init__(self, config: dict, config_recuperacion: dict | None = None):
        """`config` es generacion.toml. `config_recuperacion` es recuperacion.toml ya cargado;
        si no se da, se lee de la ruta de [contexto] config_recuperacion."""
        self.config = config
        self.por_source = int(config["contexto"]["por_source"])
        self.modo = config.get("estrategia", {}).get("modo", "una_llamada")
        if self.modo not in ESTRATEGIAS:
            sys.exit(f"[estrategia] modo = {self.modo!r}: usa {list(ESTRATEGIAS)}")
        if config_recuperacion is None:
            config_recuperacion = cargar_toml(config["contexto"].get("config_recuperacion", "src/config/recuperacion.toml"))
        self.buscador = BuscadorHibrido(config_recuperacion)

    def responder(self, pregunta: str):
        """Responde una pregunta y devuelve el dict descrito al principio del módulo."""
        busqueda = self.buscador.buscar_pregunta(pregunta, top=self.por_source, source="ambos")
        chunks = {"book": busqueda.bloques.get("book", []), "script": busqueda.bloques.get("script", [])}

        if self.modo == "por_fuente":
            # Solo las fuentes con pasajes; si no hay ninguna (un capítulo que no existe),
            # las dos, y la llamada final se abstiene
            fuentes = [f for f in chunks if chunks[f]] or list(chunks)
            texto, por_fuente, llamadas = self._generar_por_fuente(pregunta, {f: chunks[f] for f in fuentes})
        else:
            prompt = construir_prompt(pregunta, chunks["book"], chunks["script"])
            llamadas = [generar(prompt.sistema, prompt.usuario, self.config)]
            texto, por_fuente = llamadas[0].texto, {}

        contextos = chunks["book"] + chunks["script"]
        validas, inventadas = validar_citas(texto, {c["chunk_id"] for c in contextos})
        return {
            "question": pregunta,
            "answer": texto,
            "contexts": [{campo: c[campo] for campo in CAMPOS_CONTEXTO} for c in contextos],
            "citations": validas,
            "invented_citations": inventadas,
            # En por_fuente, si las dos fuentes se abstienen y la llamada final escribe algo,
            # no cuenta como abstención: es una alucinación (se ve en book_answer/script_answer)
            "abstained": es_abstencion(texto),
            "empty": not texto.strip(),
            **_resumen_llamadas(llamadas),
            "retrieval_query": busqueda.consulta,
            "filters": list(busqueda.filtros),
            "rewrite": asdict(busqueda.reformulacion) if busqueda.reformulacion else None,
            "strategy": self.modo,
            "book_answer": por_fuente.get("book"),
            "script_answer": por_fuente.get("script"),
        }

    def _generar_por_fuente(self, pregunta: str, chunks_por_fuente: dict[str, list[dict]]):
        """Devuelve (respuesta final, {fuente: su respuesta}, llamadas hechas al LLM)."""
        llamadas, por_fuente = [], {}
        for fuente, chunks in chunks_por_fuente.items():
            prompt = construir_prompt_fuente(pregunta, fuente, chunks)
            llamadas.append(generar(prompt.sistema, prompt.usuario, self.config))
            por_fuente[fuente] = llamadas[-1].texto
        if len(por_fuente) == 1:  # una sola fuente: no hay nada que juntar
            return llamadas[-1].texto, por_fuente, llamadas

        prompt = construir_prompt_conclusion(pregunta, por_fuente["book"], por_fuente["script"])
        llamadas.append(generar(prompt.sistema, prompt.usuario, self.config))
        return llamadas[-1].texto, por_fuente, llamadas


def _resumen_llamadas(llamadas: list):
    """Claves de la salida que vienen del LLM. prompt_tokens es el mayor de las llamadas,
    completion_tokens la suma y el resto, de la última llamada."""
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
