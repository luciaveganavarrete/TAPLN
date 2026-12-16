"""Fase 5: búsqueda híbrida, BM25 + denso fusionados con Reciprocal Rank Fusion (RRF).

Para cada fuente (book, script) se calculan un ranking BM25 y uno denso y se fusionan
con RRF. El libro y el guion nunca se mezclan: la salida es {"book": [...], "script":
[...]}, así el LLM recibe siempre pasajes de las dos fuentes, que es lo que necesitan las
preguntas comparativas.

RRF solo mira la posición de cada chunk en cada ranking:
    score(chunk) = Σ_rankings  peso / (k + posición)
Las puntuaciones de BM25 (sin tope) y del coseno (de −1 a 1) no se pueden sumar sin
normalizarlas y ajustar un peso; RRF no lo necesita. k = 60 es el valor habitual.

Dos puntos de entrada en BuscadorHibrido:
    buscar_pregunta(pregunta)  la que usa el sistema: reformula la pregunta si toca
                               (reformular.py), saca de ella los filtros (filtros.py) y
                               llama a buscar(). Por defecto hace lo que diga el bloque
                               BÚSQUEDA de recuperacion.toml.
    buscar(consulta)           busca la consulta tal cual, con todo indicado a mano. Es lo
                               que usa la línea de comandos, útil para depurar.

Uso, desde la raíz del proyecto (requiere los índices de embeber_bm25.py y embeber_denso.py):
    uv run python src/busqueda/buscar.py "What does Hagrid give Harry for his birthday?"
    uv run python src/busqueda/buscar.py "the gamekeeper's gift" --modo denso --rerank
    uv run python src/busqueda/buscar.py "Dursleys" --prefijo hp1:book:ch01 --source book --top 5
"""

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Se ejecuta por ruta (python src/busqueda/...): añade src/ para poder importar el resto
sys.path.append(str(Path(__file__).resolve().parent.parent))

from busqueda.filtros import extraer_prefijos, quitar_filtros  # noqa: E402
from busqueda.indices import IndiceBM25, IndiceDenso  # noqa: E402
from busqueda.reformular import ParametrosReformulacion, Reformulacion, Reformulador  # noqa: E402
from busqueda.rerank import ParametrosRerank, combinar_con_rrf, puntuar  # noqa: E402
from comun.archivos import cargar_toml  # noqa: E402
from comun.chunks import chunks_por_source, huella_chunks  # noqa: E402
from embeddings.embeber_bm25 import tokenizar  # noqa: E402

MODOS = ("hibrido", "bm25", "denso")
TIPOS_RANKING = ("bm25", "denso")
# Chunks que aporta cada ranking antes de fusionar. Es un tope: un chunk que no está entre
# los candidatos de ningún ranking no puede salir.
CANDIDATOS_POR_RANKING = 50
MAX_CARACTERES_TROZO = 300  # lo que enseña la línea de comandos de cada chunk

PATRON_FIN_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[A-Z\"“'(])")


def pesos_rrf_de_config(config: dict):
    """{(fuente, tipo): peso} de [rrf.pesos.<fuente>]. Para si a una fuente le falta
    "bm25" o "denso" o tiene un nombre mal escrito."""
    pesos = {}
    for fuente in config["sources"]:
        pesos_fuente = config["rrf"]["pesos"].get(fuente, {})
        if set(pesos_fuente) != set(TIPOS_RANKING):
            sys.exit(f"recuperacion.toml [rrf.pesos.{fuente}]: tiene que tener exactamente "
                     f"{', '.join(TIPOS_RANKING)} (tiene: {', '.join(pesos_fuente) or 'nada'})")
        for tipo, valor in pesos_fuente.items():
            pesos[(fuente, tipo)] = float(valor)
    return pesos


def rrf(rankings: dict[tuple[str, str], list[str]], k: int, pesos: dict[tuple[str, str], float]):
    """{(fuente, tipo): [chunk_id, ...]} -> [(chunk_id, score)] de mayor a menor score.
    Los empates se deshacen por chunk_id, para que el orden sea siempre el mismo."""
    puntos: dict[str, float] = {}
    for clave, ranking in rankings.items():
        peso = pesos[clave]
        if not ranking or peso == 0.0:
            continue
        for posicion, chunk_id in enumerate(ranking, start=1):
            puntos[chunk_id] = puntos.get(chunk_id, 0.0) + peso / (k + posicion)
    return sorted(puntos.items(), key=lambda par: (-par[1], par[0]))


