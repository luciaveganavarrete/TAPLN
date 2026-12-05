"""Búsqueda híbrida: BM25 + embeddings densos, fusionados con Reciprocal Rank Fusion (RRF).

IDEA GENERAL
    Para una consulta se calculan hasta CUATRO rankings independientes, uno por índice:
        BM25 book, BM25 script, denso book, denso script
    y se fusionan en uno solo. Cada buscador tiene un punto fuerte distinto:
        - BM25 acierta con nombres propios y términos raros ("Quirrell", "forehead").
        - El denso acierta con sinónimos y paráfrasis ("mark on his head" ~ "scar").
    Juntos cubren los fallos del otro.

POR QUÉ RRF Y NO SUMAR PUNTUACIONES
    Las puntuaciones de BM25 (0 a ~20, sin tope) y del coseno (-1 a 1) no son
    comparables. Opciones barajadas:
      a) Sumar puntuaciones normalizadas (min-max) con un peso: hay que ajustar el
         peso y la normalización depende de los valores extremos de cada consulta.
      b) RRF (la elegida): solo usa la POSICIÓN de cada chunk en cada ranking,
             puntuación(chunk) = suma sobre rankings de  1 / (k + posición)
         No tiene pesos que ajustar. k = 60 es el valor estándar: suaviza la ventaja
         del primer puesto sobre el segundo.
      c) RRF ponderado (un peso por ranking, p. ej. más al denso): queda como
         experimento, para ajustarlo con el test set y no a ojo.
    Un chunk alto en varios rankings sube; uno que solo destaca en uno queda más abajo.

SALIDA
    buscar() devuelve {bloque: [resultado, ...]}:
        "book" y "script": ranking de cada fuente por separado (útil para depurar y evaluar)
        "global": fusión de todos los rankings (el que se usará para responder)
    Si se pide una sola fuente, solo aparece su bloque.

Requiere haber ejecutado antes embeber_bm25.py y embeber_denso.py.

USO (desde la raíz del proyecto)
    python src/busqueda/buscar.py "What does Hagrid give Harry for his birthday?"
    python src/busqueda/buscar.py "the gamekeeper's gift" --modo denso
    python src/busqueda/buscar.py "Hagrid" --source book --top 5
    python src/busqueda/buscar.py "Dursleys" --prefijo hp1:book:ch01 --candidatos 50
    python src/busqueda/buscar.py "the gamekeeper's gift" --rerank
"""

from __future__ import annotations

import argparse
import heapq
import json
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent))

from comun.archivos import cargar_toml, leer_jsonl  # noqa: E402
from comun.chunks import chunks_por_source, huella_chunks  # noqa: E402
from busqueda.rerank import ordenar, puntuar  # noqa: E402
from embeddings.embeber_bm25 import (  # noqa: E402
    leer_vocabulario,
    similitud,
    tokenizar,
    vectorizar_consulta,
)


CANDIDATOS_POR_DEFECTO = 30
K_RRF_POR_DEFECTO = 60
MAX_CARACTERES_TROZO = 300
MODELO_RERANK_POR_DEFECTO = "cross-encoder/ms-marco-MiniLM-L6-v2"
RERANK_CANDIDATOS_POR_DEFECTO = 20

# Pesos por defecto de cada ranking dentro del RRF (todos iguales). Se usan cuando
# embeddings.toml no tiene [rrf.pesos]; lo que pongan allí sustituye a estos valores.
PESOS_RANKINGS: dict[tuple[str, str], float] = {
    ("book", "bm25"): 1.0,
    ("book", "denso"): 1.0,
    ("script", "bm25"): 1.0,
    ("script", "denso"): 1.0,
}

# Fin de frase aproximado: signo de cierre + espacio(s) antes de mayúscula, comilla o paréntesis.
PATRON_FIN_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[A-Z\"“'(])")


# =============================================================================
# LÓGICA PURA (sin lectura de archivos)
# =============================================================================

