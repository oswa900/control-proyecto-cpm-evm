"""Genera el avance semanal del caso de ejemplo (datos sintéticos, semilla fija).

La ejecución "real" usa la duración más probable de cada tarea salvo las
desviaciones de ``DESVIACIONES``, que cuentan la historia del caso: el
integrador tardó más en cotizar y diseñar, y el robot llegó 12 días tarde.
Cada tarea inicia en cuanto terminan sus predecesoras reales.

El avance físico se reporta como lo haría un responsable: redondeado a
múltiplos de 5 %, y 100 % solo cuando la tarea de verdad terminó.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from .cpm import Red, pasadas
from .datos import leer_proyecto

# Duración real (días hábiles) distinta de la más probable.
DESVIACIONES = {"T03": 18, "T05": 22, "T09": 62, "T10": 22}
# Costo real / presupuesto distinto del ruido general.
SOBRECOSTOS = {"T05": 1.10, "T06": 1.06, "T10": 1.15}
ULTIMO_CORTE = date(2026, 12, 4)
SEMILLA = 7


def generar_avance(carpeta: str | Path) -> pd.DataFrame:
    proyecto = leer_proyecto(carpeta)
    tareas, cal = proyecto.tareas, proyecto.calendario
    rng = np.random.default_rng(SEMILLA)

    real = tareas["probable"].astype(float).copy()
    for t, d in DESVIACIONES.items():
        real[t] = d
    factor = pd.Series(rng.normal(1.02, 0.03, len(tareas)).round(3), index=tareas.index)
    for t, f in SOBRECOSTOS.items():
        factor[t] = f

    p = pasadas(Red.desde_tareas(tareas), real.to_numpy())
    inicio_real = pd.Series(p.es[0], index=tareas.index)

    filas = []
    corte = proyecto.inicio + timedelta(days=(4 - proyecto.inicio.weekday()) % 7)
    while corte <= ULTIMO_CORTE:
        t = cal.dia(corte) + 1  # días hábiles completos al cierre del corte
        for tarea in tareas.index:
            d = real[tarea]
            trabajado = min(max(t - inicio_real[tarea], 0), d)
            if d == 0 or trabajado <= 0:
                continue  # hitos sin costo o tareas sin iniciar: no se reportan
            pct = 100 if trabajado >= d else int(np.clip(5 * round(20 * trabajado / d), 5, 95))
            costo = round(tareas.loc[tarea, "presupuesto"] * factor[tarea] * trabajado / d)
            filas.append(
                {
                    "fecha_corte": corte.isoformat(),
                    "id": tarea,
                    "avance_pct": pct,
                    "costo_real": costo,
                }
            )
        corte += timedelta(days=7)

    df = pd.DataFrame(filas)
    df.to_csv(Path(carpeta) / "avance.csv", index=False, lineterminator="\n")
    return df
