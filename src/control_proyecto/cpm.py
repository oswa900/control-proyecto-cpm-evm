"""Método de la ruta crítica (CPM) con relaciones fin-inicio.

Las pasadas hacia adelante y hacia atrás trabajan sobre una matriz de
duraciones de forma ``(corridas, tareas)``. El cronograma base es el caso de una
sola corrida; la simulación Monte Carlo usa exactamente el mismo código con miles
de corridas, así que ambos no pueden dar resultados distintos para la misma red.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .calendario import Calendario
from .datos import ErrorDatos

TOLERANCIA = 1e-6


@dataclass(frozen=True)
class Red:
    ids: list[str]
    orden: list[int]  # índices en orden topológico
    pred: list[list[int]]
    suc: list[list[int]]

    @classmethod
    def desde_tareas(cls, tareas: pd.DataFrame) -> Red:
        ids = list(tareas.index)
        pos = {t: i for i, t in enumerate(ids)}
        pred = [[pos[p] for p in ps] for ps in tareas["predecesoras"]]
        suc: list[list[int]] = [[] for _ in ids]
        for j, ps in enumerate(pred):
            for p in ps:
                suc[p].append(j)

        # Kahn: respeta el orden del archivo cuando hay empates.
        pendientes = [len(ps) for ps in pred]
        listos = [i for i, n in enumerate(pendientes) if n == 0]
        orden: list[int] = []
        while listos:
            i = listos.pop(0)
            orden.append(i)
            for j in suc[i]:
                pendientes[j] -= 1
                if pendientes[j] == 0:
                    listos.append(j)
        if len(orden) < len(ids):
            en_ciclo = [ids[i] for i, n in enumerate(pendientes) if n > 0]
            raise ErrorDatos([f"las predecesoras forman un ciclo entre: {', '.join(en_ciclo)}"])
        return cls(ids, orden, pred, suc)


@dataclass(frozen=True)
class Pasadas:
    es: np.ndarray  # inicio temprano
    ef: np.ndarray  # fin temprano
    ls: np.ndarray  # inicio tardío
    lf: np.ndarray  # fin tardío
    fin: np.ndarray  # duración del proyecto por corrida

    @property
    def holgura_total(self) -> np.ndarray:
        return self.ls - self.es

    @property
    def critica(self) -> np.ndarray:
        return self.holgura_total <= TOLERANCIA


def pasadas(red: Red, duraciones: np.ndarray) -> Pasadas:
    d = np.atleast_2d(np.asarray(duraciones, dtype=np.float64))
    es = np.zeros_like(d)
    ef = np.zeros_like(d)
    for j in red.orden:
        if red.pred[j]:
            es[:, j] = ef[:, red.pred[j]].max(axis=1)
        ef[:, j] = es[:, j] + d[:, j]
    fin = ef.max(axis=1)

    ls = np.zeros_like(d)
    lf = np.zeros_like(d)
    for j in reversed(red.orden):
        lf[:, j] = ls[:, red.suc[j]].min(axis=1) if red.suc[j] else fin
        ls[:, j] = lf[:, j] - d[:, j]
    return Pasadas(es, ef, ls, lf, fin)


def cronograma(
    tareas: pd.DataFrame, calendario: Calendario, columna: str = "probable"
) -> pd.DataFrame:
    """Cronograma determinista con holguras y fechas.

    Por defecto usa la duración más probable, que es como se arma casi cualquier
    plan. La simulación Monte Carlo muestra cuánto riesgo esconde esa elección.
    """
    red = Red.desde_tareas(tareas)
    dur = tareas[columna].to_numpy(dtype=np.float64)
    p = pasadas(red, dur)
    es, ef, ls = p.es[0], p.ef[0], p.ls[0]
    fin = p.fin[0]

    holgura_libre = np.array(
        [
            (min(es[s] for s in red.suc[j]) if red.suc[j] else fin) - ef[j]
            for j in range(len(red.ids))
        ]
    )
    df = pd.DataFrame(
        {
            "nombre": tareas["nombre"],
            "fase": tareas["fase"],
            "duracion": dur,
            "inicio_temprano": es,
            "fin_temprano": ef,
            "inicio_tardio": ls,
            "fin_tardio": p.lf[0],
            "holgura_total": p.holgura_total[0],
            "holgura_libre": holgura_libre,
            "critica": p.critica[0],
            "presupuesto": tareas["presupuesto"],
        },
        index=tareas.index,
    )
    df["fecha_inicio"] = [
        calendario.fecha_fin(f) if d == 0 else calendario.fecha(s)
        for s, f, d in zip(es, ef, dur, strict=True)
    ]
    df["fecha_fin"] = [calendario.fecha_fin(f) for f in ef]
    df.attrs["duracion_proyecto"] = float(fin)
    return df


def ruta_critica(crono: pd.DataFrame) -> list[str]:
    """Tareas críticas en orden de inicio."""
    criticas = crono[crono["critica"]]
    return criticas.sort_values(["inicio_temprano", "fin_temprano"]).index.tolist()
