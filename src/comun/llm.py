"""Cliente de Ollama: generar() manda un prompt al LLM local y devuelve su respuesta.

Lo usan la generación, la reformulación de la búsqueda y el juez, cada uno con su
configuración: [ollama] (modelo, url) y [llm] (temperatura, max_tokens, num_ctx, timeout,
cache, reintentos, espera_inicial).

    caché       la misma petición (modelo, parámetros y prompt) no se recalcula; se guarda
                en [llm] cache, un JSON por petición. Las respuestas vacías no se guardan.
    reintentos  ante errores temporales (5xx, red, timeout), con espera exponencial
    num_ctx     se fija siempre: si el prompt no cabe en el contexto, Ollama lo recorta sin avisar

Necesita Ollama en marcha y el modelo descargado (`ollama list`).
"""

import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path


class ErrorLLM(Exception):
    """Fallo al llamar al modelo (tras agotar los reintentos)."""


class _ErrorHTTP(Exception):
    """Error de una petición. status: código HTTP, 0 si es de red o timeout (se reintenta)
    y -1 si la conexión se rechaza (Ollama apagado; no se reintenta)."""

    def __init__(self, status: int, cuerpo: str):
        super().__init__(f"{status}: {cuerpo}")
        self.status = status
        self.cuerpo = cuerpo


@dataclass(frozen=True)
class RespuestaLLM:
    """Respuesta del LLM. Los campos se guardan tal cual en la caché."""

    texto: str
    modelo: str
    motivo_fin: str | None  # "stop" o "length" (cortada por max_tokens)
    vacia: bool
    desde_cache: bool = False
    # Tokens que cuenta Ollama, para ver si el prompt cabe en num_ctx. Si el servidor
    # reutiliza el principio de un prompt anterior, tokens_prompt puede contar solo lo nuevo.
    # None en las respuestas cacheadas antes de guardarlos.
    tokens_prompt: int | None = None
    tokens_respuesta: int | None = None
    num_ctx: int | None = None


@dataclass(frozen=True)
class ParametrosLLM:
    """[llm] y [ollama] con los valores por defecto."""

    modelo: str
    url: str
    temperatura: float
    max_tokens: int
    num_ctx: int
    timeout: int
    carpeta_cache: Path
    reintentos: int
    espera_inicial: float

    @classmethod
    def desde_config(cls, config: dict):
        """Para si falta el modelo."""
        seccion = config.get("llm", {})
        ollama = config.get("ollama", {})

        modelo = ollama.get("modelo", "")
        if not modelo:
            sys.exit("Falta el modelo de Ollama en la configuración ([ollama] modelo)")

        return cls(
            modelo=modelo,
            url=ollama.get("url", "http://localhost:11434"),
            temperatura=float(seccion.get("temperatura", 0.0)),
            max_tokens=int(seccion.get("max_tokens", 1024)),
            num_ctx=int(seccion.get("num_ctx", 8192)),
            timeout=int(seccion.get("timeout", 300)),
            carpeta_cache=Path(seccion.get("cache", "datos/llm_cache")),
            reintentos=int(seccion.get("reintentos", 2)),
            espera_inicial=float(seccion.get("espera_inicial", 2.0)),
        )


# --- Caché ---------------------------------------------------------------------------------

