"""Divide las unidades de la ingesta (párrafos y escenas) en chunks listos para indexar.

Para cada título de la configuración, lee datos/procesado/<titulo>_book.jsonl y
<titulo>_script.jsonl (salida de procesar.py, contrato I1) y escribe en datos/chunks/:
  - <titulo>_chunks.jsonl: chunks de libro y guion {chunk_id, source, unit_ids, text, meta} (contrato I2)
  - <titulo>_chunks_estadisticas.json: parámetros usados y tamaños, para comparar configuraciones
La lógica está en segmentar.py. No se modifica el texto: solo se agrupa y se reparte.

Uso (solo librería estándar), desde la raíz del proyecto:
    python src/chunking/trocear.py --config src/config/chunking.toml [--titulo hp1]
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

# comun.py vive en src/ingesta: los scripts del proyecto importan sus módulos hermanos sin paquete
sys.path.append(str(Path(__file__).resolve().parent.parent / "ingesta"))

from comun import cargar_toml, escribir_jsonl, ruta  # noqa: E402
from segmentar import crear_contador, trocear_guion, trocear_libro  # noqa: E402


def _leer_jsonl(ruta_jsonl: Path) -> list[dict]:
    with ruta_jsonl.open(encoding="utf-8") as f:
        return [json.loads(linea) for linea in f]


def _tamanos(chunks: list[dict]) -> dict:
    """Resumen de tamaños (en tokens estimados) de una lista de chunks."""
    n = sorted(c["meta"]["n_tokens"] for c in chunks)
    return {
        "min": n[0],
        "mediana": statistics.median(n),
        "media": round(statistics.mean(n)),
        "p90": n[int(0.9 * len(n))],
        "max": n[-1],
    }


def _estadisticas(chunks: list[dict], parametros: dict) -> dict:
    por_fuente = {}
    for fuente in ("book", "script"):
        cs = [c for c in chunks if c["source"] == fuente]
        if not cs:
            continue
        est = {
            "chunks": len(cs),
            "tokens": _tamanos(cs),
            "chunks_con_solape": sum(1 for c in cs if c["meta"]["overlap_tokens"] > 0),
        }
        if fuente == "script":
            escenas = {c["unit_ids"][0]: c["meta"]["n_parts"] for c in cs}
            est["escenas_enteras"] = sum(1 for p in escenas.values() if p == 1)
            est["escenas_partidas"] = sum(1 for p in escenas.values() if p > 1)
        else:
            est["capitulos"] = len({c["meta"]["chapter"] for c in cs})
        por_fuente[fuente] = est
    return {"parametros": parametros, **por_fuente}


def trocear_titulo(config: dict, titulo: str) -> None:
    contar = crear_contador(config["tokens"]["tokens_por_palabra"])
    libro, guion = config["libro"], config["guion"]

    parrafos = _leer_jsonl(ruta(config, "unidades", titulo, "book"))
    escenas = _leer_jsonl(ruta(config, "unidades", titulo, "script"))
    chunks = trocear_libro(
        parrafos,
        objetivo=libro["objetivo"],
        maximo=libro["maximo"],
        solape=libro["solape"],
        minimo=libro["minimo"],
        contar=contar,
    ) + trocear_guion(
        escenas,
        objetivo=guion["objetivo"],
        maximo=guion["maximo"],
        solape_intervenciones=guion["solape_intervenciones"],
        minimo=guion["minimo"],
        corte_en_accion=guion["corte_en_accion"],
        contar=contar,
    )

    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):  # no debería pasar: los ids salen de unit_ids únicos
        sys.exit(f"{titulo}: hay chunk_id repetidos")

    escribir_jsonl(ruta(config, "chunks", titulo), chunks)
    parametros = {k: config[k] for k in ("tokens", "libro", "guion")}
    est = _estadisticas(chunks, parametros)
    ruta(config, "chunks_estadisticas", titulo).write_text(
        json.dumps(est, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    for fuente, e in est.items():
        if fuente == "parametros":
            continue
        t = e["tokens"]
        extra = (
            f", {e['escenas_enteras']} escenas enteras y {e['escenas_partidas']} partidas"
            if fuente == "script"
            else f", {e['capitulos']} capítulos"
        )
        print(
            f"{titulo}/{fuente}: {e['chunks']} chunks{extra}; tokens (est.) "
            f"min {t['min']}, mediana {t['mediana']}, media {t['media']}, p90 {t['p90']}, max {t['max']}; "
            f"{e['chunks_con_solape']} con solape"
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Divide párrafos y escenas en chunks.")
    parser.add_argument("--config", default="src/config/chunking.toml")
    parser.add_argument("--titulo", default=None, help="Solo este título (por defecto, todos los de la configuración)")
    args = parser.parse_args()
    config = cargar_toml(args.config)

    titulos = [args.titulo] if args.titulo else config["titulos"]
    for titulo in titulos:
        trocear_titulo(config, titulo)


if __name__ == "__main__":
    main()
