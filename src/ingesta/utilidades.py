"""Utilidades de la ingesta: ids estables y paso de palabras del PDF a líneas de texto."""

import re

# Configuración de la ingesta (ruta relativa a la raíz del proyecto, desde donde se ejecuta)
CONFIG_INGESTA = "src/config/ingesta.toml"


# --- Identificadores estables ---------------------------------------------------------
# Empiezan por el título, así que no se repiten entre títulos y se puede filtrar por el
# principio del id. Capítulo con 2 cifras y escena con 3: un prefijo de capítulo nunca se
# confunde con uno de escena.

def numero_escena(escena: str):
    """Parte numérica del nº de escena: '45' -> 45, '45A' -> 45."""
    return int(re.match(r"\d+", escena).group())


def id_parrafo(titulo: str, capitulo: int, parrafo: int):
    """Id de un párrafo del libro: hp1:book:ch03:p012."""
    return f"{titulo}:book:ch{capitulo:02d}:p{parrafo:03d}"


def id_escena(titulo: str, escena: str):
    """Id de una escena del guion: hp1:script:sc045, o sc045A si la escena lleva letra."""
    n = numero_escena(escena)
    letra = escena[len(str(n)):]
    return f"{titulo}:script:sc{n:03d}{letra}"


# --- Reconstrucción del texto ---------------------------------------------------------

def agrupar_lineas(palabras: list[dict], tolerancia: float = 3.0):
    """Agrupa las palabras de una página en líneas.

    Dos palabras están en la misma línea si su `top` se diferencia en `tolerancia` puntos o
    menos. Devuelve [{top, x0, text, words}] de arriba abajo; `x0` es la sangría de la línea
    (el x0 de su primera palabra).
    """
    lineas: list[dict] = []
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if lineas and abs(w["top"] - lineas[-1]["top"]) <= tolerancia:
            lineas[-1]["words"].append(w)
        else:
            lineas.append({"top": w["top"], "words": [w]})
    for linea in lineas:
        linea["words"].sort(key=lambda w: w["x0"])
        linea["x0"] = linea["words"][0]["x0"]
        linea["text"] = " ".join(w["text"] for w in linea["words"])
    return lineas


def unir_lineas(lineas: list[str]):
    """Une las líneas de un párrafo o bloque en un solo texto, separadas por un espacio."""
    return " ".join(l.strip() for l in lineas)