def k_rrf_de_config(config: dict) -> int:
    """`k` del RRF según [rrf] k del toml, o el valor por defecto si no está."""
    return int(config.get("rrf", {}).get("k", K_RRF_POR_DEFECTO))


def pesos_rrf_de_config(config: dict) -> dict[tuple[str, str], float]:
    """Pesos del RRF: los por defecto, con encima lo que diga [rrf.pesos.<source>] del toml.

    Sin validación: un nombre mal escrito en el toml se ignora y ese ranking pesa 1.0.
    """
    pesos = dict(PESOS_RANKINGS)
    for fuente, pesos_fuente in config.get("rrf", {}).get("pesos", {}).items():
        for tipo_ranking, valor in pesos_fuente.items():
            pesos[(fuente, tipo_ranking)] = float(valor)
    return pesos


def rrf(
    rankings: dict[tuple[str, str], list[str]],
    k: int = K_RRF_POR_DEFECTO,
    pesos: dict[tuple[str, str], float] | None = None,
) -> list[tuple[str, float]]:
    """Fusiona rankings con RRF ponderado.

    `rankings` es {(source, tipo): [chunk_id, ...]}, p. ej.
        {("book", "bm25"): [...], ("book", "denso"): [...], ...}
    `pesos` es {(source, tipo): peso}; si no se pasa, se usan PESOS_RANKINGS.

    Puntuación de un chunk:
        score_rrf(chunk) = Σ_r  peso(r) / (k + posición_r(chunk))
    """
    pesos = PESOS_RANKINGS if pesos is None else pesos
    puntos_por_chunk: dict[str, float] = {}

    for (fuente, tipo_ranking), ranking in rankings.items():
        if not ranking:
            continue

        peso_ranking = pesos.get((fuente, tipo_ranking), 1.0)
        if peso_ranking == 0.0:
            continue

        for posicion, chunk_id in enumerate(ranking, start=1):
            puntos_por_chunk[chunk_id] = (
                puntos_por_chunk.get(chunk_id, 0.0) + peso_ranking / (k + posicion)
            )

    return sorted(puntos_por_chunk.items(), key=lambda par: (-par[1], par[0]))


def ranking_bm25(
    consulta: str,
    posicion_termino: dict[str, int],
    registros_chunk: list[dict],
    limite: int,
    source: str,
) -> list[str]:
    """Devuelve los `limite` chunks con mayor puntuación BM25.

    Los chunks con puntuación 0 (ningún término de la consulta) se descartan:
    no son resultados, son relleno.
    """
    indices_consulta, pesos_consulta = vectorizar_consulta(consulta, posicion_termino, source)
    if not indices_consulta:
        return []

    pares_puntuados = (
        (
            similitud(indices_consulta, pesos_consulta, registro["idx"], registro["val"]),
            registro["chunk_id"],
        )
        for registro in registros_chunk
    )
    return [
        chunk_id
        for puntuacion, chunk_id in heapq.nlargest(limite, pares_puntuados)
        if puntuacion > 0
    ]


def ranking_denso(
    vector_consulta: np.ndarray,
    matriz_densa: np.ndarray,
    chunk_ids: list[str],
    limite: int,
) -> list[str]:
    """Devuelve los `limite` chunks más cercanos a la consulta.

    Con vectores normalizados, el coseno es un simple producto matriz x vector.
    """
    similitudes = matriz_densa @ vector_consulta
    indices_ordenados = np.argsort(-similitudes)[:limite]
    return [chunk_ids[indice] for indice in indices_ordenados]


def posicion_en_ranking(ranking: list[str], chunk_id: str) -> int | None:
    """Posición (desde 1) de un chunk en un ranking, o None si no aparece."""
    return ranking.index(chunk_id) + 1 if chunk_id in ranking else None


def comprobar_huella(source: str, huella_indice: str | None, huella_actual: str) -> None:
    """Para el programa si el índice no se generó con los chunks actuales."""
    if huella_indice is None:
        sys.exit(
            f"{source}: el índice no tiene huella de chunks (es anterior a esta "
            "comprobación): regéneralo con embeber_bm25.py y embeber_denso.py"
        )
    if huella_indice != huella_actual:
        sys.exit(
            f"{source}: los chunks han cambiado desde que se generó el índice: "
            "regenera con embeber_bm25.py y embeber_denso.py"
        )


