"""Funciones compartidas por los scripts de evaluación: leer el test set y calcular métricas.

Las usan los scripts de evaluación (evaluar_recuperacion.py, comparar.py y, más adelante,
evaluar_generacion.py). Están aquí, y no en uno de esos scripts, para que ningún script
tenga que importar de otro. Todo es lógica pura salvo leer el test set y los chunks.
"""

import math
import string
import sys
from collections import Counter
from pathlib import Path

import numpy as np

from comun.archivos import leer_jsonl
from comun.chunks import PATRON_CHUNK_ID, chunks_por_source

# Ruta del test set (desde la raíz del proyecto) que usan por defecto los scripts de evaluación.
TESTSET_POR_DEFECTO = "evaluacion/testset/testset.jsonl"


# =============================================================================
# TEST SET
# =============================================================================

def unidades_gold(registro: dict) -> list[str]:
    """Ids de unidad de la evidencia de una pregunta, sin repetir y en orden."""
    unidades = []
    for elemento in registro.get("gold_evidence") or []:
        unidad = elemento.get("unit_id") if isinstance(elemento, dict) else elemento
        if unidad and unidad not in unidades:
            unidades.append(unidad)
    return unidades


def variante_de(registro: dict) -> str | None:
    """Cómo nombra la obra una pregunta factual, según su campo q_variant del test set:
    "title" (el título completo), "ordinal" ("the first book") o "none" (no la nombra).

    Solo en las factuales, que es donde el test set reparte a propósito las tres formas
    (las de capítulo o escena siempre nombran la obra). En el resto, None."""
    if str(registro.get("type", "")).startswith("factual"):
        return registro.get("q_variant") or None
    return None


def fuente_de_unidad(unit_id: str) -> str:
    """'hp1:book:ch06:p002' -> 'book'; 'hp1:script:sc057' -> 'script'."""
    partes = unit_id.split(":")
    return partes[1] if len(partes) > 1 else ""


def leer_testset(ruta: Path, split: str) -> list[dict]:
    """Preguntas del split pedido ('all' = todas). Las que no traen split cuentan como dev."""
    registros = leer_jsonl(ruta)
    for i, registro in enumerate(registros):
        if not registro.get("question"):
            sys.exit(f"{ruta}: la línea {i + 1} no tiene 'question'")
        registro.setdefault("qid", f"q{i + 1:03d}")
    repetidos = [q for q, n in Counter(r["qid"] for r in registros).items() if n > 1]
    if repetidos:
        sys.exit(f"{ruta}: qid repetidos: {repetidos[:5]}")
    if split == "all":
        return registros
    return [r for r in registros if r.get("split", "dev") == split]


def unidades_de_chunks(config_recuperacion: dict) -> dict[str, set[str]]:
    """{chunk_id: {unit_id, ...}} de todos los chunks (libro y guion)."""
    mapa = {}
    for fuente in config_recuperacion.get("sources", ["book", "script"]):
        for chunk in chunks_por_source(config_recuperacion, fuente):
            mapa[chunk["chunk_id"]] = set(chunk["unit_ids"])
    return mapa


# =============================================================================
# MÉTRICAS DE RECUPERACIÓN (lógica pura)
# =============================================================================

def evaluar_ranking(
    bloques: dict[str, list[str]],
    gold: list[str],
    unidades_por_chunk: dict[str, set[str]],
    ks: tuple[int, ...],
) -> dict:
    """Mide un ranking contra la evidencia de una pregunta.

    `bloques` = {"book": [chunk_id, ...], "script": [...]} (los rankings que ve el
    generador). Una unidad de evidencia se "encuentra" en el puesto r de SU fuente si el
    chunk de ese puesto la contiene (chunk.unit_ids). Devuelve:
        rango_unidad  {unidad: puesto o None}
        primer_rango  el mejor puesto entre todas las unidades (None si ninguna)
        rr            1 / primer_rango (0 si ninguna)
        hit[k]        1 si alguna unidad aparece en los k primeros de su fuente
        recall[k]     fracción de unidades de evidencia que aparecen en los k primeros
        ndcg[k]       nDCG@k (ver ndcg), en cada fuente con evidencia y luego la media
    """
    rangos: dict[str, int | None] = {}
    for unidad in gold:
        ranking = bloques.get(fuente_de_unidad(unidad), [])
        rangos[unidad] = next(
            (puesto for puesto, chunk_id in enumerate(ranking, start=1)
             if unidad in unidades_por_chunk.get(chunk_id, ())),
            None,
        )

    encontrados = [r for r in rangos.values() if r is not None]
    primer = min(encontrados) if encontrados else None
    # nDCG: un ranking por fuente, así que se calcula en cada una y se hace la media.
    por_fuente: dict[str, list[int | None]] = {}
    for unidad, puesto in rangos.items():
        por_fuente.setdefault(fuente_de_unidad(unidad), []).append(puesto)
    return {
        "rango_unidad": rangos,
        "primer_rango": primer,
        "rr": 1.0 / primer if primer else 0.0,
        "hit": {k: int(any(r <= k for r in encontrados)) for k in ks},
        "recall": {k: sum(r <= k for r in encontrados) / len(gold) for k in ks},
        "ndcg": {k: media([ndcg(puestos, k) for puestos in por_fuente.values()]) for k in ks},
    }


