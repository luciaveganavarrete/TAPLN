"""Segmentación de las unidades de la ingesta en chunks.

  - Libro (A3-b): párrafos consecutivos agrupados hasta ~N tokens, sin cruzar capítulo
    y sin cortar nunca dentro de un párrafo (salvo que un solo párrafo no quepa).
  - Guion (A4-a): una escena = un chunk. Si la escena no cabe, se parte entre piezas
    (acciones o intervenciones, nunca por dentro de una) y cada trozo repite la cabecera.

Es lógica pura: recibe las unidades (contrato I1) y devuelve chunks (contrato I2),
sin leer ni escribir archivos (eso lo hace trocear.py). Solo librería estándar.

Los tamaños se miden con un contador de tokens que se pasa como función `contar(texto)`.
Por defecto es una estimación (palabras x 1,5, como dicen las diapositivas); cuando se
decida el modelo de embeddings (B1) se puede sustituir por su tokenizador real.
"""

import math
import re
from dataclasses import dataclass, field
from itertools import groupby
from typing import Callable

Contador = Callable[[str], int]


def crear_contador(tokens_por_palabra: float = 1.5) -> Contador:
    """Contador aproximado de tokens: nº de palabras x tokens_por_palabra, redondeado hacia arriba."""

    def contar(texto: str) -> int:
        return math.ceil(len(texto.split()) * tokens_por_palabra)

    return contar


# PARTIR TEXTO QUE NO CABE

# Fin de frase: signo de cierre + espacio + inicio de otra frase. No corta tras abreviaturas
# como "Mr." o "Mrs." (muy frecuentes en el libro).
_FRASES = re.compile(
    r"(?<=[.!?…”’\"])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bProf\.)(?<!\bSt\.)"
    r"\s+(?=[A-Z“‘\"'(])"
)


def _agrupar(trozos: list[str], maximo: int, contar: Contador) -> list[str]:
    """Une trozos consecutivos con espacios sin pasar de `maximo` tokens por parte."""
    partes: list[str] = []
    actual = ""
    for t in trozos:
        candidato = f"{actual} {t}" if actual else t
        if actual and contar(candidato) > maximo:
            partes.append(actual)
            actual = t
        else:
            actual = candidato
    if actual:
        partes.append(actual)
    return partes


def dividir_texto(texto: str, maximo: int, contar: Contador) -> list[str]:
    """Parte un texto que no cabe en `maximo` tokens: por frases y, si una frase sola
    tampoco cabe, por palabras. Las partes, unidas con un espacio, dan el texto original."""
    frases: list[str] = []
    for f in _FRASES.split(texto):
        if contar(f) > maximo:
            frases.extend(_agrupar(f.split(), maximo, contar))
        else:
            frases.append(f)
    return _agrupar(frases, maximo, contar)


# EMPAQUETADO GENÉRICO

@dataclass
class Pieza:
    """Trozo indivisible de texto: un párrafo (o parte de uno largo) o una acción/intervención."""

    texto: str
    tokens: int
    unit_id: str  # unidad de la que sale (párrafo del libro o escena del guion)
    sep: str = "\n\n"  # separador que va ANTES de la pieza al unir (" " si continúa un párrafo partido)
    dialogo: bool = False  # solo guion: es una intervención "PERSONAJE: ..."


@dataclass
class Grupo:
    """Contenido de un chunk: piezas repetidas del chunk anterior (solape) + piezas propias."""

    solape: list[Pieza] = field(default_factory=list)
    propias: list[Pieza] = field(default_factory=list)


def _suma(piezas: list[Pieza]) -> int:
    return sum(p.tokens for p in piezas)


def _unir(piezas: list[Pieza]) -> str:
    return "".join((p.sep if k else "") + p.texto for k, p in enumerate(piezas))


