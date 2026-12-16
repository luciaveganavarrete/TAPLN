"""Lógica del troceado: unidades de la ingesta -> chunks. No lee ni escribe archivos (eso
lo hace trocear.py), así que se puede probar con tests unitarios.

  - Libro: párrafos seguidos de un mismo capítulo, agrupados hasta `objetivo` tokens. Un
    párrafo no se corta salvo que él solo pase del máximo; entonces se parte por frases.
  - Guion: una escena que cabe en `maximo` es un solo chunk. Si no cabe, se parte entre
    piezas (acciones o intervenciones "PERSONAJE: ...") y cada trozo repite la cabecera de
    la escena. Una pieza más larga que el máximo se parte por frases, y cada trozo de una
    intervención lleva delante el nombre del personaje.

Los tamaños se miden con una función contar(texto) -> nº de tokens que se recibe como
parámetro (trocear.py pasa el tokenizador real del modelo denso).
"""

import re
from dataclasses import dataclass, field
from itertools import groupby
from typing import Callable

Contador = Callable[[str], int]

# Fin de frase: signo de cierre + espacio + inicio de otra frase. No corta después de
# Mr. / Mrs. / Ms. / Dr. / Prof. / St.
_FRASES = re.compile(
    r"(?<=[.!?…”’\"])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bProf\.)(?<!\bSt\.)"
    r"\s+(?=[A-Z“‘\"'(])"
)

# Intervención del guion: "HARRY: ...", "PROFESSOR MCGONAGALL (O.S.): ...". El grupo
# `nombre` es el personaje, hasta el primer ": ".
_HABLANTE = re.compile(r"^(?P<nombre>[A-Z0-9][A-Z0-9 .'’\-/()#]*?): ")


# --- Partir un texto que no cabe -------------------------------------------------------

def _agrupar(trozos: list[str], maximo: int, contar: Contador):
    """Une trozos seguidos (con un espacio) en partes de como mucho `maximo` tokens."""
    partes, actual = [], ""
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


def dividir_texto(texto: str, maximo: int, contar: Contador):
    """Parte un texto en trozos de como mucho `maximo` tokens: por frases y, si una frase
    sola no cabe, por palabras. Unidos con un espacio, los trozos dan el texto original."""
    frases = []
    for f in _FRASES.split(texto):
        if contar(f) > maximo:
            frases.extend(_agrupar(f.split(), maximo, contar))
        else:
            frases.append(f)
    return _agrupar(frases, maximo, contar)


# --- Empaquetado común a libro y guion -------------------------------------------------

@dataclass
class Pieza:
    """Texto que no se corta: un párrafo (o parte de uno largo), una acción o una intervención."""

    texto: str
    tokens: int
    unit_id: str  # párrafo o escena de la que sale
    sep: str = "\n\n"  # separador que va DELANTE al unir; " " si continúa un párrafo partido
    dialogo: bool = False  # guion: es una intervención "PERSONAJE: ..."


@dataclass
class Grupo:
    """Contenido de un chunk: piezas repetidas del chunk anterior + piezas nuevas."""

    solape: list[Pieza] = field(default_factory=list)
    propias: list[Pieza] = field(default_factory=list)


def _suma(piezas: list[Pieza]):
    return sum(p.tokens for p in piezas)


def _unir(piezas: list[Pieza]):
    """Texto de las piezas, cada una con su separador delante (salvo la primera)."""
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
):
    """Agrupa piezas seguidas en chunks y devuelve la lista de Grupos.

    Un chunk se cierra al llegar a `objetivo` tokens o cuando la pieza siguiente haría pasar
    de `maximo`. Siempre entra al menos una pieza, así que el bucle siempre avanza.

      base:   tokens que lleva todo chunk (la cabecera de escena que se repite).
      solape: solape(propias, siguiente) -> piezas del final del chunk que se repiten al
              principio del siguiente. Si el solape más la primera pieza nueva no cabe, se
              renuncia a él: mejor un chunk sin solape que uno que pase del máximo.
      corte:  corte(propias, siguiente, tokens_previos) -> índice k donde es mejor cortar
              que en el final natural (las piezas desde k pasan al chunk siguiente), o None.
      minimo: si el último chunk aporta menos tokens nuevos y cabe junto al anterior, se
              juntan, para no dejar trozos muy pequeños al final de un capítulo o escena.
    """
    grupos: list[Grupo] = []
    i = 0  # siguiente pieza por colocar
    repetir: list[Pieza] = []  # solape heredado por el chunk que se va a construir

    while i < len(piezas):
        if repetir and base + _suma(repetir) + piezas[i].tokens > maximo:
            repetir = []
        previos = base + _suma(repetir)
        tokens, propias = previos, []
        while i < len(piezas):
            p = piezas[i]
            if propias and (tokens >= objetivo or tokens + p.tokens > maximo):
                break
            propias.append(p)
            tokens += p.tokens
            i += 1

        if corte and i < len(piezas):
            k = corte(propias, piezas[i], previos)
            if k:
                i -= len(propias) - k
                propias = propias[:k]

        grupos.append(Grupo(repetir, propias))
        repetir = solape(propias, piezas[i]) if solape and i < len(piezas) else []

    if len(grupos) > 1:
        previo, ultimo = grupos[-2], grupos[-1]
        nuevos = _suma(ultimo.propias)
        if nuevos < minimo and base + _suma(previo.solape) + _suma(previo.propias) + nuevos <= maximo:
            previo.propias += ultimo.propias
            grupos.pop()
    return grupos


