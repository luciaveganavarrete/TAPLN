"""Juez LLM: correctitud y fidelidad de las respuestas, y su validación contra un anotador.

    correctitud  ¿dice lo mismo que la respuesta de referencia?         correcta / incorrecta
    fidelidad    ¿lo que afirma lo dicen los pasajes que CITA?          fiel / no_fiel

Se resuelven por regla, sin llamar al LLM:
    - respondible y el sistema se abstiene         -> correctitud "incorrecta"
    - no respondible: correcta si se abstiene, incorrecta si contesta
    - contesta pero no cita ningún pasaje          -> fidelidad "no_fiel"
Criterios y casos límite: src/evaluacion/guia-anotacion.md.

SUBCOMANDOS (desde la raíz del proyecto; en Colab, `python` en vez de `uv run python`)
    responder  Responde el test set con el sistema actual (JSONL, se reanuda si se corta).
    muestrear  Elige N respuestas (por tipo) y deja los archivos para anotarlas sin ver al juez.
    juzgar     Pasa el juez a las respuestas (todas, o solo las de una muestra).
    acuerdo    Compara el juez con uno o más anotadores (acuerdo, kappa, desacuerdos).
    comparar   Compara configuraciones con el juez (diferencia pareada; IC95 y p solo en test).

    python src/evaluacion/juez.py responder --salida resultados/juez/respuestas_baseline.jsonl
    python src/evaluacion/juez.py muestrear --respuestas resultados/juez/respuestas_baseline.jsonl --salida resultados/juez/validacion
    python src/evaluacion/juez.py juzgar --respuestas resultados/juez/respuestas_baseline.jsonl --qids-de resultados/juez/validacion/muestra_qids.txt --salida resultados/juez/juicios_muestra.jsonl
    python src/evaluacion/juez.py acuerdo --juez resultados/juez/juicios_muestra.jsonl --anotaciones resultados/juez/validacion/anotar_ana.csv
    python src/evaluacion/juez.py comparar --base resultados/juez/juicios_ps8.jsonl --brazos resultados/juez/juicios_ps5.jsonl

CONFIGURACIÓN: src/config/juez.toml (modelo, num_ctx, reintentos) sobre la [llm] y [ollama] de generacion.toml.
"""

from __future__ import annotations

import argparse
import copy
import csv
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from comun.archivos import cargar_toml, leer_jsonl  # noqa: E402
from comun.chunks import PATRON_CHUNK_ID  # noqa: E402
from comun.llm import generar  # noqa: E402
from evaluacion.metricas import TESTSET_POR_DEFECTO, comparar_pareado, leer_testset  # noqa: E402
from generacion.prompt import extraer_citas  # noqa: E402

TESTSET = TESTSET_POR_DEFECTO
CONFIG_GENERACION = "src/config/generacion.toml"
CONFIG_JUEZ = "src/config/juez.toml"
NO_RESPONDIBLE = "no-respondible"

# Etiquetas de cada criterio; la positiva va primero.
CRITERIOS = {"correctitud": ("correcta", "incorrecta"), "fidelidad": ("fiel", "no_fiel")}

# Regla de decisión en dev (fijada antes de mirar los resultados de la fase B): un brazo solo cuenta
# como mejora (o empeora) si el balance neto (mejoran - empeoran) es de al menos MARGEN_NETO preguntas
# y además supera FACTOR_RUIDO veces la raíz de las preguntas que cambian de veredicto. Si los dos
# brazos fueran iguales, el neto variaría por azar con una desviación típica igual a esa raíz.
# Calibrado con la fase A: es la regla que da el mismo veredicto con k = 8 y con k = 10 en las 14
# comparaciones (ver src/evaluacion/experimentos.md, sección 2).
MARGEN_NETO = 5
FACTOR_RUIDO = 1.5


def umbral_neto(mejoran: int, empeoran: int, minimo: int = MARGEN_NETO) -> int:
    """Balance neto mínimo (en valor absoluto) para leer una diferencia como mejora o empeora en dev:
    al menos `minimo` y estrictamente más de FACTOR_RUIDO * raíz(mejoran + empeoran)."""
    return max(minimo, math.floor(FACTOR_RUIDO * math.sqrt(mejoran + empeoran)) + 1)

