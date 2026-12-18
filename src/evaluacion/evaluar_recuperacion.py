"""Mide la búsqueda sobre el test set: ¿salen los pasajes de la evidencia, y en qué puesto?

    uv run python src/evaluacion/evaluar_recuperacion.py --modo hibrido --salida resultados/busqueda/a1_hibrido

Cada pregunta pasa por BuscadorHibrido.buscar_pregunta, la misma búsqueda del sistema, sin
generar respuestas. Una ejecución es una configuración: la búsqueda del --modo y solo las
piezas que se pidan (--filtros, --rerank, --reformular), diga lo que diga el toml.

Métricas (solo preguntas con evidencia; cada unidad se busca en el ranking de su fuente):
Hit@k, Recall@k, MRR y nDCG@k, con k principal = chunks por fuente que recibe el LLM (--k).

Salida, en --salida:
    resultados.csv    una fila por grupo (total, fuente:<f>, tipo:<t>; se solapan) y una
                      columna por métrica y k
    por_pregunta.csv  consulta, filtros, puesto de cada unidad de evidencia y las métricas
                      con el k principal (lo que lee comparar.py)
    meta.json         qué se ejecutó (comando, sha256 del test set, configuración) y la
                      mediana de segundos por pregunta
"""

import argparse
import hashlib
import json
import statistics
import sys
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from busqueda.buscar import CANDIDATOS_POR_RANKING, MODOS, BuscadorHibrido  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from evaluacion.informes import escribir_csv  # noqa: E402
from evaluacion.metricas import (  # noqa: E402
    TESTSET_POR_DEFECTO,
    agregar,
    evaluar_ranking,
    formatear,
    fuente_de_unidad,
    leer_testset,
    media,
    posible_fuga,
    unidades_de_chunks,
    unidades_gold,
    variante_de,
)

CONFIG_POR_DEFECTO = "src/config/recuperacion.toml"
# k que se miden, además del de --k. Llegan a 20 para la curva de Recall@k (elegir por_source).
KS = (1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20)
FUENTES = ("book", "script")


def config_del_experimento(args: argparse.Namespace):
    """El toml con las opciones encima. Los interruptores (modo y el "activa" de cada pieza)
    salen siempre de las opciones, para que meta.json diga exactamente lo que se ejecutó."""
    config = cargar_toml(args.config)
    config["busqueda"]["modo"] = args.modo
    config["filtros"]["activa"] = args.filtros
    config["rerank"]["activa"] = args.rerank
    config["reformulacion"]["activa"] = args.reformular
    if args.rerank_peso is not None:
        config["rerank"]["peso"] = args.rerank_peso
    if args.rerank_candidatos is not None:
        config["rerank"]["candidatos"] = args.rerank_candidatos
    if args.variante:
        config["reformulacion"]["variante"] = args.variante
    if args.combinar:
        config["reformulacion"]["combinar"] = args.combinar
    return config


def describir(args: argparse.Namespace, config: dict):
    """Lo que distingue esta ejecución de otras (va a meta.json)."""
    return {
        "toml": args.config,
        "chunks": config["salidas"]["chunks"],
        "modo": args.modo,
        "filtros": args.filtros,
        "rerank": (
            f"peso {config['rerank']['peso']}, {config['rerank']['candidatos']} candidatos"
            if args.rerank else None
        ),
        "reformulacion": (
            f"{config['reformulacion']['variante']}, {config['reformulacion']['combinar']}"
            if args.reformular else None
        ),
        "candidatos_por_ranking": args.candidatos_por_ranking,
    }


def ks_y_top(k: int, rerank: bool, rerank_candidatos: int):
    """(k que se miden, resultados por fuente que se piden a la búsqueda).

    Sin rerank el orden no depende de cuántos se pidan y se pide el mayor k. Con rerank sí:
    se pide lo mismo que el sistema, max(k, candidatos), y los k mayores no se miden."""
    ks = tuple(sorted(set(KS) | {k}))
    if not rerank:
        return ks, max(ks)
    top = max(k, rerank_candidatos)
    return tuple(x for x in ks if x <= top), top


def _medidas(medida: dict):
    """rr, hit, recall y ndcg de evaluar_ranking, con las claves de k en texto (como en JSON)."""
    return {"rr": medida["rr"], **{m: {str(k): v for k, v in medida[m].items()} for m in ("hit", "recall", "ndcg")}}


