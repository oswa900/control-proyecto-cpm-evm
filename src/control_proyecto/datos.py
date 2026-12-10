"""Lectura y validación de los archivos del proyecto.

Un proyecto vive en una carpeta con tres archivos:

- ``proyecto.json``: nombre, inicio, fecha comprometida, moneda y feriados.
- ``tareas.csv``: una fila por actividad con sus predecesoras y estimaciones.
- ``avance.csv``: avance físico y costo real acumulados en cada fecha de corte.

Las validaciones juntan todos los problemas antes de fallar, para que quien
captura corrija el archivo de una sola vez.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from .calendario import Calendario

COLUMNAS_TAREAS = [
    "id",
    "nombre",
    "fase",
    "predecesoras",
    "optimista",
    "probable",
    "pesimista",
    "presupuesto",
    "responsable",
]
COLUMNAS_AVANCE = ["fecha_corte", "id", "avance_pct", "costo_real"]


class ErrorDatos(ValueError):
    """Uno o más problemas en los datos de entrada."""

    def __init__(self, problemas: list[str]) -> None:
        self.problemas = problemas
        super().__init__("\n".join(f"- {p}" for p in problemas))


@dataclass
class Proyecto:
    nombre: str
    inicio: date
    fecha_compromiso: date
    moneda: str
    calendario: Calendario
    tareas: pd.DataFrame
    avance: pd.DataFrame = field(default_factory=pd.DataFrame)


def leer_proyecto(carpeta: str | Path) -> Proyecto:
    carpeta = Path(carpeta)
    cfg = json.loads((carpeta / "proyecto.json").read_text(encoding="utf-8"))
    calendario = Calendario(cfg["inicio"], cfg.get("feriados", []))
    tareas = validar_tareas(pd.read_csv(carpeta / "tareas.csv", dtype=str, keep_default_na=False))
    ruta_avance = carpeta / "avance.csv"
    avance = (
        validar_avance(
            pd.read_csv(ruta_avance, dtype=str, keep_default_na=False), tareas, calendario
        )
        if ruta_avance.exists()
        else pd.DataFrame(columns=COLUMNAS_AVANCE)
    )
    return Proyecto(
        nombre=cfg["nombre"],
        inicio=pd.Timestamp(cfg["inicio"]).date(),
        fecha_compromiso=pd.Timestamp(cfg["fecha_compromiso"]).date(),
        moneda=cfg.get("moneda", ""),
        calendario=calendario,
        tareas=tareas,
        avance=avance,
    )


def _numero(serie: pd.Series) -> pd.Series:
    return pd.to_numeric(serie.str.strip(), errors="coerce")


def validar_tareas(crudo: pd.DataFrame) -> pd.DataFrame:
    """Regresa las tareas limpias, indexadas por ``id``, o lanza ``ErrorDatos``."""
    faltan = [c for c in COLUMNAS_TAREAS if c not in crudo.columns]
    if faltan:
        raise ErrorDatos([f"tareas.csv: faltan las columnas {', '.join(faltan)}"])

    t = crudo[COLUMNAS_TAREAS].copy()
    t["id"] = t["id"].str.strip()
    problemas: list[str] = []

    if (t["id"] == "").any():
        filas = [str(i + 2) for i in t.index[t["id"] == ""]]
        problemas.append(f"tareas.csv: filas sin id: {', '.join(filas)}")
    repetidos = sorted(t.loc[t["id"].duplicated() & (t["id"] != ""), "id"].unique())
    if repetidos:
        problemas.append(f"ids repetidos: {', '.join(repetidos)}")

    for col in ["optimista", "probable", "pesimista", "presupuesto"]:
        texto = t[col]
        t[col] = _numero(texto)
        malos = t.loc[t[col].isna() | (t[col] < 0), "id"].tolist()
        if malos:
            problemas.append(f"{col} vacío, no numérico o negativo en: {', '.join(malos)}")

    estim = t[["optimista", "probable", "pesimista"]].notna().all(axis=1)
    orden_malo = estim & ~((t["optimista"] <= t["probable"]) & (t["probable"] <= t["pesimista"]))
    for _, fila in t[orden_malo].iterrows():
        problemas.append(
            f"{fila['id']}: se requiere optimista ≤ probable ≤ pesimista "
            f"({fila['optimista']:g}, {fila['probable']:g}, {fila['pesimista']:g})"
        )

    ids = set(t["id"])
    t["predecesoras"] = [
        [p.strip() for p in texto.replace(",", ";").split(";") if p.strip()]
        for texto in t["predecesoras"]
    ]
    for _, fila in t.iterrows():
        for p in fila["predecesoras"]:
            if p == fila["id"]:
                problemas.append(f"{fila['id']} es predecesora de sí misma")
            elif p not in ids:
                problemas.append(f"{fila['id']}: la predecesora {p} no existe")

    if problemas:
        raise ErrorDatos(problemas)

    t = t.set_index("id")
    # Importación aquí para evitar un ciclo: cpm usa ErrorDatos.
    from .cpm import Red

    Red.desde_tareas(t)  # detecta ciclos
    return t


def validar_avance(
    crudo: pd.DataFrame, tareas: pd.DataFrame, calendario: Calendario
) -> pd.DataFrame:
    """Regresa el avance limpio y ordenado, o lanza ``ErrorDatos``.

    Los valores son acumulados: el avance y el costo de una tarea no pueden
    bajar entre un corte y el siguiente.
    """
    faltan = [c for c in COLUMNAS_AVANCE if c not in crudo.columns]
    if faltan:
        raise ErrorDatos([f"avance.csv: faltan las columnas {', '.join(faltan)}"])

    a = crudo[COLUMNAS_AVANCE].copy()
    a["id"] = a["id"].str.strip()
    a["fecha_corte"] = pd.to_datetime(a["fecha_corte"].str.strip(), errors="coerce")
    a["avance_pct"] = _numero(a["avance_pct"])
    a["costo_real"] = _numero(a["costo_real"])
    problemas: list[str] = []

    for i, fila in a.iterrows():
        n = i + 2  # fila en el archivo, contando el encabezado
        if pd.isna(fila["fecha_corte"]):
            problemas.append(f"avance.csv fila {n}: fecha de corte inválida")
        elif calendario.dia(fila["fecha_corte"]) < 0:
            problemas.append(f"avance.csv fila {n}: fecha de corte antes del inicio")
        if fila["id"] not in tareas.index:
            problemas.append(f"avance.csv fila {n}: la tarea {fila['id']!r} no existe")
        if pd.isna(fila["avance_pct"]) or not 0 <= fila["avance_pct"] <= 100:
            problemas.append(f"avance.csv fila {n}: avance_pct debe estar entre 0 y 100")
        if pd.isna(fila["costo_real"]) or fila["costo_real"] < 0:
            problemas.append(f"avance.csv fila {n}: costo_real vacío o negativo")

    dup = a.duplicated(["fecha_corte", "id"], keep=False) & a["fecha_corte"].notna()
    for (f, t), _ in a[dup].groupby(["fecha_corte", "id"]):
        problemas.append(f"{t} aparece más de una vez en el corte {f.date()}")

    if problemas:
        raise ErrorDatos(problemas)

    a = a.sort_values(["id", "fecha_corte"]).reset_index(drop=True)
    for col, nombre in [("avance_pct", "el avance"), ("costo_real", "el costo real")]:
        baja = a.groupby("id")[col].diff() < 0
        for _, fila in a[baja].iterrows():
            problemas.append(
                f"{fila['id']}: {nombre} baja en el corte {fila['fecha_corte'].date()} "
                "(los valores son acumulados)"
            )
    if problemas:
        raise ErrorDatos(problemas)

    a["fecha_corte"] = a["fecha_corte"].dt.date
    return a.sort_values(["fecha_corte", "id"]).reset_index(drop=True)


def avance_a_la_fecha(avance: pd.DataFrame, ids: pd.Index, fecha_corte: date) -> pd.DataFrame:
    """Último avance y costo reportados por tarea hasta ``fecha_corte`` (0 si nunca)."""
    previo = avance[avance["fecha_corte"] <= fecha_corte]
    ultimo = previo.groupby("id")[["avance_pct", "costo_real"]].last()
    return ultimo.reindex(ids, fill_value=0.0).astype(np.float64)
