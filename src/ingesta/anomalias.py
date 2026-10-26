"""Informe de anomalías del corpus para revisión humana (M1, A2=b).

Rehace la segmentación sobre el texto crudo SIN aplicar correcciones, pasa varios
detectores de erratas y comprueba cada entrada del diccionario de correcciones
(cuántas veces aparece de verdad). No modifica nada: solo escribe el informe en
datos/informes/anomalias_<titulo>.md, fuera de git porque cita fragmentos cortos del texto.

Uso (solo librería estándar):
    python src/ingesta/anomalias.py --config src/config/ingesta.toml [--titulo hp1]
"""

import argparse
import collections
import re
from pathlib import Path

from comun import (
    cargar_paginas,
    cargar_toml,
    correcciones_de,
    fuentes_por_titulo,
    id_escena,
    numero_escena,
    patron_correccion,
    ruta,
)
from guion import componer_escenas, extraer_elementos, personajes_de
from libro import segmentar_libro

NOMBRES = {"book": "libro", "script": "guion"}

# Ordinales (20th) y notación de ajedrez (Nh3, e4) del guion, que no son erratas
_LETRA_DIGITO_OK = re.compile(r"^\d+(st|nd|rd|th|ST|ND|RD|TH)$|^[KQRBN]?[a-h]x?[1-8]$")
_CARACTER_OK = re.compile(r"[A-Za-z0-9\s.,;:!?'\"“”‘’\-—–()…/&*]")
_SUFIJOS = [("'s", ""), ("’s", ""), ("s", ""), ("es", ""), ("ed", ""), ("ed", "e"), ("ing", ""), ("ing", "e"),
            ("ly", ""), ("d", ""), ("er", ""), ("est", ""), ("ies", "y"), ("ied", "y"), ("n't", ""), ("’t", "")]


def contexto(texto: str, inicio: int, fin: int, margen: int = 35) -> str:
    a, b = max(0, inicio - margen), min(len(texto), fin + margen)
    return ("…" if a else "") + texto[a:b].replace("\n", " ").replace("|", "/") + ("…" if b < len(texto) else "")


def conocida(palabra: str, lexico: set[str]) -> bool:
    p = palabra.lower()
    if p in lexico:
        return True
    return any(p.endswith(s) and p[: -len(s)] + r in lexico for s, r in _SUFIJOS)


def detectar(textos: list[tuple[str, str]], lexico: set[str] | None) -> list[dict]:
    """textos = [(unit_id, texto)]. Devuelve candidatas {detector, token, unit_id, contexto}."""
    candidatas = []
    frec = collections.Counter(
        t.lower() for _, tx in textos for t in re.findall(r"[A-Za-z]+", tx)
    )
    for uid, tx in textos:
        for m in re.finditer(r"\S+", tx):
            tok = m.group()
            limpio = re.sub(r"^[^\w]+|[^\w]+$", "", tok)
            detector = None
            if re.search(r"[a-z][A-Z]", limpio) and not re.match(r"^(Mc|Mac)[A-Z]", limpio):
                detector = "mayúscula interna"
            elif re.search(r"[A-Za-z]\d|\d[A-Za-z]", limpio) and not _LETRA_DIGITO_OK.match(limpio):
                detector = "letra y dígito"
            elif any(not _CARACTER_OK.match(c) for c in tok):
                detector = "carácter raro"
            elif re.search(r"[a-z]\.[a-z]", tok):
                detector = "punto interno"
            elif (
                lexico is not None
                and limpio.isalpha()
                and not tok.startswith(("'", "’", "‘"))
                and frec[limpio.lower()] <= 2
                and not conocida(limpio, lexico)
            ):
                detector = "palabra rara"
            if detector:
                candidatas.append(
                    {"detector": detector, "token": limpio or tok, "crudo": tok, "unit_id": uid,
                     "contexto": contexto(tx, m.start(), m.end())}
                )
    return candidatas


