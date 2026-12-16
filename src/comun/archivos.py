"""Configuración, rutas de los archivos de datos y lectura y escritura de JSONL."""

import json
import sys
import tomllib
from pathlib import Path

# Nombre de cada clase de archivo: (carpeta de [salidas] en el toml, plantilla del nombre).
# Es el único sitio donde se construyen.
_ARCHIVOS = {
    "crudo": ("crudo", "{titulo}_{tipo}.pages.jsonl"),
    "unidades": ("procesado", "{titulo}_{tipo}.jsonl"),
    "texto": ("procesado", "{titulo}_{tipo}.txt"),
    "estadisticas": ("procesado", "{titulo}_estadisticas.json"),
    "chunks": ("chunks", "{titulo}_chunks.jsonl"),  # libro y guion juntos
    "chunks_estadisticas": ("chunks", "{titulo}_chunks_estadisticas.json"),
}


def cargar_toml(ruta: str | Path):
    """Un TOML como diccionario."""
    with open(ruta, "rb") as f:
        return tomllib.load(f)


def ruta(config: dict, clase: str, titulo: str, tipo: str | None = None):
    """Ruta de un archivo de datos, p. ej. ruta(config, "crudo", "hp1", "book")
    -> datos/crudo/hp1_book.pages.jsonl. `tipo` no hace falta si la plantilla no lo usa."""
    carpeta, plantilla = _ARCHIVOS[clase]
    return Path(config["salidas"][carpeta]) / plantilla.format(titulo=titulo, tipo=tipo)


def fuentes_por_titulo(config: dict, titulo: str | None = None):
    """Las entradas [[fuente]] del toml como {titulo: {tipo: fuente}}, en su orden.
    Con `titulo`, solo ese; para si no existe o si una fuente está repetida."""
    grupos = {}
    for f in config["fuente"]:
        if titulo is None or f["titulo"] == titulo:
            if f["tipo"] in grupos.setdefault(f["titulo"], {}):
                sys.exit(f"Configuración: fuente repetida {f['titulo']}/{f['tipo']}")
            grupos[f["titulo"]][f["tipo"]] = f
    if not grupos:
        sys.exit(f"Configuración: no hay ninguna fuente con titulo = {titulo!r}")
    return grupos


def escribir_jsonl(ruta: Path, registros: list[dict]):
    """Un registro JSON por línea, con los caracteres no ASCII tal cual. Crea la carpeta."""
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def leer_jsonl(ruta: Path):
    """Lista de registros de un JSONL."""
    with ruta.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]