def posicion_en_ranking(ranking: list[str], chunk_id: str):
    """Posición (desde 1) del chunk en el ranking, o None si no está."""
    return ranking.index(chunk_id) + 1 if chunk_id in ranking else None


def trozo_relevante(texto: str, consulta: str, source: str, max_chars: int = MAX_CARACTERES_TROZO):
    """La parte del chunk que más tiene que ver con la consulta, para enseñarla en pantalla.

    Busca las frases seguidas que contienen más términos de la consulta sin pasar de
    `max_chars` (a igual número, las menos frases). Si ningún término aparece (una
    paráfrasis que solo acierta el denso), devuelve el principio del chunk.
    """
    terminos = set(tokenizar(consulta, source))
    frases = [f for f in PATRON_FIN_FRASE.split(texto) if f.strip()]
    if not terminos or not frases:
        return texto[:max_chars].strip()

    coincidencias = [len(terminos & set(tokenizar(f, source))) for f in frases]
    mejor_inicio, mejor_fin, mejores = 0, 1, coincidencias[0]
    for inicio in range(len(frases)):
        for fin in range(inicio + 1, len(frases) + 1):
            if fin > inicio + 1 and len(" ".join(frases[inicio:fin])) > max_chars:
                break
            n = sum(coincidencias[inicio:fin])
            if n > mejores or (n == mejores and fin - inicio < mejor_fin - mejor_inicio):
                mejor_inicio, mejor_fin, mejores = inicio, fin, n
    if mejores == 0:
        return texto[:max_chars].strip()

    trozo = " ".join(frases[mejor_inicio:mejor_fin]).strip()
    if len(trozo) <= max_chars:
        return trozo
    # Una sola frase ya pasa del tope: se recorta alrededor de la primera coincidencia
    minusculas = trozo.lower()
    primera = min((minusculas.find(t) for t in terminos if t in minusculas), default=0)
    inicio_recorte = max(0, primera - max_chars // 3)
    return trozo[inicio_recorte:inicio_recorte + max_chars].strip()


@dataclass
class ResultadoBusqueda:
    """Lo que devuelve buscar_pregunta()."""

    bloques: dict[str, list[dict]]  # {fuente: [resultado, ...]}, ver buscar()
    filtros: tuple[str, ...]  # prefijos aplicados; () si ninguno
    consulta: str  # texto con el que se buscó: sin filtros y, si se reformuló, reformulado
    reformulacion: Reformulacion | None


class BuscadorHibrido:
    """Carga índices y chunks (una sola vez por objeto), rankea, fusiona y, si se pide,
    rerankea. Al evaluar muchas preguntas conviene usar siempre el mismo objeto."""

    def __init__(self, config: dict):
        self.config = config
        self.carpeta_embeddings = Path(config["salidas"]["embeddings"])
        self.k_rrf = int(config["rrf"]["k"])
        self.pesos_rrf = pesos_rrf_de_config(config)

        # Lo que hace el sistema por defecto (bloque BÚSQUEDA del toml)
        self.modo = config["busqueda"]["modo"]
        if self.modo not in MODOS:
            sys.exit(f"[busqueda] modo = {self.modo!r}: usa {list(MODOS)}")
        self.filtros_activos = bool(config["filtros"]["activa"])
        self.rerank_activo = bool(config["rerank"]["activa"])
        titulos = config["filtros"]["titulos"]
        self.nombres_titulos = {titulo: f["nombres"] for titulo, f in titulos.items()}
        self.alias_titulos = {titulo: f["alias"] for titulo, f in titulos.items()}
        self.parametros_reformulacion = ParametrosReformulacion.desde_config(config)

        # Cachés: se rellenan la primera vez que hacen falta (sin reformular, no hace falta Ollama)
        self._reformulador: Reformulador | None = None
        self._chunks_por_fuente: dict[str, list[dict]] = {}
        self._huellas: dict[str, str] = {}
        self._indices_bm25: dict[str, IndiceBM25] = {}
        self._indices_densos: dict[str, IndiceDenso] = {}

    # --- Entradas ------------------------------------------------------------------------

    def buscar_pregunta(self, pregunta: str, top: int, modo=None, filtrar=None, rerank=None, reformular=None, **opciones):
        """Busca para una pregunta del usuario y devuelve un ResultadoBusqueda.

        1. Si toca, el LLM reescribe la pregunta: esa es la consulta.
        2. Si toca, saca los filtros de la pregunta ORIGINAL (la reformulación podría
           cambiarlos) y los quita de la consulta.
        3. Llama a buscar() con esos prefijos.

        `modo`, `filtrar`, `rerank` y `reformular` a None hacen lo que diga el toml; un valor
        lo fuerza (así lo usa la evaluación). `opciones` pasan a buscar() (source,
        candidatos_por_ranking, rerank_peso...).
        """
        modo = self.modo if modo is None else modo
        filtrar = self.filtros_activos if filtrar is None else filtrar
        rerank = self.rerank_activo if rerank is None else rerank
        reformular = self.parametros_reformulacion.activa if reformular is None else reformular

        reformulacion = self._reformular(pregunta) if reformular else None
        consulta = reformulacion.consulta if reformulacion else pregunta

        prefijos = ()
        if filtrar:
            prefijos = extraer_prefijos(pregunta, self.config["titulos"], self.nombres_titulos, self.alias_titulos)
        if prefijos:
            todos_los_alias = [a for formas in self.alias_titulos.values() for a in formas]
            consulta = quitar_filtros(consulta, todos_los_alias)
        bloques = self.buscar(consulta, top=top, modo=modo, rerank=rerank, prefijos=prefijos, **opciones)
        return ResultadoBusqueda(bloques, prefijos, consulta, reformulacion)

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
    ):
        """Busca la consulta tal cual y devuelve {fuente: [resultado, ...]}, `top` por fuente.

        Cada resultado: chunk_id, source, text, score (RRF), score_rerank, score_final (None
        sin rerank), rank_bm25 y rank_denso (posición en ese ranking, o None si no estaba).

        `prefijos` filtra antes de rankear, p. ej. ("hp1:book:ch01",). Una fuente sin
        ningún chunk que cumpla el filtro sale vacía. Con `rerank`, el cross-encoder
        puntúa `rerank_candidatos` chunks por fuente (los de [rerank] si es None).
        """
        fuentes = self._resolver_fuentes(source)
        parametros_rerank = ParametrosRerank.desde_config(
            self.config, modelo=rerank_modelo, candidatos=rerank_candidatos, peso=rerank_peso
        )
        # Al rerankear se guardan más candidatos hasta después de puntuar
        limite = max(top, parametros_rerank.candidatos) if rerank else top

        chunks = {c["chunk_id"]: c for fuente in fuentes for c in self._chunks_fuente(fuente)}
        rankings = self._rankings(consulta, fuentes, modo, prefijos, candidatos_por_ranking)
        bloques = {fuente: self._fusionar(rankings, fuente, limite) for fuente in fuentes}
        if rerank:
            puntuaciones = self._puntuar_con_rerank(consulta, bloques, chunks, parametros_rerank)

        resultados = {}
        for fuente, fusionado in bloques.items():
            if rerank:
                ordenado = combinar_con_rrf(fusionado, puntuaciones, peso=parametros_rerank.peso, k=self.k_rrf)
            else:
                ordenado = [(chunk_id, score, None, None) for chunk_id, score in fusionado]
            resultados[fuente] = [_resultado(chunks[c], s, sr, sf, rankings) for c, s, sr, sf in ordenado[:top]]
        return resultados

    # --- Pasos internos ------------------------------------------------------------------

    def _reformular(self, pregunta: str):
        if self._reformulador is None:
            self._reformulador = Reformulador(self.parametros_reformulacion)
        return self._reformulador.reformular(pregunta)

    def _resolver_fuentes(self, source: str):
        fuentes = list(self.config["sources"])
        if source == "ambos":
            return fuentes
        if source not in fuentes:
            sys.exit(f"{source!r} no está en sources (sources: {', '.join(fuentes)})")
        return [source]

    def _chunks_fuente(self, fuente: str):
        """Chunks de una fuente, leídos de disco una vez. Si cambian en disco, hay que crear
        otro BuscadorHibrido."""
        if fuente not in self._chunks_por_fuente:
            self._chunks_por_fuente[fuente] = chunks_por_source(self.config, fuente)
        return self._chunks_por_fuente[fuente]

    def _huella(self, fuente: str):
        if fuente not in self._huellas:
            self._huellas[fuente] = huella_chunks(self._chunks_fuente(fuente))
        return self._huellas[fuente]

    def _indice_bm25(self, fuente: str):
        if fuente not in self._indices_bm25:
            self._indices_bm25[fuente] = IndiceBM25.cargar(self.carpeta_embeddings, fuente, self._huella(fuente))
        return self._indices_bm25[fuente]

    def _indice_denso(self, fuente: str):
        if fuente not in self._indices_densos:
            self._indices_densos[fuente] = IndiceDenso.cargar(self.carpeta_embeddings, fuente, self._huella(fuente))
        return self._indices_densos[fuente]

    def _rankings(self, consulta: str, fuentes: list[str], modo: str, prefijos: tuple[str, ...], candidatos: int):
        """{(fuente, "bm25" | "denso"): [chunk_id, ...]} según el modo."""
        rankings = {}
        for fuente in fuentes:
            if modo in ("bm25", "hibrido"):
                rankings[(fuente, "bm25")] = self._indice_bm25(fuente).rankear(consulta, candidatos, prefijos)
            if modo in ("denso", "hibrido"):
                rankings[(fuente, "denso")] = self._indice_denso(fuente).rankear(consulta, candidatos, prefijos)
        return rankings

    def _fusionar(self, rankings: dict, fuente: str, limite: int):
        """RRF de los rankings de UNA fuente, cortado a `limite`."""
        de_la_fuente = {clave: r for clave, r in rankings.items() if clave[0] == fuente and r}
        return rrf(de_la_fuente, k=self.k_rrf, pesos=self.pesos_rrf)[:limite]

    def _puntuar_con_rerank(self, consulta: str, bloques: dict, chunks: dict, parametros: ParametrosRerank):
        """{chunk_id: puntuación del cross-encoder} de los candidatos de todas las fuentes."""
        ids = sorted({chunk_id for fusionado in bloques.values() for chunk_id, _ in fusionado})
        puntuaciones = puntuar(
            consulta, [chunks[i]["text"] for i in ids],
            modelo=parametros.modelo, batch_size=parametros.batch_size, max_length=parametros.max_length,
        )
        return dict(zip(ids, puntuaciones))