def informe_titulo(config: dict, titulo: str, por_tipo: dict[str, dict], lexico_base: set[str] | None) -> list[str]:
    """Analiza las fuentes de un título (sin corregir) y devuelve las líneas del informe."""
    libro, guion = por_tipo.get("book"), por_tipo.get("script")
    correcciones = [c for f in por_tipo.values() for c in correcciones_de(f)]
    rutas_dicc = sorted({f["correcciones"] for f in por_tipo.values()})
    intencionales = [
        (re.compile(i["patron"]), i["motivo"])
        for r in rutas_dicc if Path(r).exists()
        for i in cargar_toml(r).get("intencional", [])
    ]

    # Texto sin corregir
    textos = {}
    if libro:
        unidades_libro, est_libro = segmentar_libro(cargar_paginas(ruta(config, "crudo", titulo, "book")), libro, titulo)
        textos["book"] = [(u["unit_id"], u["text"]) for u in unidades_libro]
    if guion:
        elementos, est_guion = extraer_elementos(cargar_paginas(ruta(config, "crudo", titulo, "script")), guion)
        unidades_guion, huerfanas = componer_escenas(elementos, titulo)
        # Para el guion se trabaja por elemento (así se ven los nombres de personaje tal cual)
        textos["script"] = [(id_escena(titulo, e["scene"]), e["text"]) for e in elementos]
    # Para el léxico, palabras frecuentes del propio corpus del título (nombres propios, etc.)
    lexico = None
    if lexico_base is not None:
        frec = collections.Counter(
            t.lower() for fuente in textos.values() for _, tx in fuente for t in re.findall(r"[A-Za-z]+", tx)
        )
        lexico = lexico_base | {t for t, c in frec.items() if c >= 3}

    # Comprobación del diccionario
    filas_dicc = []
    for c in correcciones:
        patron = patron_correccion(c)
        hallazgos = [(uid, contexto(tx, m.start(), m.end())) for uid, tx in textos[c["fuente"]] for m in patron.finditer(tx)]
        filas_dicc.append((c, hallazgos))

    def motivo_intencional(token):
        return next((mot for pat, mot in intencionales if pat.search(token)), None)

    def propuesta_que_cubre(fuente, token, uid):
        for c, hallazgos in filas_dicc:
            if c["fuente"] == fuente and any(u == uid for u, _ in hallazgos) and (
                token in c["original"] or c["original"].strip() in token
            ):
                return c["id"]
        return None

    candidatas = {f: detectar(tx, lexico) for f, tx in textos.items()}

    # --- Informe ---
    L = [f"# Informe de anomalías del corpus (M1): {titulo}", ""]
    L += ["Generado por `src/ingesta/anomalias.py` sobre el texto **sin corregir**. "
          f"Las correcciones solo se aplican cuando su estado en {', '.join(f'`{r}`' for r in rutas_dicc)} es `aprobada`.", ""]
    L += ["## 1. Resumen", ""]
    if libro:
        L += [f"- Libro: **{len(est_libro['capitulos'])} capítulos**, {len(unidades_libro)} párrafos."]
    if guion:
        numeros = [numero_escena(u["scene"]) for u in unidades_guion]
        saltos = [(a, b) for a, b in zip(numeros, numeros[1:]) if b != a + 1]
        L += [f"- Guion: **{len(unidades_guion)} escenas**, numeradas de {numeros[0]} a {numeros[-1]}; "
              f"saltos de numeración: {', '.join(f'{a}→{b}' for a, b in saltos) or 'ninguno'}."]
        L += [f"- Último elemento del guion: `{elementos[-1]['text'][:40]}` (página {elementos[-1]['page']}); "
              f"última escena: {unidades_guion[-1]['unit_id']} `{unidades_guion[-1]['meta']['heading']}`."]
    L += [f"- Diccionario: {len(correcciones)} propuestas "
          f"({sum(1 for c in correcciones if c.get('dudosa'))} dudosas), "
          f"{sum(1 for c in correcciones if c['estado'] == 'aprobada')} aprobadas.", ""]

    L += ["## 2. Estructura", ""]
    if libro:
        L += ["### Capítulos del libro", "", "| Nº | Título | Página | Párrafos |", "|---|---|---|---|"]
        L += [f"| {c['num']} | {c['title']} | {c['page']} | {c['parrafos']} |" for c in est_libro["capitulos"]]
        L += [""]
    L += ["### Decisiones de limpieza deterministas (no son correcciones de palabras)", ""]
    unidos = [(t, g) for t, est in (("book", est_libro if libro else None), ("script", est_guion if guion else None))
              if est for g in est["guiones_unidos"]]
    if libro:
        lineas_sueltas = sum(
            1 for u in unidades_libro if len(u["text"].split()) <= 12 and not re.search(r"[.!?…”’\"—:]$", u["text"])
        )
        L += ["- Se descartan el pie de página (`Page N of 226 … www.passuneb.com`) y el título y la autora de la página 1."]
    L += ["- Las líneas se unen con espacio; si una termina en guion de compuesto, se une sin espacio y se conserva el guion. "
          f"Casos: {', '.join(f'{NOMBRES[t]} {sum(1 for x, _ in unidos if x == t)}' for t in textos)}; "
          "todos son compuestos reales (lista abajo)."]
    if libro:
        L += [f"- Libro: párrafo nuevo si el hueco vertical supera {libro['salto_parrafo']} pt. Entre páginas, el párrafo "
              f"continúa si la última línea no acaba en signo de cierre: {est_libro['uniones_entre_paginas']} uniones.",
              f"- Libro: poemas, cartas y listas (canción del Sombrero, lista de material, acertijo de Snape…) salen con una "
              f"línea por párrafo (~{lineas_sueltas} párrafos cortos sin signo de cierre). Con A3=b se agruparán al trocear."]
    if guion:
        L += ["- Guion: cada línea se clasifica por su sangría; se descartan los números de página y de escena.",
              "- Guion: en los metadatos `characters` se quitan `(O.S.)`/`(V.O.)` y se separan los nombres con `/`; "
              "en el texto se mantienen."]
    L += ["", "Guiones unidos a final de línea:", ""]
    L += [f"- {t}: `{g}`" for t, g in unidos]
    if guion:
        L += ["", "### Guion: otros puntos estructurales", ""]
        L += [f"- Saltos de numeración {', '.join(f'{a}→{b}' for a, b in saltos)}: las páginas están completas "
              "(1–120 sin huecos), así que parecen escenas eliminadas del guion de rodaje, no páginas perdidas."]
        for num, acot in huerfanas:
            L += [f"- Escena {num}: la acotación `{acot}` no va seguida de diálogo. La línea siguiente tiene sangría de acción, "
                  "pero por el sentido es diálogo del mismo personaje (error de maquetación del original). Se conserva como "
                  "texto suelto; ¿la tratamos como diálogo?"]
        cues = collections.Counter(e["text"] for e in elementos if e["type"] == "personaje")
        L += ["", "Nombres de personaje tal como aparecen (antes de corregir):", ""]
        L += [", ".join(f"{k} ({v})" for k, v in sorted(cues.items(), key=lambda kv: (-kv[1], kv[0])))]
        L += ["", f"Personajes distintos tras normalizar marcas: "
              f"{len({p for k in cues for p in personajes_de(k)})}."]
    L += [""]

    L += ["## 3. Diccionario de correcciones propuesto", "",
          "Columna *Hallado*: veces que aparece el original en el texto sin corregir / veces esperadas.", "",
          "| Id | Fuente | Original → Propuesta | Tipo | Dudosa | Hallado | Unidad | Contexto | Nota |",
          "|---|---|---|---|---|---|---|---|---|"]
    for c, hallazgos in filas_dicc:
        aviso = "" if len(hallazgos) == c.get("ocurrencias", len(hallazgos)) else " ⚠"
        uid = ", ".join(sorted({u for u, _ in hallazgos})) or "—"
        ctx = hallazgos[0][1] if hallazgos else "NO ENCONTRADO"
        L += [f"| {c['id']} | {c['fuente']} | `{c['original']}` → `{c['propuesta']}` | {c['tipo']} | "
              f"{'sí' if c.get('dudosa') else ''} | {len(hallazgos)}/{c.get('ocurrencias', '?')}{aviso} | {uid} | {ctx} | {c.get('nota', '')} |"]

    ruta_lex = config["limpieza"]["diccionario"]
    L += ["", "## 4. Candidatas de los detectores", "",
          f"Detectores: mayúscula interna, letra y dígito, carácter raro, punto interno y palabra rara "
          f"(fuera de `{ruta_lex}` y del vocabulario frecuente del corpus, con ≤2 apariciones"
          f"{'' if lexico is not None else '; OMITIDO porque no existe el diccionario'}).", ""]
    for fuente, cands in candidatas.items():
        sin, cubiertas, intenc = [], collections.Counter(), collections.defaultdict(set)
        for cd in cands:
            pid = propuesta_que_cubre(fuente, cd["token"], cd["unit_id"])
            mot = None if pid else (motivo_intencional(cd["crudo"]) or motivo_intencional(cd["token"]))
            if pid:
                cubiertas[pid] += 1
            elif mot:
                intenc[mot].add(cd["token"])
            else:
                sin.append(cd)
        L += [f"### {fuente}: {len(cands)} candidatas", "",
              f"- Cubiertas por una propuesta: {sum(cubiertas.values())} ({', '.join(sorted(cubiertas))}).", ""]
        L += ["Intencionales (no se proponen cambios):", ""]
        L += [f"- {mot}: {', '.join(sorted(toks))}" for mot, toks in intenc.items()]
        L += ["", f"Sin propuesta ({len(sin)}): revisad si alguna merece entrada en el diccionario.", "",
              "| Detector | Token | Unidad | Contexto |", "|---|---|---|---|"]
        L += [f"| {cd['detector']} | `{cd['token']}` | {cd['unit_id']} | {cd['contexto']} |" for cd in sin]
        L += [""]

    no_encontradas = [c["id"] for c, h in filas_dicc if len(h) != c.get("ocurrencias", len(h))]
    print(f"{titulo}: propuestas con nº de apariciones distinto del esperado: {no_encontradas or 'ninguna'}")
    for f, cands in candidatas.items():
        print(f"{titulo}/{f}: {len(cands)} candidatas")
    return L


def main() -> None:
    parser = argparse.ArgumentParser(description="Genera el informe de anomalías.")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    ruta_lex = Path(config["limpieza"]["diccionario"])
    lexico_base = None
    if ruta_lex.exists():
        lexico_base = {l.strip().lower() for l in ruta_lex.open(encoding="utf-8", errors="ignore")}

    for titulo, por_tipo in fuentes_por_titulo(config, args.titulo).items():
        L = informe_titulo(config, titulo, por_tipo, lexico_base)
        salida = ruta(config, "informe", titulo)
        salida.parent.mkdir(parents=True, exist_ok=True)
        salida.write_text("\n".join(L) + "\n", encoding="utf-8")
        print(f"Informe -> {salida}")


if __name__ == "__main__":
    main()
