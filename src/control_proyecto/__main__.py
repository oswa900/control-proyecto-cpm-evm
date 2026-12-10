"""Línea de comandos.

python -m control_proyecto analizar [--carpeta data/caso] [--salida resultados]
python -m control_proyecto generar  [--carpeta data/caso]
"""

from __future__ import annotations

import argparse
import sys
from datetime import date

from .datos import ErrorDatos, leer_proyecto
from .reporte import analizar, escribir


def _imprimir(r: dict) -> None:
    mc = r["montecarlo"]
    print(r["proyecto"])
    print(f"  Plan: {r['duracion_plan_dias_habiles']:.0f} días hábiles, termina {r['fin_plan']}")
    print(f"  Ruta crítica: {' → '.join(r['ruta_critica'])}")
    print(f"  Monte Carlo ({mc['corridas']:,} corridas):")
    print(
        f"    Prob. de terminar en la fecha del plan:      {mc['prob_terminar_en_fecha_plan']:.1%}"
    )
    print(
        f"    Prob. de terminar en la fecha comprometida:  "
        f"{mc['prob_terminar_en_fecha_compromiso']:.1%} ({r['fecha_compromiso']})"
    )
    print("    " + ", ".join(f"{k} {v}" for k, v in mc["percentiles"].items()))
    if "corte" in r:
        c = r["corte"]
        print(
            f"  Corte {c['fecha']}: avance {c['avance_real_pct']:.1f} % "
            f"(plan {c['avance_planeado_pct']:.1f} %)"
        )
        print(
            f"    CPI {c['CPI']:.3f}  SPI {c['SPI']:.3f}  SPI(t) {c['SPI_t']:.3f}  "
            f"atraso {c['atraso_dias_habiles']:.1f} días hábiles"
        )
        print(f"    EAC {c['EAC_CPI']:,.0f} {r['moneda']} (BAC {r['presupuesto_BAC']:,.0f})")
        print(
            f"    Fin pronosticado: {c['fin_pronosticado_resto_segun_plan']} (resto según plan) "
            f"a {c['fin_pronosticado_mismo_ritmo']} (mismo ritmo)"
        )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="control_proyecto",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="comando", required=True)

    an = sub.add_parser("analizar", help="CPM, Monte Carlo y valor ganado de un proyecto")
    an.add_argument("--carpeta", default="data/caso")
    an.add_argument("--salida", default="resultados")
    an.add_argument("--corridas", type=int, default=10_000)
    an.add_argument("--semilla", type=int, default=2026)
    an.add_argument("--corte", type=date.fromisoformat, help="fecha de corte (AAAA-MM-DD)")
    an.add_argument("--sin-excel", action="store_true")
    an.add_argument("--sin-graficas", action="store_true")

    ge = sub.add_parser("generar", help="regenera el avance sintético del caso de ejemplo")
    ge.add_argument("--carpeta", default="data/caso")

    args = ap.parse_args(argv)
    try:
        if args.comando == "generar":
            from .demo import generar_avance

            df = generar_avance(args.carpeta)
            print(f"{len(df)} registros de avance en {args.carpeta}/avance.csv")
            return 0

        proyecto = leer_proyecto(args.carpeta)
        a = analizar(proyecto, args.corridas, args.semilla, args.corte)
        escribir(a, args.salida, excel=not args.sin_excel, png=not args.sin_graficas)
        _imprimir(a.resumen())
        print(f"Resultados en {args.salida}/")
        return 0
    except ErrorDatos as e:
        print("Los datos tienen problemas:", file=sys.stderr)
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
