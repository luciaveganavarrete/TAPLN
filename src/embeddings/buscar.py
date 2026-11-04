"""Búsqueda híbrida: BM25 + embeddings densos, fusionados con Reciprocal Rank Fusion (RRF).

IDEA GENERAL
    Para una consulta se calculan hasta CUATRO rankings independientes, uno por índice:
        BM25 book, BM25 script, denso book, denso script
    y se fusionan en uno solo. Cada buscador tiene un punto fuerte distinto:
        - BM25 acierta con nombres propios y términos raros ("Quirrell", "forehead").
        - El denso acierta con sinónimos y paráfrasis ("mark on his head" ~ "scar").
    Juntos cubren los fallos del otro.

POR QUÉ RRF Y NO SUMAR PUNTUACIONES
    Las puntuaciones de BM25 (0 a ~20, sin tope) y del coseno (-1 a 1) no son
    comparables. Opciones barajadas:
      a) Sumar puntuaciones normalizadas (min-max) con un peso: hay que ajustar el
         peso y la normalización depende de los valores extremos de cada consulta.
      b) RRF (la elegida): solo usa la POSICIÓN de cada chunk en cada ranking,
             puntuación(chunk) = suma sobre rankings de  1 / (k + posición)
         No tiene pesos que ajustar. k = 60 es el valor estándar: suaviza la ventaja
         del primer puesto sobre el segundo.
      c) RRF ponderado (un peso por ranking, p. ej. más al denso): queda como
         experimento, para ajustarlo con el test set y no a ojo.
    Un chunk alto en varios rankings sube; uno que solo destaca en uno queda más abajo.

SALIDA
    buscar() devuelve {bloque: [resultado, ...]}:
        "book" y "script": ranking de cada fuente por separado (útil para depurar y evaluar)
        "global": fusión de todos los rankings (el que se usará para responder)
    Si se pide una sola fuente, solo aparece su bloque.

Requiere haber ejecutado antes embeber_bm25.py y embeber_denso.py.

USO (desde la raíz del proyecto)
    python src/embeddings/buscar.py "What does Hagrid give Harry for his birthday?"
    python src/embeddings/buscar.py "the gamekeeper's gift" --modo denso
    python src/embeddings/buscar.py "Hagrid" --source book --top 5
    python src/embeddings/buscar.py "Hagrid" --titulo hp1 --candidatos 50
"""

import argparse
import heapq
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml  # noqa: E402
from embeber_bm25 import (  # noqa: E402
    chunks_por_source,
    leer_vectores,
    leer_vocabulario,
    similitud,
    vectorizar_consulta,
)


# =============================================================================
# LÓGICA PURA (sin lectura de archivos)
# =============================================================================

