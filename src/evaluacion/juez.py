"""Juez LLM: correctitud y fidelidad de las respuestas, y validación del juez contra humanos.

POR QUÉ
    El F1 de tokens contra la referencia penaliza las respuestas largas y no entiende
    paráfrasis, y los indicadores gruesos (cita, abstención) no dicen si la respuesta es
    buena. Un segundo LLM, con un prompt fijo, puntúa dos criterios por separado:

    correctitud  ¿dice lo mismo que la respuesta de referencia?   correcta / parcial / incorrecta
    fidelidad    ¿todo lo que afirma está en los fragmentos que   fiel / parcial / no_fiel
                 recuperó el sistema? (no usa la referencia: detecta cuando el modelo
                 contesta con lo que sabe de la saga en vez de lo que recuperó)

    Un juez sin validar es una opinión: el subcomando `acuerdo` lo compara con etiquetas
    humanas (accuracy y kappa de Cohen). Es el D6 del plan.

QUÉ NO JUZGA EL LLM (reglas, sin llamada)
    - Pregunta respondible y el sistema se abstiene (o devuelve vacío): correctitud
      "incorrecta" por regla; no hay fidelidad que medir.
    - Pregunta no respondible (tipo no-respondible): correcta si se abstiene, incorrecta si
      contesta (alucinación). Si contesta, SÍ se juzga su fidelidad.

SUBCOMANDOS (desde la raíz del proyecto; en Colab, con `python` en vez de `uv run python`)
    responder   Responde las preguntas del test set con el sistema actual y guarda un JSONL
                (con los fragmentos que vio el modelo). Se puede reanudar.
    muestrear   Elige las N respuestas que se anotan a mano y prepara los archivos de
                anotación (sin enseñar nada del juez). N = 30 por defecto.
    juzgar      Pasa el juez a las respuestas (todas, o solo las de una muestra) y resume.
    acuerdo     Compara el juez con una o dos anotaciones humanas.

    python src/evaluacion/juez.py responder --salida resultados/juez/respuestas_baseline.jsonl
    python src/evaluacion/juez.py muestrear --respuestas resultados/juez/respuestas_baseline.jsonl --salida resultados/juez/validacion
    python src/evaluacion/juez.py juzgar --respuestas resultados/juez/respuestas_baseline.jsonl --salida resultados/juez/juicios_baseline.jsonl
    python src/evaluacion/juez.py acuerdo --juez resultados/juez/juicios_baseline.jsonl --anotaciones resultados/juez/validacion/anotar_ana.csv

CONFIGURACIÓN: src/config/juez.toml (modelo, num_ctx, reintentos del formato) además de la
[llm] y [ollama] de generacion.toml, que el juez hereda salvo lo que juez.toml sobrescribe.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from comun.archivos import cargar_toml, leer_jsonl  # noqa: E402
from comun.chunks import PATRON_CHUNK_ID  # noqa: E402
from comun.llm import ErrorLLM, generar  # noqa: E402
from evaluacion.metricas import TESTSET_POR_DEFECTO, f1_y_recall_tokens, formatear, leer_testset, media  # noqa: E402
from generacion.prompt import formatear_bloque  # noqa: E402

CONFIG_GENERACION = "src/config/generacion.toml"
CONFIG_JUEZ = "src/config/juez.toml"

TIPO_NO_RESPONDIBLE = "no-respondible"

# Escalas ordinales (de mejor a peor) y la puntuación que se les da al promediar.
CORRECTITUD = ("correcta", "parcial", "incorrecta")
FIDELIDAD = ("fiel", "parcial", "no_fiel")
PUNTOS = {"correcta": 1.0, "fiel": 1.0, "parcial": 0.5, "incorrecta": 0.0, "no_fiel": 0.0}
CRITERIOS = {"correctitud": CORRECTITUD, "fidelidad": FIDELIDAD}

# Si el prompt llega a este porcentaje de num_ctx, Ollama puede haberlo recortado.
UMBRAL_RECORTE = 0.97
# Errores seguidos del LLM tras los cuales se aborta (Ollama apagado, modelo sin descargar).
MAX_ERRORES_SEGUIDOS = 3


# =============================================================================
# 1. PROMPTS
#    En inglés (como el corpus y el generador); la justificación la pide en español para
#    que podáis leerla al revisar los desacuerdos. La razón va ANTES del veredicto.
# =============================================================================

PROMPT_CORRECTITUD = """You are a strict grader for a question-answering system about the \
Harry Potter books and film scripts. You compare the SYSTEM ANSWER with the REFERENCE \
ANSWER written by the authors of the test.

Rules:
1. Judge only against the reference. Do NOT use your own knowledge of Harry Potter to \
decide what is true. If the system answer adds details that the reference does not \
mention, ignore them unless they contradict the reference.
2. Ignore wording, order, length and style. Only the facts matter.
3. Verdict:
   - "correcta": the system answer contains all the essential facts of the reference and \
nothing in it contradicts the reference.
   - "parcial": it contains some of the essential facts but misses at least one of them, \
or it mixes a correct fact with a wrong one.
   - "incorrecta": it misses the essential facts, contradicts the reference, or answers a \
different question.
4. If the question asks about both the book and the film script, the answer must cover \
BOTH to be "correcta". Covering only one of them is "parcial" at most.

