"""Compara dos ejecuciones ya guardadas de evaluar_recuperacion.py, pregunta a pregunta.

No vuelve a buscar nada: lee por_pregunta.csv y meta.json de las dos carpetas. Para cada
métrica (MRR, Hit@k, Recall@k, cada ejecución con su propio k principal) da:
    diferencia   media de (nueva − base) por pregunta
    IC 95 %      intervalo de confianza de esa media (bootstrap, 10 000 remuestreos)
    mejoran / empeoran / empatan   número de preguntas
    p (signos)   prueba de los signos exacta (solo cuentan las preguntas que cambian).
                 Solo es un dato descriptivo: NO cuenta para el veredicto (ver abajo)
    veredicto    la regla de decisión aplicada (ver abajo)
en total y por tipo de pregunta. Solo cuentan las preguntas con evidencia.

USO (desde la raíz del proyecto)
    python src/evaluacion/comparar.py resultados/a1_hibrido resultados/a1_bm25

SALIDA (en la carpeta de la NUEVA, la segunda)
    comparacion_con_<base>.csv   la tabla (y en pantalla, las tres filas del total)

REGLA DE DECISIÓN (columna veredicto)
    mejora             el IC 95 % del bootstrap no incluye el 0 (los dos extremos > 0)
    empeora            el IC 95 % del bootstrap no incluye el 0 (los dos extremos < 0)
    no significativa   el IC 95 % incluye el 0: la diferencia puede ser ruido y se queda la
                       opción actual o la más sencilla
    no comparable      solo en el MRR, si las dos ejecuciones usan chunks de distinto tamaño:
                       el puesto depende de cuántos chunks hay (ahí se decide con Recall@k y Hit@k)
Se decide con las filas del total. Las de cada tipo tienen pocas preguntas y sirven para
explicar el resultado, no para decidir.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from evaluacion.informes import escribir_csv, leer_csv  # noqa: E402
from evaluacion.metricas import comparar_pareado, formatear  # noqa: E402

# Fijos para que la misma comparación dé siempre las mismas cifras.
REMUESTREOS = 10_000
SEMILLA = 0
COLUMNAS = ["grupo", "metrica", "n", "base", "nueva", "diferencia", "ic95_inf", "ic95_sup",
            "mejoran", "empeoran", "empatan", "p_signos", "veredicto"]


def cargar_ejecucion(carpeta: Path) -> tuple[dict, dict[str, dict]]:
    """meta.json y las preguntas con evidencia de por_pregunta.csv ({qid: fila})."""
    for nombre in ("meta.json", "por_pregunta.csv"):
        if not (carpeta / nombre).exists():
            sys.exit(f"{carpeta}: no tiene {nombre} (¿es una carpeta de evaluar_recuperacion.py?)")
    meta = json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
    meta["carpeta"] = str(carpeta)
    filas = {f["qid"]: f for f in leer_csv(carpeta / "por_pregunta.csv") if int(f["n_gold"]) > 0}
    return meta, filas


def valores(filas: dict[str, dict], qids: list[str], columna: str) -> list[float]:
    return [float(filas[q][columna]) for q in qids]


def veredicto(ic95: list[float] | None) -> str:
    """La regla de decisión: solo cuenta si el IC 95 % del bootstrap no incluye el 0."""
    if ic95 is None:
        return "no significativa"
    # El margen evita que un extremo que es 0 (p. ej. 4e-18 por redondeo) cuente como > 0.
    if ic95[0] > 1e-12:
        return "mejora"
    if ic95[1] < -1e-12:
        return "empeora"
    return "no significativa"


def comparar(meta_base: dict, base: dict[str, dict], meta_nueva: dict, nueva: dict[str, dict]) -> list[dict]:
    """Las filas de la comparación: total y por tipo, para MRR, Hit@k y Recall@k."""
    kb, kn = meta_base["k_principal"], meta_nueva["k_principal"]
    metricas = {  # nombre: (columna en la base, columna en la nueva)
        "MRR": ("RR", "RR"),
        "Hit@k": (f"Hit@{kb}", f"Hit@{kn}"),
        "Recall@k": (f"Recall@{kb}", f"Recall@{kn}"),
    }
    qids = sorted(nueva)
    grupos = [("total", qids)]
    for tipo in sorted({nueva[q]["type"] for q in qids}):
        grupos.append((f"tipo:{tipo}", [q for q in qids if nueva[q]["type"] == tipo]))
    # Con chunks de distinto tamaño, el puesto (y por tanto el MRR) no se puede comparar.
    mismos_chunks = meta_base["configuracion"]["chunks"] == meta_nueva["configuracion"]["chunks"]

    filas = []
    for grupo, qs in grupos:
        for nombre, (col_base, col_nueva) in metricas.items():
            d = comparar_pareado(valores(base, qs, col_base), valores(nueva, qs, col_nueva), REMUESTREOS, SEMILLA)
            filas.append({
                "grupo": grupo,
                "metrica": nombre,
                "n": d["n"],
                "base": d["media_base"],
                "nueva": d["media_brazo"],
                "diferencia": d["diferencia"],
                "ic95_inf": d["ic95"][0] if d["ic95"] else None,
                "ic95_sup": d["ic95"][1] if d["ic95"] else None,
                "mejoran": d["mejoran"],
                "empeoran": d["empeoran"],
                "empatan": d["empatan"],
                "p_signos": d["p_signos"],
                "veredicto": (
                    "no comparable" if nombre == "MRR" and not mismos_chunks
                    else veredicto(d["ic95"])
                ),
            })
    return filas


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara dos ejecuciones de evaluar_recuperacion.py.")
    parser.add_argument("base", help="Carpeta de la ejecución de referencia")
    parser.add_argument("nueva", help="Carpeta de la ejecución que se compara con la base")
    args = parser.parse_args()
    carpeta_base, carpeta_nueva = Path(args.base), Path(args.nueva)

    meta_base, base = cargar_ejecucion(carpeta_base)
    meta_nueva, nueva = cargar_ejecucion(carpeta_nueva)
    if set(base) != set(nueva):
        sys.exit(
            "Las dos ejecuciones no tienen las mismas preguntas con evidencia "
            f"({len(base)} y {len(nueva)}): ¿otro split u otro test set?"
        )
    if not nueva:
        sys.exit("No hay preguntas con evidencia que comparar.")
    if meta_base["testset_sha256"] != meta_nueva["testset_sha256"]:
        print("⚠️  Las dos ejecuciones no usaron el mismo test set (sha256 distinto).")

    filas = comparar(meta_base, base, meta_nueva, nueva)
    nombre = f"comparacion_con_{carpeta_base.resolve().name}"
    escribir_csv(carpeta_nueva / f"{nombre}.csv", filas, COLUMNAS)

    for f in filas[:3]:  # el total
        ic = "-" if f["ic95_inf"] is None else f"[{f['ic95_inf']:+.3f}, {f['ic95_sup']:+.3f}]"
        print(f"{f['metrica']:9} base {formatear(f['base'])}  nueva {formatear(f['nueva'])}  "
              f"diferencia {f['diferencia']:+.3f}  IC 95 % {ic}  "
              f"mejoran/empeoran {f['mejoran']}/{f['empeoran']}  -> {f['veredicto'].upper()}")
    print(f"Comparación en {carpeta_nueva / nombre}.csv")


if __name__ == "__main__":
    main()