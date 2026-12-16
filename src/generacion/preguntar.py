"""Pregunta al RAG desde la línea de comandos (con Ollama en marcha).

    uv run python src/generacion/preguntar.py "What does Hagrid give Harry for his birthday?"
    uv run python src/generacion/preguntar.py "..." --contextos   # chunks enteros enviados
    uv run python src/generacion/preguntar.py "..." --guardar datos/respuestas.jsonl
    uv run python src/generacion/preguntar.py                      # modo interactivo

En modo interactivo los modelos y los índices se cargan una sola vez; se sale con "salir"
o Ctrl+D. La configuración es src/config/generacion.toml (modelo y estrategia) y
recuperacion.toml (búsqueda, filtros, rerank y reformulación).
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml  # noqa: E402
from comun.llm import ErrorLLM  # noqa: E402
from generacion.responder import Respondedor  # noqa: E402

PALABRAS_SALIDA = {"salir", "exit", "quit"}

# A partir de esta fracción de num_ctx se avisa: al llenarlo, Ollama recorta el prompt sin avisar.
UMBRAL_USO_CONTEXTO = 0.8


def linea_tokens(resultado: dict):
    """Uso del contexto, con aviso si se acerca al límite. None si no hay datos."""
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


def imprimir(resultado: dict, mostrar_contextos: bool):
    """Muestra la respuesta, sus citas y avisos."""
    print(f"\nPregunta: {resultado['question']}")
    print(f"[{resultado['model']}{' · caché' if resultado['from_cache'] else ''}]\n")

    if resultado["empty"]:
        print(f"El modelo no devolvió texto (motivo: {resultado['finish_reason']}).")
        return

    print(resultado["answer"])
    print()
    if resultado["strategy"] == "por_fuente":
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


def imprimir_contextos(contextos: list[dict]):
    """Cada chunk enviado, entero y en el orden del prompt, con su puesto en cada ranking
    ("-" si no estaba entre los candidatos de ese buscador)."""
    print("\nContexto enviado al modelo (chunks enteros, en el orden del prompt):")
    for chunk in contextos:
        palabras = len(chunk["text"].split())
        print(
            f"\n[{chunk['chunk_id']}] {palabras} palabras · "
            f"bm25 #{chunk['rank_bm25'] or '-'} · denso #{chunk['rank_denso'] or '-'}"
        )
        print(chunk["text"].strip())


def guardar(resultado: dict, args: argparse.Namespace):
    """Añade el resultado al JSONL si se pidió --guardar."""
    if args.guardar:
        destino = Path(args.guardar)
        destino.parent.mkdir(parents=True, exist_ok=True)
        with destino.open("a", encoding="utf-8") as archivo:
            archivo.write(json.dumps(resultado, ensure_ascii=False) + "\n")
        print(f"\nGuardado en {destino}")


def responder_e_imprimir(respondedor: Respondedor, pregunta: str, args: argparse.Namespace):
    """Responde una pregunta, la muestra y, si se pidió, la añade al JSONL."""
    resultado = respondedor.responder(pregunta)
    imprimir(resultado, args.contextos)
    guardar(resultado, args)


def bucle_interactivo(respondedor: Respondedor, args: argparse.Namespace):
    """Lee preguntas hasta "salir" o Ctrl+D. Si el LLM falla en una, lo dice y sigue."""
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


def main():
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
    args = parser.parse_args()

    respondedor = Respondedor(cargar_toml(args.config))
    if args.pregunta:
        responder_e_imprimir(respondedor, args.pregunta, args)
    else:
        bucle_interactivo(respondedor, args)


if __name__ == "__main__":
    main()