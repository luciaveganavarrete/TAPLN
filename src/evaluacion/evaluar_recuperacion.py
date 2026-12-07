"""Mide la BÚSQUEDA sobre el test set: ¿salen los pasajes correctos, y en qué puesto?

No genera respuestas y no usa el LLM (salvo para reformular la pregunta, con --reformular).
Cada pregunta pasa por BuscadorHibrido.buscar_pregunta(), la misma búsqueda que usa el
sistema al responder.

UNA EJECUCIÓN = UNA CONFIGURACIÓN, Y LAS PIEZAS SE AÑADEN
    Por defecto no se añade nada: solo la búsqueda del --modo elegido (el baseline). Cada
    pieza se añade con su opción (--filtros, --rerank, --reformular), sin mirar lo que diga
    el toml, para que cada ejecución sea exactamente lo que pone su comando. Este script no
    compara: para saber si una configuración es mejor que otra, se comparan dos ejecuciones
    ya guardadas con comparar.py.

EXPERIMENTOS (orden y criterios: claude/notas-experimentos.md del proyecto)
    A1  --modo bm25 | denso | hibrido
    A2  lo mejor de A1 con --config <toml de cada tamaño de chunk> --k 12 | 8 | 6
    A3  lo mejor de A2 + --filtros
    A4  lo mejor de A3 + --rerank --rerank-candidatos 30 --rerank-peso 1  (y peso 1000)
    A5  lo mejor de A4 + --reformular [--variante expandida]  (necesita Ollama o su caché)

MÉTRICAS (solo preguntas con evidencia; cada unidad se busca en el ranking de SU fuente)
    Hit@k     ¿aparece alguna unidad de evidencia entre los k primeros de su fuente?
    Recall@k  fracción de las unidades de evidencia que aparecen entre los k primeros
    MRR       1 / puesto de la primera unidad encontrada (0 si no aparece ninguna)
    k principal (--k, 8 por defecto) = chunks de cada fuente que recibe el LLM ([contexto]
    por_source de generacion.toml). Las cifras se dan en total, por fuente, por tipo de
    pregunta y, en las factuales, según cómo nombran la obra (q_variant: title, ordinal, none).

USO (desde la raíz del proyecto)
    python src/evaluacion/evaluar_recuperacion.py --modo hibrido --salida resultados/a1_hibrido
    python src/evaluacion/evaluar_recuperacion.py --modo hibrido --filtros --salida resultados/a3_filtros

SALIDA (en --salida)
    resumen.md          las tablas, para leer y pegar en el Diario
    resultados.csv      las cifras agregadas: total, por fuente, por tipo y por variante, para cada k
    por_pregunta.csv    una fila por pregunta: consulta, filtros, puestos de la evidencia y
                        RR, Hit@k y Recall@k con el k principal (lo que usa comparar.py)
    predictions.jsonl   lo mismo y además el ranking completo de cada fuente
    meta.json           qué se ejecutó: test set (y su sha256), split, k, configuración...
    config/recuperacion_usada.json   la configuración de búsqueda que se usó de verdad
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from busqueda.buscar import CANDIDATOS_POR_RANKING, MODOS, BuscadorHibrido  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from evaluacion.informes import escribir_csv, resumen_evaluacion  # noqa: E402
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
# Valores de k que se miden (más el de --k). Llegan hasta 20 para tener la curva de
# Recall@k, que sirve para elegir por_source.
KS = (1, 3, 5, 8, 12, 20)
FUENTES = ("book", "script")


# =============================================================================
# CONFIGURACIÓN DEL EXPERIMENTO
# =============================================================================

def config_del_experimento(args: argparse.Namespace) -> dict:
    """El toml con lo que dicen las opciones encima.

    Los interruptores (modo y el "activa" de filtros, rerank y reformulación) se ponen
    siempre desde las opciones: así config/recuperacion_usada.json dice exactamente lo que
    se ejecutó, aunque el toml diga otra cosa."""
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


def describir(args: argparse.Namespace, config: dict) -> dict:
    """Lo que distingue esta ejecución de otras (va a meta.json y a los resúmenes)."""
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


def ks_y_top(k: int, rerank: bool, rerank_candidatos: int) -> tuple[tuple[int, ...], int]:
    """Qué k se miden y cuántos resultados por fuente se piden a la búsqueda.

    Sin rerank, el orden no depende de cuántos se pidan: se piden tantos como el mayor k.
    Con rerank sí (puntúa max(top, candidatos) chunks): se pide lo mismo que pediría el
    sistema, max(k, candidatos), para que los k primeros sean exactamente los suyos; los k
    mayores que eso no se pueden medir."""
    ks = tuple(sorted(set(KS) | {k}))
    if not rerank:
        return ks, max(ks)
    top = max(k, rerank_candidatos)
    return tuple(x for x in ks if x <= top), top


# =============================================================================
# EVALUAR UNA PREGUNTA
# =============================================================================

def evaluar_pregunta(
    buscador: BuscadorHibrido,
    registro: dict,
    unidades_por_chunk: dict[str, set[str]],
    args: argparse.Namespace,
    top: int,
    ks: tuple[int, ...],
) -> dict:
    """Busca una pregunta como lo hace el sistema y mide dónde sale su evidencia."""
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
    }
    if not gold:
        return fila

    medida = evaluar_ranking(ranking, gold, unidades_por_chunk, ks)
    fila["puestos"] = medida["rango_unidad"]
    fila["rr"] = medida["rr"]
    fila["hit"] = {str(k): v for k, v in medida["hit"].items()}
    fila["recall"] = {str(k): v for k, v in medida["recall"].items()}

    # Las mismas medidas para cada fuente por separado (solo las fuentes con evidencia).
    fila["por_fuente"] = {}
    for fuente in FUENTES:
        gold_fuente = [u for u in gold if fuente_de_unidad(u) == fuente]
        if gold_fuente:
            m = evaluar_ranking(ranking, gold_fuente, unidades_por_chunk, ks)
            fila["por_fuente"][fuente] = {
                "rr": m["rr"],
                "hit": {str(k): v for k, v in m["hit"].items()},
                "recall": {str(k): v for k, v in m["recall"].items()},
            }
    return fila


# =============================================================================
# AGREGAR
# =============================================================================

def tabla_resultados(filas: list[dict], ks: tuple[int, ...]) -> list[dict]:
    """resultados.csv: una fila por grupo (total, cada fuente, cada tipo de pregunta y, en
    las factuales, cada forma de nombrar la obra)."""
    con_gold = [f for f in filas if f["n_gold"] > 0]
    grupos = [("total", con_gold)]
    for fuente in FUENTES:
        de_fuente = [f["por_fuente"][fuente] for f in con_gold if fuente in f["por_fuente"]]
        if de_fuente:
            grupos.append((f"fuente:{fuente}", de_fuente))
    for tipo in sorted({str(f["type"]) for f in con_gold}):
        grupos.append((f"tipo:{tipo}", [f for f in con_gold if str(f["type"]) == tipo]))
    for variante in sorted({f["variante"] for f in con_gold if f["variante"]}):
        grupos.append((f"variante:{variante}", [f for f in con_gold if f["variante"] == variante]))
    return [{"grupo": nombre, **agregar(grupo, ks)} for nombre, grupo in grupos]


def tabla_por_pregunta(filas: list[dict], k: int) -> list[dict]:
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
        if f["reformulacion"] is not None:
            fila["reformulada"] = f["reformulacion"]["reformulada"]
            fila["posible_fuga"] = f["posible_fuga"]
        tabla.append(fila)
    return tabla


def columnas_por_pregunta(k: int, reformular: bool) -> list[str]:
    columnas = ["qid", "type", "variante", "title", "question", "consulta", "filtros", "n_gold",
                "puestos_evidencia", "RR", f"Hit@{k}", f"Recall@{k}"]
    return columnas + (["reformulada", "posible_fuga"] if reformular else [])


def resumen_reformulacion(filas: list[dict]) -> dict:
    """Cuántas reformulaciones fallaron, cuántas no cambiaron nada y cuántas pudieron
    colar la respuesta (ver posible_fuga en metricas.py)."""
    usadas = [f for f in filas if f["reformulacion"]["usada"]]
    return {
        "preguntas": len(filas),
        "fallbacks": len(filas) - len(usadas),
        "sin_cambios": sum(1 for f in usadas if f["reformulacion"]["reformulada"].strip() == f["question"].strip()),
        "palabras_media": media([len(f["reformulacion"]["reformulada"].split()) for f in usadas]),
        "posible_fuga": sum(1 for f in filas if f["posible_fuga"]),
    }


# =============================================================================
# LÍNEA DE COMANDOS
# =============================================================================

def leer_opciones() -> argparse.Namespace:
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


def main() -> None:
    args = leer_opciones()
    config = config_del_experimento(args)
    ks, top = ks_y_top(args.k, args.rerank, int(config["rerank"]["candidatos"]))

    preguntas = leer_testset(Path(args.testset), args.split)
    if not preguntas:
        sys.exit(f"No hay preguntas con split = {args.split!r} en {args.testset}")
    salida = Path(args.salida)
    (salida / "config").mkdir(parents=True, exist_ok=True)

    buscador = BuscadorHibrido(config)
    unidades_por_chunk = unidades_de_chunks(config)
    configuracion = describir(args, config)
    print(f"{len(preguntas)} preguntas (split {args.split}); configuración: {configuracion}")

    filas = []
    with open(salida / "predictions.jsonl", "w", encoding="utf-8") as archivo:
        for i, registro in enumerate(preguntas, start=1):
            fila = evaluar_pregunta(buscador, registro, unidades_por_chunk, args, top, ks)
            filas.append(fila)
            archivo.write(json.dumps(fila, ensure_ascii=False) + "\n")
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
        "reformulacion": resumen_reformulacion(filas) if args.reformular else None,
    }
    resultados = tabla_resultados(filas, ks)

    escribir_csv(salida / "resultados.csv", resultados, list(resultados[0]))
    escribir_csv(salida / "por_pregunta.csv", tabla_por_pregunta(filas, args.k), columnas_por_pregunta(args.k, args.reformular))
    (salida / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "config" / "recuperacion_usada.json").write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    (salida / "resumen.md").write_text(resumen_evaluacion(meta, resultados, meta["reformulacion"]), encoding="utf-8")

    total = resultados[0]
    print(f"\nMRR {formatear(total['MRR'])}   Hit@{args.k} {formatear(total[f'Hit@{args.k}'])}   "
          f"Recall@{args.k} {formatear(total[f'Recall@{args.k}'])}")
    print(f"Resultados en {salida}/ (resumen.md para leerlos)")


if __name__ == "__main__":
    main()