def empaquetar(
    piezas: list[Pieza],
    *,
    objetivo: int,
    maximo: int,
    minimo: int,
    base: int = 0,
    solape: Callable[[list[Pieza], Pieza], list[Pieza]] | None = None,
    corte: Callable[[list[Pieza], Pieza, int], int | None] | None = None,
) -> list[Grupo]:
    """Agrupa piezas consecutivas en chunks.

    Un chunk se cierra al llegar a `objetivo` tokens o cuando la pieza siguiente haría
    pasar de `maximo` (tope duro). Una pieza nunca se corta. Parámetros:
      base:   tokens fijos que lleva todo chunk (la cabecera repetida de una escena).
      solape: solape(propias, siguiente) -> piezas del final del chunk que se repiten al
              principio del siguiente (puede ser []).
      corte:  corte(propias, siguiente, tokens_previos) -> índice k (1 <= k < len(propias))
              donde es preferible cortar en vez de en el final natural, o None.
      minimo: el último chunk se pega al anterior si aporta menos de `minimo` tokens nuevos
              y el resultado sigue cabiendo en `maximo`.
    """
    grupos: list[Grupo] = []
    i = 0
    repetir: list[Pieza] = []
    while i < len(piezas):
        # Si con el solape ya no cabe ni la primera pieza nueva, se renuncia al solape
        if repetir and base + _suma(repetir) + piezas[i].tokens > maximo:
            repetir = []
        previos = base + _suma(repetir)
        tokens = previos
        propias: list[Pieza] = []
        while i < len(piezas):
            p = piezas[i]
            # siempre entra al menos una pieza propia, así que el bucle avanza
            if propias and (tokens >= objetivo or tokens + p.tokens > maximo):
                break
            propias.append(p)
            tokens += p.tokens
            i += 1
        if corte and i < len(piezas):
            k = corte(propias, piezas[i], previos)
            if k:
                i -= len(propias) - k  # las piezas sobrantes pasan al chunk siguiente
                propias = propias[:k]
        grupos.append(Grupo(repetir, propias))
        repetir = solape(propias, piezas[i]) if solape and i < len(piezas) else []

    # Cola demasiado pequeña: se pega al chunk anterior si cabe
    if len(grupos) > 1:
        previo, ultimo = grupos[-2], grupos[-1]
        nuevos = _suma(ultimo.propias)
        if nuevos < minimo and base + _suma(previo.solape) + _suma(previo.propias) + nuevos <= maximo:
            previo.propias += ultimo.propias
            grupos.pop()
    return grupos


def _id_chunk(prefijo: str, n: int) -> str:
    """hp1:book:ch03 + 4 -> hp1:book:ch03:c004 (c = nº de chunk dentro del capítulo o la escena)."""
    return f"{prefijo}:c{n:03d}"


def _comprobar_tamanos(objetivo: int, maximo: int, minimo: int) -> None:
    if not 0 < objetivo <= maximo:
        raise ValueError(f"Se exige 0 < objetivo <= maximo (objetivo={objetivo}, maximo={maximo})")
    if minimo < 0:
        raise ValueError(f"minimo no puede ser negativo (minimo={minimo})")


# LIBRO

def _solape_por_tokens(objetivo_solape: int, contar: Contador, con_hablante: bool = False):
    """Solape: piezas enteras del final del chunk, añadidas hacia atrás hasta llegar a
    `objetivo_solape` tokens. La última pieza añadida puede pasarse, pero el solape nunca
    supera 2 x objetivo_solape.

    Si la última pieza ya es mayor que ese tope (un párrafo o una intervención larga), no se
    renuncia al solape: se repiten sus últimas frases enteras hasta llegar a `objetivo_solape`
    (sin pasar del tope). Con `con_hablante` (guion), el trozo de una intervención lleva delante
    el nombre del personaje, para que no quede huérfano de hablante.
    Sirve igual para el libro y para el guion: da igual si la pieza es diálogo o acción."""
    tope = 2 * objetivo_solape

    def ultimas_frases(p: Pieza) -> Pieza | None:
        m = _HABLANTE.match(p.texto) if con_hablante else None
        prefijo = p.texto[: m.end()] if m else ""
        elegidas: list[str] = []
        for f in reversed(_FRASES.split(p.texto[len(prefijo):])):
            if contar(prefijo + " ".join([f] + elegidas)) > tope:
                break  # esta frase ya no cabe en el tope
            elegidas.insert(0, f)
            if contar(prefijo + " ".join(elegidas)) >= objetivo_solape:
                break
        if not elegidas:  # ni una sola frase cabe en el tope
            return None
        texto = prefijo + " ".join(elegidas)
        return Pieza(texto, contar(texto), p.unit_id, dialogo=p.dialogo)

    def solape(propias: list[Pieza], siguiente: Pieza) -> list[Pieza]:
        elegidas: list[Pieza] = []
        total = 0
        for p in reversed(propias):
            if total >= objetivo_solape:
                break
            if total + p.tokens > tope:
                if not elegidas:  # la última pieza no cabe entera: se usan sus últimas frases
                    parcial = ultimas_frases(p)
                    if parcial:
                        elegidas.append(parcial)
                break
            elegidas.insert(0, p)
            total += p.tokens
        return elegidas

    return solape


