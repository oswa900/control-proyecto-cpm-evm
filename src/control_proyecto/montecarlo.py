"""Riesgo de plazo con simulación Monte Carlo.

Cada duración se muestrea de una distribución PERT-beta definida por la
estimación optimista (o), más probable (m) y pesimista (p):

    α = 1 + 4(m − o)/(p − o),   β = 1 + 4(p − m)/(p − o),   d = o + (p − o)·Beta(α, β)

con media (o + 4m + p)/6. En cada corrida se recalcula la ruta crítica completa,
así que el resultado incluye el sesgo de convergencia: cuando dos rutas llegan
al mismo punto, el proyecto espera a la más lenta de las dos, y por eso la
fecha del plan determinista casi nunca es la mediana real.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import numpy as np
import pandas as pd

from .calendario import Calendario
from .cpm import Red, pasadas

PERCENTILES = (10, 50, 80, 90, 95)


def muestrear_pert(
    o: np.ndarray, m: np.ndarray, p: np.ndarray, n: int, rng: np.random.Generator
) -> np.ndarray:
    """Matriz ``(n, tareas)`` de duraciones PERT-beta. Si o = p la duración es fija."""
    o, m, p = (np.asarray(x, dtype=np.float64) for x in (o, m, p))
    d = np.tile(m, (n, 1))
    rango = p - o
    var = rango > 0
    if var.any():
        a = 1 + 4 * (m[var] - o[var]) / rango[var]
        b = 1 + 4 * (p[var] - m[var]) / rango[var]
        d[:, var] = o[var] + rango[var] * rng.beta(a, b, size=(n, int(var.sum())))
    return d


def _spearman(x: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Correlación de rangos de cada columna de ``x`` con ``y``; 0 si la columna es constante."""
    rx = pd.DataFrame(x).rank().to_numpy()
    ry = pd.Series(y).rank().to_numpy()
    rx = rx - rx.mean(axis=0)
    ry = ry - ry.mean()
    den = np.sqrt((rx**2).sum(axis=0) * (ry**2).sum())
    with np.errstate(invalid="ignore", divide="ignore"):
        r = (rx * ry[:, None]).sum(axis=0) / den
    return np.nan_to_num(r)


@dataclass(frozen=True)
class ResultadoMC:
    fin: np.ndarray  # duración del proyecto en días hábiles, por corrida
    por_tarea: pd.DataFrame  # índice de criticidad y sensibilidad
    calendario: Calendario

    def percentiles(self) -> pd.DataFrame:
        filas = []
        for q in PERCENTILES:
            dias = float(np.percentile(self.fin, q))
            filas.append(
                {
                    "percentil": f"P{q}",
                    "dias_habiles": dias,
                    "fecha_fin": self.calendario.fecha_fin(dias),
                }
            )
        return pd.DataFrame(filas)

    def probabilidad_de_terminar(self, fecha: date) -> float:
        """Fracción de corridas que terminan a más tardar el día hábil de ``fecha``."""
        limite = self.calendario.dia(fecha) + 1
        return float((np.ceil(self.fin - 1e-9) <= limite).mean())


def simular(
    tareas: pd.DataFrame, calendario: Calendario, n: int = 10_000, semilla: int = 2026
) -> ResultadoMC:
    rng = np.random.default_rng(semilla)
    red = Red.desde_tareas(tareas)
    d = muestrear_pert(
        tareas["optimista"].to_numpy(),
        tareas["probable"].to_numpy(),
        tareas["pesimista"].to_numpy(),
        n,
        rng,
    )
    p = pasadas(red, d)
    o, m, pe = (
        tareas[c].to_numpy(dtype=np.float64) for c in ("optimista", "probable", "pesimista")
    )
    por_tarea = pd.DataFrame(
        {
            "nombre": tareas["nombre"],
            "duracion_media_pert": (o + 4 * m + pe) / 6,
            "indice_criticidad": p.critica.mean(axis=0),
            "sensibilidad_spearman": _spearman(d, p.fin),
        },
        index=tareas.index,
    )
    return ResultadoMC(fin=p.fin, por_tarea=por_tarea, calendario=calendario)
