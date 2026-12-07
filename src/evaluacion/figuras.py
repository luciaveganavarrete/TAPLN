"""Tablas y figuras para la memoria, a partir de ejecuciones ya guardadas.

No busca ni calcula métricas nuevas: solo lee lo que escribieron evaluar_recuperacion.py
(resultados.csv y meta.json) y comparar.py (comparacion_con_*.csv), y lo junta. Cada orden
escribe en --salida una tabla en Markdown (.md, para pegar en la memoria) y, si tiene, una
figura (.png). Las ejecuciones se llaman como su carpeta (a1_hibrido, a3_filtros...).

    tabla        una fila por ejecución: MRR, Hit@k y Recall@k (total y por fuente), y los
                 datos de la reformulación si alguna la usa          -> tabla.md
    curva        Recall@k para k = 1..20 de varias ejecuciones       -> curva_<fuente>.png
    diferencias  cada comparación con su diferencia e IC 95 %        -> diferencias.md/.png
    tipos        Recall@k por tipo de pregunta de varias ejecuciones -> tipos.md/.png
                 (con --por variante: las factuales según cómo nombran la obra -> variantes.md/.png)

USO (desde la raíz del proyecto)
    python src/evaluacion/figuras.py tabla resultados/a1_bm25 resultados/a1_denso resultados/a1_hibrido --salida figuras/a1
    python src/evaluacion/figuras.py curva resultados/a1_bm25 resultados/a1_denso resultados/a1_hibrido --salida figuras/a1
    python src/evaluacion/figuras.py diferencias resultados/a3_filtros/comparacion_con_a2_300.csv \\
        resultados/a4_peso1/comparacion_con_a3_filtros.csv --salida figuras/decisiones
    python src/evaluacion/figuras.py tipos resultados/a1_hibrido resultados/a5_expandida --salida figuras/final
    python src/evaluacion/figuras.py tipos resultados/a2_300 resultados/a3_filtros --por variante --salida figuras/a3

Ojo con las curvas de ejecuciones con distinto tamaño de chunk: el mismo k no es la misma
cantidad de texto, así que ahí se comparan en la tabla, cada una con su k.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # solo escribe archivos, no abre ventanas
import matplotlib.pyplot as plt  # noqa: E402

SRC = Path(__file__).resolve().parent.parent
sys.path.append(str(SRC))

from evaluacion.informes import leer_csv, piezas_anadidas, tabla_md  # noqa: E402

METRICAS = ("MRR", "Hit@k", "Recall@k")  # las de comparar.py


# =============================================================================
# LEER LO GUARDADO
# =============================================================================

def numero(valor: str) -> float | str | None:
    """Los CSV se leen como texto: '5' -> 5, '0.85' -> 0.85, '' -> None, el resto igual."""
    if valor == "":
        return None
    for tipo in (int, float):
        try:
            return tipo(valor)
        except ValueError:
            pass
    return valor


def cargar_ejecucion(carpeta: Path) -> tuple[dict, dict[str, dict]]:
    """meta.json y resultados.csv de una ejecución ({grupo: fila})."""
    for nombre in ("meta.json", "resultados.csv"):
        if not (carpeta / nombre).exists():
            sys.exit(f"{carpeta}: no tiene {nombre} (¿es una carpeta de evaluar_recuperacion.py?)")
    meta = json.loads((carpeta / "meta.json").read_text(encoding="utf-8"))
    resultados = {
        fila["grupo"]: {c: numero(v) for c, v in fila.items()}
        for fila in leer_csv(carpeta / "resultados.csv")
    }
    return meta, resultados


def escribir_tabla(salida: Path, nombre: str, filas: list[dict], columnas: list[str], con_signo: tuple[str, ...] = ()) -> None:
    """La tabla en Markdown (sin las columnas que están vacías en todas las filas)."""
    columnas = [c for c in columnas if any(f.get(c) is not None for f in filas)]
    (salida / f"{nombre}.md").write_text("\n".join(tabla_md(filas, columnas, con_signo=con_signo)) + "\n", encoding="utf-8")


def guardar_figura(figura, ruta: Path) -> None:
    figura.tight_layout()
    figura.savefig(ruta, dpi=150)
    plt.close(figura)
    print(f"  {ruta}")


# =============================================================================
# LAS CUATRO ÓRDENES
# =============================================================================

def tabla(carpetas: list[Path], salida: Path) -> None:
    """Una fila por ejecución, cada una con su propio k principal."""
    filas = []
    for carpeta in carpetas:
        meta, res = cargar_ejecucion(carpeta)
        k, conf = meta["k_principal"], meta["configuracion"]
        reform = meta.get("reformulacion") or {}
        filas.append({
            "ejecucion": carpeta.name,
            "modo": conf["modo"],
            "añadido": piezas_anadidas(conf),
            "k": k,
            "n": int(res["total"]["n"]),
            "MRR": res["total"]["MRR"],
            "Hit@k": res["total"][f"Hit@{k}"],
            "Recall@k": res["total"][f"Recall@{k}"],
            "Recall@k libro": res.get("fuente:book", {}).get(f"Recall@{k}"),
            "Recall@k guion": res.get("fuente:script", {}).get(f"Recall@{k}"),
            "fallbacks": reform.get("fallbacks"),
            "sin cambios": reform.get("sin_cambios"),
            "palabras (media)": reform.get("palabras_media"),
            "posible fuga": reform.get("posible_fuga"),
        })
    escribir_tabla(salida, "tabla", filas, list(filas[0]))
    print(f"  {salida / 'tabla.md'}")


def curva(carpetas: list[Path], salida: Path, fuente: str) -> None:
    """Recall@k frente a k, una línea por ejecución."""
    grupo = "total" if fuente == "total" else f"fuente:{fuente}"
    figura, eje = plt.subplots(figsize=(7, 4))
    todos_ks, principales = set(), set()
    for carpeta in carpetas:
        meta, res = cargar_ejecucion(carpeta)
        ks = meta["ks"]
        todos_ks.update(ks)
        principales.add(meta["k_principal"])
        eje.plot(ks, [res[grupo][f"Recall@{k}"] for k in ks], marker="o", label=carpeta.name)
    # Línea discontinua en el k principal (los chunks de cada fuente que recibe el LLM).
    for i, k in enumerate(sorted(principales)):
        eje.axvline(k, color="grey", linestyle="--", linewidth=1,
                    label="k principal (lo que recibe el LLM)" if i == 0 else None)
    eje.set_xticks(sorted(todos_ks))
    eje.set_xlabel("k (chunks por fuente)")
    eje.set_ylabel("Recall@k")
    eje.set_ylim(0, 1.02)
    eje.set_title(f"Recall@k ({'total' if fuente == 'total' else fuente})")
    eje.grid(alpha=0.3)
    eje.legend(loc="lower right")  # abajo a la derecha las curvas suelen estar altas: no tapa nada
    guardar_figura(figura, salida / f"curva_{fuente}.png")


def diferencias(comparaciones: list[Path], salida: Path) -> None:
    """Tabla y figura de varias comparaciones de comparar.py (solo el total)."""
    filas = []
    for ruta in comparaciones:
        if not ruta.exists():
            sys.exit(f"No existe {ruta} (¿has ejecutado comparar.py?)")
        base = ruta.stem.removeprefix("comparacion_con_")
        nombre = f"{base} → {ruta.parent.name}"
        for fila in leer_csv(ruta):
            if fila["grupo"] == "total":
                filas.append({"comparacion": nombre, **{c: numero(v) for c, v in fila.items() if c != "grupo"}})
    escribir_tabla(salida, "diferencias", filas, list(filas[0]), con_signo=("diferencia", "ic95_inf", "ic95_sup"))
    print(f"  {salida / 'diferencias.md'}")

    # Un panel por métrica: punto = diferencia media, barra = IC 95 %, línea en el 0.
    nombres = list(dict.fromkeys(f["comparacion"] for f in filas))
    figura, ejes = plt.subplots(1, len(METRICAS), figsize=(4 * len(METRICAS), 0.6 * len(nombres) + 1.5), sharey=True)
    for eje, metrica in zip(ejes, METRICAS):
        de_metrica = {f["comparacion"]: f for f in filas if f["metrica"] == metrica}
        for y, nombre in enumerate(nombres):
            f = de_metrica[nombre]
            if f["ic95_inf"] is not None:
                eje.plot([f["ic95_inf"], f["ic95_sup"]], [y, y], color="tab:blue")
            eje.plot(f["diferencia"], y, "o", color="tab:blue")
        eje.axvline(0, color="grey", linestyle="--")
        eje.set_title(f"{metrica} (nueva − base)")
        eje.grid(axis="x", alpha=0.3)
    ejes[0].set_yticks(range(len(nombres)), nombres)
    ejes[0].invert_yaxis()  # la primera comparación arriba
    guardar_figura(figura, salida / "diferencias.png")


def tipos(carpetas: list[Path], salida: Path, por: str = "tipo") -> None:
    """Recall@k por tipo de pregunta (o, con por="variante", de las factuales según cómo
    nombran la obra): tabla y barras agrupadas, una barra por ejecución."""
    nombre_archivo = "tipos" if por == "tipo" else "variantes"
    datos = {}
    for carpeta in carpetas:
        meta, res = cargar_ejecucion(carpeta)
        k = meta["k_principal"]
        datos[carpeta.name] = {
            g.removeprefix(f"{por}:"): fila[f"Recall@{k}"] for g, fila in res.items() if g.startswith(f"{por}:")
        }
    lista_tipos = sorted({t for por_tipo in datos.values() for t in por_tipo})
    if not lista_tipos:
        sys.exit(f"Estas ejecuciones no tienen grupos '{por}:' en resultados.csv")
    filas = [{por: t, **{nombre: datos[nombre].get(t) for nombre in datos}} for t in lista_tipos]
    escribir_tabla(salida, nombre_archivo, filas, [por, *datos])
    print(f"  {salida / (nombre_archivo + '.md')}")

    figura, eje = plt.subplots(figsize=(1.6 * len(lista_tipos) + 2, 4))
    ancho = 0.8 / len(datos)
    for i, (nombre, por_tipo) in enumerate(datos.items()):
        xs = [x + i * ancho for x in range(len(lista_tipos))]
        eje.bar(xs, [por_tipo.get(t) or 0 for t in lista_tipos], width=ancho, label=nombre)
    eje.set_xticks([x + ancho * (len(datos) - 1) / 2 for x in range(len(lista_tipos))], lista_tipos)
    eje.set_ylabel("Recall@k (k principal de cada ejecución)")
    eje.set_ylim(0, 1.15)  # hueco arriba para la leyenda
    eje.grid(axis="y", alpha=0.3)
    eje.legend(loc="upper center", ncol=len(datos))
    guardar_figura(figura, salida / f"{nombre_archivo}.png")


# =============================================================================
# LÍNEA DE COMANDOS
# =============================================================================

def main() -> None:
    parser = argparse.ArgumentParser(description="Tablas y figuras para la memoria a partir de resultados guardados.")
    parser.add_argument("orden", choices=["tabla", "curva", "diferencias", "tipos"])
    parser.add_argument("rutas", nargs="+", type=Path,
                        help="Carpetas de ejecuciones (o archivos comparacion_con_*.csv para 'diferencias')")
    parser.add_argument("--salida", required=True, type=Path, help="Carpeta donde se escriben, p. ej. figuras/a1")
    parser.add_argument("--fuente", default="total", choices=["total", "book", "script"], help="Solo para 'curva'")
    parser.add_argument("--por", default="tipo", choices=["tipo", "variante"], help="Solo para 'tipos'")
    args = parser.parse_args()

    args.salida.mkdir(parents=True, exist_ok=True)
    if args.orden == "tabla":
        tabla(args.rutas, args.salida)
    elif args.orden == "curva":
        curva(args.rutas, args.salida, args.fuente)
    elif args.orden == "diferencias":
        diferencias(args.rutas, args.salida)
    else:
        tipos(args.rutas, args.salida, args.por)


if __name__ == "__main__":
    main()