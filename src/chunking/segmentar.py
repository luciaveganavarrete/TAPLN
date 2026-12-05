"""Segmentación de las unidades de la ingesta en chunks.

  - Libro: párrafos consecutivos agrupados hasta ~N tokens, sin cruzar capítulo
    y sin cortar nunca dentro de un párrafo (salvo que un single párrafo no quepa)
  - Guion: una escena = un chunk. Si la escena no cabe, se parte entre piezas
    (acciones o intervenciones, nunca por dentro de una) y cada trozo repite la cabecera.

    Qué es cada cosa:
      - Acción: línea de descripción, sin personaje. Ej: "Harry walks into the room."
      - Intervención: línea de diálogo con el nombre delante. Ej: "HARRY: Where am I?"

    Cada acción o intervención es una PIEZA. Los cortes se hacen solo ENTRE piezas,
    nunca a mitad de una línea, para que ningún chunk contenga una frase a medias.

    Única excepción: si una sola pieza es más larga que el máximo (descontada la
    cabecera), se parte por frases (ver _piezas_escena). Cada trozo de una intervención
    repite el nombre del personaje delante, para no quedar sin hablante. El solape
    hace algo parecido: si la última pieza es enorme, repite solo sus últimas frases
    completas (con el nombre del personaje delante).

Es solo logica: recibe las unidades y devuelve chunks, sin leer ni escribir archivos (eso lo hace trocear.py)

Los tamaños se miden con un contador de tokens que se pasa como función 'contar(texto)'.
Por defecto es una estimación (palabras x 1,5), cuando se
decida el modelo de embeddings se puede sustituir por su tokenizador real.
"""

import math
import re
from dataclasses import dataclass, field
from itertools import groupby
from typing import Callable

# Un Contador es cualquier función que recibe un texto (str) y devuelve cuántos tokens tiene (int). 
# Así el resto del código no depende de CÓMO se cuenta (palabras x 1,5 o tokenizador real del modelo de embeddings sin tocar el resto del codigo)
Contador = Callable[[str], int]

# CONTADOR DE TOKENS

def crear_contador(tokens_por_palabra: float = 1.5) -> Contador:
    """Contador aproximado de tokens: num de palabras x tokens_por_palabra, redondeado hacia arriba"""

    # Función fábrica
    # crear_contador devuelve otra función (contar) que para que recuerde el valor de tokens_por_palabra con el que se creó
    def contar(texto: str) -> int:
        # separamosp por espacios, ese es el num de palabras
        # ceil redondea hacia arriba para no quedarnos cortos
        return math.ceil(len(texto.split()) * tokens_por_palabra)

    return contar


# PARTIR TEXTO QUE NO CABE

# Expresión regular que detecta un FIN DE FRASE (el hueco donde se puede cortar)
# signo de cierre + espacio + inicio de otra frase
# justo antes NO puede haber Mr. / Mrs. / Ms. / Dr. / Prof. / St.
_FRASES = re.compile(
    r"(?<=[.!?…”’\"])(?<!\bMr\.)(?<!\bMrs\.)(?<!\bMs\.)(?<!\bDr\.)(?<!\bProf\.)(?<!\bSt\.)"
    r"\s+(?=[A-Z“‘\"'(])"
)

def _agrupar(trozos: list[str], maximo: int, contar: Contador) -> list[str]:
    """Une trozos consecutivos con espacios sin pasar de 'maximo' tokens por parte."""
    partes: list[str] = [] # partes ya cerradas
    actual = "" # parte que se está construyendo
    for t in trozos:
        # Probamos a añadir el trozo a la parte actual (con un espacio si ya hay algo)
        candidato = f"{actual} {t}" if actual else t
        if actual and contar(candidato) > maximo:
            # Si con este trozo nos pasamos, cerramos la parte actual y empezamos otra con t
            partes.append(actual)
            actual = t
        else:
            # Si cabe lo añadimos
            actual = candidato

    # la última parte, que quedó sin cerrar
    if actual:
        partes.append(actual)
    return partes