def ndcg(puestos: list[int | None], k: int) -> float:
    """nDCG@k (relevancia binaria) de las unidades de evidencia de UNA fuente. Si varias
    están en el mismo chunk, ocupan posiciones seguidas (dos en el chunk 2: posiciones 2 y 3),
    como en el ideal, así que nunca pasa de 1."""
    posiciones: list[int] = []
    for puesto in sorted(p for p in puestos if p is not None):
        posiciones.append(max(puesto, posiciones[-1] + 1) if posiciones else puesto)
    dcg = sum(1 / math.log2(pos + 1) for pos in posiciones if pos <= k)
    ideal = sum(1 / math.log2(i + 1) for i in range(1, min(len(puestos), k) + 1))
    return dcg / ideal if ideal else 0.0


def agregar(filas: list[dict], ks: tuple[int, ...]) -> dict:
    """Medias de MRR, Hit@k, Recall@k y nDCG@k de un grupo de preguntas.

    Cada fila tiene "rr", "hit", "recall" y "ndcg" (con las claves de k en texto: "1",
    "8"...), como las que devuelve evaluar_ranking() una vez guardadas."""
    return {
        "n": len(filas),
        "MRR": media([f["rr"] for f in filas]),
        **{f"Hit@{k}": media([f["hit"][str(k)] for f in filas]) for k in ks},
        **{f"Recall@{k}": media([f["recall"][str(k)] for f in filas]) for k in ks},
        **{f"nDCG@{k}": media([f["ndcg"][str(k)] for f in filas]) for k in ks},
    }


# Palabras que no cuentan como "fuga" de la respuesta en una reformulación.
STOPWORDS_FUGA = {
    "what", "which", "who", "whom", "does", "that", "this", "with", "from", "have", "were",
    "they", "their", "there", "about", "when", "where", "into", "than", "then", "also",
}


def posible_fuga(pregunta: str, reformulada: str, referencia: str | None) -> bool:
    """Heurística: ¿la reformulación tiene palabras de la respuesta de referencia que la
    pregunta original no tenía? Indica que el LLM pudo "contestar" dentro de la consulta con
    lo que sabe de la saga: entonces la mejora de la búsqueda no viene solo de reescribir.
    Solo mira palabras de 4+ letras. Es una pista, no una prueba."""
    if not referencia or not reformulada:
        return False
    en_pregunta = set(normalizar_tokens(pregunta))
    palabras_respuesta = {
        t for t in normalizar_tokens(referencia)
        if len(t) >= 4 and t not in STOPWORDS_FUGA and t not in en_pregunta
    }
    return bool(palabras_respuesta & set(normalizar_tokens(reformulada)))


# =============================================================================
# ESTADÍSTICA PAREADA (lógica pura)
# =============================================================================

def prueba_aleatorizacion(diferencias: list[float], repeticiones: int, semilla: int) -> float:
    """p bilateral de la prueba de aleatorización pareada: si las dos ejecuciones fueran
    iguales, el signo de cada diferencia sería suerte; se cambian al azar y se cuenta en
    cuántas repeticiones la media queda tan lejos del 0 como la de verdad."""
    rng = np.random.default_rng(semilla)
    datos = np.asarray(diferencias, dtype=float)
    signos = rng.choice((-1.0, 1.0), size=(repeticiones, len(datos)))
    extremas = int((np.abs((signos * datos).mean(axis=1)) >= abs(datos.mean()) - 1e-12).sum())
    return (extremas + 1) / (repeticiones + 1)


def bootstrap_ic(diferencias: list[float], repeticiones: int, semilla: int) -> tuple[float, float]:
    """IC 95 % de la media de las diferencias (bootstrap pareado, percentiles)."""
    rng = np.random.default_rng(semilla)
    datos = np.asarray(diferencias, dtype=float)
    medias = rng.choice(datos, size=(repeticiones, len(datos)), replace=True).mean(axis=1)
    return float(np.percentile(medias, 2.5)), float(np.percentile(medias, 97.5))


