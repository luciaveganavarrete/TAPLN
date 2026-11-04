"""Lectura de configuración, rutas y escritura de archivos, compartidas por ingesta y chunking."""

import json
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
    # chunking: libro y guion juntos en un solo archivo por título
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


def leer_jsonl(ruta: Path) -> list[dict]:
    """Lee un archivo JSONL (un registro JSON por línea) y devuelve la lista de diccionarios."""
    with ruta.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]
