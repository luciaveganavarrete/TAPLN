"""Búsqueda híbrida: BM25 + embeddings densos, fusionados con Reciprocal Rank Fusion (RRF).

Hay CUATRO rankings independientes, cada uno con su propio índice:
    BM25 books, BM25 scripts, denso books, denso scripts

Se fusionan por posición (las puntuaciones de BM25 y del coseno no son comparables,
las posiciones sí):

    puntuación_RRF(chunk) = suma sobre rankings de  1 / (k + posición)     (k = 60)

Un chunk que queda alto en varios rankings sube; uno que solo destaca en uno queda
más abajo. Los índices de books y scripts son globales a todos los títulos: cada
chunk_id lleva dentro su título (hp1:book:ch03:c004), así que no se pierde.

Filtros opcionales:
  --source {book,script,ambos}  restringe a un tipo de texto (por defecto: ambos)
  --titulo hp3                  restringe a un título (por defecto: todos)

Requiere haber ejecutado antes embeber.py (BM25) y embeber_denso.py (densos).

Uso, desde la raíz del proyecto:
    python src/embeddings/buscar.py "What does Hagrid give Harry for his birthday?"
    python src/embeddings/buscar.py "the gamekeeper's gift" --modo denso
    python src/embeddings/buscar.py "Hagrid" --source book --top 3
    python src/embeddings/buscar.py "Hagrid" --titulo hp1
"""

import argparse
import heapq
import json
import sys
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml, ruta  # noqa: E402
from embeber_bm25 import (  # noqa: E402  (BM25, mismo directorio)
    leer_chunks,
    leer_vectores,
    leer_vocabulario,
    similitud,
    vectorizar_consulta,
)

PREFIJO_BGE = "Represent this sentence for searching relevant passages: "

# LÓGICA PURA (sin E/S)