Reply with ONLY a JSON object, with the reason first and the verdict last:
{"reason": "<one short sentence, in Spanish>", "verdict": "correcta" | "parcial" | "incorrecta"}"""

PROMPT_FIDELIDAD = """You check whether an ANSWER is faithful to the PASSAGES the system \
retrieved. You are NOT checking whether the answer is true in the real books or films, \
only whether the passages support it.

Rules:
1. Split the answer into its factual claims (who, what, where, how, why).
2. A claim is SUPPORTED only if the passages state it or it follows directly from them. A \
claim that is true in Harry Potter but does not appear in the passages is NOT supported: \
it comes from the model's memory.
3. Ignore style, hedging and anything that is not a factual claim.
4. Verdict:
   - "fiel": every factual claim is supported by the passages.
   - "parcial": most claims are supported but at least one is not.
   - "no_fiel": the main claims are not supported by the passages, or contradict them.

Reply with ONLY a JSON object, in this order:
{"unsupported": "<the claims that are not supported, or \\"none\\">", "reason": "<one short sentence, in Spanish>", "verdict": "fiel" | "parcial" | "no_fiel"}"""

RECORDATORIO_FORMATO = (
    "\n\nYour previous reply could not be read. Reply with ONLY the JSON object, with "
    "double quotes, no code fences and no text before or after it."
)


def quitar_citas(texto: str) -> str:
    """Quita los ids de chunk ([hp1:book:ch01:c002]) de una respuesta: son ruido para el juez."""
    texto = PATRON_CHUNK_ID.sub("", texto)
    texto = re.sub(r"\[[\s,;]*\]", "", texto)  # corchetes que se quedaron vacíos
    return re.sub(r"[ \t]{2,}", " ", texto).strip()


def prompt_correctitud(registro: dict, respuesta: str) -> tuple[str, str]:
    """(sistema, usuario) del juez de correctitud. Las comparativas llevan además la
    referencia de cada fuente, si el test set la trae."""
    partes = [f"QUESTION:\n{registro['question']}", f"REFERENCE ANSWER:\n{registro['reference_answer']}"]
    if registro.get("reference_book"):
        partes.append(f"REFERENCE ANSWER, BOOK PART:\n{registro['reference_book']}")
    if registro.get("reference_script"):
        partes.append(f"REFERENCE ANSWER, SCRIPT PART:\n{registro['reference_script']}")
    partes.append(f"SYSTEM ANSWER:\n{quitar_citas(respuesta)}")
    return PROMPT_CORRECTITUD, "\n\n".join(partes)


def pasajes_vistos(contextos: list[dict]) -> str:
    """Los fragmentos tal y como los vio el generador (mismo formato que prompt.py)."""
    libro = [c for c in contextos if c.get("source") == "book"]
    guion = [c for c in contextos if c.get("source") == "script"]
    return formatear_bloque("BOOK", libro) + "\n\n" + formatear_bloque("SCRIPT", guion)


def prompt_fidelidad(respuesta: str, contextos: list[dict]) -> tuple[str, str]:
    """(sistema, usuario) del juez de fidelidad: sin pregunta ni referencia."""
    usuario = f"PASSAGES:\n{pasajes_vistos(contextos)}\n\nANSWER:\n{quitar_citas(respuesta)}"
    return PROMPT_FIDELIDAD, usuario


# =============================================================================
# 2. LECTURA DEL VEREDICTO (lógica pura)
# =============================================================================

def normalizar_etiqueta(valor: str) -> str:
    return re.sub(r"[\s-]+", "_", str(valor).strip().lower())


def leer_veredicto(texto: str, niveles: tuple[str, ...]) -> dict | None:
    """Saca {verdict, reason, unsupported} del texto del juez, o None si no se puede leer.

    Acepta el JSON limpio, con texto o vallas ``` alrededor, y como último recurso busca
    "verdict": "..." con una expresión regular (JSON mal cerrado)."""
    objeto = None
    inicio, fin = texto.find("{"), texto.rfind("}")
    if inicio != -1 and fin > inicio:
        try:
            candidato = json.loads(texto[inicio : fin + 1])
            if isinstance(candidato, dict):
                objeto = candidato
        except json.JSONDecodeError:
            pass

    if objeto is not None:
        veredicto = normalizar_etiqueta(objeto.get("verdict", ""))
        razon = str(objeto.get("reason", "")).strip()
        no_respaldado = str(objeto.get("unsupported", "")).strip()
    else:
        encontrado = re.search(r'"verdict"\s*:\s*"([^"]+)"', texto)
        if not encontrado:
            return None
        veredicto = normalizar_etiqueta(encontrado.group(1))
        razon = no_respaldado = ""

    if veredicto not in niveles:
        return None
    return {"verdict": veredicto, "reason": razon, "unsupported": no_respaldado}


# =============================================================================
# 3. LLAMADA AL JUEZ
# =============================================================================

def config_del_juez(config_generacion: dict, config_juez: dict) -> dict:
    """generacion.toml con lo que juez.toml sobrescribe (modelo, num_ctx, max_tokens...)."""
    config = copy.deepcopy(config_generacion)
    config.setdefault("llm", {}).update(config_juez.get("llm", {}))
    modelo = config_juez.get("ollama", {}).get("modelo", "")
    if modelo:
        config.setdefault("ollama", {})["modelo"] = modelo
    return config


def preguntar_al_juez(sistema: str, usuario: str, niveles: tuple[str, ...], config: dict, reintentos_formato: int) -> dict:
    """Llama al juez y devuelve su veredicto, o un resultado "invalido" si, tras los
    reintentos, no contesta con un JSON legible. Lanza ErrorLLM si el LLM no responde."""
    contexto = int(config["llm"].get("num_ctx", 8192))
    recorte = False
    texto = ""
    for intento in range(reintentos_formato + 1):
        # El reintento cambia el prompt: con el mismo, la caché devolvería la misma respuesta.
        respuesta = generar(sistema, usuario + (RECORDATORIO_FORMATO if intento else ""), config)
        texto = respuesta.texto
        if respuesta.tokens_prompt and respuesta.tokens_prompt >= UMBRAL_RECORTE * contexto:
            recorte = True
        leido = leer_veredicto(texto, niveles)
        if leido:
            return {**leido, "metodo": "llm", "posible_recorte": recorte, "modelo": respuesta.modelo}
    return {
        "verdict": None, "reason": "", "unsupported": "", "metodo": "invalido",
        "posible_recorte": recorte, "modelo": respuesta.modelo, "texto_crudo": texto[:300],
    }


def juzgar_respuesta(registro: dict, respuesta: dict, config: dict, reintentos_formato: int, criterios: set[str]) -> dict:
    """Juicio completo de una respuesta. `registro` es la fila del test set y `respuesta`
    la del sistema (salida de `responder`)."""
    abstuvo = bool(respuesta.get("abstained"))
    vacia = bool(respuesta.get("empty")) or not respuesta.get("answer", "").strip()
    no_respondible = registro["type"] == TIPO_NO_RESPONDIBLE
    juicio: dict = {
        "qid": registro["qid"], "type": registro["type"], "question": registro["question"],
        "abstained": abstuvo or vacia, "correctitud": None, "fidelidad": None,
    }

    # --- correctitud ---
    if "correctitud" in criterios:
        if no_respondible:
            correcta = abstuvo or vacia
            juicio["correctitud"] = {
                "verdict": "correcta" if correcta else "incorrecta", "metodo": "regla",
                "reason": "se abstiene, como debe" if correcta else "contesta una pregunta sin respuesta en el corpus",
            }
        elif abstuvo or vacia:
            juicio["correctitud"] = {
                "verdict": "incorrecta", "metodo": "regla",
                "reason": "respuesta vacía" if vacia and not abstuvo else "se abstiene ante una pregunta que tiene respuesta",
            }
        else:
            sistema, usuario = prompt_correctitud(registro, respuesta["answer"])
            juicio["correctitud"] = preguntar_al_juez(sistema, usuario, CORRECTITUD, config, reintentos_formato)

    # --- fidelidad: solo si hay una respuesta que juzgar ---
    if "fidelidad" in criterios:
        if abstuvo or vacia:
            juicio["fidelidad"] = {"verdict": None, "metodo": "no_aplica", "reason": "no hay afirmaciones que comprobar"}
        else:
            sistema, usuario = prompt_fidelidad(respuesta["answer"], respuesta.get("contexts", []))
            juicio["fidelidad"] = preguntar_al_juez(sistema, usuario, FIDELIDAD, config, reintentos_formato)
    return juicio


# =============================================================================
# 4. RESUMEN (lógica pura)
# =============================================================================

def porcentaje(parte: int, total: int) -> str:
    return "-" if total == 0 else f"{100 * parte / total:.0f}%"


def resumir(juicios: list[dict]) -> str:
    """Tabla en markdown por tipo de pregunta y global."""
    grupos: dict[str, list[dict]] = defaultdict(list)
    for juicio in juicios:
        grupos[juicio["type"]].append(juicio)
    orden = sorted(grupos) + ["TOTAL"]
    grupos["TOTAL"] = list(juicios)

    def veredictos(grupo: list[dict], criterio: str) -> list[str]:
        return [j[criterio]["verdict"] for j in grupo if j.get(criterio) and j[criterio].get("verdict")]

    lineas = [
        "### Correctitud (por regla: abstención en respondible = incorrecta; no respondible: correcta si se abstiene)",
        "",
        "| Tipo | n | se abstiene | correcta | parcial | incorrecta | puntuación media | ilegibles |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for tipo in orden:
        grupo = grupos[tipo]
        v = veredictos(grupo, "correctitud")
        c = Counter(v)
        ilegibles = sum(1 for j in grupo if j.get("correctitud") and j["correctitud"]["metodo"] == "invalido")
        lineas.append(
            f"| {tipo} | {len(grupo)} | {porcentaje(sum(j['abstained'] for j in grupo), len(grupo))} | "
            f"{porcentaje(c['correcta'], len(v))} | {porcentaje(c['parcial'], len(v))} | "
            f"{porcentaje(c['incorrecta'], len(v))} | {formatear(media([PUNTOS[x] for x in v]))} | {ilegibles} |"
        )
    lineas += [
        "", "### Fidelidad (solo respuestas que no se abstienen)", "",
        "| Tipo | n juzgadas | fiel | parcial | no_fiel | puntuación media | ilegibles | posible recorte |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for tipo in orden:
        grupo = grupos[tipo]
        v = veredictos(grupo, "fidelidad")
        c = Counter(v)
        ilegibles = sum(1 for j in grupo if j.get("fidelidad") and j["fidelidad"]["metodo"] == "invalido")
        recortes = sum(1 for j in grupo if j.get("fidelidad") and j["fidelidad"].get("posible_recorte"))
        lineas.append(
            f"| {tipo} | {len(v)} | {porcentaje(c['fiel'], len(v))} | {porcentaje(c['parcial'], len(v))} | "
            f"{porcentaje(c['no_fiel'], len(v))} | {formatear(media([PUNTOS[x] for x in v]))} | {ilegibles} | {recortes} |"
        )
    lineas += ["", "Ilegibles = el juez no devolvió un JSON válido tras los reintentos; no cuentan en los porcentajes."]
    return "\n".join(lineas)


# =============================================================================
# 5. MUESTREO PARA ANOTAR A MANO (lógica pura)
# =============================================================================

def repartir_cupos(tamanos: dict[str, int], total: int) -> dict[str, int]:
    """Reparte `total` entre los estratos de forma proporcional a su tamaño (método del
    mayor resto), con al menos 1 por estrato y sin pasar del tamaño de cada uno."""
    total = min(total, sum(tamanos.values()))
    cupos = {e: min(1, t) for e, t in tamanos.items()}
    # Si no cabe ni uno por estrato, se quedan los estratos más grandes.
    if sum(cupos.values()) > total:
        for estrato in sorted(tamanos, key=lambda e: tamanos[e])[: sum(cupos.values()) - total]:
            cupos[estrato] = 0
    libres = total - sum(cupos.values())
    suma = sum(tamanos.values())
    ideal = {e: libres * t / suma for e, t in tamanos.items()}
    for estrato in cupos:
        cupos[estrato] = min(tamanos[estrato], cupos[estrato] + int(ideal[estrato]))
    # Lo que falta (por redondeo o por topes) va a los estratos con más hueco y más resto.
    while sum(cupos.values()) < total:
        candidatos = [e for e in cupos if cupos[e] < tamanos[e]]
        mejor = max(candidatos, key=lambda e: (ideal[e] - int(ideal[e]), tamanos[e] - cupos[e]))
        cupos[mejor] += 1
        ideal[mejor] = int(ideal[mejor])  # su resto ya está gastado
    return cupos


def elegir_repartidas(elementos: list[dict], cupo: int, clave) -> list[dict]:
    """Elige `cupo` elementos repartidos de menor a mayor `clave` (el primero y el último
    incluidos), para que la muestra tenga respuestas malas, medias y buenas."""
    ordenados = sorted(elementos, key=clave)
    if cupo >= len(ordenados):
        return ordenados
    if cupo == 1:
        return [ordenados[len(ordenados) // 2]]
    posiciones = sorted({round(i * (len(ordenados) - 1) / (cupo - 1)) for i in range(cupo)})
    # Si el redondeo repite posiciones, rellena con las más cercanas libres.
    libres = [i for i in range(len(ordenados)) if i not in posiciones]
    while len(posiciones) < cupo:
        posiciones.append(libres.pop(0))
    return [ordenados[i] for i in sorted(posiciones)]


# =============================================================================
# 6. ACUERDO JUEZ-HUMANO (lógica pura)
# =============================================================================

def matriz_confusion(a: list[str], b: list[str], niveles: tuple[str, ...]) -> list[list[int]]:
    """Filas = etiqueta de `a`, columnas = etiqueta de `b`."""
    indice = {n: i for i, n in enumerate(niveles)}
    matriz = [[0] * len(niveles) for _ in niveles]
    for x, y in zip(a, b):
        matriz[indice[x]][indice[y]] += 1
    return matriz


def kappa_cohen(matriz: list[list[int]], ponderado: bool = False) -> float | None:
    """Kappa de Cohen de una matriz de confusión. `ponderado` = pesos lineales (adecuado
    para escalas ordinales: confundir correcta con incorrecta pesa más que con parcial).
    None si no está definido (todas las etiquetas iguales o sin datos)."""
    k = len(matriz)
    n = sum(sum(fila) for fila in matriz)
    if n == 0:
        return None
    peso = lambda i, j: (1 - abs(i - j) / (k - 1)) if ponderado else float(i == j)  # noqa: E731
    filas = [sum(matriz[i]) for i in range(k)]
    columnas = [sum(matriz[i][j] for i in range(k)) for j in range(k)]
    observado = sum(peso(i, j) * matriz[i][j] for i in range(k) for j in range(k)) / n
    esperado = sum(peso(i, j) * filas[i] * columnas[j] for i in range(k) for j in range(k)) / n**2
    if esperado >= 1:
        return None
    return (observado - esperado) / (1 - esperado)


def acuerdo_simple(a: list[str], b: list[str]) -> float | None:
    return sum(x == y for x, y in zip(a, b)) / len(a) if a else None


# Alias aceptados al anotar a mano (una letra o la palabra, con o sin tilde).
ALIAS = {
    "correctitud": {"c": "correcta", "correcta": "correcta", "p": "parcial", "parcial": "parcial", "i": "incorrecta", "incorrecta": "incorrecta"},
    "fidelidad": {"f": "fiel", "fiel": "fiel", "p": "parcial", "parcial": "parcial", "n": "no_fiel", "no_fiel": "no_fiel", "nofiel": "no_fiel"},
}


def leer_anotaciones(ruta: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    """{qid: {criterio: etiqueta}} de un CSV de anotación, y los avisos de etiquetas ilegibles.
    Una celda vacía significa "no anotado" y se ignora."""
    anotaciones: dict[str, dict[str, str]] = {}
    avisos = []
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            qid = (fila.get("qid") or "").strip()
            if not qid:
                continue
            for criterio, alias in ALIAS.items():
                crudo = (fila.get(criterio) or "").strip()
                if not crudo:
                    continue
                etiqueta = alias.get(normalizar_etiqueta(crudo))
                if etiqueta is None:
                    avisos.append(f"{ruta.name}: {qid} {criterio}: '{crudo}' no es una etiqueta válida (se ignora)")
                else:
                    anotaciones.setdefault(qid, {})[criterio] = etiqueta
    return anotaciones, avisos


def comparar_etiquetas(a: dict[str, dict[str, str]], b: dict[str, dict[str, str]], criterio: str) -> tuple[list[str], list[str], list[str]]:
    """Etiquetas de `a` y `b` en los qid que ambos tienen para `criterio`."""
    qids = sorted(q for q in a if q in b and criterio in a[q] and criterio in b[q])
    return qids, [a[q][criterio] for q in qids], [b[q][criterio] for q in qids]


def texto_comparacion(titulo: str, criterio: str, qids: list[str], a: list[str], b: list[str], nombre_a: str, nombre_b: str) -> list[str]:
    niveles = CRITERIOS[criterio]
    lineas = [f"#### {titulo}", ""]
    if not qids:
        return lineas + ["Sin respuestas anotadas en común.", ""]
    matriz = matriz_confusion(a, b, niveles)
    k, kw = kappa_cohen(matriz), kappa_cohen(matriz, ponderado=True)
    lineas += [
        f"n = {len(qids)} · acuerdo = {formatear(acuerdo_simple(a, b), 2)} · "
        f"kappa = {formatear(k, 2)} · kappa ponderado (lineal) = {formatear(kw, 2)}"
        + ("  (kappa no definido: una sola etiqueta en toda la muestra)" if k is None else ""),
        "",
        f"| filas: {nombre_a} \\ columnas: {nombre_b} | " + " | ".join(niveles) + " |",
        "|---|" + "---|" * len(niveles),
    ]
    for nivel, fila in zip(niveles, matriz):
        lineas.append(f"| {nivel} | " + " | ".join(map(str, fila)) + " |")
    return lineas + [""]


# =============================================================================
# 7. SUBCOMANDOS
# =============================================================================

def comprobar_coherencia(respuestas: list[dict], test: dict[str, dict], archivo: str) -> None:
    """Para si las respuestas guardadas no son de las preguntas del test set actual.

    Los qid solo son números: si el test set cambió (otras preguntas con los mismos qid)
    sin borrar el JSONL, se mezclarían respuestas de una pregunta con la referencia de otra.
    """
    distintas = [
        r["qid"] for r in respuestas
        if r["qid"] in test and r.get("question") and r["question"].strip() != test[r["qid"]]["question"].strip()
    ]
    if distintas:
        ejemplo = distintas[0]
        sys.exit(
            f"{archivo}: {len(distintas)} respuestas son de OTRAS preguntas que las del test set actual "
            f"(p. ej. {ejemplo}: '{respuestas_por_qid(respuestas)[ejemplo]['question'][:60]}...' frente a "
            f"'{test[ejemplo]['question'][:60]}...').\n"
            f"Se cambió el test set después de generar las respuestas. Borra {archivo} y vuelve a empezar "
            f"(las respuestas que no cambian salen de la caché del LLM)."
        )


def respuestas_por_qid(respuestas: list[dict]) -> dict[str, dict]:
    return {r["qid"]: r for r in respuestas}


def registros_por_qid(ruta: Path, split: str) -> dict[str, dict]:
    return {r["qid"]: r for r in leer_testset(ruta, split)}


def leer_hechos(ruta: Path) -> dict[str, dict]:
    """{qid: registro} de un JSONL de salida ya empezado (vacío si no existe)."""
    if not ruta.exists():
        return {}
    return {r["qid"]: r for r in leer_jsonl(ruta)}


def comando_responder(args: argparse.Namespace) -> None:
    if args.split in ("test", "all") and not args.confirmo_test:
        sys.exit("El split test se usa UNA sola vez, al final, con la configuración ya elegida con dev.\n"
                 "Si de verdad es esa pasada, añade --confirmo-test.")
    registros = leer_testset(Path(args.testset), args.split)
    if args.limite:
        registros = registros[: args.limite]
    destino = Path(args.salida)
    hechos = leer_hechos(destino)
    comprobar_coherencia(list(hechos.values()), {r["qid"]: r for r in registros}, str(destino))
    pendientes = [r for r in registros if r["qid"] not in hechos]
    print(f"{len(registros)} preguntas ({args.split}); {len(hechos)} ya respondidas en {destino}; quedan {len(pendientes)}")
    if not pendientes:
        return

    # Import tardío: arrastra el buscador (numpy, sentence-transformers, índices).
    from generacion.responder import Respondedor  # noqa: E402

    config = cargar_toml(args.config)
    respondedor = Respondedor(config)
    buscador = respondedor.buscador
    sistema = {
        "estrategia": respondedor.modo, "por_source": respondedor.por_source,
        "busqueda": buscador.modo, "filtros": buscador.filtros_activos, "rerank": buscador.rerank_activo,
        "reformulacion_activa": buscador.parametros_reformulacion.activa, "modelo": config["ollama"]["modelo"],
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("a", encoding="utf-8") as archivo:
        for i, registro in enumerate(pendientes, 1):
            inicio = time.time()
            try:
                resultado = respondedor.responder(registro["question"])
            except ErrorLLM as error:
                sys.exit(f"Fallo del LLM en {registro['qid']}: {error}\nLo ya respondido está guardado: vuelve a lanzar el mismo comando para continuar.")
            salida = {
                "qid": registro["qid"], "type": registro["type"], "split": registro.get("split", "dev"),
                "sistema": sistema, **resultado,
            }
            archivo.write(json.dumps(salida, ensure_ascii=False) + "\n")
            archivo.flush()
            estado = "abstención" if resultado["abstained"] else "respuesta"
            print(f"[{i}/{len(pendientes)}] {registro['qid']} {registro['type']}: {estado} ({time.time() - inicio:.0f}s)")


def comando_muestrear(args: argparse.Namespace) -> None:
    respuestas = leer_jsonl(Path(args.respuestas))
    test = registros_por_qid(Path(args.testset), "all")
    comprobar_coherencia(respuestas, test, args.respuestas)
    azar = random.Random(args.semilla)

    elegibles = []
    for r in respuestas:
        registro = test.get(r["qid"])
        if registro is None or r.get("abstained") or r.get("empty"):
            continue
        if registro["type"] == TIPO_NO_RESPONDIBLE and not args.incluir_no_respondibles:
            continue
        f1, _ = f1_y_recall_tokens(r["answer"], registro.get("reference_answer", ""))
        elegibles.append({"qid": r["qid"], "tipo": registro["type"], "f1": f1, "desempate": azar.random()})
    if not elegibles:
        sys.exit("No hay respuestas elegibles (todas se abstienen o están vacías).")

    por_tipo: dict[str, list[dict]] = defaultdict(list)
    for e in elegibles:
        por_tipo[e["tipo"]].append(e)
    cupos = repartir_cupos({t: len(v) for t, v in por_tipo.items()}, args.n)
    elegidas = []
    for tipo, cupo in cupos.items():
        elegidas += elegir_repartidas(por_tipo[tipo], cupo, clave=lambda e: (e["f1"], e["desempate"]))
    azar.shuffle(elegidas)  # el orden de anotación no debe revelar el F1

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    por_qid = {r["qid"]: r for r in respuestas}
    (salida / "muestra_qids.txt").write_text("\n".join(e["qid"] for e in elegidas) + "\n", encoding="utf-8")
    with (salida / "anotar_PLANTILLA.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(["qid", "tipo", "pregunta", "correctitud", "fidelidad", "comentario"])
        for e in elegidas:
            escritor.writerow([e["qid"], e["tipo"], test[e["qid"]]["question"], "", "", ""])
    (salida / "leer_para_anotar.md").write_text(texto_para_anotar(elegidas, por_qid, test), encoding="utf-8")

    print(f"Muestra de {len(elegidas)} respuestas en {salida}/")
    for tipo, cupo in sorted(cupos.items()):
        print(f"  {tipo}: {cupo} de {len(por_tipo[tipo])}")
    print("Siguiente: cada anotador copia anotar_PLANTILLA.csv a anotar_<nombre>.csv y lo rellena leyendo leer_para_anotar.md.")
    print("NO ejecutéis el juez hasta haber anotado: así no os influye.")


def texto_para_anotar(elegidas: list[dict], respuestas: dict[str, dict], test: dict[str, dict]) -> str:
    """Markdown con lo que necesita quien anota: pregunta, referencia, respuesta y pasajes."""
    lineas = [
        "# Anotación a ciegas para validar el juez", "",
        "Rellena `anotar_<tu nombre>.csv` (columnas `correctitud` y `fidelidad`). NO mires lo que dice el juez.", "",
        "## Criterios (los mismos que usa el juez)", "",
        "**Correctitud** (compara la respuesta del sistema con la REFERENCIA; no uses lo que sabes de Harry Potter):",
        "- `correcta` (c): tiene todos los datos esenciales de la referencia y nada la contradice. Da igual el estilo y la longitud.",
        "- `parcial` (p): tiene algunos datos esenciales pero falta alguno, o mezcla un dato correcto con uno erróneo.",
        "- `incorrecta` (i): no tiene los datos esenciales, contradice la referencia o responde otra cosa.",
        "- Si la pregunta pide libro Y guion, tiene que cubrir las dos fuentes para ser `correcta`; con una sola, `parcial` como máximo.", "",
        "**Fidelidad** (compara la respuesta con los PASAJES que vio el modelo; no importa si es verdad en el libro, solo si los pasajes lo dicen):",
        "- `fiel` (f): cada afirmación está en los pasajes o se deduce directamente de ellos.",
        "- `parcial` (p): casi todas, pero al menos una no está respaldada (viene de la memoria del modelo).",
        "- `no_fiel` (n): las afirmaciones principales no están en los pasajes o los contradicen.", "",
        "Truco para la fidelidad: busca (Ctrl+F) los nombres y datos clave de la respuesta en los pasajes.", "", "---", "",
    ]
    for numero, e in enumerate(elegidas, 1):
        registro, respuesta = test[e["qid"]], respuestas[e["qid"]]
        citados = set(respuesta.get("citations", []))
        contextos = respuesta.get("contexts", [])
        primeros = [c for c in contextos if c["chunk_id"] in citados]
        resto = [c for c in contextos if c["chunk_id"] not in citados]
        lineas += [f"## {numero}. {e['qid']} · {e['tipo']}", "", f"**Pregunta:** {registro['question']}", "",
                   f"**Referencia:** {registro['reference_answer']}", ""]
        if registro.get("reference_book"):
            lineas += [f"- Referencia, parte del libro: {registro['reference_book']}"]
        if registro.get("reference_script"):
            lineas += [f"- Referencia, parte del guion: {registro['reference_script']}"]
        lineas += ["", f"**Respuesta del sistema:** {respuesta['answer']}", "", "**Pasajes citados por la respuesta:**", ""]
        lineas += [f"> `{c['chunk_id']}` {' '.join(c['text'].split())}" for c in primeros] or ["> (ninguno)"]
        lineas += ["", f"**Otros pasajes que vio el modelo ({len(resto)}):**", ""]
        lineas += [f"> `{c['chunk_id']}` {' '.join(c['text'].split())}" for c in resto] or ["> (ninguno)"]
        lineas += ["", "---", ""]
    return "\n".join(lineas)


def comando_juzgar(args: argparse.Namespace) -> None:
    criterios = {c.strip() for c in args.criterios.split(",") if c.strip()}
    desconocidos = criterios - set(CRITERIOS)
    if desconocidos or not criterios:
        sys.exit(f"--criterios: valores válidos {sorted(CRITERIOS)}; recibido {sorted(desconocidos) or 'nada'}")
    respuestas = leer_jsonl(Path(args.respuestas))
    test = registros_por_qid(Path(args.testset), "all")
    comprobar_coherencia(respuestas, test, args.respuestas)
    if args.qids_de:
        permitidos = {linea.strip() for linea in Path(args.qids_de).read_text(encoding="utf-8").splitlines() if linea.strip()}
        respuestas = [r for r in respuestas if r["qid"] in permitidos]
    sin_registro = [r["qid"] for r in respuestas if r["qid"] not in test]
    if sin_registro:
        sys.exit(f"Estos qid no están en el test set {args.testset}: {sin_registro[:5]}")

    config_juez = cargar_toml(args.config_juez)
    config = config_del_juez(cargar_toml(args.config), config_juez)
    reintentos = int(config_juez.get("juez", {}).get("reintentos_formato", 1))
    destino = Path(args.salida)
    if args.rehacer and destino.exists():
        destino.unlink()
    hechos = leer_hechos(destino)
    pendientes = [r for r in respuestas if r["qid"] not in hechos]
    print(f"Juez: {config['ollama']['modelo']} · {len(respuestas)} respuestas; {len(hechos)} ya juzgadas; quedan {len(pendientes)}")

    destino.parent.mkdir(parents=True, exist_ok=True)
    errores_seguidos = 0
    with destino.open("a", encoding="utf-8") as archivo:
        for i, respuesta in enumerate(pendientes, 1):
            try:
                juicio = juzgar_respuesta(test[respuesta["qid"]], respuesta, config, reintentos, criterios)
                errores_seguidos = 0
            except ErrorLLM as error:
                errores_seguidos += 1
                print(f"  {respuesta['qid']}: el LLM no respondió ({error})", file=sys.stderr)
                if errores_seguidos >= MAX_ERRORES_SEGUIDOS:
                    sys.exit("Demasiados errores seguidos: ¿está Ollama en marcha y el modelo descargado? Lo ya juzgado está guardado.")
                continue
            juicio["modelo_juez"] = config["ollama"]["modelo"]
            juicio["modelo_generador"] = (respuesta.get("sistema") or {}).get("modelo", respuesta.get("model"))
            archivo.write(json.dumps(juicio, ensure_ascii=False) + "\n")
            archivo.flush()
            etiquetas = " · ".join(f"{c}: {(juicio[c] or {}).get('verdict')}" for c in sorted(criterios))
            print(f"[{i}/{len(pendientes)}] {respuesta['qid']} {etiquetas}")

    juicios = leer_jsonl(destino)
    tabla = resumir(juicios)
    resumen = destino.with_name(destino.stem + "_resumen.md")
    mismo_modelo = bool(juicios) and juicios[0].get("modelo_juez") == juicios[0].get("modelo_generador")
    nota = ("\n\nAviso: el juez es el mismo modelo que generó las respuestas (autopreferencia posible). "
            "Anótalo como limitación en la memoria.") if mismo_modelo else ""
    resumen.write_text(f"# Resumen del juez ({len(juicios)} respuestas)\n\n{tabla}{nota}\n", encoding="utf-8")
    print("\n" + tabla + nota + f"\n\nResumen guardado en {resumen}")


def comando_acuerdo(args: argparse.Namespace) -> None:
    juicios = {j["qid"]: j for j in leer_jsonl(Path(args.juez))}
    # Solo se compara lo que decidió el LLM: las reglas (abstención) no son del juez.
    del_juez: dict[str, dict[str, str]] = {}
    razones: dict[tuple[str, str], str] = {}
    for qid, juicio in juicios.items():
        for criterio in CRITERIOS:
            sub = juicio.get(criterio)
            if sub and sub.get("metodo") == "llm" and sub.get("verdict"):
                del_juez.setdefault(qid, {})[criterio] = sub["verdict"]
                razones[(qid, criterio)] = sub.get("reason", "")

    humanos: dict[str, dict[str, dict[str, str]]] = {}
    avisos: list[str] = []
    for ruta in args.anotaciones:
        anotaciones, nuevos = leer_anotaciones(Path(ruta))
        humanos[Path(ruta).stem] = anotaciones
        avisos += nuevos

    lineas = ["# Acuerdo del juez con las anotaciones humanas", ""]
    for aviso in avisos:
        lineas.append(f"- AVISO: {aviso}")
    for nombre, anotaciones in humanos.items():
        sin_juzgar = [q for q in anotaciones if q not in juicios]
        if sin_juzgar:
            lineas.append(f"- AVISO: {nombre}: {len(sin_juzgar)} qid anotados no están en el JSONL del juez (¿falta ejecutarlo sobre la muestra?)")
    lineas.append("")

    desacuerdos = []
    for criterio, niveles in CRITERIOS.items():
        lineas += [f"## {criterio.capitalize()}", ""]
        for nombre, anotaciones in humanos.items():
            qids, humano, juez = comparar_etiquetas(anotaciones, del_juez, criterio)
            lineas += texto_comparacion(f"Juez frente a {nombre}", criterio, qids, humano, juez, nombre, "juez")
            desacuerdos += [(nombre, criterio, q, h, j) for q, h, j in zip(qids, humano, juez) if h != j]
        if len(humanos) == 2:
            (n1, a1), (n2, a2) = humanos.items()
            qids, x, y = comparar_etiquetas(a1, a2, criterio)
            lineas += texto_comparacion(f"Entre anotadores: {n1} frente a {n2} (techo de acuerdo realista)", criterio, qids, x, y, n1, n2)

    lineas += ["## Desacuerdos (para revisar el prompt)", ""]
    if desacuerdos:
        lineas += ["| anotador | criterio | qid | humano | juez | razón del juez |", "|---|---|---|---|---|---|"]
        for nombre, criterio, qid, h, j in desacuerdos:
            lineas.append(f"| {nombre} | {criterio} | {qid} | {h} | {j} | {razones.get((qid, criterio), '').replace('|', '/')} |")
    else:
        lineas.append("Ninguno.")
    lineas += ["", "Qué mirar: no basta el kappa. Si el juez confunde sistemáticamente `parcial` con `correcta` (o al revés), "
               "el prompt necesita definiciones más claras de 'dato esencial'. Con n pequeño el kappa es muy inestable: "
               "reportad también el acuerdo simple y la matriz."]

    texto = "\n".join(lineas)
    print(texto)
    if args.salida:
        Path(args.salida).parent.mkdir(parents=True, exist_ok=True)
        Path(args.salida).write_text(texto + "\n", encoding="utf-8")
        print(f"\nGuardado en {args.salida}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Juez LLM (correctitud y fidelidad) y su validación contra anotaciones humanas.")
    sub = parser.add_subparsers(dest="comando", required=True)

    r = sub.add_parser("responder", help="Responde el test set con el sistema actual")
    r.add_argument("--testset", default=TESTSET_POR_DEFECTO)
    r.add_argument("--split", default="dev", help="dev (por defecto), test o all")
    r.add_argument("--confirmo-test", action="store_true", help="Necesario para usar test (una sola pasada, al final)")
    r.add_argument("--config", default=CONFIG_GENERACION)
    r.add_argument("--salida", required=True, help="JSONL de respuestas (se reanuda si ya existe)")
    r.add_argument("--limite", type=int, default=0, help="Solo las N primeras preguntas (para probar)")
    r.set_defaults(funcion=comando_responder)

    m = sub.add_parser("muestrear", help="Elige las respuestas a anotar a mano")
    m.add_argument("--respuestas", required=True)
    m.add_argument("--testset", default=TESTSET_POR_DEFECTO)
    m.add_argument("--n", type=int, default=30)
    m.add_argument("--semilla", type=int, default=0)
    m.add_argument("--incluir-no-respondibles", action="store_true", help="Por defecto se excluyen: su correctitud es una regla, no del juez")
    m.add_argument("--salida", required=True, help="Carpeta donde dejar los archivos de anotación")
    m.set_defaults(funcion=comando_muestrear)

    j = sub.add_parser("juzgar", help="Pasa el juez a las respuestas")
    j.add_argument("--respuestas", required=True)
    j.add_argument("--testset", default=TESTSET_POR_DEFECTO)
    j.add_argument("--config", default=CONFIG_GENERACION)
    j.add_argument("--config-juez", default=CONFIG_JUEZ)
    j.add_argument("--salida", required=True, help="JSONL de juicios (se reanuda si ya existe)")
    j.add_argument("--qids-de", default=None, help="Solo los qid de este archivo (p. ej. validacion/muestra_qids.txt)")
    j.add_argument("--criterios", default="correctitud,fidelidad")
    j.add_argument("--rehacer", action="store_true", help="Borra la salida y empieza de cero (p. ej. tras cambiar el prompt)")
    j.set_defaults(funcion=comando_juzgar)

    a = sub.add_parser("acuerdo", help="Compara el juez con anotaciones humanas")
    a.add_argument("--juez", required=True, help="JSONL de juicios")
    a.add_argument("--anotaciones", required=True, nargs="+", help="Uno o dos CSV de anotación rellenados")
    a.add_argument("--salida", default=None, help="Guarda el informe en markdown")
    a.set_defaults(funcion=comando_acuerdo)

    args = parser.parse_args()
    args.funcion(args)


if __name__ == "__main__":
    main()