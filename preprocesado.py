import subprocess
import sys


def ejecutar(comando: list[str]) -> None:
    """Ejecuta un comando del sistema y detiene el script si falla."""
    print(f"\n> Ejecutando: {' '.join(comando)}")
    resultado = subprocess.run(comando)
    if resultado.returncode != 0:
        print(f"\n[ERROR] El comando falló con el código de salida {resultado.returncode}")
        sys.exit(resultado.returncode)


def main() -> None:
    # 1. Extrayendo texto crudo de los PDFs
    print("\n--- Paso 1: Extrayendo texto crudo de los PDFs ---")
    ejecutar(["uv", "run", "python", "-m", "ingesta.extraer"])

    # 2. Limpiando y segmentando el texto en unidades lógicas
    print("\n--- Paso 2: Limpiando y segmentando ---")
    ejecutar(["uv", "run", "python", "-m", "ingesta.procesar", "--config", "src/config/ingesta.toml"])

    # 3. Troceando las unidades en chunks optimizados
    print("\n--- Paso 3: Troceando en chunks ---")
    ejecutar(["uv", "run", "python", "-m", "chunking.trocear", "--config", "src/config/chunking.toml"])

    # 4.1. Generando el índice léxico BM25
    print("\n--- Paso 4.1: Generando índice BM25 ---")
    ejecutar(["uv", "run", "python", "src/embeddings/embeber_bm25.py", "--config", "src/config/recuperacion.toml"])

    # 4.2. Generando los embeddings semánticos densos
    print("\n--- Paso 4.2: Generando embeddings densos ---")
    ejecutar(["uv", "run", "python", "src/embeddings/embeber_denso.py", "--config", "src/config/recuperacion.toml"])

    print("Pipeline completado!!!!")



if __name__ == "__main__":
    main()