# =============================================================================
# 1. PROMPTS (en inglés, como el corpus; la razón, en español, va ANTES del veredicto)
# =============================================================================

PROMPT_CORRECTITUD = """You are a strict grader for a question-answering system about the \
Harry Potter books and film scripts. You compare the SYSTEM ANSWER with the REFERENCE \
ANSWER written by the authors of the test.

Rules:
1. Judge only against the reference. Do NOT use your own knowledge of Harry Potter to \
decide what is true. If the system answer adds details that the reference does not \
mention, ignore them unless they contradict the reference.
2. Ignore wording, order, length and style. Only the facts matter.
3. Verdict (there is no middle option):
   - "correcta": the system answer contains all the essential facts of the reference and \
nothing in it contradicts the reference. Essential facts are the ones the QUESTION asks \
for (if it asks who and why, both parts). Details of the reference that the question does \
not ask for are context: missing them does not make the answer incorrect.
   - "incorrecta": anything else. It misses at least one essential fact, it mixes a \
correct fact with a wrong one, it contradicts the reference, or it answers a different \
question.
4. If the question asks about both the book and the film script, the answer must cover \
BOTH to be "correcta". Covering only one of them is "incorrecta".
5. An answer that says it cannot find the information is "incorrecta".

Reply with ONLY a JSON object, with the reason first and the verdict last:
{"reason": "<one short sentence, in Spanish>", "verdict": "correcta" | "incorrecta"}"""

PROMPT_FIDELIDAD = """You check whether an ANSWER is faithful to the PASSAGES it cites. You \
are NOT checking whether the answer is true in the real books or films, only whether the \
passages support it.

Rules:
1. Split the answer into its factual claims (who, what, where, how, why).
2. A claim is SUPPORTED only if the passages state it or it follows directly from them. A \
claim that is true in Harry Potter but does not appear in the passages is NOT supported: \
it comes from the model's memory.
3. Check every specific detail of a claim separately: who does it, to whom, in what \
order, where, how and why. A claim is NOT supported if the passages describe the same \
scene but give a different person, a different order of events or no reason. Being \
plausible, or fitting the scene, is not enough.
4. Reasons and motives ("so that...", "because...") must be in the passages. If the \
answer explains why something happened and the passages only show that it happened, the \
explanation is NOT supported.
5. Ignore style, hedging and anything that is not a factual claim.
6. Verdict (there is no middle option):
   - "fiel": every factual claim is supported by the passages.
   - "no_fiel": at least one factual claim is not supported by the passages, or it \
contradicts them.

Example (invented, only to show the format):
PASSAGES:
Tom hands Anna a key. TOM: Open the door.

ANSWER:
Anna hands Tom a key so that he can leave.

{"unsupported": "Anna hands Tom a key (the passages say Tom hands it to Anna); the reason \
'so that he can leave' is not in the passages", "reason": "Cambia quién da la llave e \
inventa el motivo.", "verdict": "no_fiel"}

Reply with ONLY a JSON object, in this order:
{"unsupported": "<the claims that are not supported, or \\"none\\">", "reason": "<one short sentence, in Spanish>", "verdict": "fiel" | "no_fiel"}"""

RECORDATORIO_FORMATO = (
    "\n\nYour previous reply could not be read. Reply with ONLY the JSON object, with "
    "double quotes, no code fences and no text before or after it."
)


def quitar_citas(texto: str) -> str:
    """Quita los ids de chunk ([hp1:book:ch01:c002]) de la respuesta: son ruido para el juez."""
    texto = PATRON_CHUNK_ID.sub("", texto)
    return re.sub(r"\[[\s,;]*\]", "", texto).strip()


def chunks_citados(respuesta: dict) -> list[dict]:
    """Los chunks que la respuesta cita (solo ids que estaban en el contexto).
    En "por_fuente" la respuesta final puede no traer citas: se usan las de las respuestas
    del libro y del guion que la generaron."""
    por_id = {c["chunk_id"]: c for c in respuesta.get("contexts", [])}
    ids = list(respuesta.get("citations") or [])
    if not ids and respuesta.get("strategy") == "por_fuente":
        ids = extraer_citas(" ".join(str(respuesta.get(k) or "") for k in ("book_answer", "script_answer")))
    return [por_id[i] for i in dict.fromkeys(ids) if i in por_id]