def comparar_pareado(
    base: list[float], brazo: list[float], remuestreos: int, semilla: int, en_test: bool = False
) -> dict:
    """Compara dos listas de valores de las MISMAS preguntas, en el mismo orden (lo usa juez.py comparar).

    Siempre da la diferencia y cuántas preguntas mejoran, empeoran y empatan. El IC 95 % (bootstrap
    pareado) y la p (prueba de aleatorización pareada, la misma que usa comparar.py) solo se calculan
    con `en_test=True`: en dev se prueban muchas configuraciones con las mismas preguntas y se elige
    la mejor, así que un intervalo o una p calculados después exageran la mejora (ver
    src/evaluacion/experimentos.md, sección 2)."""
    diferencias = [b - a for a, b in zip(base, brazo)]
    mejoran = sum(d > 1e-12 for d in diferencias)
    empeoran = sum(d < -1e-12 for d in diferencias)
    calcular = en_test and len(diferencias) >= 2
    ic = bootstrap_ic(diferencias, remuestreos, semilla) if calcular else None
    p = prueba_aleatorizacion(diferencias, remuestreos, semilla) if calcular else None
    return {
        "n": len(diferencias),
        "media_base": float(np.mean(base)) if base else None,
        "media_brazo": float(np.mean(brazo)) if brazo else None,
        "diferencia": float(np.mean(diferencias)) if diferencias else None,
        "ic95": list(ic) if ic else None,
        "p": p,
        "mejoran": int(mejoran),
        "empeoran": int(empeoran),
        "empatan": len(diferencias) - int(mejoran) - int(empeoran),
    }


# =============================================================================
# MÉTRICAS DE RESPUESTA (lógica pura)
# =============================================================================

_ARTICULOS = {"a", "an", "the"}


def normalizar_tokens(texto: str) -> list[str]:
    """Minúsculas, sin ids de chunk, sin puntuación ni artículos (como SQuAD)."""
    texto = PATRON_CHUNK_ID.sub(" ", texto.lower())
    texto = texto.translate(str.maketrans({c: " " for c in string.punctuation + "“”‘’—"}))
    return [t for t in texto.split() if t not in _ARTICULOS]


def f1_y_recall_tokens(respuesta: str, referencia: str) -> tuple[float, float]:
    """F1 y recall de tokens de `respuesta` contra `referencia` (multiconjunto, como SQuAD).
    El F1 castiga las respuestas largas; el recall mide si dice lo que debe aunque se alargue."""
    resp, ref = normalizar_tokens(respuesta), normalizar_tokens(referencia)
    comunes = sum((Counter(resp) & Counter(ref)).values())
    if not resp or not ref or comunes == 0:
        return 0.0, 0.0
    precision, recall = comunes / len(resp), comunes / len(ref)
    return 2 * precision * recall / (precision + recall), recall


def metricas_generacion(resultado: dict, registro: dict, unidades_por_chunk: dict[str, set[str]]) -> dict:
    """Indicadores gruesos de una respuesta: F1 y recall de tokens contra la referencia, si
    cita algún chunk que contiene la evidencia y si se abstiene."""
    gold = set(unidades_gold(registro))
    referencia = registro.get("reference_answer")
    f1 = recall = None
    if referencia and gold and not resultado["abstained"]:
        f1, recall = f1_y_recall_tokens(resultado["answer"], referencia)
    elif referencia and gold:  # se abstuvo ante una pregunta con respuesta: cuenta como 0
        f1 = recall = 0.0
    cita_evidencia = None
    if gold:
        cita_evidencia = int(any(unidades_por_chunk.get(c, set()) & gold for c in resultado["citations"]))
    return {
        "answer": resultado["answer"],
        "citations": resultado["citations"],
        "invented_citations": resultado["invented_citations"],
        "abstained": resultado["abstained"],
        "f1": f1,
        "token_recall": recall,
        "cita_evidencia": cita_evidencia,
    }


# =============================================================================
# UTILIDADES PARA RESUMIR
# =============================================================================

def media(valores: list[float | int | None]) -> float | None:
    limpios = [v for v in valores if v is not None]
    return float(np.mean(limpios)) if limpios else None


def formatear(valor: float | None, decimales: int = 3) -> str:
    return "-" if valor is None else f"{valor:.{decimales}f}"