def dividir_texto(texto: str, maximo: int, contar: Contador) -> list[str]:
    """Parte un texto que no cabe en 'maximo' tokens: por frases y, si una frase sola
    tampoco cabe, por palabras. Las partes (unidas con un espacio) dan el texto original."""
    frases: list[str] = []
    # Cortamos en frases con la expresion de regex
    for f in _FRASES.split(texto):
        if contar(f) > maximo:
            # Si una frase sola ya es más larga que el máximo (CASO EXTREMO)
            # la cortamos por palabras y reagrupamos respetando el máximo
            frases.extend(_agrupar(f.split(), maximo, contar))
        else:
            frases.append(f)
    # Juntamos frases consecutivas hasta llenar cada parte sin pasarnos del máximo
    return _agrupar(frases, maximo, contar)


# EMPAQUETADO GENÉRICO

@dataclass
class Pieza:
    """Trozo indivisible de texto: un párrafo (o parte de uno largo) o una acción/intervención."""

    texto: str # el contenido de la pieza tal cual
    tokens: int # cuántos tokens estimados ocupa ese texto (lo calcula contar(texto) )
    unit_id: str # unidad de la que sale (párrafo del libro o escena del guion)
    sep: str = "\n\n" # separador que va ANTES de la pieza al unir (" " si continúa un párrafo partido)
    dialogo: bool = False  # solo para guion: es una intervención "PERSONAJE: ..."

@dataclass
class Grupo:
    """Contenido de un chunk: piezas repetidas del chunk anterior (solapamiento) + piezas propias."""

    # field(default_factory=list) crea una lista NUEVA para cada Grupo
    # (si se pusiera "= []" todos los grupos compartirían la misma lista)
    solape: list[Pieza] = field(default_factory=list) # lo que se repite del chunk anterior
    propias: list[Pieza] = field(default_factory=list) # lo que es nuevo en este chunk

def _suma(piezas: list[Pieza]) -> int:
    """Total de tokens de una lista de piezas."""
    return sum(p.tokens for p in piezas)