def prompt_correctitud(registro: dict, respuesta: str) -> tuple[str, str]:
    partes = [f"QUESTION:\n{registro['question']}", f"REFERENCE ANSWER:\n{registro['reference_answer']}"]
    if registro.get("reference_book"):
        partes.append(f"REFERENCE ANSWER, BOOK PART:\n{registro['reference_book']}")
    if registro.get("reference_script"):
        partes.append(f"REFERENCE ANSWER, SCRIPT PART:\n{registro['reference_script']}")
    partes.append(f"SYSTEM ANSWER:\n{quitar_citas(respuesta)}")
    return PROMPT_CORRECTITUD, "\n\n".join(partes)


def prompt_fidelidad(respuesta: str, chunks: list[dict]) -> tuple[str, str]:
    pasajes = "\n\n".join(f"[{c['chunk_id']}]\n{c['text'].strip()}" for c in chunks)
    return PROMPT_FIDELIDAD, f"PASSAGES:\n{pasajes}\n\nANSWER:\n{quitar_citas(respuesta)}"


# =============================================================================
# 2. EL JUEZ
# =============================================================================

def etiqueta(crudo: str, niveles: tuple[str, ...]) -> str | None:
    """La etiqueta que designa `crudo` (palabra o inicial, sin importar mayúsculas), o None."""
    x = re.sub(r"[\s-]+", "_", crudo.strip().lower())
    return next((n for n in niveles if x in (n, n[0])), None)


def leer_veredicto(texto: str, niveles: tuple[str, ...]) -> dict | None:
    """{verdict, reason} del texto del juez (JSON limpio, con vallas, o mal cerrado), o None."""
    try:
        objeto = json.loads(texto[texto.find("{") : texto.rfind("}") + 1])
    except json.JSONDecodeError:
        objeto = None
    if isinstance(objeto, dict):
        veredicto, razon = etiqueta(str(objeto.get("verdict", "")), niveles), str(objeto.get("reason", ""))
    else:
        encontrado = re.search(r'"verdict"\s*:\s*"([^"]+)"', texto)
        veredicto, razon = (etiqueta(encontrado.group(1), niveles) if encontrado else None), ""
    return {"verdict": veredicto, "reason": razon} if veredicto else None


def config_del_juez(config_generacion: dict, config_juez: dict) -> dict:
    """generacion.toml con lo que juez.toml sobrescribe (modelo, num_ctx, max_tokens...)."""
    config = copy.deepcopy(config_generacion)
    config.setdefault("llm", {}).update(config_juez.get("llm", {}))
    if config_juez.get("ollama", {}).get("modelo"):
        config.setdefault("ollama", {})["modelo"] = config_juez["ollama"]["modelo"]
    return config


def preguntar_al_juez(sistema: str, usuario: str, niveles: tuple[str, ...], config: dict, reintentos: int) -> dict:
    """Llama al juez; si no contesta un JSON legible, reintenta y al final devuelve "invalido"."""
    for intento in range(reintentos + 1):
        # El reintento cambia el prompt: con el mismo, la caché devolvería la misma respuesta mala.
        texto = generar(sistema, usuario + (RECORDATORIO_FORMATO if intento else ""), config).texto
        leido = leer_veredicto(texto, niveles)
        if leido:
            return {**leido, "metodo": "llm"}
    return {"verdict": None, "reason": "", "metodo": "invalido"}


def juzgar_respuesta(registro: dict, respuesta: dict, config: dict, reintentos: int) -> dict:
    """Juicio de una respuesta (`registro` = fila del test set, `respuesta` = salida de `responder`)."""
    sin_respuesta = bool(respuesta.get("abstained") or respuesta.get("empty") or not respuesta.get("answer", "").strip())
    juicio = {"qid": registro["qid"], "type": registro["type"], "abstained": sin_respuesta}

    if registro["type"] == NO_RESPONDIBLE:
        juicio["correctitud"] = {"verdict": "incorrecta" if not sin_respuesta else "correcta", "metodo": "regla",
                                 "reason": "contesta una pregunta sin respuesta en el corpus" if not sin_respuesta else "se abstiene, como debe"}
    elif sin_respuesta:
        juicio["correctitud"] = {"verdict": "incorrecta", "metodo": "regla", "reason": "se abstiene o está vacía"}
    else:
        sistema, usuario = prompt_correctitud(registro, respuesta["answer"])
        juicio["correctitud"] = preguntar_al_juez(sistema, usuario, CRITERIOS["correctitud"], config, reintentos)

    chunks = [] if sin_respuesta else chunks_citados(respuesta)
    if sin_respuesta:
        juicio["fidelidad"] = {"verdict": None, "metodo": "no_aplica", "reason": "no hay afirmaciones que comprobar"}
    elif not chunks:
        juicio["fidelidad"] = {"verdict": "no_fiel", "metodo": "regla", "reason": "no cita ningún pasaje"}
    else:
        sistema, usuario = prompt_fidelidad(respuesta["answer"], chunks)
        juicio["fidelidad"] = preguntar_al_juez(sistema, usuario, CRITERIOS["fidelidad"], config, reintentos)
    return juicio


