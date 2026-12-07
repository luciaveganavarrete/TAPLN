"""Escritura de los resultados de la evaluación: CSV y resúmenes en Markdown.

Solo da formato y escribe archivos: no calcula ninguna métrica (eso está en metricas.py)
ni busca nada. Lo usan evaluar_recuperacion.py, comparar.py y figuras.py.

    escribir_csv(), leer_csv()  cualquier tabla (lista de filas) a un CSV, y al revés
    tabla_md()                  cualquier tabla a Markdown
    resumen_evaluacion()        el resumen.md de una ejecución de evaluar_recuperacion.py
    resumen_comparacion()       el .md de una comparación de comparar.py
"""

from __future__ import annotations

import csv
from pathlib import Path

from evaluacion.metricas import formatear


def escribir_csv(ruta: Path, filas: list[dict], columnas: list[str]) -> None:
    """Escribe `filas` en un CSV con esas columnas y en ese orden. Los None quedan vacíos."""
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, extrasaction="ignore")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: ("" if fila.get(c) is None else fila[c]) for c in columnas})


def leer_csv(ruta: Path) -> list[dict]:
    """Lee un CSV escrito con escribir_csv(). Los valores quedan como texto."""
    with open(ruta, newline="", encoding="utf-8") as archivo:
        return list(csv.DictReader(archivo))


def tabla_md(
    filas: list[dict], columnas: list[str], nombres: dict[str, str] | None = None, con_signo: tuple[str, ...] = ()
) -> list[str]:
    """Tabla en Markdown. Los números se escriben con 3 decimales (con signo en `con_signo`)."""
    nombres = nombres or {}
    lineas = [
        "| " + " | ".join(nombres.get(c, c) for c in columnas) + " |",
        "|" + "---|" * len(columnas),
    ]
    for fila in filas:
        celdas = []
        for c in columnas:
            valor = fila.get(c)
            if valor is None:
                celdas.append("-")
            elif isinstance(valor, float):
                celdas.append(f"{valor:+.3f}" if c in con_signo else formatear(valor))
            else:
                celdas.append(str(valor))
        lineas.append("| " + " | ".join(celdas) + " |")
    return lineas


def piezas_anadidas(conf: dict) -> str:
    """Lo que se ha añadido a la búsqueda base, p. ej. "filtros, rerank (peso 1.0, 30 candidatos)"."""
    piezas = []
    if conf["filtros"]:
        piezas.append("filtros")
    if conf["rerank"]:
        piezas.append(f"rerank ({conf['rerank']})")
    if conf["reformulacion"]:
        piezas.append(f"reformulación ({conf['reformulacion']})")
    return ", ".join(piezas) if piezas else "nada"


def describir_configuracion(conf: dict) -> str:
    """Una línea con lo que distingue una ejecución: modo y lo que se ha añadido."""
    return (
        f"modo `{conf['modo']}`, añadido: {piezas_anadidas(conf)}; "
        f"chunks de `{conf['chunks']}`, {conf['candidatos_por_ranking']} candidatos por ranking"
    )


def resumen_evaluacion(meta: dict, resultados: list[dict], reformulacion: dict | None) -> str:
    """resumen.md de una ejecución: qué se ejecutó y las tablas de resultados.csv."""
    k, ks = meta["k_principal"], meta["ks"]
    lineas = [
        "# Evaluación de la búsqueda",
        "",
        f"- Test set: `{meta['testset']}` (sha256 `{meta['testset_sha256'][:12]}…`), split `{meta['split']}`",
        f"- Preguntas: {meta['n_preguntas']} ({meta['n_con_evidencia']} con evidencia; "
        f"{meta['n_sin_evidencia']} sin respuesta en el corpus, que no cuentan aquí)",
        f"- Configuración: {describir_configuracion(meta['configuracion'])}",
        f"- k principal: **{k}** (chunks de cada fuente que recibe el LLM)",
        f"- Preguntas en las que se aplicó algún filtro: {meta['preguntas_con_filtro']}",
        "",
        "## Total y por fuente",
        "",
    ]
    columnas = ["grupo", "n", "MRR"] + [f"Hit@{x}" for x in ks] + [f"Recall@{x}" for x in ks]
    lineas += tabla_md([r for r in resultados if r["grupo"] == "total" or r["grupo"].startswith("fuente:")], columnas)
    lineas += ["", "## Por tipo de pregunta", ""]
    lineas += tabla_md(
        [r for r in resultados if r["grupo"].startswith("tipo:")],
        ["grupo", "n", "MRR", f"Hit@{k}", f"Recall@{k}"],
    )
    variantes = [r for r in resultados if r["grupo"].startswith("variante:")]
    if variantes:
        lineas += [
            "",
            "## Factuales según cómo nombran la obra",
            "",
            "`title`: con el título completo; `ordinal`: \"the first book\"...; `none`: sin nombrarla.",
            "",
        ]
        lineas += tabla_md(variantes, ["grupo", "n", "MRR", f"Hit@{k}", f"Recall@{k}"])
    if reformulacion:
        lineas += ["", "## Reformulación", ""]
        lineas += tabla_md(
            [reformulacion],
            ["preguntas", "fallbacks", "sin_cambios", "palabras_media", "posible_fuga"],
            {"fallbacks": "fallbacks (se buscó con la original)", "palabras_media": "palabras (media)",
             "posible_fuga": "posible fuga de la respuesta", "sin_cambios": "sin cambios"},
        )
    lineas += [
        "",
        "Las mismas cifras están en `resultados.csv`, y el detalle de cada pregunta en "
        "`por_pregunta.csv` y `predictions.jsonl`. Para saber si esta configuración es mejor "
        "que otra, compáralas con `comparar.py`.",
    ]
    return "\n".join(lineas) + "\n"


def resumen_comparacion(meta_base: dict, meta_nueva: dict, filas: list[dict], testset_distinto: bool) -> str:
    """Markdown de una comparación: qué se compara y la tabla de comparacion.csv."""
    lineas = [
        "# Comparación de dos ejecuciones",
        "",
        f"- **Base:** `{meta_base['carpeta']}`: {describir_configuracion(meta_base['configuracion'])}; k = {meta_base['k_principal']}",
        f"- **Nueva:** `{meta_nueva['carpeta']}`: {describir_configuracion(meta_nueva['configuracion'])}; k = {meta_nueva['k_principal']}",
        "- Diferencia = nueva − base, calculada pregunta a pregunta (solo preguntas con evidencia).",
        "",
    ]
    if testset_distinto:
        lineas += ["> ⚠️ Las dos ejecuciones no usaron el mismo test set (sha256 distinto).", ""]
    lineas += tabla_md(
        filas,
        ["grupo", "metrica", "n", "base", "nueva", "diferencia", "ic95_inf", "ic95_sup", "mejoran", "empeoran", "empatan", "p_signos"],
        {"ic95_inf": "IC 95 % inf.", "ic95_sup": "IC 95 % sup.", "p_signos": "p (signos)", "metrica": "métrica"},
        con_signo=("diferencia", "ic95_inf", "ic95_sup"),
    )
    lineas += [
        "",
        "Cómo leerlo: la nueva es mejor de verdad si el IC 95 % de la diferencia no incluye el 0 "
        "(los dos extremos positivos) y la prueba de los signos da p < 0,05. Si no, la diferencia "
        "puede ser ruido y se queda la opción más sencilla.",
    ]
    return "\n".join(lineas) + "\n"