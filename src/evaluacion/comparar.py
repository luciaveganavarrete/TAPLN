"""Compara dos ejecuciones ya guardadas de evaluar_recuperacion.py, pregunta a pregunta.

No vuelve a buscar nada: lee por_pregunta.csv y meta.json de las dos carpetas. Para cada
métrica (MRR, Hit@k, Recall@k, cada ejecución con su propio k principal) da:
    diferencia   media de (nueva − base) por pregunta
    IC 95 %      intervalo de confianza de esa media (bootstrap, 10 000 remuestreos)
    mejoran / empeoran / empatan   número de preguntas
    p (signos)   prueba de los signos exacta (solo cuentan las preguntas que cambian)
en total, por tipo de pregunta y, en las factuales, según cómo nombran la obra (variante).
Solo cuentan las preguntas con evidencia.

USO (desde la raíz del proyecto)
    python src/evaluacion/comparar.py resultados/a1_hibrido resultados/a1_bm25

SALIDA (en la carpeta de la NUEVA, la segunda)
    comparacion_con_<base>.csv   la tabla
    comparacion_con_<base>.md    la tabla en Markdown, con qué se compara y cómo leerla
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from evaluacion.informes import escribir_csv, leer_csv, resumen_comparacion  # noqa: E402
from evaluacion.metricas import comparar_pareado, formatear  # noqa: E402

# Fijos para que la misma comparación dé siempre las mismas cifras.
REMUESTREOS = 10_000
SEMILLA = 0
COLUMNAS = ["grupo", "metrica", "n", "base", "nueva", "diferencia", "ic95_inf", "ic95_sup",
            "mejoran", "empeoran", "empatan", "p_signos"]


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


def comparar(meta_base: dict, base: dict[str, dict], meta_nueva: dict, nueva: dict[str, dict]) -> list[dict]:
    """Las filas de la comparación: total, por tipo y por variante, para MRR, Hit@k y Recall@k."""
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
    # Ejecuciones anteriores a la columna "variante" no la tienen: entonces no hay estos grupos.
    for variante in sorted({nueva[q].get("variante") for q in qids if nueva[q].get("variante")}):
        grupos.append((f"variante:{variante}", [q for q in qids if nueva[q].get("variante") == variante]))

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
    testset_distinto = meta_base["testset_sha256"] != meta_nueva["testset_sha256"]
    if testset_distinto:
        print("⚠️  Las dos ejecuciones no usaron el mismo test set (sha256 distinto).")

    filas = comparar(meta_base, base, meta_nueva, nueva)
    nombre = f"comparacion_con_{carpeta_base.resolve().name}"
    escribir_csv(carpeta_nueva / f"{nombre}.csv", filas, COLUMNAS)
    (carpeta_nueva / f"{nombre}.md").write_text(
        resumen_comparacion(meta_base, meta_nueva, filas, testset_distinto), encoding="utf-8"
    )

    for f in filas[:3]:  # el total
        ic = "-" if f["ic95_inf"] is None else f"[{f['ic95_inf']:+.3f}, {f['ic95_sup']:+.3f}]"
        print(f"{f['metrica']:9} base {formatear(f['base'])}  nueva {formatear(f['nueva'])}  "
              f"diferencia {f['diferencia']:+.3f}  IC 95 % {ic}  "
              f"mejoran/empeoran {f['mejoran']}/{f['empeoran']}  p {formatear(f['p_signos'])}")
    print(f"Comparación en {carpeta_nueva / nombre}.md")


if __name__ == "__main__":
    main()