def resumir(juicios: list[dict]) -> str:
    """Tabla en markdown por tipo de pregunta y total."""
    grupos: dict[str, list[dict]] = defaultdict(list)
    for j in juicios:
        grupos[j["type"]].append(j)
    grupos["TOTAL"] = list(juicios)
    lineas = ["| Tipo | n | se abstiene | correcta | fiel (de las que contestan) | ilegibles |", "|---|---|---|---|---|---|"]
    for tipo in sorted(grupos, key=lambda t: (t == "TOTAL", t)):
        g = grupos[tipo]
        c = Counter(j["correctitud"]["verdict"] for j in g)
        f = Counter(j["fidelidad"]["verdict"] for j in g)
        juzgadas = f["fiel"] + f["no_fiel"]
        ilegibles = sum(1 for j in g for k in CRITERIOS if j[k]["metodo"] == "invalido")
        pct = lambda a, b: "-" if not b else f"{100 * a / b:.0f}%"  # noqa: E731
        lineas.append(f"| {tipo} | {len(g)} | {pct(sum(j['abstained'] for j in g), len(g))} | {pct(c['correcta'], len(g) - c[None])} | "
                      f"{pct(f['fiel'], juzgadas)} | {ilegibles} |")
    return "\n".join(lineas)


# =============================================================================
# 3. MUESTRA PARA ANOTAR
# =============================================================================

def repartir_cupos(tamanos: dict[str, int], total: int) -> dict[str, int]:
    """Reparte `total` entre los tipos en proporción a su tamaño, con al menos 1 por tipo
    y sin pasar del tamaño de cada uno."""
    total = min(total, sum(tamanos.values()))
    suma = sum(tamanos.values())
    cupos = {t: min(n, max(1, round(total * n / suma))) for t, n in tamanos.items()}
    while sum(cupos.values()) > total:
        cupos[max(cupos, key=cupos.get)] -= 1
    while sum(cupos.values()) < total:
        cupos[max(cupos, key=lambda t: tamanos[t] - cupos[t])] += 1
    return cupos


def texto_para_anotar(qids: list[str], respuestas: dict[str, dict], test: dict[str, dict]) -> str:
    """Markdown con lo que necesita quien anota: pregunta, referencia, respuesta y pasajes citados."""
    lineas = [
        "# Anotación a ciegas para validar el juez", "",
        "Rellena `anotar_<tu nombre>.csv` (columnas `correctitud` y `fidelidad`). NO mires lo que dice el juez.",
        "Etiquetas: correctitud `c`/`i` (correcta / incorrecta) y fidelidad `f`/`n` (fiel / no_fiel). Criterios completos: `src/evaluacion/guia-anotacion.md`.", "", "---", "",
    ]
    for numero, qid in enumerate(qids, 1):
        registro, respuesta = test[qid], respuestas[qid]
        lineas += [f"## {numero}. {qid} · {registro['type']}", "", f"**Pregunta:** {registro['question']}", "",
                   f"**Referencia:** {registro['reference_answer']}"]
        for clave, nombre in (("reference_book", "libro"), ("reference_script", "guion")):
            if registro.get(clave):
                lineas.append(f"- Referencia, parte del {nombre}: {registro[clave]}")
        lineas += ["", f"**Respuesta del sistema:** {respuesta['answer']}", "", "**Pasajes citados (contra estos se juzga la fidelidad):**", ""]
        lineas += [f"> `{c['chunk_id']}` {' '.join(c['text'].split())}" for c in chunks_citados(respuesta)] or ["> (ninguno)"]
        lineas += ["", "---", ""]
    return "\n".join(lineas)


