"""Hace una pregunta al sistema RAG completo desde la línea de comandos.

USO (desde la raíz del proyecto, con Ollama en marcha)
    uv run python src/generacion/preguntar.py "What does Hagrid give Harry for his birthday?"
    uv run python src/generacion/preguntar.py "..." --contextos     # chunks enteros enviados
    uv run python src/generacion/preguntar.py "..." --guardar datos/respuestas.jsonl
    uv run python src/generacion/preguntar.py "..." --reformular     # un LLM reescribe la pregunta antes de buscar
    uv run python src/generacion/preguntar.py "..." --comparar       # baseline y reformulación, una tras otra
    uv run python src/generacion/preguntar.py                        # modo interactivo

Sin pregunta entra en modo interactivo: escribes una pregunta tras otra y se responde cada
una, hasta que escribes "salir" (o pulsas Ctrl+D). El modelo de embeddings y los índices se
cargan una sola vez, así que las preguntas siguientes son más rápidas. --contextos y
--guardar valen también en ese modo.

Cada pregunta hace una llamada al modelo, o tres con [estrategia] modo = "por_fuente" (salvo
que las respuestas estén en la caché), y carga el modelo de embeddings para la consulta, así
que los primeros segundos son de carga. Con "por_fuente" se enseña también lo que respondió
cada fuente antes de compararlas. El modelo se elige en src/config/generacion.toml.

REFORMULACIÓN (opcional, ver doc/reformulacion.md)
    --reformular        fuerza la capa de reformulación aunque [reformulacion] activa = false
    --sin-reformular    la desactiva aunque activa = true
    --comparar          responde la pregunta dos veces (baseline y con reformulación) y
                        enseña las dos respuestas y qué chunks cambian
Sin ninguna de las tres, manda [reformulacion] activa de embeddings.toml (false por defecto).
La reformulación es parte de la búsqueda (busqueda/reformular.py): solo cambia el texto
con el que se busca; el LLM que responde recibe siempre la pregunta original.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from comun.archivos import cargar_toml  # noqa: E402
from comun.llm import ErrorLLM  # noqa: E402
from generacion.responder import Respondedor  # noqa: E402

# Lo que se escribe en el modo interactivo para terminar.
PALABRAS_SALIDA = {"salir", "exit", "quit"}

# Si el prompt ocupa esta fracción del contexto o más, se avisa: al llegar al 100 %,
# Ollama recorta el prompt en silencio y el modelo pierde parte de las fuentes.
UMBRAL_USO_CONTEXTO = 0.8


def linea_tokens(resultado: dict) -> str | None:
    """Resumen del uso del contexto, con aviso si se acerca al límite. None si no hay datos
    (p. ej. una respuesta guardada en la caché antes de registrar los tokens)."""
    prompt, contexto = resultado["prompt_tokens"], resultado["num_ctx"]
    if prompt is None or not contexto:
        return None

    uso = prompt / contexto
    linea = (
        f"Tokens: prompt {prompt} de {contexto} ({uso:.0%} del contexto), "
        f"respuesta {resultado['completion_tokens']}"
    )
    if uso >= UMBRAL_USO_CONTEXTO:
        linea += (
            "\nAVISO: el prompt casi llena el contexto; Ollama podría haberlo recortado. "
            "Sube num_ctx en generacion.toml o reduce [contexto] por_source."
        )
    return linea


def imprimir(resultado: dict, mostrar_contextos: bool) -> None:
    """Muestra la respuesta, sus citas y avisos."""
    print(f"\nPregunta: {resultado['question']}")
    print(f"[{resultado['model']}{' · caché' if resultado['from_cache'] else ''}]\n")

    if resultado["empty"]:
        print(f"El modelo no devolvió texto (motivo: {resultado['finish_reason']}).")
        return

    print(resultado["answer"])
    print()
    if resultado["strategy"] == "por_fuente":
        # Lo que respondió cada llamada por fuente, antes de que la llamada 3 lo compare.
        # Solo las fuentes que se llamaron (con un filtro de capítulo o escena, una).
        if resultado["book_answer"] is not None:
            print(f"Respuesta del libro: {resultado['book_answer']}")
        if resultado["script_answer"] is not None:
            print(f"Respuesta del guion: {resultado['script_answer']}")
        print()
    if resultado["filters"]:
        print(f"Filtro de búsqueda: {', '.join(resultado['filters'])}")
    if resultado["filters"] or resultado.get("rewrite"):
        print(f"Consulta usada para buscar: {resultado['retrieval_query']}")
    if resultado.get("rewrite"):
        reformulacion = resultado["rewrite"]
        if not reformulacion["usada"]:
            print(
                "Aviso: la reformulación no sirvió "
                f"({reformulacion['motivo_fallback']}); se buscó con la pregunta original."
            )
    if resultado["finish_reason"] == "length":
        print("Aviso: la respuesta se cortó por llegar a max_tokens.")
    if resultado["abstained"]:
        print("Aviso: el modelo dice que el contexto no contiene la respuesta.")
    resumen_tokens = linea_tokens(resultado)
    if resumen_tokens:
        print(resumen_tokens)
    print(f"Citas válidas: {', '.join(resultado['citations']) or '(ninguna)'}")
    if resultado["invented_citations"]:
        print(
            "AVISO citas inventadas (no estaban en el contexto): "
            f"{', '.join(resultado['invented_citations'])}"
        )
    elif not resultado["citations"] and not resultado["abstained"]:
        print("Aviso: la respuesta no cita ningún chunk.")

    if mostrar_contextos:
        imprimir_contextos(resultado["contexts"])


def imprimir_contextos(contextos: list[dict]) -> None:
    """Enseña EXACTAMENTE lo que recibió el modelo: cada chunk entero, en el mismo orden
    que en el prompt, con su posición en los dos rankings (None = no estaba en los
    candidatos de ese buscador). Para ojear un ranking con trozos cortos, usa buscar.py."""
    print("\nContexto enviado al modelo (chunks enteros, en el orden del prompt):")
    for chunk in contextos:
        palabras = len(chunk["text"].split())
        print(
            f"\n[{chunk['chunk_id']}] {palabras} palabras · "
            f"bm25 #{chunk['rank_bm25'] or '-'} · denso #{chunk['rank_denso'] or '-'}"
        )
        print(chunk["text"].strip())


def reformular_segun_args(args: argparse.Namespace) -> bool | None:
    """True/False si se forzó en la línea de comandos; None = lo que diga embeddings.toml."""
    if args.reformular:
        return True
    if args.sin_reformular:
        return False
    return None


def guardar(resultado: dict, args: argparse.Namespace) -> None:
    """Añade el resultado al JSONL si se pidió --guardar."""
    if args.guardar:
        destino = Path(args.guardar)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(resultado, ensure_ascii=False) + "\n")
        print(f"\nGuardado en {destino}")


def comparar_e_imprimir(respondedor: Respondedor, pregunta: str, args: argparse.Namespace) -> None:
    """Responde con y sin reformulación y resume en qué cambian los chunks recuperados."""
    base = respondedor.responder(pregunta, reformular=False)
    nueva = respondedor.responder(pregunta, reformular=True)

    print("\n" + "=" * 70 + "\nBASELINE (sin reformular)\n" + "=" * 70)
    imprimir(base, args.contextos)
    print("\n" + "=" * 70 + "\nCON REFORMULACIÓN\n" + "=" * 70)
    imprimir(nueva, args.contextos)

    ids_base = [c["chunk_id"] for c in base["contexts"]]
    ids_nueva = [c["chunk_id"] for c in nueva["contexts"]]
    print("\n" + "=" * 70 + "\nQUÉ CAMBIA EN LOS CHUNKS ENVIADOS AL MODELO\n" + "=" * 70)
    print(f"Solo en baseline:      {', '.join(i for i in ids_base if i not in ids_nueva) or '(nada)'}")
    print(f"Solo con reformulación: {', '.join(i for i in ids_nueva if i not in ids_base) or '(nada)'}")
    print(f"En los dos:            {len([i for i in ids_base if i in ids_nueva])} de {len(ids_base)}")

    for resultado, etiqueta in ((base, "baseline"), (nueva, "reformulacion")):
        resultado["brazo"] = etiqueta
        guardar(resultado, args)


def responder_e_imprimir(respondedor: Respondedor, pregunta: str, args: argparse.Namespace) -> None:
    """Responde una pregunta, la muestra y, si se pidió, la añade al JSONL."""
    if args.comparar:
        comparar_e_imprimir(respondedor, pregunta, args)
        return

    resultado = respondedor.responder(pregunta, reformular=reformular_segun_args(args))
    imprimir(resultado, args.contextos)
    guardar(resultado, args)


def bucle_interactivo(respondedor: Respondedor, args: argparse.Namespace) -> None:
    """Lee preguntas una tras otra hasta que se escribe "salir" o se cierra la entrada.
    Si el modelo falla en una pregunta (p. ej. Ollama apagado), lo cuenta y sigue."""
    print('Escribe una pregunta ("salir" o Ctrl+D para terminar).')
    while True:
        try:
            pregunta = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break

        if pregunta.lower() in PALABRAS_SALIDA:
            break
        if not pregunta:
            continue

        try:
            responder_e_imprimir(respondedor, pregunta, args)
        except ErrorLLM as error:
            print(f"Error: {error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Pregunta al RAG sobre Harry Potter.")
    parser.add_argument(
        "pregunta",
        nargs="?",
        default=None,
        help="La pregunta. Si se omite, se entra en modo interactivo",
    )
    parser.add_argument("--config", default="src/config/generacion.toml")
    parser.add_argument("--contextos", action="store_true", help="Muestra los chunks enteros enviados al modelo")
    parser.add_argument("--guardar", default=None, help="Añade el resultado a este JSONL")
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument("--reformular", action="store_true", help="Reformula la pregunta con un LLM antes de buscar")
    grupo.add_argument("--sin-reformular", action="store_true", help="No reformula (baseline), aunque embeddings.toml lo active")
    grupo.add_argument("--comparar", action="store_true", help="Responde con y sin reformulación y compara")
    args = parser.parse_args()

    respondedor = Respondedor(cargar_toml(args.config))
    if args.pregunta:
        responder_e_imprimir(respondedor, args.pregunta, args)
    else:
        bucle_interactivo(respondedor, args)


if __name__ == "__main__":
    main()