def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fusiona rankings (listas de chunk_id, el mejor primero) con RRF.

    Devuelve [(chunk_id, puntuación)] de mayor a menor. Los empates se resuelven por
    chunk_id para que el resultado sea siempre el mismo.
    """
    puntos: dict[str, float] = {}
    for ranking in rankings:
        for pos, cid in enumerate(ranking, start=1):
            puntos[cid] = puntos.get(cid, 0.0) + 1.0 / (k + pos)
    return sorted(puntos.items(), key=lambda p: (-p[1], p[0]))


def ranking_bm25(consulta: str, pos: dict[str, int], registros: list[dict], n: int, source: str) -> list[str]:
    """Los n chunks con mayor puntuación BM25. Los de puntuación 0 (sin ningún término
    de la consulta) se descartan: no son resultados, son relleno."""
    q_idx, q_val = vectorizar_consulta(consulta, pos, source)
    if not q_idx:
        return []
    puntuados = ((similitud(q_idx, q_val, r["idx"], r["val"]), r["chunk_id"]) for r in registros)
    return [cid for s, cid in heapq.nlargest(n, puntuados) if s > 0]


def ranking_denso(q_vec: np.ndarray, matriz: np.ndarray, ids: list[str], n: int) -> list[str]:
    """Los n chunks más cercanos a la consulta. Con vectores normalizados, el coseno
    es un simple producto matriz x vector."""
    return [ids[i] for i in np.argsort(-(matriz @ q_vec))[:n]]


def _posicion(ranking: list[str], chunk_id: str) -> int | None:
    """Posición (desde 1) de un chunk en un ranking, o None si no está."""
    return ranking.index(chunk_id) + 1 if chunk_id in ranking else None


def _titulo_de(chunk_id: str) -> str:
    """hp1:book:ch03:c004 -> hp1."""
    return chunk_id.split(":", 1)[0]


# El filtro por título se aplica ANTES de rankear, no después: si se filtrase después,
# los candidatos de otros títulos ocuparían sitio en el top y podrían quedar menos
# resultados de los pedidos.

def _filtrar_bm25(registros: list[dict], titulo: str | None) -> list[dict]:
    return registros if not titulo else [r for r in registros if _titulo_de(r["chunk_id"]) == titulo]


def _filtrar_denso(matriz: np.ndarray, ids: list[str], titulo: str | None) -> tuple[np.ndarray, list[str]]:
    if not titulo:
        return matriz, ids
    keep = [i for i, cid in enumerate(ids) if _titulo_de(cid) == titulo]
    return matriz[keep], [ids[i] for i in keep]


# =============================================================================
# CARGA DE ÍNDICES Y DEL MODELO
# =============================================================================

@lru_cache(maxsize=None)
def _modelo(nombre: str):
    """Carga el modelo UNA sola vez por proceso. Cargarlo tarda segundos: sin esta
    caché, evaluar 60 preguntas lo cargaría 60 veces. La importación está aquí dentro
    para que --modo bm25 no necesite torch.
    (Para nomic o gte-v1.5 haría falta SentenceTransformer(nombre, trust_remote_code=True).)"""
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(nombre)


@lru_cache(maxsize=None)
def _vector_consulta(nombre: str, prefijo: str, consulta: str) -> np.ndarray:
    """Vector de la consulta, con el prefijo del modelo. Se cachea porque con dos
    sources se pide dos veces el mismo vector."""
    return _modelo(nombre).encode(prefijo + consulta, normalize_embeddings=True).astype(np.float32)


def _cargar_indices(config: dict, src: str, modo: str) -> dict:
    """Lee del disco solo lo que el modo necesita (BM25, denso o ambos)."""
    carpeta = Path(config["salidas"]["embeddings"])
    datos: dict = {}

    if modo in ("bm25", "hibrido"):
        voc, vec = carpeta / f"{src}_vocabulario.json", carpeta / f"{src}_vectores.jsonl"
        if not (voc.exists() and vec.exists()):
            sys.exit(f"{src}: faltan índices BM25: ejecuta antes embeber_bm25.py")
        datos["pos"] = {t: i for i, t in enumerate(leer_vocabulario(voc)["vocabulario"])}
        datos["registros"] = leer_vectores(vec)

    if modo in ("denso", "hibrido"):
        npy, meta = carpeta / f"{src}_densos.npy", carpeta / f"{src}_densos.json"
        if not (npy.exists() and meta.exists()):
            sys.exit(f"{src}: faltan embeddings densos: ejecuta antes embeber_denso.py")
        info = json.loads(meta.read_text(encoding="utf-8"))
        # El prefijo se lee del PROPIO índice, no del toml: así la consulta siempre usa
        # el modelo y el prefijo con los que se generó la matriz, aunque el toml cambie.
        # Esto evita el fallo de consultar a un modelo con el prefijo de otro.
        if "prefijo_consulta" not in info:
            sys.exit(f"{src}: el índice denso es antiguo: regenéralo con embeber_denso.py")
        datos["matriz"] = np.load(npy)
        datos["ids"] = info["chunk_ids"]
        datos["modelo"] = info["modelo"]
        datos["prefijo"] = info["prefijo_consulta"]
    return datos


# =============================================================================
# BÚSQUEDA
# =============================================================================

def buscar(
    config: dict,
    consulta: str,
    top: int = 5,
    candidatos: int = 30,
    modo: str = "hibrido",
    source: str = "ambos",
    titulo: str | None = None,
    k_rrf: int = 60,
) -> dict[str, list[dict]]:
    """Devuelve {bloque: [resultado, ...]} (ver la descripción del módulo).

    Cada resultado: chunk_id, source, titulo, text, score (RRF), rank_bm25, rank_denso.
    rank_* es la posición del chunk en ese ranking, o None si no estaba entre los
    `candidatos` de ese buscador.

    `candidatos` es cuántos chunks aporta cada ranking ANTES de fusionar. Es un tope
    duro: un chunk fuera de los candidatos de todos los rankings no puede salir nunca,
    por muy bueno que sea. Subirlo (50-100) mejora la cobertura a costa de nada
    apreciable con un corpus de unos cientos de chunks.
    """
    if source != "ambos" and source not in config["sources"]:
        sys.exit(f"{source!r} no está en sources (sources: {', '.join(config['sources'])})")
    sources = config["sources"] if source == "ambos" else [source]

    # Textos de los chunks, para mostrarlos. chunk_id es único entre sources (lleva
    # "book"/"script" dentro), así que basta un único diccionario.
    chunks = {c["chunk_id"]: c for src in sources for c in chunks_por_source(config, src)}

    # Un ranking por (source, buscador): {("book", "bm25"): [chunk_id, ...], ...}
    rankings: dict[tuple[str, str], list[str]] = {}
    for src in sources:
        datos = _cargar_indices(config, src, modo)
        if modo in ("bm25", "hibrido"):
            registros = _filtrar_bm25(datos["registros"], titulo)
            rankings[(src, "bm25")] = ranking_bm25(consulta, datos["pos"], registros, candidatos, src)
        if modo in ("denso", "hibrido"):
            q_vec = _vector_consulta(datos["modelo"], datos["prefijo"], consulta)
            matriz, ids = _filtrar_denso(datos["matriz"], datos["ids"], titulo)
            rankings[(src, "denso")] = ranking_denso(q_vec, matriz, ids, candidatos)

    def fusionar(srcs: list[str]) -> list[tuple[str, float]]:
        return rrf([r for (s, _), r in rankings.items() if s in srcs and r], k=k_rrf)

    def anotar(cid: str, score: float) -> dict:
        c = chunks[cid]
        return {
            "chunk_id": cid,
            "source": c["source"],
            "titulo": _titulo_de(cid),
            "text": c["text"],
            "score": score,
            "rank_bm25": _posicion(rankings.get((c["source"], "bm25"), []), cid),
            "rank_denso": _posicion(rankings.get((c["source"], "denso"), []), cid),
        }

    resultados = {src: [anotar(cid, s) for cid, s in fusionar([src])[:top]] for src in sources}
    if source == "ambos":
        resultados["global"] = [anotar(cid, s) for cid, s in fusionar(sources)[:top]]
    return resultados


# =============================================================================
# LÍNEA DE COMANDOS
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Búsqueda híbrida BM25 + densa con RRF.")
    parser.add_argument("consulta")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--top", type=int, default=3, help="Resultados por bloque de salida")
    parser.add_argument("--candidatos", type=int, default=30, help="Candidatos de cada ranking")
    parser.add_argument("--modo", choices=["hibrido", "bm25", "denso"], default="hibrido")
    parser.add_argument("--source", choices=["book", "script", "ambos"], default="ambos",
                        help="Restringe a un tipo de texto (por defecto: ambos)")
    parser.add_argument("--titulo", default=None, help="Restringe a un título (p. ej. hp1)")
    args = parser.parse_args()

    res = buscar(
        cargar_toml(args.config), args.consulta,
        top=args.top, candidatos=args.candidatos,
        modo=args.modo, source=args.source, titulo=args.titulo,
    )
    print(f"consulta: {args.consulta!r}  modo={args.modo}  source={args.source}"
          + (f"  titulo={args.titulo}" if args.titulo else ""))
    for nombre, lista in res.items():
        print(f"\n[{nombre}]")
        if not lista:
            print("  (sin resultados)")
        for i, r in enumerate(lista, start=1):
            print(f"  {i}. {r['chunk_id']} [{r['source']}] score={r['score']:.4f} "
                  f"(bm25: {r['rank_bm25'] or '-'}, denso: {r['rank_denso'] or '-'})")
            print(f"     {r['text'][:160].strip()!r}")


if __name__ == "__main__":
    main()