def _resultado(chunk: dict, score_rrf, score_rerank, score_final, rankings: dict):
    """Diccionario de un resultado (lo usan la generación, la evaluación y la línea de comandos)."""
    fuente, chunk_id = chunk["source"], chunk["chunk_id"]
    return {
        "chunk_id": chunk_id,
        "source": fuente,
        "text": chunk["text"],
        "score": score_rrf,
        "score_rerank": score_rerank,
        "score_final": score_final,
        "rank_bm25": posicion_en_ranking(rankings.get((fuente, "bm25"), []), chunk_id),
        "rank_denso": posicion_en_ranking(rankings.get((fuente, "denso"), []), chunk_id),
    }


def main():
    parser = argparse.ArgumentParser(description="Búsqueda híbrida BM25 + densa con RRF.")
    parser.add_argument("consulta")
    parser.add_argument("--config", default="src/config/recuperacion.toml")
    parser.add_argument("--top", type=int, default=3, help="Resultados por fuente")
    parser.add_argument("--candidatos-por-ranking", type=int, default=CANDIDATOS_POR_RANKING,
                        help="Chunks que aporta cada ranking (BM25 o denso) antes de fusionar")
    parser.add_argument("--modo", choices=MODOS, default="hibrido")
    parser.add_argument("--source", choices=["book", "script", "ambos"], default="ambos")
    parser.add_argument("--prefijo", action="append", default=[],
                        help="Solo chunks cuyo id empieza así (p. ej. hp1:book:ch01 o hp1:). Se puede repetir")
    parser.add_argument("--rerank", action="store_true", help="Reordena con el cross-encoder")
    parser.add_argument("--rerank-candidatos", type=int, default=None, help="Por defecto, [rerank] candidatos")
    parser.add_argument("--rerank-modelo", default=None, help="Por defecto, [rerank] modelo")
    parser.add_argument("--rerank-peso", type=float, default=None, help="Por defecto, [rerank] peso")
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
    for fuente, lista in resultados.items():
        print(f"\n[{fuente}]")
        if not lista:
            print("  (sin resultados)")
        for posicion, r in enumerate(lista, start=1):
            extra = f" rerank={r['score_rerank']:.4f} final={r['score_final']:.4f}" if r["score_final"] is not None else ""
            print(f"  {posicion}. {r['chunk_id']} [{r['source']}] score={r['score']:.4f}{extra}"
                  f" (bm25: {r['rank_bm25'] or '-'}, denso: {r['rank_denso'] or '-'})")
            print(f"     {trozo_relevante(r['text'], args.consulta, r['source'])!r}")


if __name__ == "__main__":
    main()