# =============================================================================
# 4. ACUERDO CON EL ANOTADOR
# =============================================================================

def kappa_cohen(matriz: list[list[int]]) -> float | None:
    """Kappa de Cohen de una matriz de confusión; None si no está definido (una sola etiqueta)."""
    n = sum(map(sum, matriz))
    if n == 0:
        return None
    observado = sum(matriz[i][i] for i in range(len(matriz))) / n
    esperado = sum(sum(matriz[i]) * sum(fila[i] for fila in matriz) for i in range(len(matriz))) / n**2
    return None if esperado >= 1 else (observado - esperado) / (1 - esperado)


def leer_anotaciones(ruta: Path) -> dict[str, dict[str, str]]:
    """{qid: {criterio: etiqueta}} de un CSV de anotación. Celda vacía = no anotado."""
    anotaciones: dict[str, dict[str, str]] = {}
    with ruta.open(encoding="utf-8-sig", newline="") as archivo:
        for fila in csv.DictReader(archivo):
            for criterio, niveles in CRITERIOS.items():
                crudo = (fila.get(criterio) or "").strip()
                if not crudo:
                    continue
                valor = etiqueta(crudo, niveles)
                if valor is None:
                    sys.exit(f"{ruta.name}: {fila['qid']} {criterio}: '{crudo}' no es una etiqueta válida (valen {'/'.join(niveles)} o su inicial)")
                anotaciones.setdefault(fila["qid"].strip(), {})[criterio] = valor
    return anotaciones


# =============================================================================
# 5. SUBCOMANDOS
# =============================================================================

def registros_por_qid(ruta: str) -> dict[str, dict]:
    return {r["qid"]: r for r in leer_testset(Path(ruta), "all")}


def leer_hechos(ruta: Path) -> dict[str, dict]:
    return {r["qid"]: r for r in leer_jsonl(ruta)} if ruta.exists() else {}


def comprobar_coherencia(respuestas: list[dict], test: dict[str, dict], archivo: str) -> None:
    """Para si las respuestas guardadas son de otras preguntas que las del test set actual
    (los qid son solo números: si el test set cambió, se mezclarían con la referencia de otra pregunta)."""
    distintas = [r["qid"] for r in respuestas if r["qid"] in test and r.get("question") and r["question"].strip() != test[r["qid"]]["question"].strip()]
    if distintas:
        sys.exit(f"{archivo}: {len(distintas)} respuestas son de otras preguntas que las del test set actual (p. ej. {distintas[0]}). "
                 f"Se cambió el test set después de responder: borra {archivo} y vuelve a empezar (la caché del LLM evita repetir lo que no cambió).")


def comando_responder(args: argparse.Namespace) -> None:
    if args.split in ("test", "all") and not args.confirmo_test:
        sys.exit("El split test se usa UNA sola vez, al final, con la configuración ya elegida con dev.\nSi de verdad es esa pasada, añade --confirmo-test.")
    registros = leer_testset(Path(args.testset), args.split)
    if args.limite:
        registros = registros[: args.limite]
    destino = Path(args.salida)
    hechos = leer_hechos(destino)
    comprobar_coherencia(list(hechos.values()), {r["qid"]: r for r in registros}, str(destino))
    pendientes = [r for r in registros if r["qid"] not in hechos]
    print(f"{len(registros)} preguntas ({args.split}); {len(hechos)} ya respondidas; quedan {len(pendientes)}")
    if not pendientes:
        return

    from generacion.responder import Respondedor  # import tardío: arrastra el buscador y los índices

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
            resultado = respondedor.responder(registro["question"])
            salida = {"qid": registro["qid"], "type": registro["type"], "sistema": sistema, **resultado}
            archivo.write(json.dumps(salida, ensure_ascii=False) + "\n")
            archivo.flush()
            print(f"[{i}/{len(pendientes)}] {registro['qid']} {registro['type']}: {'abstención' if resultado['abstained'] else 'respuesta'}")


