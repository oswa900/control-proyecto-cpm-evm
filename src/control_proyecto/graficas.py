"""Gráficas del reporte: Gantt, curva S y distribución de la fecha de término."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from .calendario import Calendario  # noqa: E402
from .evm import valor_planeado  # noqa: E402
from .montecarlo import ResultadoMC  # noqa: E402

TINTA = "#1f2933"
GRIS = "#9aa5b1"
GRIS_CLARO = "#e4e7eb"
CRITICA = "#b3261e"
PLAN = "#1f3b5c"
GANADO = "#2e7d32"
REAL = "#d9730d"

plt.rcParams.update(
    {
        "font.size": 9,
        "axes.edgecolor": GRIS,
        "axes.labelcolor": TINTA,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "xtick.color": TINTA,
        "ytick.color": TINTA,
        "svg.hashsalt": "control-proyecto",
    }
)


MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def _mes(x, _pos=None) -> str:
    f = mdates.num2date(x)
    return f"{MESES[f.month - 1]} {f.year}"


def _dia_mes(x, _pos=None) -> str:
    f = mdates.num2date(x)
    return f"{f.day} {MESES[f.month - 1]}"


def _formato_fechas(ax) -> None:
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(_mes)


def gantt(
    crono: pd.DataFrame, estado: pd.DataFrame | None, corte: date | None, destino: Path
) -> None:
    fig, ax = plt.subplots(figsize=(10, 6.4))
    filas = crono.iloc[::-1]
    y = np.arange(len(filas))
    for yi, (tid, t) in zip(y, filas.iterrows(), strict=True):
        etiqueta = f"{tid}  {t['nombre']}"
        color = CRITICA if t["critica"] else PLAN
        if t["duracion"] == 0:
            ax.plot(t["fecha_fin"], yi, marker="D", color=color, markersize=7, zorder=3)
        else:
            inicio = pd.Timestamp(t["fecha_inicio"])
            ancho = pd.Timestamp(t["fecha_fin"]) + timedelta(days=1) - inicio
            ax.barh(yi, ancho, left=inicio, height=0.6, color=color, alpha=0.25)
            if estado is not None and estado.loc[tid, "avance_real_pct"] > 0:
                ax.barh(
                    yi,
                    ancho * estado.loc[tid, "avance_real_pct"] / 100,
                    left=inicio,
                    height=0.6,
                    color=color,
                )
        ax.text(
            -0.01,
            yi,
            etiqueta,
            transform=ax.get_yaxis_transform(),
            ha="right",
            va="center",
            color=TINTA,
        )
    if corte is not None:
        ax.axvline(pd.Timestamp(corte), color=TINTA, linestyle="--", linewidth=1)
        ax.text(
            pd.Timestamp(corte),
            len(filas) - 0.3,
            f" corte {corte:%d/%m/%Y}",
            color=TINTA,
            va="bottom",
        )
    ax.set_yticks([])
    ax.set_ylim(-0.8, len(filas) + 0.2)
    ax.spines["left"].set_visible(False)
    _formato_fechas(ax)
    ax.grid(axis="x", color=GRIS_CLARO)
    ax.set_title(
        "Cronograma base: rojo = ruta crítica; parte sólida = avance real reportado",
        loc="left",
        color=TINTA,
    )
    fig.subplots_adjust(left=0.34, right=0.98, top=0.94, bottom=0.06)
    fig.savefig(destino, dpi=150)
    plt.close(fig)


def curva_s(
    crono: pd.DataFrame, ind: pd.DataFrame, cal: Calendario, moneda: str, destino: Path
) -> None:
    pd_plan = crono.attrs["duracion_proyecto"]
    t = np.arange(int(np.ceil(pd_plan)) + 1)
    pv = valor_planeado(crono, t)
    fechas_pv = [pd.Timestamp(cal.fecha(max(k - 1, 0))) for k in t]
    cortes = pd.to_datetime(ind["fecha_corte"])
    miles = 1_000

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(fechas_pv, pv / miles, color=PLAN, linewidth=1.5, label="Valor planeado (PV)")
    ax.plot(
        cortes,
        ind["EV"] / miles,
        color=GANADO,
        marker="o",
        markersize=3.5,
        linewidth=1.8,
        label="Valor ganado (EV)",
    )
    ax.plot(
        cortes,
        ind["AC"] / miles,
        color=REAL,
        marker="o",
        markersize=3.5,
        linewidth=1.8,
        label="Costo real (AC)",
    )
    ultimo = ind.iloc[-1]
    ax.axhline(ind.attrs["BAC"] / miles, color=GRIS, linestyle=":", linewidth=1)
    ax.text(
        fechas_pv[0],
        ind.attrs["BAC"] / miles,
        f"BAC {ind.attrs['BAC'] / miles:,.0f} k",
        va="bottom",
        color=TINTA,
    )

    # Cronograma ganado: el EV de hoy es el PV que el plan esperaba ES días hábiles después
    # del inicio. La flecha horizontal es el atraso en tiempo.
    fecha_es = pd.Timestamp(cal.fecha(max(int(np.floor(ultimo["ES"])) - 1, 0)))
    corte = pd.Timestamp(ultimo["fecha_corte"])
    ax.annotate(
        "",
        xy=(fecha_es, ultimo["EV"] / miles),
        xytext=(corte, ultimo["EV"] / miles),
        arrowprops={"arrowstyle": "->", "color": TINTA},
    )
    ax.text(
        fecha_es,
        ultimo["EV"] / miles * 1.04,
        f"{-ultimo['SV_t_dias']:.1f} días hábiles de atraso",
        ha="right",
        color=TINTA,
    )

    ax.set_ylabel(f"Acumulado (miles de {moneda})")
    _formato_fechas(ax)
    ax.grid(color=GRIS_CLARO)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.93))
    ax.set_title(
        f"Curva S al corte {corte:%d/%m/%Y}: CPI {ultimo['CPI']:.2f}, "
        f"SPI {ultimo['SPI']:.2f}, SPI(t) {ultimo['SPI_t']:.2f}",
        loc="left",
        color=TINTA,
    )
    fig.tight_layout()
    fig.savefig(destino, dpi=150)
    plt.close(fig)


def distribucion_fin(
    mc: ResultadoMC, cal: Calendario, marcas: dict[str, date], destino: Path
) -> None:
    dias = np.ceil(mc.fin - 1e-9).astype(int) - 1
    fechas = np.busday_offset(cal.inicio, dias, holidays=cal.feriados)
    valores, cuentas = np.unique(fechas, return_counts=True)
    x = pd.to_datetime(valores)
    acumulada = np.cumsum(cuentas) / cuentas.sum()

    fig, ax = plt.subplots(figsize=(10, 4.6))
    ax.bar(x, cuentas / cuentas.sum() * 100, width=0.8, color=GRIS)
    ax.set_ylabel("Corridas que terminan ese día (%)")
    ax2 = ax.twinx()
    ax2.plot(x, acumulada * 100, color=PLAN, linewidth=1.8)
    ax2.set_ylabel("Probabilidad de terminar a más tardar ese día (%)", color=PLAN)
    ax2.set_ylim(0, 102)
    ax2.spines["right"].set_visible(True)

    estilos = [CRITICA, REAL, GANADO, TINTA]
    for (texto, fecha), color in zip(marcas.items(), estilos, strict=False):
        prob = mc.probabilidad_de_terminar(fecha) * 100
        ax2.axvline(
            pd.Timestamp(fecha),
            color=color,
            linestyle="--",
            linewidth=1.2,
            label=f"{texto}: {fecha:%d/%m/%Y} (prob. {prob:.0f} %)",
        )
    ax2.legend(frameon=False, loc="center right")
    p80 = np.percentile(mc.fin, 80)
    ax2.axhline(80, color=GRIS, linestyle=":", linewidth=1)
    ax2.text(x[0], 81, f"P80 = {cal.fecha_fin(p80):%d/%m/%Y}", color=TINTA)
    ax.xaxis.set_major_formatter(_dia_mes)
    ax.set_title(
        f"Fecha de término en {len(mc.fin):,} corridas Monte Carlo", loc="left", color=TINTA
    )
    fig.tight_layout()
    fig.savefig(destino, dpi=150)
    plt.close(fig)
