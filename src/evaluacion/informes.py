"""Tablas de la evaluación (listas de dicts) a CSV y Markdown, y lectura de los CSV."""

import csv
from pathlib import Path

from evaluacion.metricas import formatear


def escribir_csv(ruta: Path, filas: list[dict], columnas: list[str]):
    """Escribe `filas` en un CSV con esas columnas y en ese orden. Los None quedan vacíos."""
    with open(ruta, "w", newline="", encoding="utf-8") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=columnas, extrasaction="ignore")
        escritor.writeheader()
        for fila in filas:
            escritor.writerow({c: ("" if fila.get(c) is None else fila[c]) for c in columnas})


def leer_csv(ruta: Path):
    """Filas de un CSV, con los valores como texto."""
    with open(ruta, newline="", encoding="utf-8") as archivo:
        return list(csv.DictReader(archivo))


def tabla_md(filas: list[dict], columnas: list[str], con_signo: tuple[str, ...] = ()):
    """Tabla en Markdown. Los números se escriben con 3 decimales (con signo en `con_signo`)."""
    lineas = ["| " + " | ".join(columnas) + " |", "|" + "---|" * len(columnas)]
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