def rrf(rankings: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Fusiona varios rankings (listas de chunk_id, el mejor primero) con RRF."""
    puntos: dict[str, float] = {}
    for ranking in rankings:
        for pos, cid in enumerate(ranking, start=1):
            puntos[cid] = puntos.get(cid, 0.0) + 1.0 / (k + pos)
    return sorted(puntos.items(), key=lambda p: (-p[1], p[0]))


def ranking_bm25(
    consulta: str, pos: dict[str, int], registros: list[dict], n: int, source: str
) -> list[str]:
    q_idx, q_val = vectorizar_consulta(consulta, pos, source)
    if not q_idx:
        return []
    puntuados = ((similitud(q_idx, q_val, r["idx"], r["val"]), r["chunk_id"]) for r in registros)
    return [cid for s, cid in heapq.nlargest(n, puntuados) if s > 0]


def ranking_denso(q_vec: np.ndarray, matriz: np.ndarray, ids: list[str], n: int) -> list[str]:
    puntuaciones = matriz @ q_vec
    mejores = np.argsort(-puntuaciones)[:n]
    return [ids[i] for i in mejores]


# FILTROS (se aplican antes de rankear, para no gastar candidatos en chunks descartados)


def _titulo_de_chunk(chunk_id: str) -> str:
    """hp1:book:ch03:c004 -> hp1."""
    return chunk_id.split(":", 1)[0]


def _filtrar_bm25(registros: list[dict], titulo: str | None) -> list[dict]:
    if not titulo:
        return registros
    return [r for r in registros if _titulo_de_chunk(r["chunk_id"]) == titulo]


def _filtrar_denso(
    matriz: np.ndarray, ids: list[str], titulo: str | None
) -> tuple[np.ndarray, list[str]]:
    if not titulo:
        return matriz, ids
    keep = [i for i, cid in enumerate(ids) if _titulo_de_chunk(cid) == titulo]
    return matriz[keep], [ids[i] for i in keep]


# E/S + ORQUESTACIÓN


def _cargar_source(config: dict, src: str, modo: str) -> dict:
    """Carga los índices de un source (books o scripts)."""
    carpeta = Path(config["salidas"]["embeddings"])
    # Mapa chunk_id -> {source, text}; se lee una vez por source
    chunks: dict[str, dict] = {}
    for t in config["titulos"]:
        ruta_chunks = ruta(config, "chunks", t)
        if ruta_chunks.exists():
            for c in leer_chunks(ruta_chunks):
                if c["source"] == src:
                    chunks[c["chunk_id"]] = c

    datos: dict = {"chunks": chunks}
    if modo in ("bm25", "hibrido"):
        voc = carpeta / f"{src}_vocabulario.json"
        vec = carpeta / f"{src}_vectores.jsonl"
        if not (voc.exists() and vec.exists()):
            sys.exit(f"{src}: faltan índices BM25: ejecuta antes embeber.py")
        vocabulario = leer_vocabulario(voc)["vocabulario"]
        datos["pos"] = {term: i for i, term in enumerate(vocabulario)}
        datos["registros"] = leer_vectores(vec)
    if modo in ("denso", "hibrido"):
        npy = carpeta / f"{src}_densos.npy"
        meta = carpeta / f"{src}_densos.json"
        if not (npy.exists() and meta.exists()):
            sys.exit(f"{src}: faltan embeddings densos: ejecuta antes embeber_denso.py")
        datos["matriz"] = np.load(npy)
        info = json.loads(meta.read_text(encoding="utf-8"))
        datos["ids_densos"] = info["chunk_ids"]
        datos["modelo"] = info["modelo"]
    return datos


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
    """Devuelve {fuente: [resultado, ...]} con el top de cada fuente.

    Si source = "ambos", las claves son "book", "script" y "global" (fusión).
    Si source = "book" o "script", solo esa clave.
    Cada resultado: chunk_id, source, text, score (RRF o único), rank_bm25, rank_denso.
    """
    denso_cfg = config.get("denso", {})
    prefijo = denso_cfg["prefijo_consulta"] if "prefijo_consulta" in denso_cfg else PREFIJO_BGE

    sources = config["sources"] if source == "ambos" else [source]
    if source != "ambos" and source not in config["sources"]:
        sys.exit(f"{source!r} no está en sources (sources: {', '.join(config['sources'])})")

    modelos: dict[str, object] = {}
    qvecs: dict[str, np.ndarray] = {}

    # Un ranking por (source, tipo_buscador). Cada entrada: (source, tipo, lista de chunk_ids)
    rankings: list[tuple[str, str, list[str]]] = []
    # Posiciones por chunk para anotar en la salida: (source, tipo) -> {chunk_id: pos}
    posiciones: dict[tuple[str, str], dict[str, int]] = {}
    chunks_por_source: dict[str, dict[str, dict]] = {}

    for src in sources:
        datos = _cargar_source(config, src, modo)
        chunks_por_source[src] = datos["chunks"]

        if modo in ("bm25", "hibrido"):
            registros = _filtrar_bm25(datos["registros"], titulo)
            r = ranking_bm25(consulta, datos["pos"], registros, candidatos, src)
            rankings.append((src, "bm25", r))
            posiciones[(src, "bm25")] = {cid: i for i, cid in enumerate(r, start=1)}
        if modo in ("denso", "hibrido"):
            nombre = datos["modelo"]
            if nombre not in modelos:
                from sentence_transformers import SentenceTransformer

                modelos[nombre] = SentenceTransformer(nombre)
                qvecs[nombre] = modelos[nombre].encode(
                    prefijo + consulta, normalize_embeddings=True
                ).astype(np.float32)
            matriz, ids = _filtrar_denso(datos["matriz"], datos["ids_densos"], titulo)
            r = ranking_denso(qvecs[nombre], matriz, ids, candidatos)
            rankings.append((src, "denso", r))
            posiciones[(src, "denso")] = {cid: i for i, cid in enumerate(r, start=1)}

    # Fusión global con RRF sobre TODOS los rankings no vacíos
    listas = [r for _, _, r in rankings if r]
    fusion = rrf(listas, k=k_rrf)

    def _anotar(cid: str, score: float) -> dict:
        # Buscar el chunk en el source correspondiente (el prefijo del chunk_id lo dice)
        src = cid.split(":", 2)[1]  # hp1:book:... -> book
        info = chunks_por_source.get(src, {}).get(cid, {})
        return {
            "chunk_id": cid,
            "source": src,
            "titulo": _titulo_de_chunk(cid),
            "text": info.get("text", ""),
            "score": score,
            "rank_bm25": posiciones.get((src, "bm25"), {}).get(cid),
            "rank_denso": posiciones.get((src, "denso"), {}).get(cid),
        }

    resultados: dict[str, list[dict]] = {}
    # Salida por source individual (útil para depurar y para evaluar)
    for src in sources:
        listas_src = [r for s, _, r in rankings if s == src and r]
        fusion_src = rrf(listas_src, k=k_rrf)[:top] if listas_src else []
        resultados[src] = [_anotar(cid, score) for cid, score in fusion_src]
    # Fusión global (la que se usa para responder al usuario)
    if source == "ambos":
        resultados["global"] = [_anotar(cid, score) for cid, score in fusion[:top]]
    return resultados


def main() -> None:
    parser = argparse.ArgumentParser(description="Búsqueda híbrida BM25 + densa con RRF.")
    parser.add_argument("consulta")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--top", type=int, default=3, help="Resultados por bloque de salida")
    parser.add_argument("--candidatos", type=int, default=30, help="Candidatos de cada ranking")
    parser.add_argument("--modo", choices=["hibrido", "bm25", "denso"], default="hibrido")
    parser.add_argument(
        "--source", choices=["book", "script", "ambos"], default="ambos",
        help="Restringe a un tipo de texto (por defecto: ambos)",
    )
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
            continue
        for i, r in enumerate(lista, start=1):
            print(
                f"  {i}. {r['chunk_id']} [{r['source']}] score={r['score']:.4f} "
                f"(bm25: {r['rank_bm25'] or '-'}, denso: {r['rank_denso'] or '-'})"
            )
            print(f"     {r['text'][:160].strip()!r}")


if __name__ == "__main__":
    main()