def titulo_de_chunk(chunk_id: str) -> str:
    """Extrae el título del chunk_id: hp1:book:ch03:c004 -> hp1."""
    return chunk_id.split(":", 1)[0]


def trozo_relevante(
    texto: str,
    consulta: str,
    source: str,
    max_chars: int = MAX_CARACTERES_TROZO,
) -> str:
    """Devuelve solo la parte del chunk donde está la respuesta a la consulta.

    En vez de mostrar siempre el principio del chunk (que puede no tener nada que ver
    con la pregunta), se parte el texto en frases y se busca la ventana de frases
    consecutivas que más términos de la consulta cubre sin pasar de `max_chars`:
      a) Mostrar una sola frase. Descartada: la respuesta puede estar en la frase
         siguiente a la que contiene los términos de la consulta.
      b) La ventana elegida. Cubre varios términos a la vez y no corta frases a mitad.

    Si ningún término de la consulta aparece (p. ej. una paráfrasis que solo acierta el
    buscador denso), se muestra el principio del chunk.
    """
    terminos_consulta = set(tokenizar(consulta, source))
    frases = [frase for frase in PATRON_FIN_FRASE.split(texto) if frase.strip()]

    if not terminos_consulta or not frases:
        return texto[:max_chars].strip()

    coincidencias_por_frase = [
        len(terminos_consulta & set(tokenizar(frase, source))) for frase in frases
    ]

    mejor_inicio, mejor_fin = 0, 1
    mejores_coincidencias = coincidencias_por_frase[0]

    for inicio in range(len(frases)):
        for fin in range(inicio + 1, len(frases) + 1):
            if fin > inicio + 1 and len(" ".join(frases[inicio:fin])) > max_chars:
                break

            coincidencias_ventana = sum(coincidencias_por_frase[inicio:fin])
            es_mejor = (
                coincidencias_ventana > mejores_coincidencias
                or (
                    coincidencias_ventana == mejores_coincidencias
                    and (fin - inicio) < (mejor_fin - mejor_inicio)
                )
            )
            if es_mejor:
                mejor_inicio, mejor_fin = inicio, fin
                mejores_coincidencias = coincidencias_ventana

    if mejores_coincidencias == 0:
        return texto[:max_chars].strip()

    trozo = " ".join(frases[mejor_inicio:mejor_fin]).strip()
    if len(trozo) <= max_chars:
        return trozo

    # Una frase sola ya supera el tope: se recorta alrededor de la primera coincidencia.
    trozo_minusculas = trozo.lower()
    posicion_coincidencia = min(
        (
            trozo_minusculas.find(termino)
            for termino in terminos_consulta
            if termino in trozo_minusculas
        ),
        default=0,
    )
    inicio_recorte = max(0, posicion_coincidencia - max_chars // 3)
    return trozo[inicio_recorte:inicio_recorte + max_chars].strip()


# =============================================================================
# PARÁMETROS DEL RERANKER
# =============================================================================

@dataclass(frozen=True)
class ParametrosRerank:
    """Parámetros resueltos del cross-encoder para una búsqueda."""

    modelo: str
    candidatos: int
    batch_size: int
    max_length: int
    peso: float

    @classmethod
    def desde_config(
        cls,
        config: dict,
        *,
        modelo: str | None = None,
        candidatos: int | None = None,
        peso: float | None = None,
    ) -> "ParametrosRerank":
        """Combina la configuración y los overrides de la línea de comandos."""
        seccion = config.get("rerank", {})
        return cls(
            modelo=modelo or seccion.get("modelo", MODELO_RERANK_POR_DEFECTO),
            candidatos=int(
                candidatos
                if candidatos is not None
                else seccion.get("candidatos", RERANK_CANDIDATOS_POR_DEFECTO)
            ),
            batch_size=int(seccion.get("batch_size", 16)),
            max_length=int(seccion.get("max_length", 512)),
            peso=float(peso if peso is not None else seccion.get("peso", 0.05)),
        )


# =============================================================================
# ÍNDICES CARGADOS EN MEMORIA
# =============================================================================

@dataclass
class IndiceBM25:
    """Índice léxico de una única fuente (`book` o `script`)."""

    source: str
    posicion_termino: dict[str, int]
    registros_chunk: list[dict]

    @classmethod
    def cargar(cls, carpeta_embeddings: Path, source: str, huella_actual: str) -> "IndiceBM25":
        """Carga el vocabulario y los vectores BM25 de una fuente.

        `huella_actual` es la de los chunks de ahora mismo; si no coincide con la del
        índice, se aborta (ver comprobar_huella).
        """
        archivo_vocabulario = carpeta_embeddings / f"{source}_vocabulario.json"
        archivo_vectores = carpeta_embeddings / f"{source}_vectores.jsonl"

        if not (archivo_vocabulario.exists() and archivo_vectores.exists()):
            sys.exit(f"{source}: faltan índices BM25: ejecuta antes embeber_bm25.py")

        datos_vocabulario = leer_vocabulario(archivo_vocabulario)
        comprobar_huella(source, datos_vocabulario.get("huella_chunks"), huella_actual)

        vocabulario = datos_vocabulario["vocabulario"]
        return cls(
            source=source,
            posicion_termino={termino: indice for indice, termino in enumerate(vocabulario)},
            registros_chunk=leer_jsonl(archivo_vectores),
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]) -> list[str]:
        """Rankea los chunks de esta fuente; con `prefijos`, solo los cuyo id empieza por
        alguno de ellos (generacion/filtros.py). Con () no se filtra."""
        registros_filtrados = (
            self.registros_chunk
            if not prefijos
            else [
                registro
                for registro in self.registros_chunk
                if registro["chunk_id"].startswith(prefijos)
            ]
        )
        return ranking_bm25(
            consulta,
            self.posicion_termino,
            registros_filtrados,
            limite,
            self.source,
        )


