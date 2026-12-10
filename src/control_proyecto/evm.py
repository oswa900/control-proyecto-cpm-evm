"""Valor ganado (EVM) y cronograma ganado (Earned Schedule).

Línea base de costo: el presupuesto de cada tarea se reparte en partes iguales
entre sus días hábiles del cronograma base. El valor planeado acumulado tras
``t`` días hábiles completos es

    PV(t) = Σ presupuesto_i · min(max((t − ES_i) / d_i, 0), 1)

(los hitos, con d = 0, cuentan completos cuando t ≥ ES). Un corte en la fecha
``f`` mide al cierre de ese día, así que t = día(f) + 1.

El SPI clásico (EV/PV) siempre regresa a 1.0 al terminar, aunque el proyecto
haya llegado tarde, porque al final EV = PV = BAC. El cronograma ganado mide el
atraso en tiempo: ES es el momento en que el plan esperaba tener el EV que hoy
se tiene, y SPI(t) = ES / AT no pierde validez al final del proyecto.

Se dan dos pronósticos de duración, que acotan el resultado:

- ``duracion_pronosticada`` = PD / SPI(t): lo que falta avanza al mismo ritmo
  que hasta hoy.
- ``duracion_resto_segun_plan`` = AT + (PD − ES): el atraso ya acumulado se
  queda, pero lo que falta avanza como en el plan.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .calendario import Calendario
from .datos import avance_a_la_fecha


def valor_planeado(crono: pd.DataFrame, t: np.ndarray | float) -> np.ndarray:
    """PV acumulado tras ``t`` días hábiles completos (acepta un arreglo de t)."""
    t = np.atleast_1d(np.asarray(t, dtype=np.float64))[:, None]
    es = crono["inicio_temprano"].to_numpy()[None, :]
    d = crono["duracion"].to_numpy()[None, :]
    b = crono["presupuesto"].to_numpy()[None, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        fraccion = np.where(d > 0, np.clip((t - es) / d, 0, 1), (t >= es).astype(float))
    return (b * fraccion).sum(axis=1)


def cronograma_ganado(curva_pv: np.ndarray, ev: float) -> float:
    """ES por interpolación lineal sobre la curva PV diaria (curva_pv[t] = PV(t)).

    C = último t entero con PV(t) ≤ EV; ES = C + (EV − PV(C)) / (PV(C+1) − PV(C)).
    """
    c = int(np.searchsorted(curva_pv, ev + 1e-9, side="right")) - 1
    if c >= len(curva_pv) - 1:
        return float(len(curva_pv) - 1)
    return c + (ev - curva_pv[c]) / (curva_pv[c + 1] - curva_pv[c])


def _division(a: float, b: float) -> float:
    return a / b if b else math.nan


def indicadores(crono: pd.DataFrame, avance: pd.DataFrame, calendario: Calendario) -> pd.DataFrame:
    """Una fila por fecha de corte con los indicadores de valor ganado."""
    bac = float(crono["presupuesto"].sum())
    duracion_plan = crono.attrs["duracion_proyecto"]
    curva_pv = valor_planeado(crono, np.arange(math.ceil(duracion_plan) + 1))

    filas = []
    for fecha in sorted(avance["fecha_corte"].unique()):
        actual = avance_a_la_fecha(avance, crono.index, fecha)
        at = calendario.dia(fecha) + 1
        pv = float(valor_planeado(crono, at)[0])
        ev = float((crono["presupuesto"] * actual["avance_pct"] / 100).sum())
        ac = float(actual["costo_real"].sum())
        cpi = _division(ev, ac)
        spi = _division(ev, pv)
        es = cronograma_ganado(curva_pv, ev)
        spi_t = _division(es, at)
        duracion_pronosticada = _division(duracion_plan, spi_t)
        duracion_resto_plan = at + (duracion_plan - es)
        eac = _division(bac, cpi)
        filas.append(
            {
                "fecha_corte": fecha,
                "dia_habil": at,
                "PV": pv,
                "EV": ev,
                "AC": ac,
                "SV": ev - pv,
                "CV": ev - ac,
                "SPI": spi,
                "CPI": cpi,
                "avance_planeado_pct": 100 * pv / bac,
                "avance_real_pct": 100 * ev / bac,
                "ES": es,
                "SV_t_dias": es - at,
                "SPI_t": spi_t,
                "EAC_CPI": eac,
                "EAC_CPI_SPI": ac + _division(bac - ev, cpi * spi),
                "ETC": eac - ac,
                "VAC": bac - eac,
                "TCPI": _division(bac - ev, bac - ac),
                "duracion_pronosticada": duracion_pronosticada,
                "fin_pronosticado": (
                    calendario.fecha_fin(duracion_pronosticada)
                    if math.isfinite(duracion_pronosticada)
                    else None
                ),
                "duracion_resto_segun_plan": duracion_resto_plan,
                "fin_resto_segun_plan": calendario.fecha_fin(duracion_resto_plan),
            }
        )
    df = pd.DataFrame(filas)
    df.attrs["BAC"] = bac
    return df


def estado_por_tarea(
    crono: pd.DataFrame, avance: pd.DataFrame, calendario: Calendario, fecha_corte
) -> pd.DataFrame:
    """PV, EV y AC por tarea en una fecha de corte, para ubicar las desviaciones."""
    actual = avance_a_la_fecha(avance, crono.index, fecha_corte)
    at = calendario.dia(fecha_corte) + 1
    es = crono["inicio_temprano"].to_numpy()
    d = crono["duracion"].to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        frac = np.where(d > 0, np.clip((at - es) / d, 0, 1), (at >= es).astype(float))
    b = crono["presupuesto"]
    df = pd.DataFrame(
        {
            "nombre": crono["nombre"],
            "fase": crono["fase"],
            "critica": crono["critica"],
            "avance_planeado_pct": 100 * frac,
            "avance_real_pct": actual["avance_pct"],
            "PV": b * frac,
            "EV": b * actual["avance_pct"] / 100,
            "AC": actual["costo_real"],
        },
        index=crono.index,
    )
    df["SV"] = df["EV"] - df["PV"]
    df["CV"] = df["EV"] - df["AC"]
    return df