def comando_muestrear(args: argparse.Namespace) -> None:
    respuestas = leer_jsonl(Path(args.respuestas))
    test = registros_por_qid(args.testset)
    comprobar_coherencia(respuestas, test, args.respuestas)
    azar = random.Random(args.semilla)

    # Los tipos salen de los datos: si el dev set cambia, la muestra se adapta. Las abstenciones no se muestrean (su veredicto es una regla).
    por_tipo: dict[str, list[str]] = defaultdict(list)
    for r in respuestas:
        if r["qid"] in test and not r.get("abstained") and not r.get("empty"):
            por_tipo[test[r["qid"]]["type"]].append(r["qid"])
    if not por_tipo:
        sys.exit("No hay respuestas elegibles (todas se abstienen o están vacías).")
    cupos = repartir_cupos({t: len(v) for t, v in por_tipo.items()}, args.n)
    elegidas = [q for tipo, cupo in cupos.items() for q in azar.sample(por_tipo[tipo], cupo)]
    azar.shuffle(elegidas)

    salida = Path(args.salida)
    salida.mkdir(parents=True, exist_ok=True)
    (salida / "muestra_qids.txt").write_text("\n".join(elegidas) + "\n", encoding="utf-8")
    with (salida / "anotar_PLANTILLA.csv").open("w", encoding="utf-8", newline="") as archivo:
        escritor = csv.writer(archivo)
        escritor.writerow(["qid", "tipo", "pregunta", "correctitud", "fidelidad", "comentario"])
        for q in elegidas:
            escritor.writerow([q, test[q]["type"], test[q]["question"], "", "", ""])
    (salida / "leer_para_anotar.md").write_text(texto_para_anotar(elegidas, {r["qid"]: r for r in respuestas}, test), encoding="utf-8")
    print(f"Muestra de {len(elegidas)} respuestas en {salida}/: " + ", ".join(f"{t} {c}" for t, c in sorted(cupos.items())))
    print("Cada anotador copia anotar_PLANTILLA.csv a anotar_<nombre>.csv y lo rellena leyendo leer_para_anotar.md.")
    print("NO ejecutéis el juez hasta haber anotado: así no os influye.")


def comando_juzgar(args: argparse.Namespace) -> None:
    respuestas = leer_jsonl(Path(args.respuestas))
    test = registros_por_qid(args.testset)
    comprobar_coherencia(respuestas, test, args.respuestas)
    if args.qids_de:
        permitidos = set(Path(args.qids_de).read_text(encoding="utf-8").split())
        respuestas = [r for r in respuestas if r["qid"] in permitidos]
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
    with destino.open("a", encoding="utf-8") as archivo:
        for i, respuesta in enumerate(pendientes, 1):
            juicio = juzgar_respuesta(test[respuesta["qid"]], respuesta, config, reintentos)
            juicio["modelo_juez"] = config["ollama"]["modelo"]
            juicio["modelo_generador"] = (respuesta.get("sistema") or {}).get("modelo", respuesta.get("model"))
            archivo.write(json.dumps(juicio, ensure_ascii=False) + "\n")
            archivo.flush()
            print(f"[{i}/{len(pendientes)}] {respuesta['qid']} correctitud: {juicio['correctitud']['verdict']} · fidelidad: {juicio['fidelidad']['verdict']}")

    juicios = leer_jsonl(destino)
    nota = ""
    if juicios and juicios[0]["modelo_juez"] == juicios[0]["modelo_generador"]:
        nota = "\n\nAviso: el juez es el mismo modelo que generó las respuestas (autopreferencia posible). Anótalo como limitación en la memoria."
    texto = f"# Resumen del juez ({len(juicios)} respuestas, juez {juicios[0]['modelo_juez'] if juicios else '-'})\n\n{resumir(juicios)}{nota}\n"
    destino.with_name(destino.stem + "_resumen.md").write_text(texto, encoding="utf-8")
    print("\n" + texto)


