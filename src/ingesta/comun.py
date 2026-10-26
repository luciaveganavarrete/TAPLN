"""Utilidades compartidas por la limpieza del libro y del guion."""

import json
import re
import sys
import tomllib
from pathlib import Path


def cargar_toml(ruta: str | Path) -> dict:
    with open(ruta, "rb") as f:
        return tomllib.load(f)


# Único sitio donde se construyen los nombres de archivo: (sección de [salidas], plantilla)
_ARCHIVOS = {
    "crudo": ("crudo", "{titulo}_{tipo}.pages.jsonl"),
    "unidades": ("procesado", "{titulo}_{tipo}.jsonl"),
    "texto": ("procesado", "{titulo}_{tipo}.txt"),
    "estadisticas": ("procesado", "{titulo}_estadisticas.json"),
    "informe": ("informes", "anomalias_{titulo}.md"),
}


def ruta(config: dict, clase: str, titulo: str, tipo: str | None = None) -> Path:
    """Ruta de un archivo de la ingesta, p. ej. ruta(config, "crudo", "hp1", "book")
    -> datos/crudo/hp1_book.pages.jsonl."""
    carpeta, plantilla = _ARCHIVOS[clase]
    return Path(config["salidas"][carpeta]) / plantilla.format(titulo=titulo, tipo=tipo)


def fuentes_por_titulo(config: dict, titulo: str | None = None) -> dict[str, dict[str, dict]]:
    """Agrupa las entradas [[fuente]] como {titulo: {tipo: fuente}}, en el orden del TOML.

    Con titulo, devuelve solo ese título (y falla si no existe en la configuración).
    """
    grupos: dict[str, dict[str, dict]] = {}
    for f in config["fuente"]:
        if titulo is None or f["titulo"] == titulo:
            if f["tipo"] in grupos.setdefault(f["titulo"], {}):
                sys.exit(f"Configuración: fuente repetida {f['titulo']}/{f['tipo']}")
            grupos[f["titulo"]][f["tipo"]] = f
    if not grupos:
        sys.exit(f"Configuración: no hay ninguna fuente con titulo = {titulo!r}")
    return grupos


def cargar_paginas(ruta: Path) -> list[dict]:
    with ruta.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f]


def numero_escena(escena: str) -> int:
    """Parte numérica del nº de escena original: '45' -> 45, '45A' -> 45."""
    return int(re.match(r"\d+", escena).group())


def id_parrafo(titulo: str, capitulo: int, parrafo: int) -> str:
    """Id estable de un párrafo del libro: hp1:book:ch03:p012."""
    return f"{titulo}:book:ch{capitulo:02d}:p{parrafo:03d}"


def id_escena(titulo: str, escena: str) -> str:
    """Id estable de una escena del guion: hp1:script:sc045 (o sc045A si la escena lleva letra)."""
    n = numero_escena(escena)
    return f"{titulo}:script:sc{n:03d}{escena[len(str(n)):]}"


def agrupar_lineas(palabras: list[dict], tolerancia: float = 3.0) -> list[dict]:
    """Agrupa palabras en líneas por su coordenada vertical.

    Devuelve [{top, x0, words}] ordenadas de arriba abajo y con las palabras de izquierda a derecha.
    """
    lineas: list[dict] = []
    for w in sorted(palabras, key=lambda w: (w["top"], w["x0"])):
        if lineas and abs(w["top"] - lineas[-1]["top"]) <= tolerancia:
            lineas[-1]["words"].append(w)
        else:
            lineas.append({"top": w["top"], "words": [w]})
    for l in lineas:
        l["words"].sort(key=lambda w: w["x0"])
        l["x0"] = l["words"][0]["x0"]
        l["text"] = " ".join(w["text"] for w in l["words"])
    return lineas


# Guion de compuesto partido a final de línea: "You-" + "Know-Who" -> "You-Know-Who".
# En este corpus todos los casos son compuestos reales (ver informe), así que se conserva el guion.
_GUION_FINAL = re.compile(r"[A-Za-z]-$")


def unir_lineas(lineas: list[str], registro: list | None = None) -> str:
    """Une líneas de un mismo bloque con espacios; si una acaba en guion de compuesto, sin espacio."""
    texto = ""
    for l in lineas:
        l = l.strip()
        if not texto:
            texto = l
        elif _GUION_FINAL.search(texto):
            if registro is not None:
                registro.append(texto[-20:] + "|" + l[:20])
            texto += l
        else:
            texto += " " + l
    return texto


def correcciones_de(fuente: dict) -> list[dict]:
    """Todas las entradas del diccionario de esta fuente (su título y su tipo), en cualquier estado."""
    ruta = Path(fuente["correcciones"])
    if not ruta.exists():
        return []
    entradas = cargar_toml(ruta).get("correccion", [])
    return [c for c in entradas if c["titulo"] == fuente["titulo"] and c["fuente"] == fuente["tipo"]]


def cargar_correcciones(fuente: dict) -> list[dict]:
    """Devuelve solo las correcciones aprobadas para esta fuente."""
    return [c for c in correcciones_de(fuente) if c.get("estado") == "aprobada"]


def patron_correccion(c: dict) -> re.Pattern:
    """Patrón de una corrección: el original literal, sin pegarse a otras letras
    ("eally" no debe tocar "really"). Con completo = true, solo si es todo el texto."""
    if c.get("completo"):
        return re.compile(r"^" + re.escape(c["original"]) + r"$")
    return re.compile(r"(?<!\w)" + re.escape(c["original"]) + r"(?!\w)")


def aplicar_correcciones(unidades: list[dict], correcciones: list[dict]) -> list[dict]:
    """Sustituye cada original aprobado y registra cuántas veces se aplicó.

    Si el nº de apariciones no coincide con el esperado, avisa en vez de fallar en silencio.
    """
    aplicadas = []
    for c in correcciones:
        patron, n = patron_correccion(c), 0
        for u in unidades:
            u["text"], k = patron.subn(lambda _: c["propuesta"], u["text"])
            if k:
                u.setdefault("meta", {}).setdefault("correcciones", []).append(c["id"])
                n += k
        if n != c.get("ocurrencias", n):
            print(f"AVISO: corrección {c['id']} aplicada {n} veces (esperadas {c['ocurrencias']})", file=sys.stderr)
        aplicadas.append({"id": c["id"], "veces": n})
    return aplicadas


def escribir_jsonl(ruta: Path, registros: list[dict]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8") as f:
        for r in registros:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