@dataclass
class IndiceDenso:
    """Índice semántico de una única fuente (`book` o `script`)."""

    source: str
    matriz_densa: np.ndarray
    chunk_ids: list[str]
    modelo: str
    prefijo_consulta: str

    @classmethod
    def cargar(cls, carpeta_embeddings: Path, source: str, huella_actual: str) -> "IndiceDenso":
        """Carga la matriz densa y sus metadatos (aborta si los chunks han cambiado)."""
        archivo_matriz = carpeta_embeddings / f"{source}_densos.npy"
        archivo_metadatos = carpeta_embeddings / f"{source}_densos.json"

        if not (archivo_matriz.exists() and archivo_metadatos.exists()):
            sys.exit(f"{source}: faltan embeddings densos: ejecuta antes embeber_denso.py")

        metadatos = json.loads(archivo_metadatos.read_text(encoding="utf-8"))

        # El prefijo se lee del PROPIO índice, no del toml: así la consulta siempre usa
        # el modelo y el prefijo con los que se generó la matriz, aunque el toml cambie.
        if "prefijo_consulta" not in metadatos:
            sys.exit(f"{source}: el índice denso es antiguo: regenéralo con embeber_denso.py")

        comprobar_huella(source, metadatos.get("huella_chunks"), huella_actual)

        return cls(
            source=source,
            matriz_densa=np.load(archivo_matriz),
            chunk_ids=metadatos["chunk_ids"],
            modelo=metadatos["modelo"],
            prefijo_consulta=metadatos["prefijo_consulta"],
        )

    def rankear(self, consulta: str, limite: int, prefijos: tuple[str, ...]) -> list[str]:
        """Rankea los chunks de esta fuente; con `prefijos`, solo los cuyo id empieza por
        alguno de ellos (generacion/filtros.py). Con () no se filtra."""
        vector_consulta = _vector_consulta_cacheado(
            self.modelo,
            self.prefijo_consulta,
            consulta,
        )

        if not prefijos:
            return ranking_denso(vector_consulta, self.matriz_densa, self.chunk_ids, limite)

        indices_filtrados = [
            indice
            for indice, chunk_id in enumerate(self.chunk_ids)
            if chunk_id.startswith(prefijos)
        ]
        chunk_ids_filtrados = [self.chunk_ids[indice] for indice in indices_filtrados]
        return ranking_denso(
            vector_consulta,
            self.matriz_densa[indices_filtrados],
            chunk_ids_filtrados,
            limite,
        )


