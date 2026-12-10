"""El caso de ejemplo corre completo y sus resultados tienen sentido."""

import json
import shutil
from pathlib import Path

import pandas as pd

from control_proyecto.__main__ import main

CASO = Path(__file__).parents[1] / "data" / "caso"


def test_caso_completo(tmp_path):
    assert (
        main(["analizar", "--carpeta", str(CASO), "--salida", str(tmp_path), "--corridas", "2000"])
        == 0
    )
    for archivo in [
        "cronograma.csv",
        "valor_ganado.csv",
        "estado_tareas.csv",
        "criticidad.csv",
        "montecarlo_percentiles.csv",
        "resumen.json",
        "reporte_proyecto.xlsx",
        "gantt.png",
        "curva_s.png",
        "distribucion_fin.png",
    ]:
        assert (tmp_path / archivo).stat().st_size > 0, archivo

    r = json.loads((tmp_path / "resumen.json").read_text(encoding="utf-8"))
    assert r["fin_plan"] == "2027-02-09"
    assert r["ruta_critica"][0] == "T01" and r["ruta_critica"][-1] == "T23"
    # El plan con duraciones más probables es optimista: menos de la mitad de las corridas lo logra.
    assert r["montecarlo"]["prob_terminar_en_fecha_plan"] < 0.5
    assert r["corte"]["SPI_t"] < 1 and r["corte"]["CPI"] < 1

    ev = pd.read_csv(tmp_path / "valor_ganado.csv")
    assert ev["EV"].is_monotonic_increasing and ev["AC"].is_monotonic_increasing
    assert (ev["EV"] <= r["presupuesto_BAC"]).all()


def test_excel_tiene_todas_las_hojas(tmp_path):
    main(
        [
            "analizar",
            "--carpeta",
            str(CASO),
            "--salida",
            str(tmp_path),
            "--corridas",
            "200",
            "--sin-graficas",
        ]
    )
    hojas = pd.ExcelFile(tmp_path / "reporte_proyecto.xlsx").sheet_names
    assert hojas == [
        "Resumen",
        "Cronograma",
        "Valor ganado",
        "Monte Carlo",
        "Criticidad",
        "Estado por tarea",
    ]


def test_datos_con_errores_salen_con_codigo_2(tmp_path, capsys):
    carpeta = tmp_path / "malo"
    shutil.copytree(CASO, carpeta)
    tareas = (carpeta / "tareas.csv").read_text(encoding="utf-8")
    (carpeta / "tareas.csv").write_text(
        tareas.replace(
            "T02,Especificación técnica de la celda,Planeación,T01",
            "T02,Especificación técnica de la celda,Planeación,T22",
        ),
        encoding="utf-8",
    )
    assert main(["analizar", "--carpeta", str(carpeta), "--salida", str(tmp_path / "s")]) == 2
    assert "ciclo" in capsys.readouterr().err


def test_generar_es_reproducible(tmp_path):
    carpeta = tmp_path / "caso"
    shutil.copytree(CASO, carpeta)
    assert main(["generar", "--carpeta", str(carpeta)]) == 0
    original = (CASO / "avance.csv").read_bytes()
    assert (carpeta / "avance.csv").read_bytes() == original
