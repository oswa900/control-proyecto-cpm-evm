"""Arma todos los resultados de un proyecto y los escribe en CSV, JSON, Excel y PNG."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import graficas
from .cpm import cronograma, ruta_critica
from .datos import Proyecto
from .evm import estado_por_tarea, indicadores
from .montecarlo import ResultadoMC, simular


@dataclass
class Analisis:
    proyecto: Proyecto
    crono: pd.DataFrame
    mc: ResultadoMC
    evm: pd.DataFrame
    estado: pd.DataFrame | None
    corte: date | None

    def resumen(self) -> dict:
        p, c, mc = self.proyecto, self.crono, self.mc
        fin_plan = c["fecha_fin"].max()
        r = {
            "proyecto": p.nombre,
            "inicio": p.inicio.isoformat(),
            "presupuesto_BAC": round(float(c["presupuesto"].sum()), 2),
            "moneda": p.moneda,
            "duracion_plan_dias_habiles": c.attrs["duracion_proyecto"],
            "fin_plan": fin_plan.isoformat(),
            "fecha_compromiso": p.fecha_compromiso.isoformat(),
            "ruta_critica": ruta_critica(c),
            "montecarlo": {
                "corridas": len(mc.fin),
                "prob_terminar_en_fecha_plan": round(mc.probabilidad_de_terminar(fin_plan), 4),
                "prob_terminar_en_fecha_compromiso": round(
                    mc.probabilidad_de_terminar(p.fecha_compromiso), 4
                ),
                "percentiles": {
                    f["percentil"]: f["fecha_fin"].isoformat()
                    for _, f in mc.percentiles().iterrows()
                },
            },
        }
        if self.corte is not None:
            u = self.evm[self.evm["fecha_corte"] <= self.corte].iloc[-1]
            r["corte"] = {
                "fecha": self.corte.isoformat(),
                "avance_planeado_pct": round(u["avance_planeado_pct"], 2),
                "avance_real_pct": round(u["avance_real_pct"], 2),
                **{k: round(float(u[k]), 2) for k in ("PV", "EV", "AC", "SV", "CV")},
                **{k: round(float(u[k]), 3) for k in ("SPI", "CPI", "SPI_t", "TCPI")},
                "atraso_dias_habiles": round(-float(u["SV_t_dias"]), 2),
                "EAC_CPI": round(float(u["EAC_CPI"]), 2),
                "EAC_CPI_SPI": round(float(u["EAC_CPI_SPI"]), 2),
                "fin_pronosticado_mismo_ritmo": u["fin_pronosticado"].isoformat(),
                "fin_pronosticado_resto_segun_plan": u["fin_resto_segun_plan"].isoformat(),
            }
        return r


def analizar(
    proyecto: Proyecto, corridas: int = 10_000, semilla: int = 2026, corte: date | None = None
) -> Analisis:
    crono = cronograma(proyecto.tareas, proyecto.calendario)
    mc = simular(proyecto.tareas, proyecto.calendario, corridas, semilla)
    evm = indicadores(crono, proyecto.avance, proyecto.calendario)
    if corte is None and len(evm):
        corte = evm["fecha_corte"].iloc[-1]
    estado = estado_por_tarea(crono, proyecto.avance, proyecto.calendario, corte) if corte else None
    return Analisis(proyecto, crono, mc, evm, estado, corte)


def _redondear(df: pd.DataFrame, decimales: int = 4) -> pd.DataFrame:
    return df.round(decimales)


def escribir(a: Analisis, salida: str | Path, excel: bool = True, png: bool = True) -> None:
    salida = Path(salida)
    salida.mkdir(parents=True, exist_ok=True)
    crono = a.crono.copy()
    crono["critica"] = crono["critica"].map({True: "sí", False: "no"})
    tablas = {
        "cronograma": crono,
        "valor_ganado": a.evm,
        "montecarlo_percentiles": a.mc.percentiles(),
        "criticidad": a.mc.por_tarea.sort_values("sensibilidad_spearman", ascending=False),
    }
    if a.estado is not None:
        estado = a.estado.copy()
        estado["critica"] = estado["critica"].map({True: "sí", False: "no"})
        tablas["estado_tareas"] = estado
    for nombre, df in tablas.items():
        con_indice = df.index.name == "id"
        _redondear(df).to_csv(salida / f"{nombre}.csv", index=con_indice, lineterminator="\n")
    (salida / "resumen.json").write_text(
        json.dumps(a.resumen(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    if excel:
        _excel(a, tablas, salida / "reporte_proyecto.xlsx")
    if png:
        cal = a.proyecto.calendario
        graficas.gantt(a.crono, a.estado, a.corte, salida / "gantt.png")
        if len(a.evm):
            graficas.curva_s(a.crono, a.evm, cal, a.proyecto.moneda, salida / "curva_s.png")
        marcas = {"Plan": a.crono["fecha_fin"].max(), "Compromiso": a.proyecto.fecha_compromiso}
        if len(a.evm):
            u = a.evm[a.evm["fecha_corte"] <= a.corte].iloc[-1]
            marcas["Pronóstico EVM"] = u["fin_resto_segun_plan"]
        graficas.distribucion_fin(a.mc, cal, marcas, salida / "distribucion_fin.png")


_TITULOS = {
    "cronograma": "Cronograma",
    "valor_ganado": "Valor ganado",
    "estado_tareas": "Estado por tarea",
    "montecarlo_percentiles": "Monte Carlo",
    "criticidad": "Criticidad",
}


def _excel(a: Analisis, tablas: dict[str, pd.DataFrame], destino: Path) -> None:
    encabezado = PatternFill("solid", fgColor="1F3B5C")
    r = a.resumen()
    filas = [
        ("Proyecto", r["proyecto"]),
        ("Inicio", r["inicio"]),
        (f"Presupuesto (BAC, {r['moneda']})", r["presupuesto_BAC"]),
        ("Fin según el plan", r["fin_plan"]),
        ("Fecha comprometida", r["fecha_compromiso"]),
        ("Prob. de terminar en la fecha del plan", r["montecarlo"]["prob_terminar_en_fecha_plan"]),
        (
            "Prob. de terminar en la fecha comprometida",
            r["montecarlo"]["prob_terminar_en_fecha_compromiso"],
        ),
        *[(f"Fin {k} (Monte Carlo)", v) for k, v in r["montecarlo"]["percentiles"].items()],
        ("Ruta crítica", " → ".join(r["ruta_critica"])),
    ]
    if "corte" in r:
        filas += [(f"Corte: {k}", v) for k, v in r["corte"].items()]

    with pd.ExcelWriter(destino, engine="openpyxl") as w:
        pd.DataFrame(filas, columns=["Indicador", "Valor"]).to_excel(
            w, sheet_name="Resumen", index=False
        )
        for nombre, df in tablas.items():
            df.to_excel(w, sheet_name=_TITULOS[nombre], index=df.index.name == "id")
        for hoja in w.book.worksheets:
            for celda in hoja[1]:
                celda.font = Font(bold=True, color="FFFFFF")
                celda.fill = encabezado
                celda.alignment = Alignment(wrap_text=True, vertical="center")
            hoja.freeze_panes = "B2"
            for col in hoja.columns:
                largo = max(len(str(c.value)) if c.value is not None else 0 for c in col)
                hoja.column_dimensions[get_column_letter(col[0].column)].width = min(
                    max(10, largo + 2), 48
                )
                for c in col[1:]:
                    if isinstance(c.value, float):
                        c.number_format = "#,##0.00" if abs(c.value) >= 10 else "0.000"
