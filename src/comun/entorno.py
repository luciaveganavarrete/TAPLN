"""Carga de variables secretas (claves de API) desde el archivo `.env` de la raíz.

Python no lee `.env` por sí solo. Esta función, solo con la librería estándar, copia
cada `NOMBRE=valor` del archivo a `os.environ`.

REGLAS
    - Una variable ya definida en el entorno real manda sobre el `.env`.
    - Las líneas vacías, los comentarios (#) y los valores vacíos (`GEMINI_API_KEY=`,
      como en `.env.example`) se ignoran.
    - Un valor entre comillas simples o dobles se usa sin ellas; `export` al principio
      de la línea se tolera.
    - Si no existe `.env`, no hace nada: la variable puede venir del entorno.
"""

import os
from pathlib import Path

RAIZ_PROYECTO = Path(__file__).resolve().parents[2]  # src/comun/entorno.py -> raíz


def cargar_env(ruta: Path | None = None) -> None:
    """Lee `.env` (por defecto, el de la raíz del proyecto) y rellena os.environ."""
    ruta = ruta or RAIZ_PROYECTO / ".env"
    if not ruta.exists():
        return

    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip().removeprefix("export ").strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue

        nombre, valor = (parte.strip() for parte in linea.split("=", 1))
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]

        if nombre and valor:
            os.environ.setdefault(nombre, valor)