# =============================================================================
# MODELO DENSO (carga perezosa y cacheada)
# =============================================================================

@lru_cache(maxsize=None)
def _cargar_modelo_denso(nombre_modelo: str):
    """Carga el modelo una sola vez por proceso.

    La importación va aquí dentro para que --modo bm25 no necesite torch.
    (Para nomic o gte-v1.5 haría falta SentenceTransformer(..., trust_remote_code=True).)
    """
    from sentence_transformers import SentenceTransformer

    return SentenceTransformer(nombre_modelo)


@lru_cache(maxsize=None)
def _vector_consulta_cacheado(
    nombre_modelo: str,
    prefijo_consulta: str,
    consulta: str,
) -> np.ndarray:
    """Vector de la consulta con el prefijo del modelo.

    Se cachea porque, al buscar en dos fuentes, se pide dos veces el mismo vector.
    """
    return _cargar_modelo_denso(nombre_modelo).encode(
        prefijo_consulta + consulta,
        normalize_embeddings=True,
    ).astype(np.float32)


# =============================================================================
# ORQUESTACIÓN DE LA BÚSQUEDA
# =============================================================================

class BuscadorHibrido:
    """Coordina carga de índices, rankings, fusión RRF y reranking opcional."""

    def __init__(self, config: dict):
        self.config = config
        self.carpeta_embeddings = Path(config["salidas"]["embeddings"])
        # [rrf] del toml: k y pesos por ranking (o los valores por defecto si no está).
        self.k_rrf = k_rrf_de_config(config)
        self.pesos_rrf = pesos_rrf_de_config(config)
        self._indices_bm25: dict[str, IndiceBM25] = {}
        self._indices_densos: dict[str, IndiceDenso] = {}
        self._chunks_por_fuente: dict[str, list[dict]] = {}
        self._huellas: dict[str, str] = {}

    def _chunks_fuente(self, fuente: str) -> list[dict]:
        """Chunks de una fuente, leídos de disco una sola vez por buscador.

        Al evaluar muchas preguntas con el mismo BuscadorHibrido, así no se releen los
        JSONL en cada consulta. Si los chunks cambian en disco, hay que crear otro
        BuscadorHibrido (la caché vive solo en este objeto).
        """
        if fuente not in self._chunks_por_fuente:
            self._chunks_por_fuente[fuente] = chunks_por_source(self.config, fuente)
        return self._chunks_por_fuente[fuente]

    def _huella_actual(self, fuente: str) -> str:
        """Huella de los chunks actuales de una fuente (calculada una vez por buscador)."""
        if fuente not in self._huellas:
            self._huellas[fuente] = huella_chunks(self._chunks_fuente(fuente))
        return self._huellas[fuente]

    def buscar(
        self,
        consulta: str,
        top: int = 5,
        candidatos: int = CANDIDATOS_POR_DEFECTO,
        modo: str = "hibrido",
        source: str = "ambos",
        prefijos: tuple[str, ...] = (),
        k_rrf: int | None = None,
        rerank: bool = False,
        rerank_candidatos: int | None = None,
        rerank_modelo: str | None = None,
        rerank_peso: float | None = None,
    ) -> dict[str, list[dict]]:
        """Devuelve {bloque: [resultado, ...]} (ver la descripción del módulo).

        Cada resultado contiene: chunk_id, source, titulo, text, score (RRF),
        score_rerank, score_final, rank_bm25 y rank_denso. `rank_*` es la posición del
        chunk en ese ranking, o None si no estaba entre los `candidatos` de ese buscador.

        `candidatos` es cuántos chunks aporta cada ranking ANTES de fusionar. Es un tope
        duro: un chunk fuera de los candidatos de todos los rankings no puede salir
        nunca, por muy bueno que sea.

        `prefijos` filtra ANTES de rankear: solo compiten los chunks cuyo id empieza por
        alguno, p. ej. ("hp1:book:ch01",) para el capítulo 1. Un bloque sin ningún chunk
        que cumpla el filtro (el guion con un filtro de capítulo) sale vacío. Con () no se
        filtra nada.

        Con `rerank=True` se puntúan `rerank_candidatos` chunks por bloque y se combinan
        con el RRF:
            score_final = score_rrf + peso / (k_rrf + posición_rerank)
        `peso` sale de [rerank] (0.05 por defecto). Si no se rerankea, `score_rerank` y
        `score_final` son None.
        """
        fuentes = self._resolver_fuentes(source)
        # Si no se pasa k_rrf, manda [rrf] k del toml (o 60).
        k_rrf = self.k_rrf if k_rrf is None else k_rrf
        parametros_rerank = ParametrosRerank.desde_config(
            self.config,
            modelo=rerank_modelo,
            candidatos=rerank_candidatos,
            peso=rerank_peso,
        )

        # Al rerankear hay que conservar más candidatos hasta después de puntuar.
        limite_por_bloque = max(top, parametros_rerank.candidatos) if rerank else top

        chunks = self._cargar_chunks(fuentes)
        rankings = self._construir_rankings(consulta, fuentes, modo, prefijos, candidatos)
        bloques = self._construir_bloques(rankings, fuentes, source, limite_por_bloque, k_rrf)

        puntuaciones_rerank = (
            self._puntuar_con_rerank(consulta, bloques, chunks, parametros_rerank)
            if rerank
            else {}
        )

        resultados: dict[str, list[dict]] = {}
        for nombre_bloque, ranking_fusionado in bloques.items():
            if rerank:
                ranking_ordenado = ordenar(
                    ranking_fusionado,
                    puntuaciones_rerank,
                    peso=parametros_rerank.peso,
                    k=k_rrf,
                )
            else:
                ranking_ordenado = [
                    (chunk_id, score_rrf, None, None)
                    for chunk_id, score_rrf in ranking_fusionado
                ]

            resultados[nombre_bloque] = [
                self._anotar_resultado(
                    chunk_id,
                    score_rrf,
                    score_rerank,
                    score_final,
                    rankings,
                    chunks,
                )
                for chunk_id, score_rrf, score_rerank, score_final in ranking_ordenado[:top]
            ]

        return resultados

    def _resolver_fuentes(self, source: str) -> list[str]:
        """Valida `source` y devuelve las fuentes que hay que consultar."""
        fuentes_disponibles = list(self.config["sources"])
        if source != "ambos" and source not in fuentes_disponibles:
            sys.exit(
                f"{source!r} no está en sources "
                f"(sources: {', '.join(fuentes_disponibles)})"
            )
        return fuentes_disponibles if source == "ambos" else [source]

    def _cargar_chunks(self, fuentes: list[str]) -> dict[str, dict]:
        """Indexa los textos por chunk_id para poder anotar los resultados."""
        return {
            chunk["chunk_id"]: chunk
            for fuente in fuentes
            for chunk in self._chunks_fuente(fuente)
        }

    def _indice_bm25(self, fuente: str) -> IndiceBM25:
        """Carga el índice BM25 de una fuente una sola vez por buscador."""
        if fuente not in self._indices_bm25:
            self._indices_bm25[fuente] = IndiceBM25.cargar(
                self.carpeta_embeddings, fuente, self._huella_actual(fuente)
            )
        return self._indices_bm25[fuente]

    def _indice_denso(self, fuente: str) -> IndiceDenso:
        """Carga el índice denso de una fuente una sola vez por buscador."""
        if fuente not in self._indices_densos:
            self._indices_densos[fuente] = IndiceDenso.cargar(
                self.carpeta_embeddings, fuente, self._huella_actual(fuente)
            )
        return self._indices_densos[fuente]

    def _construir_rankings(
        self,
        consulta: str,
        fuentes: list[str],
        modo: str,
        prefijos: tuple[str, ...],
        candidatos_por_ranking: int,
    ) -> dict[tuple[str, str], list[str]]:
        """Calcula un ranking por (fuente, tipo de buscador)."""
        rankings: dict[tuple[str, str], list[str]] = {}

        for fuente in fuentes:
            if modo in ("bm25", "hibrido"):
                rankings[(fuente, "bm25")] = self._indice_bm25(fuente).rankear(
                    consulta,
                    candidatos_por_ranking,
                    prefijos,
                )
            if modo in ("denso", "hibrido"):
                rankings[(fuente, "denso")] = self._indice_denso(fuente).rankear(
                    consulta,
                    candidatos_por_ranking,
                    prefijos,
                )

        return rankings

    def _fusionar(
        self,
        rankings: dict[tuple[str, str], list[str]],
        fuentes_incluidas: list[str],
        limite: int,
        k_rrf: int,
    ) -> list[tuple[str, float]]:
        """Fusiona con RRF los rankings de las fuentes indicadas."""
        rankings_incluidos = {
            clave: ranking
            for clave, ranking in rankings.items()
            if clave[0] in fuentes_incluidas and ranking
        }
        return rrf(rankings_incluidos, k=k_rrf, pesos=self.pesos_rrf)[:limite]

    def _construir_bloques(
        self,
        rankings: dict[tuple[str, str], list[str]],
        fuentes: list[str],
        source: str,
        limite_por_bloque: int,
        k_rrf: int,
    ) -> dict[str, list[tuple[str, float]]]:
        """Construye los bloques de salida (book, script y global si aplica)."""
        bloques = {
            fuente: self._fusionar(rankings, [fuente], limite_por_bloque, k_rrf)
            for fuente in fuentes
        }
        if source == "ambos":
            bloques["global"] = self._fusionar(
                rankings,
                fuentes,
                limite_por_bloque,
                k_rrf,
            )
        return bloques

    def _puntuar_con_rerank(
        self,
        consulta: str,
        bloques: dict[str, list[tuple[str, float]]],
        chunks: dict[str, dict],
        parametros: ParametrosRerank,
    ) -> dict[str, float]:
        """Puntúa con el cross-encoder todos los chunks candidatos de los bloques."""
        chunk_ids_unicos = sorted(
            {chunk_id for ranking in bloques.values() for chunk_id, _ in ranking}
        )
        textos = [chunks[chunk_id]["text"] for chunk_id in chunk_ids_unicos]
        puntuaciones = puntuar(
            consulta,
            textos,
            modelo=parametros.modelo,
            batch_size=parametros.batch_size,
            max_length=parametros.max_length,
        )
        return dict(zip(chunk_ids_unicos, puntuaciones))

    @staticmethod
    def _anotar_resultado(
        chunk_id: str,
        score_rrf: float,
        score_rerank: float | None,
        score_final: float | None,
        rankings: dict[tuple[str, str], list[str]],
        chunks: dict[str, dict],
    ) -> dict:
        """Convierte un chunk en el diccionario que consume la CLI y los tests."""
        chunk = chunks[chunk_id]
        return {
            "chunk_id": chunk_id,
            "source": chunk["source"],
            "titulo": titulo_de_chunk(chunk_id),
            "text": chunk["text"],
            "score": score_rrf,
            "score_rerank": score_rerank,
            "score_final": score_final,
            "rank_bm25": posicion_en_ranking(
                rankings.get((chunk["source"], "bm25"), []),
                chunk_id,
            ),
            "rank_denso": posicion_en_ranking(
                rankings.get((chunk["source"], "denso"), []),
                chunk_id,
            ),
        }


