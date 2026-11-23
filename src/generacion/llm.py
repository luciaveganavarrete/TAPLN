"""Cliente del LLM generador: un único punto de entrada, `generar()`, con dos backends.

BACKENDS (se elige con [llm] backend en generacion.toml)
    gemini : API REST de Google (Gemini). Necesita GEMINI_API_KEY en el .env.
    ollama : modelo local servido por Ollama (plan B, sin red ni claves).
El resto del sistema solo llama a generar(); no sabe qué modelo hay debajo.

SOLO LIBRERÍA ESTÁNDAR (urllib): sin dependencias nuevas.

LO QUE HACE ADEMÁS DE LLAMAR AL MODELO
    - Caché en disco: la misma petición (backend, modelo, parámetros y prompt) no vuelve
      a gastar cuota. Las respuestas bloqueadas o vacías NO se cachean.
    - Reintentos con espera creciente ante errores temporales (429, 5xx, timeouts).
    - Tope de peticiones por minuto, para no chocar con la cuota gratuita.
    - Detecta respuestas bloqueadas (filtros de seguridad, RECITATION...) y las marca
      con `bloqueada=True` en vez de devolver un texto vacío sin explicación.

La clave viaja en una cabecera HTTP, nunca en la URL, y no se escribe en ningún log.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path

from comun.entorno import cargar_env

URL_GEMINI = "https://generativelanguage.googleapis.com/v1beta/models/{modelo}:generateContent"

# Motivos de fin con los que Gemini corta una respuesta por política. RECITATION es el
# que salta cuando el modelo repite texto con copyright: con Harry Potter es plausible.
MOTIVOS_BLOQUEO = frozenset(
    {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"}
)

BACKENDS = ("gemini", "ollama")


class ErrorLLM(Exception):
    """Fallo al llamar al modelo (tras agotar los reintentos)."""


class _ErrorHTTP(Exception):
    """Error de red o HTTP de una petición. status: código HTTP, 0 = red/timeout (se
    reintenta), -1 = conexión rechazada (no se reintenta)."""

    def __init__(self, status: int, cuerpo: str):
        super().__init__(f"{status}: {cuerpo}")
        self.status = status
        self.cuerpo = cuerpo


@dataclass(frozen=True)
class RespuestaLLM:
    """Resultado de una generación."""

    texto: str
    backend: str
    modelo: str
    motivo_fin: str | None  # finishReason (Gemini) o done_reason (Ollama)
    bloqueada: bool  # True si no hay texto utilizable (bloqueo, vacío...)
    desde_cache: bool = False


@dataclass(frozen=True)
class ParametrosLLM:
    """Configuración resuelta de [llm] y de la sección del backend elegido."""

    backend: str
    modelo: str
    temperatura: float
    max_tokens: int
    carpeta_cache: Path
    reintentos: int
    espera_inicial: float
    peticiones_por_minuto: int
    url_ollama: str

    @classmethod
    def desde_config(cls, config: dict) -> "ParametrosLLM":
        """Lee generacion.toml y falla con un mensaje claro si falta algo esencial."""
        seccion = config.get("llm", {})
        backend = seccion.get("backend", "gemini")
        if backend not in BACKENDS:
            sys.exit(f"[llm] backend = {backend!r} no válido (opciones: {', '.join(BACKENDS)})")

        modelo = config.get(backend, {}).get("modelo", "")
        if not modelo:
            sys.exit(f"Falta [{backend}] modelo = ... en generacion.toml")

        return cls(
            backend=backend,
            modelo=modelo,
            temperatura=float(seccion.get("temperatura", 0.0)),
            max_tokens=int(seccion.get("max_tokens", 2048)),
            carpeta_cache=Path(seccion.get("cache", "datos/llm_cache")),
            reintentos=int(seccion.get("reintentos", 5)),
            espera_inicial=float(seccion.get("espera_inicial", 2.0)),
            peticiones_por_minuto=int(seccion.get("peticiones_por_minuto", 0)),
            url_ollama=config.get("ollama", {}).get("url", "http://localhost:11434"),
        )


# =============================================================================
# CACHÉ
# =============================================================================

def _clave_cache(parametros: ParametrosLLM, sistema: str, usuario: str) -> str:
    """Hash de todo lo que puede cambiar la respuesta."""
    entrada = json.dumps(
        {
            "backend": parametros.backend,
            "modelo": parametros.modelo,
            "temperatura": parametros.temperatura,
            "max_tokens": parametros.max_tokens,
            "sistema": sistema,
            "usuario": usuario,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(entrada.encode("utf-8")).hexdigest()


def _leer_cache(archivo: Path) -> RespuestaLLM | None:
    if not archivo.exists():
        return None
    datos = json.loads(archivo.read_text(encoding="utf-8"))
    return RespuestaLLM(**{**datos["respuesta"], "desde_cache": True})


def _guardar_cache(
    archivo: Path,
    respuesta: RespuestaLLM,
    sistema: str,
    usuario: str,
) -> None:
    """Guarda también el prompt, para poder revisar a mano qué se preguntó."""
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


# =============================================================================
# RED: PETICIÓN, REINTENTOS Y TOPE DE RITMO
# =============================================================================

def _post_json(url: str, cuerpo: dict, cabeceras: dict[str, str], timeout: int = 120) -> dict:
    """POST con JSON; devuelve la respuesta ya decodificada."""
    peticion = urllib.request.Request(
        url,
        data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Content-Type": "application/json", **cabeceras},
        method="POST",
    )
    try:
        with urllib.request.urlopen(peticion, timeout=timeout) as respuesta:
            return json.loads(respuesta.read().decode("utf-8"))
    except urllib.error.HTTPError as error:  # antes que URLError: es una subclase
        raise _ErrorHTTP(error.code, error.read().decode("utf-8", "replace")[:500]) from None
    except urllib.error.URLError as error:
        if isinstance(error.reason, ConnectionRefusedError):
            raise _ErrorHTTP(-1, "conexión rechazada: ¿está el servidor en marcha?") from None
        raise _ErrorHTTP(0, str(error.reason)) from None
    except TimeoutError:
        raise _ErrorHTTP(0, "timeout") from None


def _con_reintentos(llamada, parametros: ParametrosLLM) -> dict:
    """Ejecuta `llamada()` reintentando los errores temporales con espera exponencial."""
    for intento in range(parametros.reintentos + 1):
        try:
            return llamada()
        except _ErrorHTTP as error:
            temporal = error.status == 0 or error.status == 429 or error.status >= 500
            if not temporal or intento == parametros.reintentos:
                raise ErrorLLM(f"{parametros.backend}: error {error}") from None

            espera = parametros.espera_inicial * 2**intento
            # El cuerpo del error (recortado) suele decir la causa: "overloaded", cuota...
            detalle = " ".join(error.cuerpo.split())[:150]
            print(
                f"  {parametros.backend}: error {error.status}, reintento en {espera:.0f}s "
                f"({intento + 1}/{parametros.reintentos}): {detalle}",
                file=sys.stderr,
            )
            time.sleep(espera)

    raise AssertionError("inalcanzable")  # el bucle siempre devuelve o lanza


_instante_ultima_peticion = 0.0


def _esperar_turno(peticiones_por_minuto: int) -> None:
    """Deja pasar como mínimo 60/N segundos entre dos peticiones reales."""
    global _instante_ultima_peticion
    if peticiones_por_minuto > 0:
        pendiente = _instante_ultima_peticion + 60 / peticiones_por_minuto - time.monotonic()
        if pendiente > 0:
            time.sleep(pendiente)
    _instante_ultima_peticion = time.monotonic()


# =============================================================================
# BACKENDS
# =============================================================================

def _llamar_gemini(parametros: ParametrosLLM, sistema: str, usuario: str) -> RespuestaLLM:
    clave_api = os.environ.get("GEMINI_API_KEY")
    if not clave_api:
        sys.exit("Falta GEMINI_API_KEY: ponla en el archivo .env (ver .env.example)")

    cuerpo = {
        "systemInstruction": {"parts": [{"text": sistema}]},
        "contents": [{"role": "user", "parts": [{"text": usuario}]}],
        "generationConfig": {
            "temperature": parametros.temperatura,
            "maxOutputTokens": parametros.max_tokens,
        },
    }
    datos = _con_reintentos(
        lambda: _post_json(
            URL_GEMINI.format(modelo=parametros.modelo),
            cuerpo,
            {"x-goog-api-key": clave_api},
        ),
        parametros,
    )

    candidatos = datos.get("candidates") or []
    if not candidatos:
        # Sin candidatos: la propia petición fue bloqueada (promptFeedback.blockReason).
        motivo = datos.get("promptFeedback", {}).get("blockReason", "SIN_CANDIDATOS")
        return RespuestaLLM("", "gemini", parametros.modelo, motivo, bloqueada=True)

    candidato = candidatos[0]
    partes = candidato.get("content", {}).get("parts", [])
    texto = "".join(parte.get("text", "") for parte in partes).strip()
    motivo = candidato.get("finishReason")
    return RespuestaLLM(
        texto,
        "gemini",
        parametros.modelo,
        motivo,
        bloqueada=(motivo in MOTIVOS_BLOQUEO) or not texto,
    )


def _llamar_ollama(parametros: ParametrosLLM, sistema: str, usuario: str) -> RespuestaLLM:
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
        },
    }
    datos = _con_reintentos(
        lambda: _post_json(f"{parametros.url_ollama}/api/chat", cuerpo, {}),
        parametros,
    )

    texto = datos.get("message", {}).get("content", "").strip()
    return RespuestaLLM(
        texto,
        "ollama",
        parametros.modelo,
        datos.get("done_reason"),
        bloqueada=not texto,
    )


_LLAMADAS = {"gemini": _llamar_gemini, "ollama": _llamar_ollama}


# =============================================================================
# API PÚBLICA
# =============================================================================

def generar(sistema: str, usuario: str, config: dict) -> RespuestaLLM:
    """Genera una respuesta con el backend de generacion.toml (o la devuelve de la caché).

    `config` es el diccionario de generacion.toml. Una respuesta bloqueada o vacía se
    devuelve con `bloqueada=True` y NO se guarda en la caché (puede ser transitoria).
    """
    cargar_env()
    parametros = ParametrosLLM.desde_config(config)

    archivo_cache = parametros.carpeta_cache / f"{_clave_cache(parametros, sistema, usuario)}.json"
    respuesta_cacheada = _leer_cache(archivo_cache)
    if respuesta_cacheada is not None:
        return respuesta_cacheada

    _esperar_turno(parametros.peticiones_por_minuto)
    respuesta = _LLAMADAS[parametros.backend](parametros, sistema, usuario)

    if not respuesta.bloqueada:
        _guardar_cache(archivo_cache, respuesta, sistema, usuario)
    return respuesta
