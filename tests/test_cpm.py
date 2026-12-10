from datetime import date

import pytest
from conftest import ENCABEZADO, tareas_desde

from control_proyecto.calendario import Calendario
from control_proyecto.cpm import cronograma, ruta_critica
from control_proyecto.datos import ErrorDatos


def test_pasadas_de_libro(red_libro, cal):
    c = cronograma(red_libro, cal)
    assert c.attrs["duracion_proyecto"] == 9
    assert c["inicio_temprano"].tolist() == [0, 3, 3, 7]
    assert c["fin_temprano"].tolist() == [3, 5, 7, 9]
    assert c["inicio_tardio"].tolist() == [0, 5, 3, 7]
    assert c["holgura_total"].tolist() == [0, 2, 0, 0]
    assert c["holgura_libre"].tolist() == [0, 2, 0, 0]
    assert ruta_critica(c) == ["A", "C", "D"]


def test_fechas_saltan_fines_de_semana(red_libro, cal):
    c = cronograma(red_libro, cal)
    # A: lun 6 a mié 8 de julio; D: días hábiles 7 y 8 = mié 15 y jue 16.
    assert c.loc["A", "fecha_inicio"] == date(2026, 7, 6)
    assert c.loc["A", "fecha_fin"] == date(2026, 7, 8)
    assert c.loc["D", "fecha_inicio"] == date(2026, 7, 15)
    assert c.loc["D", "fecha_fin"] == date(2026, 7, 16)


def test_calendario_con_feriado():
    cal = Calendario("2026-09-14", ["2026-09-16"])  # lunes; el miércoles es feriado
    assert cal.fecha(2) == date(2026, 9, 17)
    assert cal.dia("2026-09-16") == 1  # el feriado cuenta como el martes anterior
    assert cal.dia("2026-09-19") == 3  # sábado → viernes
    assert cal.fecha_fin(3) == date(2026, 9, 17)
    with pytest.raises(ValueError):
        Calendario("2026-09-16", ["2026-09-16"])


def test_hito_sin_duracion(cal):
    t = tareas_desde(ENCABEZADO + "A,A,F,,5,5,5,0,x\nM,Hito,F,A,0,0,0,0,x\n")
    c = cronograma(t, cal)
    assert c.loc["M", "fin_temprano"] == 5
    assert c.loc["M", "fecha_fin"] == c.loc["A", "fecha_fin"]  # el hito cae el día que termina A


@pytest.mark.parametrize(
    ("filas", "mensaje"),
    [
        ("A,A,F,B,1,1,1,0,x\nB,B,F,A,1,1,1,0,x\n", "ciclo"),
        ("A,A,F,Z,1,1,1,0,x\n", "Z no existe"),
        ("A,A,F,A,1,1,1,0,x\n", "sí misma"),
        ("A,A,F,,3,2,4,0,x\n", "optimista ≤ probable ≤ pesimista"),
        ("A,A,F,,1,1,1,0,x\nA,B,F,,1,1,1,0,x\n", "repetidos"),
        ("A,A,F,,uno,1,1,0,x\n", "no numérico"),
        ("A,A,F,,1,1,1,-5,x\n", "negativo"),
    ],
)
def test_tareas_invalidas(filas, mensaje):
    with pytest.raises(ErrorDatos, match=mensaje):
        tareas_desde(ENCABEZADO + filas)


def test_reporta_todos_los_problemas_juntos():
    with pytest.raises(ErrorDatos) as e:
        tareas_desde(ENCABEZADO + "A,A,F,Z,3,2,4,0,x\nB,B,F,,1,1,x,0,x\n")
    assert len(e.value.problemas) == 3