def _piezas_libro(unidades: list[dict], maximo: int, contar: Contador) -> list[Pieza]:
    piezas: list[Pieza] = []
    for u in unidades:
        t = contar(u["text"])
        if t <= maximo:
            piezas.append(Pieza(u["text"], t, u["unit_id"]))
        else:  # un párrafo más largo que el máximo: se parte por frases
            for j, parte in enumerate(dividir_texto(u["text"], maximo, contar)):
                piezas.append(Pieza(parte, contar(parte), u["unit_id"], sep=" " if j else "\n\n"))
    return piezas


def _sin_repetidos(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))  # conserva el orden de primera aparición


def trocear_libro(
    unidades: list[dict], *, objetivo: int, maximo: int, solape: int, minimo: int, contar: Contador
) -> list[dict]:
    """Párrafos (I1) -> chunks (I2). Agrupa párrafos consecutivos de un mismo capítulo.

    `unidades` va en orden del libro. Cada capítulo se trocea por separado, así que ningún
    chunk mezcla capítulos. Los párrafos finales de cada chunk (unos `solape` tokens, ver
    _solape_por_tokens) se repiten al principio del siguiente.
    """
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks: list[dict] = []
    for capitulo, uds in groupby(unidades, key=lambda u: u["chapter"]):
        uds = list(uds)
        paginas = {u["unit_id"]: u["meta"]["pages"] for u in uds}
        titulo_cap = uds[0]["meta"]["chapter_title"]
        prefijo = uds[0]["unit_id"].rsplit(":", 1)[0]  # hp1:book:ch03
        grupos = empaquetar(
            _piezas_libro(uds, maximo, contar),
            objetivo=objetivo,
            maximo=maximo,
            minimo=minimo,
            solape=_solape_por_tokens(solape, contar),
        )
        for n, g in enumerate(grupos, start=1):
            piezas = g.solape + g.propias
            ids = _sin_repetidos([p.unit_id for p in piezas])
            texto = _unir(piezas)
            chunks.append(
                {
                    "chunk_id": _id_chunk(prefijo, n),
                    "source": "book",
                    "unit_ids": ids,
                    "text": texto,
                    "meta": {
                        "chapter": capitulo,
                        "chapter_title": titulo_cap,
                        "pages": sorted({pg for i in ids for pg in paginas[i]}),
                        "context": f"Chapter {capitulo}: {titulo_cap}",  # para B5, si se decide usarlo
                        "n_tokens": contar(texto),
                        "overlap_tokens": contar(_unir(g.solape)) if g.solape else 0,
                        "overlap_unit_ids": _sin_repetidos([p.unit_id for p in g.solape]),
                        "part": n,
                        "n_parts": len(grupos),
                    },
                }
            )
    return chunks


# GUION

# Intervención: "HARRY: ...", "PROFESSOR MCGONAGALL (O.S.): ..." (el texto de la escena la deja así)
_HABLANTE = re.compile(r"^(?P<nombre>[A-Z0-9][A-Z0-9 .'’\-/()#]*?): ")