def _id_chunk(prefijo: str, n: int):
    """hp1:book:ch03 y 4 -> hp1:book:ch03:c004 (nº de chunk dentro del capítulo o la escena)."""
    return f"{prefijo}:c{n:03d}"


def _comprobar_tamanos(objetivo: int, maximo: int, minimo: int):
    """Para con un mensaje claro si los tamaños de la configuración no tienen sentido."""
    if not 0 < objetivo <= maximo:
        raise ValueError(f"Se exige 0 < objetivo <= maximo (objetivo={objetivo}, maximo={maximo})")
    if minimo < 0:
        raise ValueError(f"minimo no puede ser negativo (minimo={minimo})")


def _sin_repetidos(ids: list[str]):
    """Quita repetidos conservando el orden."""
    return list(dict.fromkeys(ids))


def _solape_por_tokens(objetivo_solape: int, contar: Contador, con_hablante: bool = False):
    """Devuelve la función de solape para `empaquetar`, igual para libro y guion.

    Coge piezas enteras del final del chunk, hacia atrás, hasta llegar a `objetivo_solape`
    tokens, sin pasar nunca del doble. Se usan piezas enteras porque con un tope exacto de
    tokens la mayoría de chunks del libro se quedaban sin solape (el último párrafo suele
    ser largo). Si la última pieza sola ya pasa del doble, se repiten solo sus últimas
    frases enteras; con `con_hablante` (guion) llevan delante el nombre del personaje.
    """
    tope = 2 * objetivo_solape

    def ultimas_frases(p: Pieza):
        m = _HABLANTE.match(p.texto) if con_hablante else None
        prefijo = p.texto[: m.end()] if m else ""
        elegidas: list[str] = []
        for f in reversed(_FRASES.split(p.texto[len(prefijo):])):
            if contar(prefijo + " ".join([f] + elegidas)) > tope:
                break
            elegidas.insert(0, f)
            if contar(prefijo + " ".join(elegidas)) >= objetivo_solape:
                break
        if not elegidas:
            return None
        texto = prefijo + " ".join(elegidas)
        return Pieza(texto, contar(texto), p.unit_id, dialogo=p.dialogo)

    def solape(propias: list[Pieza], siguiente: Pieza):
        elegidas: list[Pieza] = []
        total = 0
        for p in reversed(propias):
            if total >= objetivo_solape:
                break
            if total + p.tokens > tope:
                if not elegidas:  # la última pieza sola ya es enorme: solo sus últimas frases
                    parcial = ultimas_frases(p)
                    if parcial:
                        elegidas.append(parcial)
                break
            elegidas.insert(0, p)
            total += p.tokens
        return elegidas

    return solape


# --- Libro -----------------------------------------------------------------------------

def _piezas_libro(unidades: list[dict], maximo: int, contar: Contador):
    """Un párrafo = una pieza. Un párrafo que pasa de `maximo` se parte por frases, y sus
    trozos se unen con un espacio para que se lean seguidos."""
    piezas: list[Pieza] = []
    for u in unidades:
        t = contar(u["text"])
        if t <= maximo:
            piezas.append(Pieza(u["text"], t, u["unit_id"]))
        else:
            for j, parte in enumerate(dividir_texto(u["text"], maximo, contar)):
                piezas.append(Pieza(parte, contar(parte), u["unit_id"], sep=" " if j else "\n\n"))
    return piezas


