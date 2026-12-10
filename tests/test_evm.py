"""Valor ganado contra cálculos a mano sobre la red X (4 días, 400) → Y (2 días, 200).

PV(t) = 100·t para t = 0..6, BAC = 600, duración planeada PD = 6.
"""

import numpy as np
import pytest
from conftest import avance_desde

from control_proyecto.cpm import cronograma
from control_proyecto.datos import ErrorDatos
from control_proyecto.evm import cronograma_ganado, estado_por_tarea, indicadores, valor_planeado

CORTE_DIA_2 = "2026-07-08"  # miércoles: cierre del día hábil 2, t = 3


def test_curva_pv(red_evm, cal):
    c = cronograma(red_evm, cal)
    assert valor_planeado(c, np.arange(8)).tolist() == [0, 100, 200, 300, 400, 500, 600, 600]


def test_indicadores_a_mano(red_evm, cal):
    c = cronograma(red_evm, cal)
    av = avance_desde(
        f"fecha_corte,id,avance_pct,costo_real\n{CORTE_DIA_2},X,50,250\n", red_evm, cal
    )
    f = indicadores(c, av, cal).iloc[0]
    assert (f["PV"], f["EV"], f["AC"]) == (300, 200, 250)
    assert f["CPI"] == pytest.approx(0.8)
    assert f["SPI"] == pytest.approx(2 / 3)
    assert f["ES"] == pytest.approx(2)
    assert f["SPI_t"] == pytest.approx(2 / 3)
    assert f["SV_t_dias"] == pytest.approx(-1)
    assert f["EAC_CPI"] == pytest.approx(750)
    assert f["EAC_CPI_SPI"] == pytest.approx(250 + 400 / (0.8 * 2 / 3))
    assert f["TCPI"] == pytest.approx(400 / 350)
    assert f["duracion_pronosticada"] == pytest.approx(9)  # 6 / (2/3)
    assert f["duracion_resto_segun_plan"] == pytest.approx(7)  # 3 + (6 − 2)


def test_spi_clasico_regresa_a_uno_pero_spi_t_no(red_evm, cal):
    """Un proyecto de 6 días que termina en el día 8: SPI = 1.0, SPI(t) = 6/8."""
    c = cronograma(red_evm, cal)
    av = avance_desde(
        "fecha_corte,id,avance_pct,costo_real\n2026-07-15,X,100,400\n2026-07-15,Y,100,200\n",
        red_evm,
        cal,
    )
    f = indicadores(c, av, cal).iloc[0]
    assert f["dia_habil"] == 8
    assert f["SPI"] == pytest.approx(1)
    assert f["SPI_t"] == pytest.approx(0.75)
    assert f["SV_t_dias"] == pytest.approx(-2)


def test_cronograma_ganado_interpola():
    curva = np.array([0, 100, 200, 300])
    assert cronograma_ganado(curva, 250) == pytest.approx(2.5)
    assert cronograma_ganado(curva, 0) == 0
    assert cronograma_ganado(curva, 300) == 3


def test_avance_se_arrastra_entre_cortes(red_evm, cal):
    """Si una tarea no se reporta en un corte, vale su último reporte."""
    c = cronograma(red_evm, cal)
    av = avance_desde(
        "fecha_corte,id,avance_pct,costo_real\n2026-07-07,X,25,90\n2026-07-09,Y,0,10\n",
        red_evm,
        cal,
    )
    ind = indicadores(c, av, cal)
    assert ind["EV"].tolist() == [100, 100]
    assert ind["AC"].tolist() == [90, 100]
    estado = estado_por_tarea(c, av, cal, ind["fecha_corte"].iloc[-1])
    assert estado.loc["X", "avance_planeado_pct"] == 100
    assert estado.loc["X", "SV"] == -300


@pytest.mark.parametrize(
    ("filas", "mensaje"),
    [
        ("2026-07-07,X,50,10\n2026-07-08,X,40,20\n", "el avance baja"),
        ("2026-07-07,X,50,30\n2026-07-08,X,60,20\n", "el costo real baja"),
        ("2026-07-07,Q,50,10\n", "no existe"),
        ("2026-07-07,X,120,10\n", "entre 0 y 100"),
        ("2026-07-07,X,10,-1\n", "negativo"),
        ("2026-07-07,X,10,1\n2026-07-07,X,20,2\n", "más de una vez"),
        ("2026-07-03,X,10,1\n", "antes del inicio"),
        ("ayer,X,10,1\n", "fecha de corte inválida"),
    ],
)
def test_avance_invalido(red_evm, cal, filas, mensaje):
    with pytest.raises(ErrorDatos, match=mensaje):
        avance_desde("fecha_corte,id,avance_pct,costo_real\n" + filas, red_evm, cal)
