from datetime import date

import numpy as np
from conftest import ENCABEZADO, tareas_desde

from control_proyecto.cpm import cronograma
from control_proyecto.montecarlo import muestrear_pert, simular


def test_sin_incertidumbre_reproduce_cpm(red_libro, cal):
    mc = simular(red_libro, cal, n=200)
    assert np.all(mc.fin == cronograma(red_libro, cal).attrs["duracion_proyecto"])
    assert mc.por_tarea["indice_criticidad"].tolist() == [1, 0, 1, 1]
    assert np.all(mc.por_tarea["sensibilidad_spearman"] == 0)


def test_pert_media_y_rango():
    rng = np.random.default_rng(1)
    d = muestrear_pert([10, 0], [15, 0], [30, 0], 200_000, rng)
    assert d[:, 0].min() >= 10
    assert d[:, 0].max() <= 30
    assert abs(d[:, 0].mean() - (10 + 4 * 15 + 30) / 6) < 0.05
    assert np.all(d[:, 1] == 0)


def test_misma_semilla_mismo_resultado(red_libro, cal):
    t = red_libro.copy()
    t["pesimista"] = t["probable"] * 2
    a = simular(t, cal, n=500, semilla=3)
    b = simular(t, cal, n=500, semilla=3)
    assert np.array_equal(a.fin, b.fin)


def test_convergencia_retrasa_la_mediana(cal):
    """Dos rutas paralelas iguales: el proyecto espera a la peor, así que la
    mediana del proyecto supera a la mediana de cada ruta."""
    t = tareas_desde(ENCABEZADO + "A,A,F,,5,10,20,0,x\nB,B,F,,5,10,20,0,x\nM,M,F,A;B,0,0,0,0,x\n")
    mc = simular(t, cal, n=20_000)
    mediana_ruta = np.median(muestrear_pert([5], [10], [20], 20_000, np.random.default_rng(0)))
    assert np.median(mc.fin) > mediana_ruta + 1
    assert abs(mc.por_tarea.loc["A", "indice_criticidad"] - 0.5) < 0.02


def test_probabilidad_por_fecha(red_libro, cal):
    mc = simular(red_libro, cal, n=10)  # siempre 9 días: termina jue 16 de julio
    assert mc.probabilidad_de_terminar(date(2026, 7, 16)) == 1
    assert mc.probabilidad_de_terminar(date(2026, 7, 15)) == 0
    assert mc.percentiles()["fecha_fin"].eq(date(2026, 7, 16)).all()