def _cortar_antes_de_accion(objetivo: int, fraccion: float):
    """Si el corte natural cae en mitad de una conversación, busca hacia atrás una acción
    (cambio de momento) donde cortar, siempre que el chunk conserve al menos
    `fraccion` x objetivo tokens. Devuelve el índice de esa acción, o None."""

    def corte(propias: list[Pieza], siguiente: Pieza, previos: int) -> int | None:
        if not siguiente.dialogo:  # el corte natural ya cae antes de una acción
            return None
        mejor = None
        acumulado = previos
        for k, p in enumerate(propias):
            if k > 0 and not p.dialogo and acumulado >= fraccion * objetivo:
                mejor = k
            acumulado += p.tokens
        return mejor

    return corte


def _piezas_escena(cuerpo: list[str], unit_id: str, maximo: int, contar: Contador) -> list[Pieza]:
    piezas: list[Pieza] = []
    for texto in cuerpo:
        m = _HABLANTE.match(texto)
        t = contar(texto)
        if t <= maximo:
            piezas.append(Pieza(texto, t, unit_id, dialogo=bool(m)))
            continue
        # Pieza más larga que el máximo: se parte por frases. Los trozos de una intervención
        # repiten el nombre del personaje para que no queden huérfanos de hablante.
        prefijo = f"{m['nombre']}: " if m else ""
        presupuesto = maximo - (contar(prefijo) if m else 0)
        if presupuesto < 1:
            raise ValueError("maximo es demasiado pequeño para cabecera y nombre de personaje")
        for j, parte in enumerate(dividir_texto(texto, presupuesto, contar)):
            parte = prefijo + parte if j else parte
            piezas.append(Pieza(parte, contar(parte), unit_id, dialogo=bool(m)))
    return piezas


def trocear_guion(
    unidades: list[dict],
    *,
    objetivo: int,
    maximo: int,
    solape: int,
    minimo: int,
    corte_en_accion: float,
    contar: Contador,
) -> list[dict]:
    """Escenas (I1) -> chunks (I2).

    Una escena que cabe en `maximo` tokens es un solo chunk con su texto íntegro. Si no cabe,
    se parte entre piezas (acciones o intervenciones, nunca por dentro de una), y cada chunk
    empieza con la cabecera de la escena para no perder el lugar y el momento. Se prefiere
    cortar justo antes de una acción. En cualquier corte se repiten al principio del chunk
    siguiente las últimas piezas (acciones o intervenciones) hasta unos `solape` tokens.
    """
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks: list[dict] = []
    for u in unidades:
        cabecera, *cuerpo = u["text"].split("\n\n")
        meta_escena = {**u["meta"], "context": cabecera}
        if contar(u["text"]) <= maximo:
            partes = [(u["text"], 0)]  # (texto del chunk, tokens de solape)
        else:
            base = contar(cabecera)
            if base >= maximo:
                raise ValueError(f"{u['unit_id']}: la cabecera sola ya ocupa el máximo ({maximo} tokens)")
            grupos = empaquetar(
                _piezas_escena(cuerpo, u["unit_id"], maximo - base, contar),
                objetivo=objetivo,
                maximo=maximo,
                minimo=minimo,
                base=base,
                solape=_solape_por_tokens(solape, contar, con_hablante=True),
                corte=_cortar_antes_de_accion(objetivo, corte_en_accion),
            )
            partes = [
                (cabecera + "\n\n" + _unir(g.solape + g.propias), contar(_unir(g.solape)) if g.solape else 0)
                for g in grupos
            ]
        for n, (texto, tok_solape) in enumerate(partes, start=1):
            chunks.append(
                {
                    "chunk_id": _id_chunk(u["unit_id"], n),
                    "source": "script",
                    "unit_ids": [u["unit_id"]],
                    "text": texto,
                    "meta": {
                        "scene": u["scene"],
                        **meta_escena,
                        "n_tokens": contar(texto),
                        "overlap_tokens": tok_solape,
                        "part": n,
                        "n_parts": len(partes),
                    },
                }
            )
    return chunks