def _unir(piezas: list[Pieza]) -> str:
    """Pega las piezas en un solo texto, poniendo el separador de cada una ANTES de ella.
    A la primera pieza (k == 0) no se le pone separador, porque no hay nada antes"""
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

    Un chunk se cierra al llegar a 'objetivo' tokens o cuando la pieza siguiente haría
    pasar de 'maximo' (el tope duro). Una pieza nunca se corta. 
    
    Parámetros:
      base:   tokens fijos que lleva todo chunk (la cabecera repetida de una escena)
      solape: solape(propias, siguiente) -> piezas del final del chunk que se repiten al
              principio del siguiente (puede ser [])
      corte:  corte(propias, siguiente, tokens_previos) -> índice k (1 <= k < len(propias))
              donde es preferible cortar en vez de en el final natural, o None.
      minimo: el último chunk se pega al anterior si aporta menos de 'minimo' tokens nuevos
              y el resultado sigue cabiendo en 'maximo'
    """
    grupos: list[Grupo] = [] # resultado: un Grupo por chunk
    i = 0 # índice de la siguiente pieza por colocar
    repetir: list[Pieza] = [] # solape que heredará el chunk que vamos a construir

    # BUCLE EXTERIOR, una vuelta = un chunk nuevo
    while i < len(piezas):
        
        # REVISAR ESTO !!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!!
        # Si el solape heredado + la primera pieza nueva ya no caben en el máximo,
        # se renuncia al solape (mejor un chunk sin solape que uno que supere el tope)
        if repetir and base + _suma(repetir) + piezas[i].tokens > maximo:
            repetir = []

        # "previos" = tokens que el chunk ya lleva antes de añadir piezas propias
        # (la cabecera fija + el solape)
        previos = base + _suma(repetir)
        tokens = previos
        propias: list[Pieza] = []

        # BUCLE INTERIOR, se añaden piezas propias hasta cerrar el chunk
        while i < len(piezas):
            p = piezas[i]

            # Se cierra el chunk si YA hay alguna pieza propia y (se llegó al objetivo
            # o la pieza siguiente haría pasar del máximo)
            # La condición "propias and ..." garantiza que SIEMPRE entra al menos una
            # pieza, así que el bucle siempre avanza (no hay riesgo de bucle infinito)
            if propias and (tokens >= objetivo or tokens + p.tokens > maximo):
                break
            propias.append(p)
            tokens += p.tokens
            i += 1

        # CORTE PREFERENTE (solo guion)
        # Si hay función 'corte' y quedan piezas por colocar, se le pregunta si hay un
        # sitio mejor donde cortar que el final natural
        if corte and i < len(piezas):
            k = corte(propias, piezas[i], previos)
            if k:
                # Las piezas de la posición k en adelante NO se quedan en este chunk:
                # se "devuelve" el índice i hacia atrás para que las coja el siguiente
                i -= len(propias) - k
                propias = propias[:k]

        # Se guarda este chunk (con su solape y sus piezas propias)
        grupos.append(Grupo(repetir, propias))
        # Se calcula el solape para el SIGUIENTE chunk (solo si queda algo por colocar)
        repetir = solape(propias, piezas[i]) if solape and i < len(piezas) else []

    # COLA DEMASIADO PEQUEÑA
    # Si el último chunk aporta muy pocos tokens nuevos (< minimo), se intenta pegar al
    # anterior, siempre que el resultado siga cabiendo en el máximo
    if len(grupos) > 1:
        previo, ultimo = grupos[-2], grupos[-1]
        nuevos = _suma(ultimo.propias)
        if nuevos < minimo and base + _suma(previo.solape) + _suma(previo.propias) + nuevos <= maximo:
            previo.propias += ultimo.propias # se fusionan
            grupos.pop() # y se elimina el último
    return grupos


def _id_chunk(prefijo: str, n: int) -> str:
    """hp1:book:ch03 + 4 -> hp1:book:ch03:c004 (c = num de chunk dentro del capítulo o la escena)."""
    return f"{prefijo}:c{n:03d}"  # :03d = número con 3 cifras rellenando con ceros (4 -> 004)


def _comprobar_tamanos(objetivo: int, maximo: int, minimo: int) -> None:
    """Valida los parámetros de tamaño antes de empezar (falla pronto y con mensaje claro)"""
    # objetivo: tamaño al que se intenta cerrar un chunk. Debe ser positivo y no pasar
    # del máximo (si no, el chunk querría llegar a un tamaño que nunca se permite)
    if not 0 < objetivo <= maximo:
        raise ValueError(f"Se exige 0 < objetivo <= maximo (objetivo={objetivo}, maximo={maximo})")
    # minimo: tokens nuevos mínimos para que una cola de capítulo/escena no se fusione con
    # el chunk anterior. 0 es válido (nunca se fusiona), un valor negativo no tiene sentido
    if minimo < 0:
        raise ValueError(f"minimo no puede ser negativo (minimo={minimo})")


# SOLAPE (se usa tanto en libro como en guion)

def _solape_por_tokens(objetivo_solape: int, contar: Contador, con_hablante: bool = False):
    """Solape: piezas enteras del final del chunk, añadidas hacia atrás hasta llegar a
    'objetivo_solape' tokens. La última pieza añadida puede pasarse, pero el solape nunca
    supera 2 x objetivo_solape.
 
    Si la última pieza ya es mayor que ese tope (un párrafo o una intervención larga), no se
    renuncia al solape: se repiten sus últimas frases enteras hasta llegar a `objetivo_solape`
    (sin pasar del tope). Con 'con_hablante' (guion), el trozo de una intervención lleva delante
    el nombre del personaje, para que no quede huérfano de hablante.
    Sirve igual para el libro y para el guion: da igual si la pieza es diálogo o acción."""

    # Se calcula una sola vez y lo ven las dos funciones internas
    tope = 2 * objetivo_solape # Tope duro del solape, nunca más del doble del objetivo 

    def ultimas_frases(p: Pieza) -> Pieza | None:
        # En el guion, si la pieza es "HARRY: ...", se separa el prefijo "HARRY: "
        # para ponérselo delante al trozo y que no quede sin hablante
        m = _HABLANTE.match(p.texto) if con_hablante else None
        prefijo = p.texto[: m.end()] if m else ""
        elegidas: list[str] = []
        # Se recorren las frases de ATRÁS hacia ADELANTE
        for f in reversed(_FRASES.split(p.texto[len(prefijo):])):
            # Si añado esta frase delante de las ya elegidas, me paso del tope?
            if contar(prefijo + " ".join([f] + elegidas)) > tope:
                break  # esta frase ya no cabe en el tope asi que paramos
            elegidas.insert(0, f) # se añade AL PRINCIPIO (vamos hacia atrás en el texto)

            # si ya llegamos al objetivo paramos
            if contar(prefijo + " ".join(elegidas)) >= objetivo_solape:
                break

        if not elegidas: # si ni una sola frase cabe en el tope
            return None
        texto = prefijo + " ".join(elegidas)
        return Pieza(texto, contar(texto), p.unit_id, dialogo=p.dialogo)

    def solape(propias: list[Pieza], siguiente: Pieza) -> list[Pieza]:
        elegidas: list[Pieza] = []
        total = 0
        # Se recorren las piezas del chunk de atrás hacia adelant
        for p in reversed(propias):
            if total >= objetivo_solape:
                break # ya hay suficiente solape
            if total + p.tokens > tope: # si esta pieza haría pasar del tope
                # Y si encima es la primera, la pieza final es enorme
                # No se renuncia al solape, se usan solo sus últimas frases
                if not elegidas:
                    parcial = ultimas_frases(p)
                    if parcial:
                        elegidas.append(parcial)
                break
            elegidas.insert(0, p) # pieza entera al principio (mantiene el orden original)
            total += p.tokens
        return elegidas

    return solape # _solape_por_tokens devuelve la función `solape` ya "configurada"


def _piezas_libro(unidades: list[dict], maximo: int, contar: Contador) -> list[Pieza]:
    """Convierte los párrafos del libro en Piezas. Un párrafo = una pieza, salvo que
    un párrafo solo ya supere el máximo."""
    piezas: list[Pieza] = []
    for u in unidades:
        t = contar(u["text"])
        if t <= maximo:
            # Caso normal: el párrafo entero es una pieza
            piezas.append(Pieza(u["text"], t, u["unit_id"]))
        else: # un párrafo más largo que el máximo: se parte por frases
            for j, parte in enumerate(dividir_texto(u["text"], maximo, contar)):
                # La primera parte lleva "\n\n" (empieza un párrafo), las siguientes " "
                # porque continúan el MISMO párrafo (así al unirlas se lee seguido)
                piezas.append(Pieza(parte, contar(parte), u["unit_id"], sep=" " if j else "\n\n"))
    return piezas


def _sin_repetidos(ids: list[str]) -> list[str]:
    # dict.fromkeys elimina duplicados y, a diferencia de set(), conserva el orden
    return list(dict.fromkeys(ids))


def trocear_libro(
    unidades: list[dict],
    *,
    objetivo: int,
    maximo: int,
    solape: int,
    minimo: int,
    contar: Contador,
    cabecera: Callable[[str], str] | None = None,
) -> list[dict]:
    """Párrafos -> chunks. Agrupa párrafos consecutivos de un mismo capítulo.

    'unidades' va en orden del libro. Cada capítulo se trocea por separado, así que ningún
    chunk mezcla capítulos. Los párrafos finales de cada chunk (unos 'solape' tokens, ver
    _solape_por_tokens) se repiten al principio del siguiente.

    'cabecera' (opcional): cabecera(contexto) -> la cabecera que trocear.py pondrá delante de
    cada chunk del capítulo. Sus tokens cuentan dentro de 'maximo' (como la cabecera de
    escena en el guion), para que el chunk con la cabecera no pase del tope.
    """
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks: list[dict] = []
    # groupby agrupa párrafos CONSECUTIVOS con el mismo "chapter":
    # en cada vuelta tenemos todos los párrafos de un capítulo (uds)
    for capitulo, uds in groupby(unidades, key=lambda u: u["chapter"]):
        uds = list(uds) # groupby da un iterador de un solo uso asi que lo pasamos a lista
        # Diccionario {id del párrafo: sus páginas}, para saber luego qué páginas toca cada chunk
        paginas = {u["unit_id"]: u["meta"]["pages"] for u in uds}
        titulo_cap = uds[0]["meta"]["chapter_title"]
        # De "hp1:book:ch03:p012" nos quedamos con "hp1:book:ch03" (quitamos lo último)
        prefijo = uds[0]["unit_id"].rsplit(":", 1)[0]
        contexto = f"Chapter {capitulo}: {titulo_cap}"
        # Tokens fijos de cada chunk: los de la cabecera que se le pondrá delante (0 si no hay)
        base = contar(cabecera(contexto)) if cabecera else 0

        # Se empaquetan las piezas del capítulo: con la cabecera como base, sin corte especial
        # y con solape. Un párrafo solo tampoco puede pasar de maximo - base
        grupos = empaquetar(
            _piezas_libro(uds, maximo - base, contar),
            objetivo=objetivo,
            maximo=maximo,
            minimo=minimo,
            base=base,
            solape=_solape_por_tokens(solape, contar),
        )
        # Cada Grupo se convierte en un chunk (diccionario)
        for n, g in enumerate(grupos, start=1): # n = 1, 2, 3... (num de chunk en el capítulo)
            piezas = g.solape + g.propias # primero lo repetido, luego lo nuevo
            ids = _sin_repetidos([p.unit_id for p in piezas]) # párrafos que toca este chunk
            texto = _unir(piezas)
            chunks.append(
                {
                    "chunk_id": _id_chunk(prefijo, n), # ejemplo: hp1:book:ch03:c002
                    "source": "book",
                    "unit_ids": ids,
                    "text": texto,
                    "meta": {
                        "chapter": capitulo,
                        "chapter_title": titulo_cap,
                        # Todas las páginas de los párrafos incluidos, sin repetir y ordenadas
                        "pages": sorted({pg for i in ids for pg in paginas[i]}),
                        "context": contexto,  # para la cabecera (B5-b)
                        "n_tokens": contar(texto),
                        # Cuántos tokens del principio son solape (0 si no hay)
                        "overlap_tokens": contar(_unir(g.solape)) if g.solape else 0,
                        # Qué párrafos son los repetidos del chunk anterior
                        "overlap_unit_ids": _sin_repetidos([p.unit_id for p in g.solape]),
                        "part": n, # este es el chunk numero n...
                        "n_parts": len(grupos), # ...de un total de len(grupos) 
                    },
                }
            )
    return chunks


# GUION

# Intervención: "HARRY: ...", "PROFESSOR MCGONAGALL (O.S.): ..." (el texto de la escena la deja así)
# Se lee así:
#   ^                      -> al principio de la línea
#   (?P<nombre>...)        -> grupo con nombre "nombre": el personaje
#   [A-Z0-9]               -> empieza por mayúscula o número
#   [A-Z0-9 .'’\-/()#]*?   -> sigue con mayúsculas, números, espacios y signos habituales
#                             en nombres (O.S., paréntesis...). El *? es "lo mínimo posible"
#   : (dos puntos y espacio) -> hasta el primer ": "
_HABLANTE = re.compile(r"^(?P<nombre>[A-Z0-9][A-Z0-9 .'’\-/()#]*?): ")


def _cortar_antes_de_accion(objetivo: int, fraccion: float):
    """Si el corte natural cae en mitad de una conversación, busca hacia atrás una acción
    (cambio de momento) donde cortar, siempre que el chunk conserve al menos
    'fraccion' x objetivo tokens. Devuelve el índice de esa acción, o None."""

    def corte(propias: list[Pieza], siguiente: Pieza, previos: int) -> int | None:
        # Si la pieza que viene después ya es una acción, el corte natural ya cae
        # justo antes de una acción: no hay nada que mejorar
        if not siguiente.dialogo: # si el corte natural ya cae antes de una acción
            return None
        mejor = None
        acumulado = previos # tokens acumulados ANTES de la pieza k
        for k, p in enumerate(propias):
            # Candidata a corte: una acción (no diálogo) que no sea la primera pieza
            # y que deje en el chunk al menos fraccion x objetivo tokens
            if k > 0 and not p.dialogo and acumulado >= fraccion * objetivo:
                mejor = k # nos quedamos con la ÚLTIMA candidata (la que deja el chunk más lleno)
            acumulado += p.tokens
        return mejor

    return corte


def _piezas_escena(cuerpo: list[str], unit_id: str, maximo: int, contar: Contador) -> list[Pieza]:
    """Convierte las líneas del cuerpo de una escena (acciones e intervenciones) en Piezas."""
    piezas: list[Pieza] = []
    for texto in cuerpo:
        m = _HABLANTE.match(texto) # ¿es una intervención "PERSONAJE: ..."?
        t = contar(texto)
        if t <= maximo:
            # Caso normal: cada línea es una pieza; dialogo=True si es intervención
            piezas.append(Pieza(texto, t, unit_id, dialogo=bool(m)))
            continue
        # Pieza más larga que el máximo: se parte por frases. Los trozos de una intervención
        # repiten el nombre del personaje para que no queden huérfanos de hablante
        prefijo = f"{m['nombre']}: " if m else ""
        # El prefijo ocupa tokens en cada trozo, así que se descuenta del presupuesto
        presupuesto = maximo - (contar(prefijo) if m else 0)
        if presupuesto < 1:
            raise ValueError("maximo es demasiado pequeño para cabecera y nombre de personaje")
        for j, parte in enumerate(dividir_texto(texto, presupuesto, contar)):
            # El primer trozo (j == 0) ya trae el nombre en su texto, los demás se lo ponen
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
    """Escenas -> chunks .

    Una escena que cabe en 'maximo' tokens es un solo chunk con su texto íntegro. Si no cabe,
    se parte entre piezas (acciones o intervenciones, nunca por dentro de una), y cada chunk
    empieza con la cabecera de la escena para no perder el lugar y el momento. Se prefiere
    cortar justo antes de una acción. En cualquier corte se repiten al principio del chunk
    siguiente las últimas piezas (acciones o intervenciones) hasta unos 'solape' tokens.
    """
    _comprobar_tamanos(objetivo, maximo, minimo)
    chunks: list[dict] = [] 
    for u in unidades: # una vuelta = una escena
        # El texto de la escena es: cabecera, línea en blanco, cuerpo...
        # El primer bloque es la cabecera (lugar/momento); el resto, el cuerpo
        cabecera, *cuerpo = u["text"].split("\n\n")
        # Metadatos de la escena + "context" = la cabecera
        meta_escena = {**u["meta"], "context": cabecera}
        if contar(u["text"]) <= maximo:
            # CASO 1: la escena cabe entera -> un solo chunk con el texto íntegro, sin solape
            partes = [(u["text"], 0)]  # (texto del chunk, tokens de solape)
        else:
            # CASO 2: no cabe -> hay que partirla
            base = contar(cabecera) # la cabecera se repite en TODOS los chunks: son tokens fijos
            if base >= maximo:
                raise ValueError(f"{u['unit_id']}: la cabecera sola ya ocupa el máximo ({maximo} tokens)")
            grupos = empaquetar(
                # maximo - base: lo que queda para el cuerpo una vez descontada la cabecera
                _piezas_escena(cuerpo, u["unit_id"], maximo - base, contar),
                objetivo=objetivo,
                maximo=maximo,
                minimo=minimo,
                base=base,
                # con_hablante=True: si se repite parte de una intervención larga,
                # se le pone delante el nombre del personaje
                solape=_solape_por_tokens(solape, contar, con_hablante=True),
                # Preferencia por cortar justo antes de una acción
                corte=_cortar_antes_de_accion(objetivo, corte_en_accion),
            )
            # Cada grupo -> (texto, tokens de solape). El texto empieza SIEMPRE con la
            # cabecera, seguida del solape y de las piezas propias
            partes = [
                (cabecera + "\n\n" + _unir(g.solape + g.propias), contar(_unir(g.solape)) if g.solape else 0)
                for g in grupos
            ]
        # Se construye el diccionario de cada chunk
        for n, (texto, tok_solape) in enumerate(partes, start=1):
            chunks.append(
                {
                    "chunk_id": _id_chunk(u["unit_id"], n),
                    "source": "script",
                    "unit_ids": [u["unit_id"]], # un chunk de guion viene de UNA sola escena
                    "text": texto,
                    "meta": { 
                        "scene": u["scene"],
                        **meta_escena, # copia los metadatos de la escena y el "context"
                        "n_tokens": contar(texto),
                        "overlap_tokens": tok_solape,
                        "part": n, # parte n...
                        "n_parts": len(partes), # ...de len(partes) (1 si la escena cupo entera)
                    },
                }
            )
    return chunks