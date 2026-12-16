"""Herramientas para construir y comprobar el test set (dev + test) a mano.

DOS SUBCOMANDOS
    buscar   Encuentra el id de unidad de un pasaje a partir de palabras clave. Es lo que
             hay que copiar en `gold_evidence`. Lee datos/procesado/ (la ingesta).
    validar  Comprueba que el test set está bien formado y que cada id de evidencia existe.
             Solo necesita datos/chunks/, así que también vale en Colab.

USO (desde la raíz del proyecto)
    python src/evaluacion/testset.py buscar owl Hedwig
    python src/evaluacion/testset.py buscar "chocolate cake" --fuente book
    python src/evaluacion/testset.py buscar HAGRID birthday --fuente script --contexto 120
    python src/evaluacion/testset.py validar
    python src/evaluacion/testset.py validar --testset evaluacion/testset/testset.jsonl

`buscar` pide que TODAS las palabras salgan en la unidad (da igual el orden y las mayúsculas).
Una frase entre comillas se busca tal cual. Cada resultado enseña un trozo de texto alrededor
de la primera palabra: ábrelo entero en datos/procesado/hp1_book.txt o hp1_script.txt si dudas.

FORMATO DEL TEST SET: un JSON por línea con
    qid, question, type, split ("dev" o "test"), reference_answer, gold_evidence
y, solo en las preguntas que tienen respuesta en el libro Y en el guion, también
    reference_book, reference_script   (la respuesta según cada fuente)
gold_evidence es la lista de unit_id (no chunk_id) que contienen la respuesta, y
reference_answer se escribe solo con lo que dice esa evidencia.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from comun.archivos import leer_jsonl  # noqa: E402
from evaluacion.metricas import TESTSET_POR_DEFECTO, fuente_de_unidad  # noqa: E402

CARPETA_PROCESADO = Path("datos/procesado")
CARPETA_CHUNKS = Path("datos/chunks")

CAMPOS = ("qid", "question", "type", "split", "reference_answer", "gold_evidence")
SPLITS = ("dev", "test")
TIPO_SIN_RESPUESTA = "no-respondible"
# "referencia": la pregunta nombra un capítulo o una escena ("In chapter 4, ...", "In the
# opening scene, ..."). Sirve para medir los filtros de búsqueda.
TIPOS = (
    "factual-libro", "factual-guion", "comparativa", "parafrasis", "perturbada",
    "referencia", TIPO_SIN_RESPUESTA,
)
# Una pregunta cuyo vocabulario ya está casi todo en la evidencia es "casi copiada": BM25 la
# acierta sin esfuerzo y no mide nada útil. Se avisa a partir de esta fracción.
UMBRAL_COPIA = 0.8
STOPWORDS = {
    "what", "which", "who", "whom", "whose", "does", "did", "that", "this", "with", "from",
    "have", "were", "they", "their", "there", "about", "when", "where", "into", "than", "then",
    "also", "harry", "the", "and", "for", "are", "his", "her", "how", "script", "book", "film",
}


# =============================================================================
# CARGA
# =============================================================================

def cargar_unidades() -> dict[str, dict]:
    """{unit_id: unidad} de todos los .jsonl de datos/procesado (libro y guion)."""
    unidades: dict[str, dict] = {}
    for ruta in sorted(CARPETA_PROCESADO.glob("*_book.jsonl")) + sorted(CARPETA_PROCESADO.glob("*_script.jsonl")):
        for unidad in leer_jsonl(ruta):
            unidades[unidad["unit_id"]] = unidad
    return unidades


def ids_de_unidad_en_chunks() -> set[str]:
    """Todos los ids de unidad que cubre algún chunk (los que de verdad se pueden recuperar)."""
    ids: set[str] = set()
    for ruta in sorted(CARPETA_CHUNKS.glob("*_chunks.jsonl")):
        for chunk in leer_jsonl(ruta):
            ids.update(chunk["unit_ids"])
    return ids


def tokens_contenido(texto: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9]+", texto.lower()) if len(t) > 3 and t not in STOPWORDS}


# =============================================================================
# BUSCAR
# =============================================================================

def comando_buscar(args: argparse.Namespace) -> None:
    unidades = cargar_unidades()
    if not unidades:
        sys.exit(f"No hay unidades en {CARPETA_PROCESADO}/. Ejecuta antes la ingesta (preprocesado.py).")

    patrones = [re.compile(re.escape(p), re.IGNORECASE) for p in args.palabras]
    encontradas = []
    for unit_id, unidad in unidades.items():
        if args.fuente and unidad["source"] != args.fuente:
            continue
        texto = unidad["text"]
        if all(p.search(texto) for p in patrones):
            encontradas.append((unit_id, texto))

    if not encontradas:
        print("Ninguna unidad contiene todas esas palabras. Prueba con menos palabras o sin plurales.")
        return

    for unit_id, texto in encontradas[: args.max]:
        centro = patrones[0].search(texto).start()
        inicio, fin = max(0, centro - args.contexto // 2), min(len(texto), centro + args.contexto)
        fragmento = " ".join(texto[inicio:fin].split())
        print(f"{unit_id}\n    ...{fragmento}...\n")
    if len(encontradas) > args.max:
        print(f"({len(encontradas)} unidades en total; se enseñan {args.max}. Añade palabras para afinar o sube --max)")


# =============================================================================
# VALIDAR
# =============================================================================

def validar_registros(registros: list[dict], ids_validos: set[str], unidades: dict[str, dict]) -> tuple[list[str], list[str]]:
    """Devuelve (errores, avisos). Un error impide usar el test set; un aviso es para revisar."""
    errores: list[str] = []
    avisos: list[str] = []
    qids: Counter = Counter()
    preguntas: Counter = Counter()
    splits_por_unidad: defaultdict = defaultdict(set)  # unidad -> splits donde es evidencia

    for i, r in enumerate(registros, start=1):
        etiqueta = f"línea {i} ({r.get('qid', '?')})"
        faltan = [c for c in CAMPOS if c not in r]
        if faltan:
            errores.append(f"{etiqueta}: faltan campos {faltan}")
            continue

        qids[r["qid"]] += 1
        preguntas[r["question"].strip().lower()] += 1
        if not r["question"].strip():
            errores.append(f"{etiqueta}: question vacía")
        if r["split"] not in SPLITS:
            errores.append(f"{etiqueta}: split {r['split']!r} (usa {SPLITS})")
        if r["type"] not in TIPOS:
            errores.append(f"{etiqueta}: tipo {r['type']!r} (usa {TIPOS})")
        if not isinstance(r["gold_evidence"], list):
            errores.append(f"{etiqueta}: gold_evidence debe ser una lista")
            continue

        gold = r["gold_evidence"]
        if len(set(gold)) != len(gold):
            errores.append(f"{etiqueta}: gold_evidence tiene ids repetidos")
        for unidad in gold:
            if unidad not in ids_validos:
                errores.append(f"{etiqueta}: la unidad {unidad!r} no existe en los chunks")
            splits_por_unidad[unidad].add(r["split"])

        sin_respuesta = r["type"] == TIPO_SIN_RESPUESTA
        if sin_respuesta and gold:
            errores.append(f"{etiqueta}: tipo {TIPO_SIN_RESPUESTA} pero tiene evidencia")
        if not sin_respuesta and not gold:
            errores.append(f"{etiqueta}: tiene que tener evidencia (o ser de tipo {TIPO_SIN_RESPUESTA})")
        if not sin_respuesta and not str(r["reference_answer"]).strip():
            errores.append(f"{etiqueta}: falta reference_answer")

        # Referencias por fuente: van las dos o ninguna, y cada una necesita evidencia de su fuente.
        por_fuente = {fuente: r.get(f"reference_{fuente}") for fuente in ("book", "script")}
        if any(por_fuente.values()):
            fuentes_gold = {fuente_de_unidad(u) for u in gold}
            for fuente, referencia in por_fuente.items():
                if not referencia:
                    errores.append(f"{etiqueta}: tiene una referencia por fuente; falta reference_{fuente}")
                elif fuente not in fuentes_gold:
                    errores.append(f"{etiqueta}: tiene reference_{fuente} pero ninguna unidad de {fuente} en gold_evidence")

        if unidades and gold and not sin_respuesta:
            evidencia = set().union(*(tokens_contenido(unidades[u]["text"]) for u in gold if u in unidades))
            consulta = tokens_contenido(r["question"])
            if consulta and len(consulta & evidencia) / len(consulta) >= UMBRAL_COPIA:
                avisos.append(f"{etiqueta}: pregunta casi copiada de la evidencia (tipo {r['type']}); mejor con otras palabras")

    errores += [f"qid repetido: {q}" for q, n in qids.items() if n > 1]
    errores += [f"pregunta repetida: {q!r}" for q, n in preguntas.items() if n > 1]
    # Si una misma evidencia está en dev y en test, ajustar con el dev "enseña" parte del test.
    errores += [
        f"la unidad {u} es evidencia en dev y en test: pasa esas preguntas al mismo split"
        for u, splits in splits_por_unidad.items() if len(splits) > 1
    ]
    return errores, avisos


def comando_validar(args: argparse.Namespace) -> None:
    ruta = Path(args.testset)
    if not ruta.exists():
        sys.exit(f"No existe {ruta}")
    registros = leer_jsonl(ruta)

    ids_validos = ids_de_unidad_en_chunks()
    if not ids_validos:
        sys.exit(f"No hay chunks en {CARPETA_CHUNKS}/: ejecuta antes src/chunking/trocear.py (o copia datos/chunks/).")
    errores, avisos = validar_registros(registros, ids_validos, cargar_unidades())

    print(f"{ruta}: {len(registros)} preguntas, sha256 {hashlib.sha256(ruta.read_bytes()).hexdigest()[:16]}…")
    tipos = sorted({r.get("type", "?") for r in registros})
    cuenta = defaultdict(Counter)
    for r in registros:
        cuenta[r.get("type", "?")][r.get("split", "?")] += 1
    print(f"\n{'tipo':<18}" + "".join(f"{s:>6}" for s in SPLITS) + f"{'total':>7}")
    for tipo in tipos:
        print(f"{tipo:<18}" + "".join(f"{cuenta[tipo][s]:>6}" for s in SPLITS) + f"{sum(cuenta[tipo].values()):>7}")
    totales = Counter(r.get("split", "?") for r in registros)
    print(f"{'TOTAL':<18}" + "".join(f"{totales[s]:>6}" for s in SPLITS) + f"{len(registros):>7}")

    for s in SPLITS:
        if 0 < totales[s] < 30:
            avisos.append(f"el split {s} tiene {totales[s]} preguntas; con menos de 30 solo se detectan diferencias muy grandes")
        for tipo in tipos:
            if cuenta[tipo][s] == 0 and totales[s] > 0:
                avisos.append(f"el split {s} no tiene ninguna pregunta de tipo {tipo}")

    for aviso in avisos:
        print(f"AVISO: {aviso}")
    for error in errores:
        print(f"ERROR: {error}")
    if errores:
        sys.exit(f"\n{len(errores)} errores: arréglalos antes de usar el test set.")
    print("\nOK: el formato y las evidencias son correctos.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Construir y validar el test set.")
    sub = parser.add_subparsers(dest="comando", required=True)

    b = sub.add_parser("buscar", help="Encuentra el id de unidad de un pasaje")
    b.add_argument("palabras", nargs="+", help="Palabras o frases (entre comillas) que debe contener la unidad")
    b.add_argument("--fuente", choices=["book", "script"], default=None)
    b.add_argument("--max", type=int, default=8, help="Máximo de unidades que se enseñan")
    b.add_argument("--contexto", type=int, default=160, help="Caracteres de texto que se enseñan")
    b.set_defaults(funcion=comando_buscar)

    v = sub.add_parser("validar", help="Comprueba el formato y las evidencias")
    v.add_argument("--testset", default=TESTSET_POR_DEFECTO)
    v.set_defaults(funcion=comando_validar)

    args = parser.parse_args()
    args.funcion(args)


if __name__ == "__main__":
    main()