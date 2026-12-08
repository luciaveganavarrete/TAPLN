"""Búsqueda híbrida: BM25 + embeddings densos, fusionados con Reciprocal Rank Fusion (RRF).

IDEA GENERAL
    Para una consulta se calculan hasta CUATRO rankings independientes, uno por índice:
        BM25 book, BM25 script, denso book, denso script
    y se fusionan los dos de cada fuente: BM25 book + denso book, y BM25 script + denso
    script. El libro y el guion NUNCA se mezclan. Cada buscador tiene un punto fuerte distinto:
        - BM25 acierta con nombres propios y términos raros ("Quirrell", "forehead").
        - El denso acierta con sinónimos y paráfrasis ("mark on his head" ~ "scar").
    Juntos cubren los fallos del otro.

POR QUÉ RRF Y NO SUMAR PUNTUACIONES
    Las puntuaciones de BM25 (0 a ~20, sin tope) y del coseno (-1 a 1) no son
    comparables. Opciones barajadas:
      a) Sumar puntuaciones normalizadas (min-max) con un peso: hay que ajustar el
         peso y la normalización depende de los valores extremos de cada consulta.
      b) RRF (la elegida): solo usa la POSICIÓN de cada chunk en cada ranking,
             puntuación(chunk) = suma sobre rankings de  peso / (k + posición)
         k = 60 es el valor estándar: suaviza la ventaja del primer puesto sobre el
         segundo. El peso de cada ranking está en [rrf.pesos] (todos a 1.0 = RRF clásico).
    Un chunk alto en varios rankings sube; uno que solo destaca en uno queda más abajo.

DOS FORMAS DE BUSCAR
    buscar_pregunta(pregunta)  la que usa el sistema. Antes de buscar, (1) reformula la
                               pregunta con un LLM si está activado (reformular.py) y
                               (2) lee en ella los filtros de título, capítulo o escena
                               (filtros.py), si están activados. El modo, los filtros, el
                               rerank y la reformulación salen del toml salvo que se le
                               indique otra cosa. Devuelve un ResultadoBusqueda.
    buscar(consulta)           la búsqueda "a mano": la consulta tal cual, sin interpretar,
                               con todo indicado explícitamente.

SALIDA
    Los chunks van en {fuente: [resultado, ...]}: un bloque "book" y otro "script", cada
    uno con su propio ranking fusionado. Si se pide una sola fuente, solo aparece su bloque.

CONFIGURACIÓN
    Todo sale del bloque BÚSQUEDA de recuperacion.toml ([busqueda], [rrf], [rerank],
    [filtros], [reformulacion]): el
    código no tiene valores por defecto propios, así que si falta algo se avisa en vez de
    usar en silencio otro valor.

Requiere haber ejecutado antes embeber_bm25.py y embeber_denso.py.

USO (desde la raíz del proyecto)
    python src/busqueda/buscar.py "What does Hagrid give Harry for his birthday?"
    python src/busqueda/buscar.py "the gamekeeper's gift" --modo denso
    python src/busqueda/buscar.py "Hagrid" --source book --top 5
    python src/busqueda/buscar.py "Dursleys" --prefijo hp1:book:ch01 --candidatos-por-ranking 50
    python src/busqueda/buscar.py "the gamekeeper's gift" --rerank
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent.parent))

from busqueda.filtros import extraer_prefijos, quitar_filtros  # noqa: E402
from busqueda.indices import IndiceBM25, IndiceDenso  # noqa: E402
from busqueda.reformular import ParametrosReformulacion, Reformulacion, Reformulador  # noqa: E402
from busqueda.rerank import ParametrosRerank, combinar_con_rrf, puntuar  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from comun.chunks import chunks_por_source, huella_chunks  # noqa: E402
from embeddings.embeber_bm25 import tokenizar  # noqa: E402


# Qué rankings se pueden usar ([busqueda] modo del toml y --modo).
MODOS = ("hibrido", "bm25", "denso")
# Chunks que aporta cada ranking (BM25 o denso de una fuente) ANTES de fusionar
CANDIDATOS_POR_RANKING = 100
# Caracteres del trozo de cada chunk que se enseña en la línea de comandos.
MAX_CARACTERES_TROZO = 300
# Tipos de ranking que se fusionan dentro de cada fuente.
TIPOS_RANKING = ("bm25", "denso")

# Fin de frase aproximado: signo de cierre + espacio(s) antes de mayúscula, comilla o paréntesis.
PATRON_FIN_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[A-Z\"“'(])")


# =============================================================================
# LÓGICA PURA (sin lectura de archivos)
# =============================================================================

def pesos_rrf_de_config(config: dict) -> dict[tuple[str, str], float]:
    """Pesos del RRF de [rrf.pesos.<source>] del toml: {(source, tipo): peso}.

    Cada fuente tiene que tener exactamente los pesos "bm25" y "denso": si falta uno o
    hay un nombre mal escrito (p. ej. "densso"), se para con un aviso.
    """
    pesos_toml = config["rrf"]["pesos"]
    pesos: dict[tuple[str, str], float] = {}
    for fuente in config["sources"]:
        pesos_fuente = pesos_toml.get(fuente, {})
        if set(pesos_fuente) != set(TIPOS_RANKING):
            sys.exit(
                f"recuperacion.toml [rrf.pesos.{fuente}]: tiene que tener exactamente "
                f"{', '.join(TIPOS_RANKING)} (tiene: {', '.join(pesos_fuente) or 'nada'})"
            )
        for tipo_ranking, valor in pesos_fuente.items():
            pesos[(fuente, tipo_ranking)] = float(valor)
    return pesos


def rrf(
    rankings: dict[tuple[str, str], list[str]],
    k: int,
    pesos: dict[tuple[str, str], float],
) -> list[tuple[str, float]]:
    """Fusiona rankings con RRF ponderado.

    `rankings` es {(source, tipo): [chunk_id, ...]}, p. ej.
        {("book", "bm25"): [...], ("book", "denso"): [...]}
    `pesos` es {(source, tipo): peso} (ver pesos_rrf_de_config).

    Puntuación de un chunk:
        score_rrf(chunk) = Σ_r  peso(r) / (k + posición_r(chunk))
    """
    puntos_por_chunk: dict[str, float] = {}

    for (fuente, tipo_ranking), ranking in rankings.items():
        if not ranking:
            continue

        peso_ranking = pesos[(fuente, tipo_ranking)]
        if peso_ranking == 0.0:
            continue

        for posicion, chunk_id in enumerate(ranking, start=1):
            puntos_por_chunk[chunk_id] = (
                puntos_por_chunk.get(chunk_id, 0.0) + peso_ranking / (k + posicion)
            )

    return sorted(puntos_por_chunk.items(), key=lambda par: (-par[1], par[0]))


def posicion_en_ranking(ranking: list[str], chunk_id: str) -> int | None:
    """Posición (desde 1) de un chunk en un ranking, o None si no aparece."""
    return ranking.index(chunk_id) + 1 if chunk_id in ranking else None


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
# ORQUESTACIÓN DE LA BÚSQUEDA
# =============================================================================

@dataclass
class ResultadoBusqueda:
    """Lo que devuelve buscar_pregunta()."""

    bloques: dict[str, list[dict]]  # {fuente: [resultado, ...]}, ver buscar()
    filtros: tuple[str, ...]  # prefijos de título, capítulo o escena aplicados (() = ninguno)
    consulta: str  # texto con el que se buscó (sin filtros; reformulado si se reformuló)
    reformulacion: Reformulacion | None  # detalle de la reformulación, o None si no se hizo

class BuscadorHibrido:
    """Coordina carga de índices, rankings, fusión RRF y reranking opcional."""

    def __init__(self, config: dict):
        self.config = config
        self.carpeta_embeddings = Path(config["salidas"]["embeddings"])
        # [rrf] del toml: k y pesos por ranking.
        self.k_rrf = int(config["rrf"]["k"])
        self.pesos_rrf = pesos_rrf_de_config(config)
        self._indices_bm25: dict[str, IndiceBM25] = {}
        self._indices_densos: dict[str, IndiceDenso] = {}
        self._chunks_por_fuente: dict[str, list[dict]] = {}
        self._huellas: dict[str, str] = {}
        # Lo que hace el sistema al buscar (bloque BÚSQUEDA del toml): buscar_pregunta() lo
        # usa salvo que se le indique otra cosa, como hace la evaluación en cada experimento.
        self.modo = config["busqueda"]["modo"]
        if self.modo not in MODOS:
            sys.exit(f"[busqueda] modo = {self.modo!r}: usa {list(MODOS)}")
        self.filtros_activos = bool(config["filtros"]["activa"])
        self.rerank_activo = bool(config["rerank"]["activa"])
        # Formas de nombrar cada título en una pregunta ([filtros.titulos], ver filtros.py).
        titulos = config["filtros"]["titulos"]
        self.nombres_titulos = {titulo: f["nombres"] for titulo, f in titulos.items()}
        self.alias_titulos = {titulo: f["alias"] for titulo, f in titulos.items()}
        # [reformulacion] del toml. El reformulador se crea la primera vez que hace falta:
        # así, sin reformular, no se necesita Ollama.
        self.parametros_reformulacion = ParametrosReformulacion.desde_config(config)
        self._reformulador: Reformulador | None = None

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
        candidatos_por_ranking: int = CANDIDATOS_POR_RANKING,
        modo: str = "hibrido",
        source: str = "ambos",
        prefijos: tuple[str, ...] = (),
        rerank: bool = False,
        rerank_candidatos: int | None = None,
        rerank_modelo: str | None = None,
        rerank_peso: float | None = None,
    ) -> dict[str, list[dict]]:
        """Busca una consulta tal cual y devuelve {fuente: [resultado, ...]}.

        Es la búsqueda "a mano": no interpreta la consulta. El sistema usa
        buscar_pregunta(), que lee los filtros en la pregunta y llama a esta.

        Cada resultado contiene: chunk_id, source, text, score (RRF), score_rerank,
        score_final, rank_bm25 y rank_denso. `rank_*` es la posición del chunk en ese
        ranking, o None si no estaba entre los `candidatos_por_ranking` de ese buscador.

        `candidatos_por_ranking` es cuántos chunks aporta cada ranking ANTES de fusionar.
        Es un tope duro: un chunk fuera de los candidatos de todos los rankings no puede
        salir nunca, por muy bueno que sea. (No confundir con [rerank] candidatos: cuántos
        chunks de cada fuente puntúa el reranker.)

        `prefijos` filtra ANTES de rankear: solo compiten los chunks cuyo id empieza por
        alguno, p. ej. ("hp1:book:ch01",) para el capítulo 1. Un bloque sin ningún chunk
        que cumpla el filtro (el guion con un filtro de capítulo) sale vacío. Con () no se
        filtra nada.

        Con `rerank=True` se puntúan `rerank_candidatos` chunks por fuente y se combinan
        con el RRF:
            score_final = score_rrf + peso / (k_rrf + posición_rerank)
        `peso` sale de [rerank] del toml. Si no se rerankea, `score_rerank` y
        `score_final` son None.
        """
        fuentes = self._resolver_fuentes(source)
        parametros_rerank = ParametrosRerank.desde_config(
            self.config,
            modelo=rerank_modelo,
            candidatos=rerank_candidatos,
            peso=rerank_peso,
        )

        # Al rerankear hay que conservar más candidatos hasta después de puntuar.
        limite_por_bloque = max(top, parametros_rerank.candidatos) if rerank else top

        chunks = self._cargar_chunks(fuentes)
        rankings = self._construir_rankings(consulta, fuentes, modo, prefijos, candidatos_por_ranking)
        bloques = {
            fuente: self._fusionar(rankings, fuente, limite_por_bloque) for fuente in fuentes
        }

        puntuaciones_rerank = (
            self._puntuar_con_rerank(consulta, bloques, chunks, parametros_rerank)
            if rerank
            else {}
        )

        resultados: dict[str, list[dict]] = {}
        for nombre_bloque, ranking_fusionado in bloques.items():
            if rerank:
                ranking_ordenado = combinar_con_rrf(
                    ranking_fusionado,
                    puntuaciones_rerank,
                    peso=parametros_rerank.peso,
                    k=self.k_rrf,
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

    def buscar_pregunta(
        self,
        pregunta: str,
        top: int,
        modo: str | None = None,
        filtrar: bool | None = None,
        rerank: bool | None = None,
        reformular: bool | None = None,
        **opciones,
    ) -> ResultadoBusqueda:
        """Busca para una pregunta: reformula (si toca), aplica sus filtros y busca.

        1. Si toca, un LLM reescribe la pregunta (reformular.py): esa es la consulta.
        2. Si toca, lee en la pregunta ORIGINAL los filtros de título, capítulo o escena
           (filtros.py): la reformulación podría cambiarlos.
        3. Los quita de la consulta: con el filtro puesto, solo serían ruido.
        4. Llama a buscar() con esos prefijos.

        `top`: resultados por fuente. `modo`, `filtrar`, `rerank` y `reformular`: None (por
        defecto) hace lo que diga el toml ([busqueda] modo y el "activa" de [filtros],
        [rerank] y [reformulacion]); un valor lo fuerza, que es lo que hace la evaluación en
        cada experimento. `opciones` son las demás de buscar(): source,
        candidatos_por_ranking, rerank_peso...
        """
        modo = self.modo if modo is None else modo
        filtrar = self.filtros_activos if filtrar is None else filtrar
        rerank = self.rerank_activo if rerank is None else rerank
        if reformular is None:
            reformular = self.parametros_reformulacion.activa

        reformulacion = self._reformular(pregunta) if reformular else None
        consulta = reformulacion.consulta if reformulacion else pregunta

        prefijos: tuple[str, ...] = ()
        if filtrar:
            prefijos = extraer_prefijos(
                pregunta, self.config["titulos"], self.nombres_titulos, self.alias_titulos
            )
        if prefijos:
            todos_los_alias = [a for formas in self.alias_titulos.values() for a in formas]
            consulta = quitar_filtros(consulta, todos_los_alias)
        bloques = self.buscar(consulta, top=top, modo=modo, rerank=rerank, prefijos=prefijos, **opciones)
        return ResultadoBusqueda(bloques, prefijos, consulta, reformulacion)

    def _reformular(self, pregunta: str) -> Reformulacion:
        """Reformula con el LLM; el reformulador se crea la primera vez que se usa."""
        if self._reformulador is None:
            self._reformulador = Reformulador(self.parametros_reformulacion)
        return self._reformulador.reformular(pregunta)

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
        fuente: str,
        limite: int,
    ) -> list[tuple[str, float]]:
        """Fusiona con RRF los rankings (BM25 y denso) de UNA fuente."""
        rankings_fuente = {
            clave: ranking
            for clave, ranking in rankings.items()
            if clave[0] == fuente and ranking
        }
        return rrf(rankings_fuente, k=self.k_rrf, pesos=self.pesos_rrf)[:limite]

    def _puntuar_con_rerank(
        self,
        consulta: str,
        bloques: dict[str, list[tuple[str, float]]],
        chunks: dict[str, dict],
        parametros: ParametrosRerank,
    ) -> dict[str, float]:
        """Puntúa con el cross-encoder los chunks candidatos de todas las fuentes."""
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
        """Convierte un chunk en el diccionario de resultado (lo usan responder.py, la
        evaluación y la línea de comandos)."""
        chunk = chunks[chunk_id]
        return {
            "chunk_id": chunk_id,
            "source": chunk["source"],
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
# LÍNEA DE COMANDOS
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Búsqueda híbrida BM25 + densa con RRF.")
    parser.add_argument("consulta")
    parser.add_argument("--config", default="src/config/recuperacion.toml")
    parser.add_argument("--top", type=int, default=3, help="Resultados por bloque de salida")
    parser.add_argument(
        "--candidatos-por-ranking",
        type=int,
        default=CANDIDATOS_POR_RANKING,
        help="Chunks que aporta cada ranking (BM25 o denso) antes de fusionar",
    )
    parser.add_argument("--modo", choices=MODOS, default="hibrido")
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
        help="Chunks que se puntúan por fuente (por defecto, [rerank].candidatos)",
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

    resultados = BuscadorHibrido(cargar_toml(args.config)).buscar(
        args.consulta,
        top=args.top,
        candidatos_por_ranking=args.candidatos_por_ranking,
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