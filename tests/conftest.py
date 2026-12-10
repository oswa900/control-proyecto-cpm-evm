import io

import pandas as pd
import pytest

from control_proyecto.calendario import Calendario
from control_proyecto.datos import validar_avance, validar_tareas

LUNES = "2026-07-06"


def tareas_desde(texto: str) -> pd.DataFrame:
    return validar_tareas(pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False))


def avance_desde(texto: str, tareas: pd.DataFrame, cal: Calendario) -> pd.DataFrame:
    crudo = pd.read_csv(io.StringIO(texto), dtype=str, keep_default_na=False)
    return validar_avance(crudo, tareas, cal)


ENCABEZADO = "id,nombre,fase,predecesoras,optimista,probable,pesimista,presupuesto,responsable\n"


@pytest.fixture
def cal() -> Calendario:
    return Calendario(LUNES)


@pytest.fixture
def red_libro() -> pd.DataFrame:
    """Red de libro de texto: A → (B, C) → D. Ruta crítica A-C-D de 9 días; B tiene 2 de holgura."""
    return tareas_desde(
        ENCABEZADO
        + "A,A,F,,3,3,3,300,x\n"
        + "B,B,F,A,2,2,2,200,x\n"
        + "C,C,F,A,4,4,4,400,x\n"
        + "D,D,F,B;C,2,2,2,200,x\n"
    )


@pytest.fixture
def red_evm() -> pd.DataFrame:
    """X (4 días, 400) → Y (2 días, 200): PV sube 100 por día hábil, BAC = 600."""
    return tareas_desde(ENCABEZADO + "X,X,F,,4,4,4,400,x\n" + "Y,Y,F,X,2,2,2,200,x\n")
