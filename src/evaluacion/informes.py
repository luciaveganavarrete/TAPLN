"""Lectura y escritura de las tablas de la evaluación: CSV y Markdown.

Solo da formato y escribe archivos: no calcula ninguna métrica (eso está en metricas.py)
ni busca nada. Lo usan evaluar_recuperacion.py, comparar.py y figuras.py.

    escribir_csv(), leer_csv()  cualquier tabla (lista de filas) a un CSV, y al revés
    tabla_md()                  cualquier tabla a Markdown (para la memoria)
    piezas_anadidas()           qué se añadió a la búsqueda base en una ejecución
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


def tabla_md(filas: list[dict], columnas: list[str], con_signo: tuple[str, ...] = ()) -> list[str]:
    """Tabla en Markdown. Los números se escriben con 3 decimales (con signo en `con_signo`)."""
    lineas = [
        "| " + " | ".join(columnas) + " |",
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