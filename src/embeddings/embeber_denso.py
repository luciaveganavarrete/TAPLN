"""Embeddings densos (semánticos) de los chunks: un índice por `source` (book, script).

QUÉ HACE
    Convierte el texto de cada chunk en un vector con un modelo de sentence-transformers.
    Dos textos con significado parecido quedan cerca en el espacio vectorial aunque no
    compartan palabras ("scar" vs "mark on his forehead"). Es lo que BM25 no puede hacer;
    BM25, en cambio, acierta con nombres propios y términos raros. Por eso se usan juntos.

POR QUÉ UN ÍNDICE POR SOURCE
    Mismo motivo que en BM25: el libro y el guion se rankean por separado y se fusionan
    después con RRF en buscar.py. Cada source tiene su matriz y su lista de chunk_ids.

SALIDAS (datos/embeddings/, una pareja por source)
    <source>_densos.npy  : matriz float32 (n_chunks x dim), filas normalizadas (L2)
    <source>_densos.json : modelo, prefijos usados, dimension y chunk_ids
                           (chunk_ids[i] es el chunk de la fila i de la matriz)

CONFIGURACIÓN (embeddings.toml)
    [denso]
    modelo = "BAAI/bge-base-en-v1.5"
    batch_size = 32
    prefijo_consulta = "Represent this sentence for searching relevant passages: "
    prefijo_documento = ""          # opcional; e5 y nomic lo necesitan (ver abajo)

USO (desde la raíz del proyecto)
    python src/embeddings/embeber_denso.py --config src/config/embeddings.toml
    python src/embeddings/embeber_denso.py --source book

IMPORTANTE: si cambias de modelo (o de prefijo de documento), borra antes los
<source>_densos.* y regenera. Un .npy de un modelo con un .json de otro darían
resultados sin sentido sin lanzar ningún error.
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml  # noqa: E402
from embeber_bm25 import chunks_por_source, huella_chunks  # noqa: E402  (misma lectura y huella que BM25)


@dataclass(frozen=True)
class ParametrosDenso:
    """Configuración del modelo y los prefijos de una indexación densa."""

    nombre_modelo: str
    batch_size: int
    prefijo_consulta: str
    prefijo_documento: str

    @classmethod
    def desde_config(cls, config: dict) -> "ParametrosDenso":
        """Lee [denso] y falla si falta el modelo.

        El modelo NO tiene valor por defecto en el código. Antes lo tenía (mpnet) y el
        toml usaba otro (bge): un desajuste así provocó que se consultase con el prefijo
        de un modelo distinto al del índice. Mejor fallar con un mensaje claro.
        """
        parametros = config.get("denso", {})
        if "modelo" not in parametros:
            sys.exit("Falta [denso] modelo = ... en embeddings.toml")

        return cls(
            nombre_modelo=parametros["modelo"],
            batch_size=int(parametros.get("batch_size", 32)),
            prefijo_consulta=parametros.get("prefijo_consulta", ""),
            prefijo_documento=parametros.get("prefijo_documento", ""),
        )


class IndexadorDenso:
    """Genera las matrices densas de todas las fuentes solicitadas."""

    def __init__(self, config: dict, source: str | None = None):
        self.config = config
        self.fuentes = self._resolver_fuentes(source)
        self.parametros = ParametrosDenso.desde_config(config)
        self.carpeta_salida = Path(config["salidas"]["embeddings"])

    def ejecutar(self) -> None:
        """Carga el modelo una vez y escribe el índice de cada fuente."""
        print(f"Cargando modelo {self.parametros.nombre_modelo} ...")
        modelo = self._cargar_modelo()
        self.carpeta_salida.mkdir(parents=True, exist_ok=True)

        for fuente in self.fuentes:
            self._indexar_fuente(fuente, modelo)

    def _resolver_fuentes(self, source: str | None) -> list[str]:
        """Valida `source` y devuelve las fuentes que hay que indexar."""
        fuentes_disponibles = list(self.config["sources"])
        if not source:
            return fuentes_disponibles

        if source not in fuentes_disponibles:
            sys.exit(
                f"{source!r} no está en sources "
                f"(sources: {', '.join(fuentes_disponibles)})"
            )
        return [source]

    def _cargar_modelo(self):
        """Importa y carga SentenceTransformer de forma perezosa.

        La importación va aquí dentro para que importar este módulo (tests, buscar.py)
        no cargue torch.
        (Para nomic o gte-v1.5 haría falta trust_remote_code=True.)
        """
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(self.parametros.nombre_modelo)

    def _indexar_fuente(self, fuente: str, modelo) -> None:
        """Codifica y guarda los chunks de una única fuente."""
        chunks_fuente = chunks_por_source(self.config, fuente)
        if not chunks_fuente:
            print(f"{fuente}: sin chunks, se omite")
            return

        # Los ids definen qué fila es cada chunk: si se repiten, la búsqueda sería ambigua.
        chunk_ids = [chunk["chunk_id"] for chunk in chunks_fuente]
        if len(chunk_ids) != len(set(chunk_ids)):
            sys.exit(f"{fuente}: hay chunk_id repetidos")

        textos = [
            self.parametros.prefijo_documento + chunk["text"]
            for chunk in chunks_fuente
        ]
        self._avisar_si_hay_truncado(fuente, textos, modelo)

        # normalize_embeddings=True: vectores de norma 1. Opciones barajadas:
        #   a) Sin normalizar y dividir por la norma en cada búsqueda: más trabajo y
        #      fácil de olvidar en un lado.
        #   b) Normalizar aquí (la elegida): el coseno pasa a ser un producto escalar
        #      (matriz @ consulta), que es justo lo que hace buscar.py.
        matriz_densa = modelo.encode(
            textos,
            batch_size=self.parametros.batch_size,
            normalize_embeddings=True,
            show_progress_bar=True,
        ).astype(np.float32, copy=False)

        self._guardar_indice(fuente, matriz_densa, chunk_ids, huella_chunks(chunks_fuente))
        print(f"{fuente}: {matriz_densa.shape[0]} chunks x {matriz_densa.shape[1]} dim")

    def _avisar_si_hay_truncado(self, fuente: str, textos: list[str], modelo) -> None:
        """Avisa si algún texto supera el máximo de tokens del modelo.

        Cada modelo tiene un máximo (mpnet 384, bge 512) y lo que lo supera se corta
        EN SILENCIO, con lo que parte del chunk no contaría en su vector. Nuestras
        longitudes son una estimación (palabras x 1,5), así que se mide con el
        tokenizador real del modelo.
        """
        longitudes_tokens = [
            len(tokens) for tokens in modelo.tokenizer(textos)["input_ids"]
        ]
        chunks_truncados = sum(
            1 for longitud in longitudes_tokens if longitud > modelo.max_seq_length
        )

        if chunks_truncados:
            print(
                f"  AVISO {fuente}: {chunks_truncados} chunks superan "
                f"{modelo.max_seq_length} tokens "
                f"(máx. {max(longitudes_tokens)}) y se truncarán"
            )

    def _guardar_indice(
        self,
        fuente: str,
        matriz_densa: np.ndarray,
        chunk_ids: list[str],
        huella: str,
    ) -> None:
        """Escribe la matriz .npy y sus metadatos .json."""
        np.save(self.carpeta_salida / f"{fuente}_densos.npy", matriz_densa)

        metadatos = {
            "source": fuente,
            "modelo": self.parametros.nombre_modelo,
            "prefijo_consulta": self.parametros.prefijo_consulta,
            "prefijo_documento": self.parametros.prefijo_documento,
            "huella_chunks": huella,
            "dimension": int(matriz_densa.shape[1]),
            "n_chunks": int(matriz_densa.shape[0]),
            "chunk_ids": chunk_ids,
        }
        (self.carpeta_salida / f"{fuente}_densos.json").write_text(
            json.dumps(metadatos, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )


def embeber_denso(config: dict, source: str | None = None) -> None:
    """Punto de entrada compatible con el resto del proyecto."""
    IndexadorDenso(config, source).ejecutar()


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera los embeddings densos por source.")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--source", default=None, choices=["book", "script"])
    args = parser.parse_args()
    embeber_denso(cargar_toml(args.config), source=args.source)


if __name__ == "__main__":
    main()
