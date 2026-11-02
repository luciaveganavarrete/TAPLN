"""Utilidades compartidas por la limpieza del libro y del guion."""

import json
import re
import sys
import tomllib
from pathlib import Path

# CONFIGURACIÓN Y RUTAS

def cargar_toml(ruta: str | Path) -> dict:
    """Lee un TOML y lo devuelve como diccionario de Python"""
    with open(ruta, "rb") as f:
        return tomllib.load(f)

# Único sitio donde se construyen los nombres de archivo (sección de [salidas], plantilla)
_ARCHIVOS = {
    # clase: (carpeta de [salidas] en ingesta.toml, plantilla del nombre)
    "crudo": ("crudo", "{titulo}_{tipo}.pages.jsonl"), # texto crudo de extraer.py
    "unidades": ("procesado", "{titulo}_{tipo}.jsonl"),
    "texto": ("procesado", "{titulo}_{tipo}.txt"),
    "estadisticas": ("procesado", "{titulo}_estadisticas.json"), # recuentos para comprobar la segmentación
    # chunking (contrato I2): libro y guion juntos en un solo archivo por título
    "chunks": ("chunks", "{titulo}_chunks.jsonl"),
    "chunks_estadisticas": ("chunks", "{titulo}_chunks_estadisticas.json"),
}

# Si mañana quisieramos cambiar .pages.jsonl por otra cosa, lo cambiamos aquí y funciona en todo el proyecto
def ruta(config: dict, clase: str, titulo: str, tipo: str | None = None) -> Path:
    """Ruta de un archivo de la ingesta, p. ej. ruta(config, "crudo", "hp1", "book")
    -> datos/crudo/hp1_book.pages.jsonl."""
    carpeta, plantilla = _ARCHIVOS[clase] # busca carpeta y plantilla según la clase de archivo
    # Une la carpeta configurada con el nombre rellenado, si la plantilla no usa {tipo}, se ignora
    return Path(config["salidas"][carpeta]) / plantilla.format(titulo=titulo, tipo=tipo)

# Convierte la lista plana de [[fuente]] del TOML en un diccionario anidado
# {
#  "hp1": {
#     "book":   {... parámetros del libro ...},
#     "script": {... parámetros del guion ...},
#  }
#}

# Si pasas titulo="hp1", solo incluye ese título
def fuentes_por_titulo(config: dict, titulo: str | None = None) -> dict[str, dict[str, dict]]:
    """Agrupa las entradas [[fuente]] como {titulo: {tipo: fuente}}, en el orden del TOML.

    Con titulo, devuelve solo ese título (y falla si no existe en la configuración).
    """
    grupos: dict[str, dict[str, dict]] = {} # resultado: {titulo: {tipo: parámetros}}
    for f in config["fuente"]: # recorre cada bloque [[fuente]] del TOML
        if titulo is None or f["titulo"] == titulo: # sin filtro, o solo el título pedido
            # setdefault crea {} para el título la primera vez; si el tipo ya estaba, es un duplicado
            if f["tipo"] in grupos.setdefault(f["titulo"], {}):
                sys.exit(f"Configuración: fuente repetida {f['titulo']}/{f['tipo']}")
            grupos[f["titulo"]][f["tipo"]] = f # guarda los parámetros bajo título y tipo
    if not grupos: # nada coincidió con el título pedido
        sys.exit(f"Configuración: no hay ninguna fuente con titulo = {titulo!r}")
    return grupos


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


def escribir_jsonl(ruta: Path, registros: list[dict]) -> None:
    """Guarda una lista de diccionarios en formato JSONL: un registro JSON por línea.
    
    Se usa para escribir las unidades procesadas (párrafos del libro o escenas del guion)
    en datos/procesado/

    Args:
        ruta: archivo de salida, p. ej. datos/procesado/hp1_book.jsonl.
        registros: lista de diccionarios; cada uno se escribe en su propia línea.
    """
    ruta.parent.mkdir(parents=True, exist_ok=True) # crea la carpeta de salida si no existe
    with ruta.open("w", encoding="utf-8") as f:
        for r in registros:
            # ensure_ascii=False conserva los caracteres tal cual (’, “, tildes...) en vez de escaparlos
            f.write(json.dumps(r, ensure_ascii=False) + "\n")