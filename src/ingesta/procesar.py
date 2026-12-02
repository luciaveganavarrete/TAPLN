"""Limpieza y segmentación de libro y guion a partir del texto crudo
 
Para cada título de la configuración, lee datos/crudo/<titulo>_<tipo>.pages.jsonl
(salida de extraer.py) y escribe en datos/procesado/:
  - <titulo>_book.jsonl, <titulo>_script.jsonl: unidades (parrafo o escena) {unit_id, title, source, chapter|scene, text, meta}
  - <titulo>_book.txt, <titulo>_script.txt: texto completo, para leerlo y revisarlo
  - <titulo>_estadisticas.json: recuentos (capítulos, escenas, uniones...)
No se corrige el texto, solo se estructura
 
Uso (solo librería estándar):
    python -m ingesta.procesar --config src/config/ingesta.toml [--titulo hp1]
"""

import argparse
import json

from comun.archivos import cargar_toml, escribir_jsonl, fuentes_por_titulo, leer_jsonl, ruta
from ingesta.guion import componer_escenas, extraer_elementos
from ingesta.libro import segmentar_libro
from ingesta.utilidades import numero_escena

def procesar_libro(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    """Lee el texto crudo del libro y lo divide en capítulos y párrafos
    Devuelve (unidades, estadísticas): una unidad por párrafo
    """
    titulo = fuente["titulo"]
    # Texto crudo de extraer.py -> párrafos
    # "fuente" lleva los parámetros del libro (pie, salto de párrafo)
    unidades, est = segmentar_libro(leer_jsonl(ruta(config, "crudo", titulo, "book")), fuente, titulo)
    print(f"{titulo}/book: {len(est['capitulos'])} capítulos, {len(unidades)} párrafos")
    return unidades, est



def procesar_guion(config: dict, fuente: dict) -> tuple[list[dict], dict]:
    """Lee el texto crudo del guion y lo divide en escenas
 
    Devuelve (unidades, estadísticas): una unidad por escena. 
    Las estadísticas incluyen comprobaciones de la numeración de escenas para detectar escenas perdidas (el guion original se salta algunas)
    """
    titulo = fuente["titulo"]
    # líneas del PDF -> elementos (cabecera, acción, personaje, diálogo...)
    elementos, est = extraer_elementos(leer_jsonl(ruta(config, "crudo", titulo, "script")), fuente)
    # elementos -> una escena por unidad (y las acotaciones sin diálogo, para revisarlas)
    unidades, est["acotaciones_huerfanas"] = componer_escenas(elementos, titulo)
 
    # Comprobación de la numeración: las escenas deberían ser consecutivas (1, 2, 3...)
    numeros = [numero_escena(u["scene"]) for u in unidades]
    est["escenas"] = len(unidades)
    est["numeracion"] = {"primera": numeros[0], "ultima": numeros[-1]}
    # Pares (a, b) de escenas seguidas cuyo número no es consecutivo (posible escena perdida; los pares iguales, 11 y 11B, no cuentan)
    est["saltos_numeracion"] = [(a, b) for a, b in zip(numeros, numeros[1:]) if b not in (a, a + 1)]
    # Principio del último elemento: comprueba que el guion no se corta antes de tiempo
    est["ultimo_elemento"] = elementos[-1]["text"][:40]
    print(f"{titulo}/script: {len(unidades)} escenas (nº {numeros[0]}-{numeros[-1]}), saltos {est['saltos_numeracion']}")
    print(f"{titulo}/script: último elemento -> {est['ultimo_elemento']!r}")
    return unidades, est

# Procesador de cada tipo de fuente
# "tipo" viene de la configuración (ingesta.toml)
PROCESADORES = {"book": procesar_libro, "script": procesar_guion}

def main() -> None:
    parser = argparse.ArgumentParser(description="Limpia y segmenta libro y guion.")
    parser.add_argument("--config", default="src/config/ingesta.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    # Para cada título (hp1...) se procesan sus fuentes: libro y guion
    for titulo, por_tipo in fuentes_por_titulo(config, args.titulo).items():
        estadisticas = {}
        for tipo, fuente in por_tipo.items():
            unidades, est = PROCESADORES[tipo](config, fuente)
            # los jsonl son la entrada de las fases siguientes
            escribir_jsonl(ruta(config, "unidades", titulo, tipo), unidades)
            # Mismo contenido en texto plano, para leerlo y revisarlo a mano
            ruta(config, "texto", titulo, tipo).write_text(
                "\n\n".join(f"[{u['unit_id']}]\n{u['text']}" for u in unidades) + "\n", encoding="utf-8"
            )
            estadisticas[tipo] = {**est, "unidades": len(unidades)}
        ruta(config, "estadisticas", titulo).write_text(
            json.dumps(estadisticas, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    main()
