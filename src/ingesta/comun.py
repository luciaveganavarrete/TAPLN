"""Utilidades específicas de la ingesta, compartidas por la limpieza del libro y del guion."""

import json
import re
from pathlib import Path

def cargar_paginas(ruta: Path) -> list[dict]:
    """Lee el JSONL que creó extraer.py y devuelve una lista 
    con un diccionario por página (page, width, height, text, words)"""
    with ruta.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f] # convierte cada línea de texto en diccionario

# IDENTIFICADORES ESTABLES

def numero_escena(escena: str) -> int:
    """Parte numérica del nº de escena original: '45' -> 45, '45A' -> 45."""
    return int(re.match(r"\d+", escena).group())


# A LO MEJOR HAY QUE AUMENTAR PARA QUE ADMITA MAS CIFRAS ! POR SI EN OTRO LIBRO HAY MAS PARRAFOS ?
# VALE NO, EL N DE PARRAFO SE REINICIA EN CADA CAPITULO, ASI QUE 3 CIFRAS SON SUFICIENTES
def id_parrafo(titulo: str, capitulo: int, parrafo: int) -> str:
    """Id estable de un párrafo del libro: hp1:book:ch03:p012."""
    return f"{titulo}:book:ch{capitulo:02d}:p{parrafo:03d}"


def id_escena(titulo: str, escena: str) -> str:
    """Id estable de una escena del guion: hp1:script:sc045 (o sc045A si la escena lleva letra)."""
    n = numero_escena(escena)
    # escena[len(str(n)):] es lo que sobra tras el número (la letra 'A'); si no hay, queda vacío
    return f"{titulo}:script:sc{n:03d}{escena[len(str(n)):]}"

# RECONSTRUCCIÓN DE TEXTO

def agrupar_lineas(palabras: list[dict], tolerancia: float = 3.0) -> list[dict]:
    """Agrupa palabras en líneas por su coordenada vertical.

    Devuelve [{top, x0, words}] ordenadas de arriba abajo y con las palabras de izquierda a derecha.
    """
    lineas: list[dict] = [] # líneas ya construidas
    # Ordena las palabras de arriba abajo y, a igual altura, de izquierda a derecha
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        # Si ya hay una línea y esta palabra está a ≤ tolerancia puntos de su altura, es de la misma línea
        if lineas and abs(w["top"] - lineas[-1]["top"]) <= tolerancia:
            lineas[-1]["words"].append(w) # se añade a la línea actual
        else:
            lineas.append({"top": w["top"], "words": [w]}) # si no, se abre una línea nueva
    for l in lineas: # completa cada línea con sus datos finales
        l["words"].sort(key=lambda w: w["x0"]) # ordena de izquierda a derecha
        l["x0"] = l["words"][0]["x0"] # sangría de la línea = x0 de su primera palabra
        l["text"] = " ".join(w["text"] for w in l["words"]) # texto de la línea: palabras con espacios
    return lineas


def unir_lineas(lineas: list[str]) -> str:
    """Une las líneas de un mismo bloque en un solo texto, separadas por un espacio."""
    return " ".join(l.strip() for l in lineas)
