"""Compara el baseline con la capa de reformulación sobre un test set (experimento E16).

PREGUNTA QUE RESPONDE
    ¿Buscar con la pregunta reescrita por un LLM encuentra más a menudo (y más arriba) los
    pasajes correctos que buscar con la pregunta tal cual? Y, opcionalmente, ¿mejora eso la
    respuesta final?

CÓMO LO HACE (cada pregunta pasa por todos los "brazos")
    base                     busca con la pregunta original (el sistema de siempre)
    <variante>-<combinar>    busca con la consulta reformulada (p. ej. conservadora-reemplazar)
    Los brazos comparten el mismo buscador, los mismos índices, las mismas preguntas y el
    mismo modelo. Lo ÚNICO que cambia es el texto de la consulta.

MÉTRICAS (todas automáticas y deterministas)
    Recuperación (siempre): Hit@k, Recall@k y MRR sobre las UNIDADES de evidencia del test
    set (gold_evidence), mirando el ranking de cada fuente (book/script) por separado,
    que es lo que ve el generador. Solo cuentan las preguntas con evidencia.
    Generación (--generar, necesita Ollama): F1 y recall de tokens contra la respuesta de
    referencia, si cita el pasaje correcto y cuántas veces se abstiene. Son indicadores
    gruesos: el juez del plan (D4-D6) es la medida buena de la respuesta.
    Comparación pareada: mismas preguntas en los dos brazos, así que se mira la diferencia
    por pregunta: media, intervalo de confianza al 95 % (bootstrap), cuántas mejoran,
    empeoran o empatan, y prueba de los signos.

FORMATO DEL TEST SET (contrato I5 de doc/plan.md): un JSON por línea con
    qid, question, type, split, reference_answer, gold_evidence
    gold_evidence: lista de ids de unidad ("hp1:book:ch06:p002", "hp1:script:sc057"); puede
    ser una lista de textos o de objetos con "unit_id". Sin evidencia (lista vacía) = pregunta
    sin respuesta en el corpus: no cuenta para recuperación y sirve para medir abstención.

USO (desde la raíz del proyecto)
    # 1) Solo recuperación, usando reformulaciones ya hechas (no necesita Ollama):
    python src/evaluacion/comparar_reformulacion.py --testset datos/testset/testset.jsonl \\
        --salida resultados/e16_conservadora --reformulaciones resultados/e16_conservadora/reformulaciones.jsonl

    # 2) Reformulando en el momento (necesita Ollama) y varias variantes a la vez:
    python src/evaluacion/comparar_reformulacion.py --testset ... --salida resultados/e16 \\
        --brazos conservadora-reemplazar,conservadora-concatenar,expandida-reemplazar

    # 3) Además, generar las respuestas con y sin reformulación (necesita Ollama):
    python src/evaluacion/comparar_reformulacion.py --testset ... --salida resultados/e16 --generar

    # Solo reformular (p. ej. en Colab con GPU) y comparar luego en local:
    python src/evaluacion/comparar_reformulacion.py --testset ... --salida resultados/e16 --solo-reformular

SALIDA (en --salida; contrato I6 de doc/plan.md)
    predictions.jsonl     una línea por pregunta y brazo: consulta, rangos de la evidencia,
                          (con --generar) la respuesta
    metrics.json          todas las cifras
    resumen.md            las tablas principales, para pegar en el Diario
    reformulaciones.jsonl lo que reescribió el LLM, pregunta a pregunta
    config/               copia de generacion.toml y embeddings.toml usados
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from comun.archivos import cargar_toml, escribir_jsonl, leer_jsonl  # noqa: E402
from evaluacion.metricas import (  # noqa: E402
    KS_POR_DEFECTO,
    comparar_pareado,
    evaluar_ranking,
    formatear,
    leer_testset,
    media,
    metricas_generacion,
    normalizar_tokens,
    unidades_de_chunks,
    unidades_gold,
)
from generacion.reformular import (  # noqa: E402
    FORMAS_COMBINAR,
    VARIANTES,
    Reformulacion,
    Reformulador,
    ReformuladorPrecalculado,
)
from generacion.responder import Respondedor  # noqa: E402

BRAZO_BASE = "base"
STOPWORDS_FUGA = {"what", "which", "who", "whom", "does", "that", "this", "with", "from", "have", "were", "they", "their", "there", "about", "when", "where", "into", "than", "then", "also"}


# =============================================================================
# FUGA DE LA RESPUESTA (propia de la reformulación)
# =============================================================================

def posible_fuga(pregunta: str, reformulada: str, referencia: str | None) -> bool:
    """Heurística: ¿la reformulación contiene palabras de la respuesta de referencia que la
    pregunta original no tenía? Indica que el LLM pudo "contestar" dentro de la consulta
    con su conocimiento de la saga; entonces la mejora de recuperación no es solo de forma.
    Solo mira palabras de 4+ letras. Es una pista, no una prueba."""
    if not referencia or not reformulada:
        return False
    en_pregunta = set(normalizar_tokens(pregunta))
    en_reformulada = set(normalizar_tokens(reformulada))
    palabras_respuesta = {
        t for t in normalizar_tokens(referencia)
        if len(t) >= 4 and t not in STOPWORDS_FUGA and t not in en_pregunta
    }
    return bool(palabras_respuesta & en_reformulada)


# =============================================================================
# BRAZOS Y REFORMULACIONES
# =============================================================================

def parsear_brazos(texto: str) -> list[tuple[str, str]]:
    """'conservadora-reemplazar,expandida-concatenar' -> [(variante, combinar), ...]"""
    brazos = []
    for parte in texto.split(","):
        parte = parte.strip()
        if not parte:
            continue
        variante, _, combinar = parte.partition("-")
        combinar = combinar or "reemplazar"
        if variante not in VARIANTES or combinar not in FORMAS_COMBINAR:
            sys.exit(f"Brazo no válido {parte!r}: usa <{'|'.join(VARIANTES)}>-<{'|'.join(FORMAS_COMBINAR)}>")
        if (variante, combinar) not in brazos:
            brazos.append((variante, combinar))
    if not brazos:
        sys.exit("--brazos está vacío")
    return brazos


def nombre_brazo(variante: str, combinar: str) -> str:
    return f"{variante}-{combinar}"


def config_del_brazo(config: dict, variante: str, combinar: str) -> dict:
    """generacion.toml con [reformulacion] variante y combinar cambiados (sin tocar el original)."""
    return {**config, "reformulacion": {**config.get("reformulacion", {}), "variante": variante, "combinar": combinar}}


def leer_reformulaciones(ruta: Path | None) -> dict[tuple[str, str], Reformulacion]:
    """{(brazo, pregunta): Reformulacion} desde un reformulaciones.jsonl anterior."""
    if ruta is None or not ruta.exists():
        return {}
    campos = Reformulacion.__dataclass_fields__
    guardadas = {}
    for registro in leer_jsonl(ruta):
        datos = {k: v for k, v in registro.items() if k in campos}
        guardadas[(registro["brazo"], registro["question"])] = Reformulacion(**datos)
    return guardadas


def obtener_reformulaciones(
    preguntas: list[dict],
    brazos: list[tuple[str, str]],
    config: dict,
    guardadas: dict[tuple[str, str], Reformulacion],
) -> dict[str, dict[str, Reformulacion]]:
    """{brazo: {pregunta: Reformulacion}}. Usa las guardadas y llama al LLM solo por las que faltan."""
    resultado: dict[str, dict[str, Reformulacion]] = {}
    for variante, combinar in brazos:
        brazo = nombre_brazo(variante, combinar)
        reformulador = None  # se crea la primera vez que hace falta (así sin LLM no se exige Ollama)
        resultado[brazo] = {}
        for i, registro in enumerate(preguntas, start=1):
            pregunta = registro["question"]
            if (brazo, pregunta) in guardadas:
                resultado[brazo][pregunta] = guardadas[(brazo, pregunta)]
                continue
            if reformulador is None:
                reformulador = Reformulador(config_del_brazo(config, variante, combinar))
            resultado[brazo][pregunta] = reformulador.reformular(pregunta)
            print(f"  [{brazo}] {i}/{len(preguntas)} reformuladas", end="\r", file=sys.stderr)
        print(file=sys.stderr)
    return resultado


def guardar_reformulaciones(
    ruta: Path, preguntas: list[dict], reformuladas: dict[str, dict[str, Reformulacion]]
) -> None:
    """Escribe el reformulaciones.jsonl (se puede reutilizar con --reformulaciones)."""
    registros = []
    for brazo, por_pregunta in reformuladas.items():
        for registro in preguntas:
            r = por_pregunta[registro["question"]]
            registros.append({"brazo": brazo, "qid": registro["qid"], "question": registro["question"], **r.__dict__})
    escribir_jsonl(ruta, registros)


# =============================================================================
# EJECUCIÓN
# =============================================================================

def recuperar(
    respondedor: Respondedor, pregunta: str, consulta: str, kmax: int, modo: str
) -> tuple[dict[str, list[str]], tuple[str, ...], str]:
    """Los rankings de libro y guion (ids de chunk) para una pregunta, con la misma búsqueda
    que usa el sistema al responder: mismos ajustes (rerank, source) y mismos filtros, que se
    leen en la pregunta original. `consulta` es el texto con el que se busca (la pregunta o su
    reformulación). Devuelve (rankings, filtros aplicados, consulta con la que se buscó)."""
    bloques, prefijos, consulta_usada = respondedor.buscador.buscar_pregunta(
        pregunta, consulta, top=kmax, source="ambos", modo=modo, rerank=respondedor.rerank
    )
    rankings = {fuente: [r["chunk_id"] for r in bloques.get(fuente, [])] for fuente in ("book", "script")}
    return rankings, prefijos, consulta_usada


def construir_metricas(
    filas: list[dict], brazos: list[str], ks: tuple[int, ...], k_principal: int, args: argparse.Namespace
) -> dict:
    """Agrega las filas por pregunta y brazo en las cifras finales."""
    por_brazo = {b: {f["qid"]: f for f in filas if f["brazo"] == b} for b in [BRAZO_BASE] + brazos}
    con_gold = [q for q, f in por_brazo[BRAZO_BASE].items() if f["n_gold"] > 0]

    def serie(brazo: str, extractor, qids: list[str]) -> list[float]:
        return [extractor(por_brazo[brazo][q]) for q in qids]

    extractores = {
        "MRR": lambda f: f["rr"],
        **{f"Hit@{k}": (lambda f, k=k: f["hit"][k]) for k in ks},
        **{f"Recall@{k}": (lambda f, k=k: f["recall"][k]) for k in ks},
    }

    def tabla(qids: list[str]) -> dict:
        return {b: {m: media(serie(b, e, qids)) for m, e in extractores.items()} for b in [BRAZO_BASE] + brazos}

    metricas: dict = {
        "meta": {
            "fecha_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "testset": str(args.testset),
            "testset_sha256": hashlib.sha256(Path(args.testset).read_bytes()).hexdigest(),
            "split": args.split,
            "n_preguntas": len(por_brazo[BRAZO_BASE]),
            "n_con_evidencia": len(con_gold),
            "n_sin_evidencia": len(por_brazo[BRAZO_BASE]) - len(con_gold),
            "modo_buscador": args.modo,
            "k_principal": k_principal,
            "remuestreos_bootstrap": args.remuestreos,
            "semilla": args.semilla,
        },
        "recuperacion": tabla(con_gold),
        "comparacion": {},
        "por_tipo": {},
        "reformulacion": {},
    }

    tipos = sorted({por_brazo[BRAZO_BASE][q]["type"] for q in con_gold})
    for tipo in tipos:
        qids = [q for q in con_gold if por_brazo[BRAZO_BASE][q]["type"] == tipo]
        metricas["por_tipo"][tipo] = {"n": len(qids), **tabla(qids)}

    for brazo in brazos:
        metricas["comparacion"][brazo] = {
            metrica: comparar_pareado(
                serie(BRAZO_BASE, extractores[metrica], con_gold),
                serie(brazo, extractores[metrica], con_gold),
                args.remuestreos,
                args.semilla,
            )
            for metrica in ("MRR", f"Hit@{k_principal}", f"Recall@{k_principal}")
        }
        filas_brazo = list(por_brazo[brazo].values())
        metricas["reformulacion"][brazo] = {
            "n": len(filas_brazo),
            "fallbacks": sum(1 for f in filas_brazo if not f["rewrite"]["usada"]),
            "palabras_media": media([len(f["rewrite"]["reformulada"].split()) for f in filas_brazo if f["rewrite"]["usada"]]),
            "sin_cambios": sum(1 for f in filas_brazo if f["rewrite"]["usada"] and f["rewrite"]["reformulada"].strip() == f["question"].strip()),
            "posible_fuga": sum(1 for f in filas_brazo if f.get("posible_fuga")),
        }

    if args.generar:
        metricas["generacion"] = construir_metricas_generacion(por_brazo, brazos, args)
    return metricas


def construir_metricas_generacion(por_brazo: dict, brazos: list[str], args: argparse.Namespace) -> dict:
    """Agrega las métricas de respuesta (solo si se usó --generar)."""
    todas = list(por_brazo[BRAZO_BASE])
    con_gold = [q for q in todas if por_brazo[BRAZO_BASE][q]["n_gold"] > 0]
    sin_gold = [q for q in todas if por_brazo[BRAZO_BASE][q]["n_gold"] == 0]
    con_referencia = [q for q in con_gold if por_brazo[BRAZO_BASE][q]["generacion"]["f1"] is not None]

    def g(brazo: str, q: str) -> dict:
        return por_brazo[brazo][q]["generacion"]

    resultado: dict = {}
    for brazo in [BRAZO_BASE] + brazos:
        resultado[brazo] = {
            "f1": media([g(brazo, q)["f1"] for q in con_referencia]),
            "token_recall": media([g(brazo, q)["token_recall"] for q in con_referencia]),
            "cita_evidencia": media([g(brazo, q)["cita_evidencia"] for q in con_gold]),
            "abstencion_con_respuesta": media([int(g(brazo, q)["abstained"]) for q in con_gold]),
            "abstencion_sin_respuesta": media([int(g(brazo, q)["abstained"]) for q in sin_gold]),
            "n_con_evidencia": len(con_gold),
            "n_con_referencia": len(con_referencia),
            "n_sin_evidencia": len(sin_gold),
        }
    resultado["comparacion"] = {
        brazo: {
            "f1": comparar_pareado([g(BRAZO_BASE, q)["f1"] for q in con_referencia], [g(brazo, q)["f1"] for q in con_referencia], args.remuestreos, args.semilla),
            "token_recall": comparar_pareado([g(BRAZO_BASE, q)["token_recall"] for q in con_referencia], [g(brazo, q)["token_recall"] for q in con_referencia], args.remuestreos, args.semilla),
        }
        for brazo in brazos
    }
    return resultado


def escribir_resumen(ruta: Path, metricas: dict, brazos: list[str]) -> None:
    """resumen.md: las tablas principales, legibles y listas para el Diario."""
    meta = metricas["meta"]
    k = meta["k_principal"]
    lineas = [
        "# Reformulación de la pregunta: baseline frente a LLM",
        "",
        f"- Test set: `{meta['testset']}` (sha256 `{meta['testset_sha256'][:12]}…`), split `{meta['split']}`",
        f"- Preguntas: {meta['n_preguntas']} ({meta['n_con_evidencia']} con evidencia para medir recuperación, {meta['n_sin_evidencia']} sin respuesta en el corpus)",
        f"- Buscador: `{meta['modo_buscador']}`. Métrica principal: k = {k} (lo que recibe el generador de cada fuente)",
        "",
        "## Recuperación (media sobre las preguntas con evidencia)",
        "",
    ]
    columnas = [m for m in next(iter(metricas["recuperacion"].values())) ]
    lineas += ["| Brazo | " + " | ".join(columnas) + " |", "|---|" + "---|" * len(columnas)]
    for brazo, valores in metricas["recuperacion"].items():
        lineas.append(f"| {brazo} | " + " | ".join(formatear(valores[c]) for c in columnas) + " |")

    lineas += ["", f"## Diferencia con el baseline (pareada; IC 95 % por bootstrap)", ""]
    lineas += ["| Brazo | Métrica | Base | Brazo | Diferencia | IC 95 % | Mejoran / empeoran / empatan | p (signos) |", "|---|---|---|---|---|---|---|---|"]
    for brazo in brazos:
        for metrica, c in metricas["comparacion"][brazo].items():
            ic = f"[{c['ic95'][0]:+.3f}, {c['ic95'][1]:+.3f}]" if c["ic95"] else "-"
            lineas.append(
                f"| {brazo} | {metrica} | {formatear(c['media_base'])} | {formatear(c['media_brazo'])} | "
                f"{'-' if c['diferencia'] is None else format(c['diferencia'], '+.3f')} | {ic} | {c['mejoran']} / {c['empeoran']} / {c['empatan']} | {formatear(c['p_signos'])} |"
            )

    lineas += ["", "## Qué hizo el reformulador", "", "| Brazo | Preguntas | Fallbacks | Sin cambios | Palabras (media) | Posible fuga de la respuesta |", "|---|---|---|---|---|---|"]
    for brazo, r in metricas["reformulacion"].items():
        lineas.append(f"| {brazo} | {r['n']} | {r['fallbacks']} | {r['sin_cambios']} | {formatear(r['palabras_media'], 1)} | {r['posible_fuga']} |")

    if metricas["por_tipo"]:
        lineas += ["", f"## Por tipo de pregunta (Recall@{k})", "", "| Tipo | n | " + " | ".join(["base"] + brazos) + " |", "|---|---|" + "---|" * (1 + len(brazos))]
        for tipo, datos in metricas["por_tipo"].items():
            celdas = [formatear(datos[b][f"Recall@{k}"]) for b in ["base"] + brazos]
            lineas.append(f"| {tipo} | {datos['n']} | " + " | ".join(celdas) + " |")

    if "generacion" in metricas:
        gen = metricas["generacion"]
        lineas += ["", "## Respuesta (indicadores gruesos; el juez del plan es la medida buena)", "", "| Brazo | F1 tokens | Recall tokens | Cita la evidencia | Se abstiene (con respuesta) | Se abstiene (sin respuesta) |", "|---|---|---|---|---|---|"]
        for brazo in [BRAZO_BASE] + brazos:
            v = gen[brazo]
            lineas.append(f"| {brazo} | {formatear(v['f1'])} | {formatear(v['token_recall'])} | {formatear(v['cita_evidencia'])} | {formatear(v['abstencion_con_respuesta'])} | {formatear(v['abstencion_sin_respuesta'])} |")
        base = gen[BRAZO_BASE]
        lineas.append("")
        lineas.append(f"n: {base['n_con_referencia']} con respuesta de referencia, {base['n_con_evidencia']} con evidencia, {base['n_sin_evidencia']} sin respuesta en el corpus.")

    lineas += ["", "> Lee las cifras con el tamaño de muestra delante: con 30 preguntas un intervalo de confianza de una proporción ronda los ±16 puntos (doc/plan.md, D1). Si el IC de la diferencia incluye el 0, no se puede afirmar que el reformulador ayude ni que perjudique."]
    ruta.write_text("\n".join(lineas) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara baseline y reformulación con LLM sobre un test set.")
    parser.add_argument("--testset", required=True, help="JSONL del test set (contrato I5)")
    parser.add_argument("--salida", required=True, help="Carpeta de resultados, p. ej. resultados/e16_conservadora")
    parser.add_argument("--split", default="dev", help="dev (por defecto), test o all")
    parser.add_argument("--confirmo-test", action="store_true", help="Necesario para usar el split test (una sola pasada, con la configuración ya congelada)")
    parser.add_argument("--config", default="src/config/generacion.toml")
    parser.add_argument("--brazos", default="conservadora-reemplazar", help="Lista <variante>-<combinar> separada por comas")
    parser.add_argument("--reformulaciones", default=None, help="reformulaciones.jsonl anterior: se reutiliza y no se llama al LLM para lo que ya esté")
    parser.add_argument("--solo-reformular", action="store_true", help="Solo genera reformulaciones.jsonl y termina")
    parser.add_argument("--generar", action="store_true", help="Además genera la respuesta de cada pregunta en cada brazo (necesita Ollama)")
    parser.add_argument("--modo", default="hibrido", choices=["hibrido", "bm25", "denso"], help="Buscador a evaluar (con --generar solo hibrido)")
    parser.add_argument("--ks", default=",".join(map(str, KS_POR_DEFECTO)), help="Valores de k, separados por comas")
    parser.add_argument("--remuestreos", type=int, default=10000, help="Remuestreos del bootstrap")
    parser.add_argument("--semilla", type=int, default=0)
    args = parser.parse_args()

    if args.split == "test" and not args.confirmo_test:
        sys.exit("El split test se usa UNA vez, con todo ya decidido con el dev. Si es el caso, añade --confirmo-test.")
    if args.generar and args.modo != "hibrido":
        sys.exit("--generar usa el buscador híbrido del sistema; quita --modo o usa --modo hibrido.")

    config = cargar_toml(args.config)
    config_embeddings = cargar_toml(config.get("contexto", {}).get("config_embeddings", "src/config/embeddings.toml"))
    brazos_def = parsear_brazos(args.brazos)
    brazos = [nombre_brazo(v, c) for v, c in brazos_def]
    ks = tuple(sorted({int(k) for k in args.ks.split(",")}))

    preguntas = leer_testset(Path(args.testset), args.split)
    if not preguntas:
        sys.exit(f"No hay preguntas con split = {args.split!r} en {args.testset}")
    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    print(f"{len(preguntas)} preguntas (split {args.split}); brazos: base, {', '.join(brazos)}")

    # 1) Reformulaciones: primero TODAS (así el LLM se carga una sola vez), después el resto.
    guardadas = leer_reformulaciones(Path(args.reformulaciones) if args.reformulaciones else None)
    reformuladas = obtener_reformulaciones(preguntas, brazos_def, config, guardadas)
    guardar_reformulaciones(salida / "reformulaciones.jsonl", preguntas, reformuladas)
    if args.solo_reformular:
        print(f"Reformulaciones guardadas en {salida / 'reformulaciones.jsonl'}")
        return

    # 2) Recuperación con cada brazo.
    respondedor = Respondedor(config, config_embeddings)
    unidades_por_chunk = unidades_de_chunks(config_embeddings)
    k_principal = respondedor.por_source
    kmax = max(max(ks), k_principal)
    ks_medidos = tuple(sorted(set(ks) | {k_principal}))

    filas: list[dict] = []
    for i, registro in enumerate(preguntas, start=1):
        pregunta, gold = registro["question"], unidades_gold(registro)
        for brazo in [BRAZO_BASE] + brazos:
            rewrite = reformuladas[brazo][pregunta] if brazo != BRAZO_BASE else None
            consulta = rewrite.consulta if rewrite else pregunta
            bloques, filtros, consulta = recuperar(respondedor, pregunta, consulta, kmax, args.modo)
            fila = {
                "qid": registro["qid"],
                "type": registro.get("type", "sin_tipo"),
                "question": pregunta,
                "brazo": brazo,
                "consulta": consulta,
                "filtros": list(filtros),
                "n_gold": len(gold),
                "gold": gold,
                "rewrite": rewrite.__dict__ if rewrite else None,
                "ranking": {fuente: ids[:k_principal] for fuente, ids in bloques.items()},
                "posible_fuga": bool(rewrite and posible_fuga(pregunta, rewrite.reformulada, registro.get("reference_answer"))),
            }
            if gold:
                fila.update(evaluar_ranking(bloques, gold, unidades_por_chunk, ks_medidos))
            else:  # sin evidencia: no cuenta para recuperación
                fila.update(rango_unidad={}, primer_rango=None, rr=0.0, hit={k: 0 for k in ks_medidos}, recall={k: 0.0 for k in ks_medidos})
            filas.append(fila)
        print(f"  recuperación {i}/{len(preguntas)}", end="\r", file=sys.stderr)
    print(file=sys.stderr)

    # 3) Generación (opcional): una pasada por brazo, para no cambiar de modelo a cada pregunta.
    if args.generar:
        por_pregunta = {r["question"]: r for r in preguntas}
        for brazo in [BRAZO_BASE] + brazos:
            if brazo == BRAZO_BASE:
                respondedor.reformulador = None
            else:
                respondedor.reformulador = ReformuladorPrecalculado(reformuladas[brazo])
            filas_brazo = [f for f in filas if f["brazo"] == brazo]
            for i, fila in enumerate(filas_brazo, start=1):
                resultado = respondedor.responder(fila["question"], reformular=(brazo != BRAZO_BASE))
                fila["generacion"] = metricas_generacion(resultado, por_pregunta[fila["question"]], unidades_por_chunk)
                print(f"  [{brazo}] respuestas {i}/{len(filas_brazo)}", end="\r", file=sys.stderr)
            print(file=sys.stderr)

    # 4) Cifras, resumen y copia de la configuración (para poder reproducirlo).
    metricas = construir_metricas(filas, brazos, ks_medidos, k_principal, args)
    escribir_jsonl(salida / "predictions.jsonl", filas)
    (salida / "metrics.json").write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")
    escribir_resumen(salida / "resumen.md", metricas, brazos)
    (salida / "config").mkdir(exist_ok=True)
    shutil.copy(args.config, salida / "config" / "generacion.toml")
    shutil.copy(config.get("contexto", {}).get("config_embeddings", "src/config/embeddings.toml"), salida / "config" / "embeddings.toml")
    print(f"Resultados en {salida}/ (empieza por resumen.md)")


if __name__ == "__main__":
    main()