def comando_acuerdo(args: argparse.Namespace) -> None:
    juicios = {j["qid"]: j for j in leer_jsonl(Path(args.juez))}
    lineas = ["# Acuerdo del juez con los anotadores", "", "Solo se compara lo que decidió el LLM (las reglas no son del juez).", ""]
    for ruta in args.anotaciones:
        nombre, anotaciones = Path(ruta).stem, leer_anotaciones(Path(ruta))
        for criterio, niveles in CRITERIOS.items():
            pares = [(anotaciones[q][criterio], j[criterio]["verdict"], q, j[criterio]["reason"]) for q, j in juicios.items()
                     if q in anotaciones and criterio in anotaciones[q] and j[criterio]["metodo"] == "llm" and j[criterio]["verdict"]]
            lineas += [f"## {criterio.capitalize()} · juez frente a {nombre}", ""]
            if not pares:
                lineas += ["Sin respuestas en común.", ""]
                continue
            matriz = [[sum(1 for h, v, *_ in pares if h == a and v == b) for b in niveles] for a in niveles]
            kappa = kappa_cohen(matriz)
            lineas += [f"n = {len(pares)} · acuerdo = {sum(h == v for h, v, *_ in pares) / len(pares):.2f} · "
                       f"kappa = {'no definido (una sola etiqueta)' if kappa is None else f'{kappa:.2f}'}", "",
                       f"| filas: {nombre} \\ columnas: juez | " + " | ".join(niveles) + " |", "|---|" + "---|" * len(niveles)]
            lineas += [f"| {a} | " + " | ".join(map(str, fila)) + " |" for a, fila in zip(niveles, matriz)]
            lineas += ["", "Desacuerdos (para revisar el prompt):", ""]
            lineas += [f"- {q}: {nombre} `{h}`, juez `{v}` — {razon}" for h, v, q, razon in pares if h != v] or ["- Ninguno."]
            lineas.append("")
    lineas.append("Con n pequeño el kappa es muy inestable (y se hunde si casi todo es una sola etiqueta): mirad también el acuerdo y la matriz.")
    texto = "\n".join(lineas)
    print(texto)
    if args.salida:
        Path(args.salida).write_text(texto + "\n", encoding="utf-8")


def comando_comparar(args: argparse.Namespace) -> None:
    """Compara configuraciones pregunta a pregunta con los juicios del juez.

    En dev (fases A y B) NO se usa significancia: se decide con la diferencia, cuántas preguntas
    mejoran y cuántas empeoran, y lo que cuesta la pieza (tiempo, complejidad). La columna "lectura"
    aplica el umbral fijado antes de mirar (umbral_neto: al menos --margen y más de 1,5 veces la raíz
    de las preguntas que cambian): con un balance neto menor es un empate. Si todas las preguntas comparadas son de test (que se mide una sola vez), se
    añaden el IC 95 % (bootstrap pareado) y la p (prueba de aleatorización pareada), igual que en
    comparar.py, y la lectura pasa a ser la de la p (< 0,05)."""
    positiva = CRITERIOS[args.criterio][0]
    split_de = {q: r.get("split", "dev") for q, r in registros_por_qid(args.testset).items()}

    def cargar(ruta: str) -> dict[str, float]:
        return {j["qid"]: float(j[args.criterio]["verdict"] == positiva) for j in leer_jsonl(Path(ruta)) if j[args.criterio]["verdict"]}

    base = cargar(args.base)
    filas = []
    for ruta in args.brazos:
        brazo = cargar(ruta)
        comunes = sorted(set(base) & set(brazo))
        en_test = bool(comunes) and all(split_de.get(q) == "test" for q in comunes)
        r = comparar_pareado([base[q] for q in comunes], [brazo[q] for q in comunes], 10000, 0, en_test=en_test)
        filas.append((Path(ruta).stem, en_test, r))

    def numero(valor, formato):
        return "-" if valor is None else format(valor, formato)

    hay_test = any(en_test for _, en_test, _ in filas)
    cabecera = ["Brazo", "n", "media base", "media brazo", "diferencia", "mejoran", "empeoran", "empatan", "neto", "umbral", "lectura"]
    cabecera += ["IC95", "p"] if hay_test else []
    lineas = [f"Base: {Path(args.base).stem} ({args.criterio}, tasa de `{positiva}`)", "",
              "| " + " | ".join(cabecera) + " |", "|" + "---|" * len(cabecera)]
    for nombre, en_test, r in filas:
        neto, umbral = r["mejoran"] - r["empeoran"], umbral_neto(r["mejoran"], r["empeoran"], args.margen)
        if en_test and r["p"] is not None:
            lectura = "no significativa" if r["p"] >= 0.05 else "mejora" if r["diferencia"] > 0 else "empeora"
        else:
            lectura = "mejora" if neto >= umbral else "empeora" if neto <= -umbral else "empate"
        celdas = [nombre, r["n"], numero(r["media_base"], ".3f"), numero(r["media_brazo"], ".3f"), numero(r["diferencia"], "+.3f"),
                  r["mejoran"], r["empeoran"], r["empatan"], f"{neto:+d}", umbral, lectura]
        if hay_test:
            celdas += [f"[{r['ic95'][0]:+.3f}, {r['ic95'][1]:+.3f}]" if r["ic95"] else "-", numero(r["p"], ".3f")]
        lineas.append("| " + " | ".join(map(str, celdas)) + " |")
    if not hay_test:
        lineas += ["", f"Dev: sin IC ni p. La lectura aplica el umbral fijado antes de mirar: el balance neto (mejoran - empeoran) tiene "
                       f"que llegar a {args.margen} y superar 1,5 veces la raíz de las preguntas que cambian; por debajo es un empate. "
                       "Si un brazo mejora, falta ver que compense su coste (tiempo, llamadas, complejidad)."]
    print("\n".join(lineas))