def evaluar_pregunta(buscador: BuscadorHibrido, registro: dict, unidades_por_chunk: dict, args: argparse.Namespace, top: int, ks: tuple[int, ...]):
    """Busca una pregunta como lo hace el sistema y mide dónde sale su evidencia."""
    inicio = time.perf_counter()
    busqueda = buscador.buscar_pregunta(
        registro["question"],
        top=top,
        modo=args.modo,
        filtrar=args.filtros,
        rerank=args.rerank,
        reformular=args.reformular,
        source="ambos",
        candidatos_por_ranking=args.candidatos_por_ranking,
    )
    segundos = time.perf_counter() - inicio
    ranking = {f: [r["chunk_id"] for r in busqueda.bloques.get(f, [])] for f in FUENTES}
    reformulacion = asdict(busqueda.reformulacion) if busqueda.reformulacion else None
    gold = unidades_gold(registro)
    fila = {
        "qid": registro["qid"],
        "type": registro.get("type"),
        "variante": variante_de(registro),
        "title": registro.get("title"),
        "question": registro["question"],
        "consulta": busqueda.consulta,
        "filtros": list(busqueda.filtros),
        "reformulacion": reformulacion,
        "posible_fuga": (
            posible_fuga(registro["question"], reformulacion["reformulada"], registro.get("reference_answer"))
            if reformulacion and reformulacion["usada"] else None
        ),
        "n_gold": len(gold),
        "ranking": ranking,
        "segundos": segundos,
    }
    if not gold:
        return fila

    medida = evaluar_ranking(ranking, gold, unidades_por_chunk, ks)
    fila["puestos"] = medida["rango_unidad"]
    fila.update(_medidas(medida))
    # Las mismas medidas en cada fuente con evidencia, por separado
    fila["por_fuente"] = {}
    for fuente in FUENTES:
        gold_fuente = [u for u in gold if fuente_de_unidad(u) == fuente]
        if gold_fuente:
            fila["por_fuente"][fuente] = _medidas(evaluar_ranking(ranking, gold_fuente, unidades_por_chunk, ks))
    return fila


def tabla_resultados(filas: list[dict], ks: tuple[int, ...]):
    """resultados.csv: una fila por grupo (total, cada fuente y cada tipo de pregunta)."""
    con_gold = [f for f in filas if f["n_gold"] > 0]
    grupos = [("total", con_gold)]
    for fuente in FUENTES:
        de_fuente = [f["por_fuente"][fuente] for f in con_gold if fuente in f["por_fuente"]]
        if de_fuente:
            grupos.append((f"fuente:{fuente}", de_fuente))
    for tipo in sorted({str(f["type"]) for f in con_gold}):
        grupos.append((f"tipo:{tipo}", [f for f in con_gold if str(f["type"]) == tipo]))
    return [{"grupo": nombre, **agregar(grupo, ks)} for nombre, grupo in grupos]


def tabla_por_pregunta(filas: list[dict], k: int):
    """por_pregunta.csv: una fila por pregunta, con las métricas del k principal."""
    tabla = []
    for f in filas:
        fila = {
            "qid": f["qid"],
            "type": f["type"],
            "variante": f["variante"],
            "title": f["title"],
            "question": f["question"],
            "consulta": f["consulta"],
            "filtros": " ".join(f["filtros"]),
            "n_gold": f["n_gold"],
        }
        if f["n_gold"]:
            fila["puestos_evidencia"] = "; ".join(f"{u}={p if p else '-'}" for u, p in f["puestos"].items())
            fila["RR"] = f["rr"]
            fila[f"Hit@{k}"] = f["hit"][str(k)]
            fila[f"Recall@{k}"] = f["recall"][str(k)]
            fila[f"nDCG@{k}"] = f["ndcg"][str(k)]
        if f["reformulacion"] is not None:
            fila["reformulada"] = f["reformulacion"]["reformulada"]
            fila["posible_fuga"] = f["posible_fuga"]
        tabla.append(fila)
    return tabla


def columnas_por_pregunta(k: int, reformular: bool):
    columnas = ["qid", "type", "variante", "title", "question", "consulta", "filtros", "n_gold",
                "puestos_evidencia", "RR", f"Hit@{k}", f"Recall@{k}", f"nDCG@{k}"]
    return columnas + (["reformulada", "posible_fuga"] if reformular else [])


def resumen_reformulacion(filas: list[dict]):
    """Reformulaciones que fallaron, que no cambiaron nada y que pudieron colar la respuesta."""
    usadas = [f for f in filas if f["reformulacion"]["usada"]]
    return {
        "preguntas": len(filas),
        "fallbacks": len(filas) - len(usadas),
        "sin_cambios": sum(1 for f in usadas if f["reformulacion"]["reformulada"].strip() == f["question"].strip()),
        "palabras_media": media([len(f["reformulacion"]["reformulada"].split()) for f in usadas]),
        "posible_fuga": sum(1 for f in filas if f["posible_fuga"]),
    }


