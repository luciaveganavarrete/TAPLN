"""Compara dos ejecuciones guardadas de evaluar_recuperacion.py, pregunta a pregunta.

Lee por_pregunta.csv y meta.json de las dos carpetas (no vuelve a buscar). Para MRR, Hit@k,
Recall@k y nDCG@k, en total y por tipo de pregunta: la media de cada una, la diferencia
(nueva − base) y cuántas preguntas mejoran, empeoran o empatan. Y el tiempo por pregunta.
Solo cuentan las preguntas con evidencia.

En dev no hay p ni IC: se decide con criterio (src/evaluacion/experimentos.md). Solo si las DOS
ejecuciones son de test se añaden el IC 95 % (bootstrap pareado) y la p (prueba de
aleatorización pareada, bilateral) con 10 000 repeticiones, y el veredicto (p < 0,05).

USO (desde la raíz del proyecto)
    python src/evaluacion/comparar.py resultados/a1_hibrido resultados/a1_bm25
Escribe comparacion_con_<base>.csv en la carpeta de la nueva.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from evaluacion.informes import escribir_csv, leer_csv  # noqa: E402
from evaluacion.metricas import bootstrap_ic, formatear, prueba_aleatorizacion  # noqa: E402

REPETICIONES = 10_000  # del bootstrap y de la prueba de aleatorización (solo en test)
SEMILLA = 0  # fija: la misma comparación da siempre las mismas cifras
COLUMNAS = ["grupo", "metrica", "n", "base", "nueva", "diferencia", "mejoran", "empeoran", "empatan"]
COLUMNAS_TEST = COLUMNAS + ["ic95_inf", "ic95_sup", "p", "veredicto"]


def cargar_ejecucion(carpeta: Path) -> tuple[dict, dict[str, dict]]:
    """meta.json y las preguntas con evidencia de por_pregunta.csv ({qid: fila})."""
    meta = json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
    filas = {f["qid"]: f for f in leer_csv(carpeta / "por_pregunta.csv") if int(f["n_gold"]) > 0}
    return meta, filas


def comparar(meta_base: dict, base: dict, meta_nueva: dict, nueva: dict, en_test: bool) -> list[dict]:
    """Una fila por grupo (total y cada tipo) y métrica."""
    kb, kn = meta_base["k_principal"], meta_nueva["k_principal"]
    metricas = {"MRR": ("RR", "RR")} | {
        f"{m}@k": (f"{m}@{kb}", f"{m}@{kn}") for m in ("Hit", "Recall", "nDCG")
    }
    qids = sorted(nueva)
    grupos = [("total", qids)] + [
        (f"tipo:{t}", [q for q in qids if nueva[q]["type"] == t]) for t in sorted({nueva[q]["type"] for q in qids})
    ]
    filas = []
    for grupo, qs in grupos:
        for nombre, (col_base, col_nueva) in metricas.items():
            a = [float(base[q][col_base]) for q in qs]
            b = [float(nueva[q][col_nueva]) for q in qs]
            difs = [y - x for x, y in zip(a, b)]
            fila = {
                "grupo": grupo, "metrica": nombre, "n": len(qs),
                "base": sum(a) / len(a), "nueva": sum(b) / len(b), "diferencia": sum(difs) / len(difs),
                "mejoran": sum(d > 1e-12 for d in difs), "empeoran": sum(d < -1e-12 for d in difs),
            }
            fila["empatan"] = len(qs) - fila["mejoran"] - fila["empeoran"]
            if en_test:
                fila["ic95_inf"], fila["ic95_sup"] = bootstrap_ic(difs, REPETICIONES, SEMILLA)
                fila["p"] = prueba_aleatorizacion(difs, REPETICIONES, SEMILLA)
                fila["veredicto"] = (
                    "no significativa" if fila["p"] >= 0.05 else "mejora" if fila["diferencia"] > 0 else "empeora"
                )
            filas.append(fila)
    return filas


def imprimir(filas: list[dict], meta_base: dict, meta_nueva: dict, en_test: bool) -> None:
    """En pantalla: el total, la diferencia por tipo (ahí se ven las regresiones) y el tiempo."""
    total = [f for f in filas if f["grupo"] == "total"]
    print(f"Total ({total[0]['n']} preguntas)")
    print(f"  {'':10}{'base':>7}{'nueva':>7}{'dif.':>8}   mejoran/empeoran/empatan")
    for f in total:
        balance = f"{f['mejoran']}/{f['empeoran']}/{f['empatan']}"
        linea = f"  {f['metrica']:10}{f['base']:>7.3f}{f['nueva']:>7.3f}{f['diferencia']:>+8.3f}   {balance:11}"
        if en_test:
            linea += (f"IC 95 % [{f['ic95_inf']:+.3f}, {f['ic95_sup']:+.3f}]  p {formatear(f['p'])}"
                      f"  -> {f['veredicto'].upper()}")
        print(linea)

    metricas = [f["metrica"] for f in total]
    print("\nPor tipo: diferencia (mejoran/empeoran)")
    print(f"  {'tipo':15}{'n':>4}" + "".join(f"{m:>16}" for m in metricas))
    for tipo in dict.fromkeys(f["grupo"] for f in filas if f["grupo"] != "total"):
        de_tipo = {f["metrica"]: f for f in filas if f["grupo"] == tipo}
        celdas = "".join(
            f"{de_tipo[m]['diferencia']:+.3f} ({de_tipo[m]['mejoran']}/{de_tipo[m]['empeoran']})".rjust(16) for m in metricas
        )
        print(f"  {tipo.removeprefix('tipo:'):15}{de_tipo['MRR']['n']:>4}{celdas}")

    print(f"\nTiempo de búsqueda por pregunta (mediana): base {meta_base['segundos_por_pregunta']} s, "
          f"nueva {meta_nueva['segundos_por_pregunta']} s")
    if meta_base["configuracion"]["chunks"] != meta_nueva["configuracion"]["chunks"]:
        print("Chunks de distinto tamaño: el MRR y el nDCG@k no se pueden comparar (solo Recall@k y Hit@k).")


def main() -> None:
    parser = argparse.ArgumentParser(description="Compara dos ejecuciones de evaluar_recuperacion.py.")
    parser.add_argument("base", help="Carpeta de la ejecución de referencia")
    parser.add_argument("nueva", help="Carpeta de la ejecución que se compara con la base")
    args = parser.parse_args()
    carpeta_base, carpeta_nueva = Path(args.base), Path(args.nueva)

    meta_base, base = cargar_ejecucion(carpeta_base)
    meta_nueva, nueva = cargar_ejecucion(carpeta_nueva)
    if set(base) != set(nueva):
        sys.exit(f"Las dos ejecuciones no tienen las mismas preguntas con evidencia ({len(base)} y {len(nueva)}).")
    if meta_base["testset_sha256"] != meta_nueva["testset_sha256"]:
        print("Las dos ejecuciones no usaron el mismo test set (sha256 distinto).")

    en_test = meta_base["split"] == meta_nueva["split"] == "test"
    filas = comparar(meta_base, base, meta_nueva, nueva, en_test)
    nombre = f"comparacion_con_{carpeta_base.resolve().name}.csv"
    escribir_csv(carpeta_nueva / nombre, filas, COLUMNAS_TEST if en_test else COLUMNAS)
    imprimir(filas, meta_base, meta_nueva, en_test)
    print(f"Comparación en {carpeta_nueva / nombre}")


if __name__ == "__main__":
    main()