def main() -> None:
    parser = argparse.ArgumentParser(description="Juez LLM (correctitud y fidelidad) y su validación.")
    sub = parser.add_subparsers(dest="comando", required=True)

    r = sub.add_parser("responder", help="Responde el test set con el sistema actual")
    r.add_argument("--testset", default=TESTSET)
    r.add_argument("--split", default="dev", help="dev (por defecto), test o all")
    r.add_argument("--confirmo-test", action="store_true", help="Necesario para usar test (una sola pasada, al final)")
    r.add_argument("--config", default=CONFIG_GENERACION, help="Otro generacion.toml, p. ej. uno con por_source = 5 para un brazo de la Fase B")
    r.add_argument("--salida", required=True, help="JSONL de respuestas (se reanuda si ya existe)")
    r.add_argument("--limite", type=int, default=0, help="Solo las N primeras preguntas (para probar)")
    r.set_defaults(funcion=comando_responder)

    m = sub.add_parser("muestrear", help="Elige las respuestas a anotar")
    m.add_argument("--respuestas", required=True)
    m.add_argument("--testset", default=TESTSET)
    m.add_argument("--n", type=int, default=30)
    m.add_argument("--semilla", type=int, default=0)
    m.add_argument("--salida", required=True, help="Carpeta donde dejar los archivos de anotación")
    m.set_defaults(funcion=comando_muestrear)

    j = sub.add_parser("juzgar", help="Pasa el juez a las respuestas")
    j.add_argument("--respuestas", required=True)
    j.add_argument("--testset", default=TESTSET)
    j.add_argument("--config", default=CONFIG_GENERACION)
    j.add_argument("--config-juez", default=CONFIG_JUEZ)
    j.add_argument("--salida", required=True, help="JSONL de juicios (se reanuda si ya existe)")
    j.add_argument("--qids-de", default=None, help="Solo los qid de este archivo (p. ej. validacion/muestra_qids.txt)")
    j.add_argument("--rehacer", action="store_true", help="Borra la salida y empieza de cero (tras cambiar el prompt)")
    j.set_defaults(funcion=comando_juzgar)

    a = sub.add_parser("acuerdo", help="Compara el juez con los anotadores")
    a.add_argument("--juez", required=True, help="JSONL de juicios")
    a.add_argument("--anotaciones", required=True, nargs="+", help="CSV de anotación rellenados (el nombre del archivo es el del anotador)")
    a.add_argument("--salida", default=None, help="Guarda el informe en markdown")
    a.set_defaults(funcion=comando_acuerdo)

    c = sub.add_parser("comparar", help="Compara configuraciones con el juez")
    c.add_argument("--base", required=True, help="JSONL de juicios de la configuración de partida")
    c.add_argument("--brazos", required=True, nargs="+", help="JSONL de juicios de los demás brazos")
    c.add_argument("--criterio", default="correctitud", choices=sorted(CRITERIOS))
    c.add_argument("--testset", default=TESTSET, help="Para saber si las preguntas son de dev o de test (el IC95 y la p solo salen en test)")
    c.add_argument("--margen", type=int, default=MARGEN_NETO, help="En dev: mínimo del balance neto (mejoran - empeoran); además tiene que superar 1,5 veces la raíz de las preguntas que cambian")
    c.set_defaults(funcion=comando_comparar)

    args = parser.parse_args()
    args.funcion(args)


if __name__ == "__main__":
    main()