def _clave_cache(parametros: ParametrosLLM, sistema: str, usuario: str):
    """Hash de todo lo que puede cambiar la respuesta. Cambiarlo invalida toda la caché."""
    entrada = json.dumps(
        {
            "modelo": parametros.modelo,
            "temperatura": parametros.temperatura,
            "max_tokens": parametros.max_tokens,
            "num_ctx": parametros.num_ctx,
            "sistema": sistema,
            "usuario": usuario,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(entrada.encode("utf-8")).hexdigest()


def _leer_cache(archivo: Path):
    """La respuesta guardada, o None si no hay."""
    if not archivo.exists():
        return None
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    return RespuestaLLM(**{**datos["respuesta"], "desde_cache": True})


def _guardar_cache(archivo: Path, respuesta: RespuestaLLM, sistema: str, usuario: str):
    """Guarda la respuesta junto con el prompt, para poder revisar qué se preguntó."""
    archivo.parent.mkdir(parents=True, exist_ok=True)
    respuesta_guardada = {
        campo: valor for campo, valor in asdict(respuesta).items() if campo != "desde_cache"
    }
    archivo.write_text(
        json.dumps(
            {"sistema": sistema, "usuario": usuario, "respuesta": respuesta_guardada},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


# --- Red -----------------------------------------------------------------------------------

def _post_json(url: str, cuerpo: dict, timeout: int):
    """POST con JSON; devuelve el JSON de la respuesta o lanza _ErrorHTTP."""
    peticion = urllib.request.Request(
        url,
        data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return json.loads(respuesta.read().decode("utf-8"))
    except urllib.error.HTTPError as error:  # antes que URLError: es una subclase
        raise _ErrorHTTP(error.code, error.read().decode("utf-8", "replace")[:500]) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, ConnectionRefusedError):
            raise _ErrorHTTP(-1, "conexión rechazada: ¿está Ollama en marcha?") from None
        raise _ErrorHTTP(0, str(error.reason)) from None
    except TimeoutError:
        raise _ErrorHTTP(0, "timeout") from None


def _con_reintentos(llamada, parametros: ParametrosLLM):
    """`llamada()`, reintentando los errores temporales con espera exponencial."""
    for intento in range(parametros.reintentos + 1):
        try:
            return llamada()
        except _ErrorHTTP as error:
            temporal = error.status == 0 or error.status >= 500
            if not temporal or intento == parametros.reintentos:
                raise ErrorLLM(f"ollama: error {error}") from None

            espera = parametros.espera_inicial * 2**intento
            detalle = " ".join(error.cuerpo.split())[:150]
            print(
                f"  ollama: error {error.status}, reintento en {espera:.0f}s "
                f"({intento + 1}/{parametros.reintentos}): {detalle}",
                file=sys.stderr,
            )
            time.sleep(espera)

    raise AssertionError("inalcanzable")  # el bucle siempre devuelve o lanza


def _llamar_ollama(parametros: ParametrosLLM, sistema: str, usuario: str):
    """Una petición a /api/chat, sin caché."""
    cuerpo = {
        "model": parametros.modelo,
        "messages": [
            {"role": "system", "content": sistema},
            {"role": "user", "content": usuario},
        ],
        "stream": False,
        "options": {
            "temperature": parametros.temperatura,
            "num_predict": parametros.max_tokens,
            "num_ctx": parametros.num_ctx,
        },
    }
    datos = _con_reintentos(
        lambda: _post_json(f"{parametros.url}/api/chat", cuerpo, parametros.timeout),
        parametros,
    )

    texto = datos.get("message", {}).get("content", "").strip()
    return RespuestaLLM(
        texto,
        parametros.modelo,
        datos.get("done_reason"),
        vacia=not texto,
        tokens_prompt=datos.get("prompt_eval_count"),
        tokens_respuesta=datos.get("eval_count"),
        num_ctx=parametros.num_ctx,
    )


def generar(sistema: str, usuario: str, config: dict):
    """Respuesta del LLM a un prompt (sistema y usuario), de la caché si ya se pidió.
    Lanza ErrorLLM si Ollama falla tras los reintentos."""
    parametros = ParametrosLLM.desde_config(config)

    archivo_cache = parametros.carpeta_cache / f"{_clave_cache(parametros, sistema, usuario)}.json"
    respuesta_cacheada = _leer_cache(archivo_cache)
    if respuesta_cacheada is not None:
        return respuesta_cacheada

    respuesta = _llamar_ollama(parametros, sistema, usuario)
    if not respuesta.vacia:
        _guardar_cache(archivo_cache, respuesta, sistema, usuario)
    return respuesta