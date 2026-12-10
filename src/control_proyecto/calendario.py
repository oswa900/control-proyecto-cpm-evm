"""Calendario laboral: convierte entre días hábiles del proyecto y fechas.

Convención usada en todo el paquete: el día 0 es la fecha de inicio. Una
actividad con inicio temprano ``ES`` y duración ``d`` trabaja los días
``ES, ES+1, ..., ES+d-1`` y termina al cierre del día ``ES+d-1``. Así, "fin = 10"
significa que se trabajaron 10 días completos (días 0 a 9).
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from datetime import date

import numpy as np
import pandas as pd


def _a_dia(fecha) -> np.datetime64:
    return np.datetime64(pd.Timestamp(fecha).date(), "D")


class Calendario:
    """Lunes a viernes, sin los días feriados indicados."""

    def __init__(self, inicio, feriados: Iterable = ()) -> None:
        self.feriados = np.array(sorted({_a_dia(f) for f in feriados}), dtype="datetime64[D]")
        self.inicio = _a_dia(inicio)
        if not np.is_busday(self.inicio, holidays=self.feriados):
            raise ValueError(f"La fecha de inicio {self.inicio} no es día hábil")

    def fecha(self, dia: int) -> date:
        """Fecha del día hábil número ``dia`` (0 = inicio)."""
        return np.busday_offset(self.inicio, int(dia), holidays=self.feriados).astype(date)

    def dia(self, fecha) -> int:
        """Número del día hábil que contiene ``fecha``.

        Si la fecha cae en fin de semana o feriado, regresa el último día hábil
        anterior: un corte del sábado cuenta lo trabajado hasta el viernes.
        """
        f = _a_dia(fecha)
        return int(np.busday_count(self.inicio, f + 1, holidays=self.feriados)) - 1

    def fecha_fin(self, fin: float) -> date:
        """Fecha en que termina un trabajo cuyo fin (en días hábiles) es ``fin``."""
        return self.fecha(max(math.ceil(fin - 1e-9) - 1, 0))