def leer_opciones():
    parser = argparse.ArgumentParser(
        description="Mide la búsqueda sobre el test set (sin generar respuestas). "
        "Por defecto no añade nada a la búsqueda del --modo: cada pieza se añade con su opción."
    )
    parser.add_argument("--modo", required=True, choices=MODOS, help="Búsqueda base (A1)")
    parser.add_argument("--salida", required=True, help="Carpeta de resultados, p. ej. resultados/a1_hibrido")
    parser.add_argument("--config", default=CONFIG_POR_DEFECTO, help="Configuración de la búsqueda (otro toml para A2)")
    parser.add_argument("--k", type=int, default=8, help="k principal: chunks de cada fuente que recibe el LLM")
    parser.add_argument("--candidatos-por-ranking", type=int, default=CANDIDATOS_POR_RANKING,
                        help="Chunks que aporta cada ranking (BM25, denso) antes de fusionar")
    parser.add_argument("--filtros", action="store_true", help="Añade los filtros de título, capítulo y escena (A3)")
    parser.add_argument("--rerank", action="store_true", help="Añade el reranker (A4)")
    parser.add_argument("--rerank-peso", type=float, default=None, help="Cambia [rerank] peso")
    parser.add_argument("--rerank-candidatos", type=int, default=None, help="Cambia [rerank] candidatos")
    parser.add_argument("--reformular", action="store_true", help="Añade la reformulación de la pregunta con el LLM (A5)")
    parser.add_argument("--variante", default=None, choices=["conservadora", "expandida"], help="Cambia [reformulacion] variante")
    parser.add_argument("--combinar", default=None, choices=["reemplazar", "concatenar"], help="Cambia [reformulacion] combinar")
    parser.add_argument("--testset", default=TESTSET_POR_DEFECTO)
    parser.add_argument("--split", default="dev", help="dev (por defecto), test o all")
    parser.add_argument("--confirmo-test", action="store_true", help="Necesario para el split test (una sola vez, con todo decidido)")
    args = parser.parse_args()

    if args.split == "test" and not args.confirmo_test:
        sys.exit("El split test se usa UNA vez, con todo ya decidido con dev. Si es el caso, añade --confirmo-test.")
    if (args.rerank_peso is not None or args.rerank_candidatos is not None) and not args.rerank:
        sys.exit("--rerank-peso y --rerank-candidatos solo tienen sentido con --rerank")
    if (args.variante or args.combinar) and not args.reformular:
        sys.exit("--variante y --combinar solo tienen sentido con --reformular")
    return args


def main():
    args = leer_opciones()
    config = config_del_experimento(args)
    ks, top = ks_y_top(args.k, args.rerank, int(config["rerank"]["candidatos"]))

    preguntas = leer_testset(Path(args.testset), args.split)
    if not preguntas:
        sys.exit(f"No hay preguntas con split = {args.split!r} en {args.testset}")
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)

    buscador = BuscadorHibrido(config)
    unidades_por_chunk = unidades_de_chunks(config)
    configuracion = describir(args, config)
    print(f"{len(preguntas)} preguntas (split {args.split}); configuración: {configuracion}")

    filas = []
    for i, registro in enumerate(preguntas, start=1):
        filas.append(evaluar_pregunta(buscador, registro, unidades_por_chunk, args, top, ks))
        if i % 10 == 0 or i == len(preguntas):
            print(f"  {i}/{len(preguntas)}")

    con_gold = sum(1 for f in filas if f["n_gold"] > 0)
    meta = {
        "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "comando": " ".join(sys.argv),
        "testset": str(args.testset),
        "testset_sha256": hashlib.sha256(Path(args.testset).read_bytes()).hexdigest(),
        "split": args.split,
        "n_preguntas": len(filas),
        "n_con_evidencia": con_gold,
        "n_sin_evidencia": len(filas) - con_gold,
        "k_principal": args.k,
        "ks": list(ks),
        "top_pedido": top,
        "configuracion": configuracion,
        "preguntas_con_filtro": sum(1 for f in filas if f["filtros"]),
        # Mediana: la primera pregunta carga los modelos y tarda mucho más
        "segundos_por_pregunta": round(statistics.median(f["segundos"] for f in filas), 3),
        "reformulacion": resumen_reformulacion(filas) if args.reformular else None,
        "config_recuperacion": config,
    }
    resultados = tabla_resultados(filas, ks)

    escribir_csv(salida / "resultados.csv", resultados, list(resultados[0]))
    escribir_csv(salida / "por_pregunta.csv", tabla_por_pregunta(filas, args.k), columnas_por_pregunta(args.k, args.reformular))
    (salida / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    total = resultados[0]
    print(f"\nMRR {formatear(total['MRR'])}   Hit@{args.k} {formatear(total[f'Hit@{args.k}'])}   "
          f"Recall@{args.k} {formatear(total[f'Recall@{args.k}'])}   "
          f"nDCG@{args.k} {formatear(total[f'nDCG@{args.k}'])}   "
          f"{meta['segundos_por_pregunta']} s/pregunta (mediana)")
    print(f"Resultados en {salida}/")


if __name__ == "__main__":
    main()