# =============================================================================
# API PÚBLICA
# =============================================================================

def buscar(
    config: dict,
    consulta: str,
    top: int = 5,
    candidatos: int = CANDIDATOS_POR_DEFECTO,
    modo: str = "hibrido",
    source: str = "ambos",
    prefijos: tuple[str, ...] = (),
    k_rrf: int | None = None,
    rerank: bool = False,
    rerank_candidatos: int | None = None,
    rerank_modelo: str | None = None,
    rerank_peso: float | None = None,
) -> dict[str, list[dict]]:
    """Punto de entrada compatible con el resto del proyecto."""
    return BuscadorHibrido(config).buscar(
        consulta,
        top=top,
        candidatos=candidatos,
        modo=modo,
        source=source,
        prefijos=prefijos,
        k_rrf=k_rrf,
        rerank=rerank,
        rerank_candidatos=rerank_candidatos,
        rerank_modelo=rerank_modelo,
        rerank_peso=rerank_peso,
    )


# =============================================================================
# LÍNEA DE COMANDOS
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Búsqueda híbrida BM25 + densa con RRF.")
    parser.add_argument("consulta")
    parser.add_argument("--config", default="src/config/embeddings.toml")
    parser.add_argument("--top", type=int, default=3, help="Resultados por bloque de salida")
    parser.add_argument(
        "--candidatos",
        type=int,
        default=CANDIDATOS_POR_DEFECTO,
        help="Candidatos de cada ranking",
    )
    parser.add_argument("--modo", choices=["hibrido", "bm25", "denso"], default="hibrido")
    parser.add_argument(
        "--source",
        choices=["book", "script", "ambos"],
        default="ambos",
        help="Restringe a un tipo de texto (por defecto: ambos)",
    )
    parser.add_argument(
        "--prefijo",
        action="append",
        default=[],
        help="Solo chunks cuyo id empieza así (p. ej. hp1:book:ch01 o hp1:). Se puede repetir",
    )
    parser.add_argument(
        "--rerank",
        action="store_true",
        help="Inclina cada bloque con un cross-encoder",
    )
    parser.add_argument(
        "--rerank-candidatos",
        type=int,
        default=None,
        help="Chunks que se puntúan por bloque (por defecto, [rerank].candidatos)",
    )
    parser.add_argument(
        "--rerank-modelo",
        default=None,
        help="Sobrescribe [rerank].modelo",
    )
    parser.add_argument(
        "--rerank-peso",
        type=float,
        default=None,
        help="Peso del reranker (por defecto, [rerank].peso)",
    )
    args = parser.parse_args()

    resultados = buscar(
        cargar_toml(args.config),
        args.consulta,
        top=args.top,
        candidatos=args.candidatos,
        modo=args.modo,
        source=args.source,
        prefijos=tuple(args.prefijo),
        rerank=args.rerank,
        rerank_candidatos=args.rerank_candidatos,
        rerank_modelo=args.rerank_modelo,
        rerank_peso=args.rerank_peso,
    )

    print(
        f"consulta: {args.consulta!r}  modo={args.modo}  source={args.source}"
        + (f"  prefijos={', '.join(args.prefijo)}" if args.prefijo else "")
        + ("  rerank=on" if args.rerank else "")
    )

    for nombre_bloque, lista_resultados in resultados.items():
        print(f"\n[{nombre_bloque}]")
        if not lista_resultados:
            print("  (sin resultados)")

        for posicion, resultado in enumerate(lista_resultados, start=1):
            extra_rerank = (
                f" rerank={resultado['score_rerank']:.4f}"
                f" final={resultado['score_final']:.4f}"
                if resultado["score_final"] is not None
                else ""
            )
            print(
                f"  {posicion}. {resultado['chunk_id']} [{resultado['source']}]"
                f" score={resultado['score']:.4f}{extra_rerank}"
                f" (bm25: {resultado['rank_bm25'] or '-'},"
                f" denso: {resultado['rank_denso'] or '-'})"
            )
            print(
                f"     {trozo_relevante(resultado['text'], args.consulta, resultado['source'])!r}"
            )


if __name__ == "__main__":
    main()