def trocear_libro(
    unidades: list[dict],
    *,
    objetivo: int,
    maximo: int,
    solape: int,
    minimo: int,
    contar: Contador,
    cabecera: Callable[[str], str] | None = None,
):
    """Párrafos (en el orden del libro) -> chunks. Cada capítulo se trocea por separado.

    `cabecera(contexto)` es la cabecera que trocear.py pondrá delante de cada chunk. Sus
    tokens cuentan dentro de `maximo`, para que el chunk con la cabecera no pase del tope.
    """
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks = []
    for capitulo, uds in groupby(unidades, key=lambda u: u["chapter"]):
        uds = list(uds)
        paginas = {u["unit_id"]: u["meta"]["pages"] for u in uds}
        titulo_cap = uds[0]["meta"]["chapter_title"]
        prefijo = uds[0]["unit_id"].rsplit(":", 1)[0]  # hp1:book:ch03:p012 -> hp1:book:ch03
        contexto = f"Chapter {capitulo}: {titulo_cap}"
        base = contar(cabecera(contexto)) if cabecera else 0

        grupos = empaquetar(
            _piezas_libro(uds, maximo - base, contar),
            objetivo=objetivo,
            maximo=maximo,
            minimo=minimo,
            base=base,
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
                        "context": contexto,
                        "n_tokens": contar(texto),
                        "overlap_tokens": contar(_unir(g.solape)) if g.solape else 0,
                        "overlap_unit_ids": _sin_repetidos([p.unit_id for p in g.solape]),
                        "part": n,
                        "n_parts": len(grupos),
                    },
                }
            )
    return chunks


# --- Guion -----------------------------------------------------------------------------

def _cortar_antes_de_accion(objetivo: int, fraccion: float):
    """Devuelve la función de corte para `empaquetar`.

    Si el corte natural cae en mitad de una conversación, retrocede hasta la última acción
    que deje en el chunk al menos `fraccion` x `objetivo` tokens: una acción suele marcar un
    cambio de momento dentro de la escena y es mejor sitio para cortar que un diálogo.
    """

    def corte(propias: list[Pieza], siguiente: Pieza, previos: int):
        if not siguiente.dialogo:  # el corte natural ya cae antes de una acción
            return None
        mejor = None
        acumulado = previos  # tokens antes de la pieza k
        for k, p in enumerate(propias):
            if k > 0 and not p.dialogo and acumulado >= fraccion * objetivo:
                mejor = k
            acumulado += p.tokens
        return mejor

    return corte


def _piezas_escena(cuerpo: list[str], unit_id: str, maximo: int, contar: Contador):
    """Cada acción o intervención del cuerpo de la escena es una pieza. Una pieza que pasa
    de `maximo` se parte por frases; los trozos de una intervención repiten el personaje."""
    piezas: list[Pieza] = []
    for texto in cuerpo:
        m = _HABLANTE.match(texto)
        t = contar(texto)
        if t <= maximo:
            piezas.append(Pieza(texto, t, unit_id, dialogo=bool(m)))
            continue
        prefijo = f"{m['nombre']}: " if m else ""
        presupuesto = maximo - (contar(prefijo) if m else 0)
        if presupuesto < 1:
            raise ValueError("maximo es demasiado pequeño para cabecera y nombre de personaje")
        for j, parte in enumerate(dividir_texto(texto, presupuesto, contar)):
            parte = prefijo + parte if j else parte  # el primer trozo ya lleva el nombre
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
):
    """Escenas -> chunks. Una escena que cabe es un chunk con su texto íntegro; si no, cada
    trozo empieza con la cabecera de la escena y lleva el solape del trozo anterior."""
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks = []
    for u in unidades:
        cabecera, *cuerpo = u["text"].split("\n\n")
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
        for n, (texto, tokens_solape) in enumerate(partes, start=1):
            chunks.append(
                {
                    "chunk_id": _id_chunk(u["unit_id"], n),
                    "source": "script",
                    "unit_ids": [u["unit_id"]],
                    "text": texto,
                    "meta": {
                        "scene": u["scene"],
                        **u["meta"],
                        "context": cabecera,
                        "n_tokens": contar(texto),
                        "overlap_tokens": tokens_solape,
                        "part": n,
                        "n_parts": len(partes),
                    },
                }
            )
    return chunks
