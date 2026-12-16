"""Pasos 1-4 seguidos, de los PDF a los índices: extraer, segmentar, trocear e indexar.

    uv run python preprocesado.py

Cada paso usa su configuración por defecto de src/config/ y se para en el primer error.
"""

import subprocess
import sys

PASOS = [
    ("Paso 1: extraer el texto de los PDF", ["-m", "ingesta.extraer"]),
    ("Paso 2: segmentar en unidades", ["-m", "ingesta.procesar"]),
    ("Paso 3: trocear en chunks", ["-m", "chunking.trocear"]),
    ("Paso 4.1: índice BM25", ["src/embeddings/embeber_bm25.py"]),
    ("Paso 4.2: embeddings densos", ["src/embeddings/embeber_denso.py"]),
]


def main():
    for nombre, argumentos in PASOS:
        comando = ["uv", "run", "python", *argumentos]
        print(f"\n--- {nombre} ---\n> {' '.join(comando)}", flush=True)
        codigo = subprocess.run(comando).returncode
        if codigo != 0:
            print(f"\n[ERROR] {nombre} ha fallado (código {codigo})")
            sys.exit(codigo)
    print("\nListo: datos procesados, chunks e índices actualizados.")


if __name__ == "__main__":
    main()
