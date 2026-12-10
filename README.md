# Control de proyectos: ruta crítica, riesgo de plazo y valor ganado

[![CI](https://github.com/oswa900/control-proyecto-cpm-evm/actions/workflows/ci.yml/badge.svg)](https://github.com/oswa900/control-proyecto-cpm-evm/actions/workflows/ci.yml)
![Python 3.11 | 3.12](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)
[![Licencia MIT](https://img.shields.io/badge/licencia-MIT-green)](LICENSE)

Un plan de proyecto responde "¿cuándo terminamos?" con una sola fecha. Este proyecto
responde las tres preguntas que de verdad hace la gerencia:

1. **¿Qué tan probable es la fecha que prometimos?** Ruta crítica (CPM) y simulación
   Monte Carlo con estimaciones de tres puntos.
2. **¿Vamos bien hoy, en costo y en tiempo?** Valor ganado (EVM): PV, EV, AC, CPI, SPI, EAC, TCPI.
3. **¿Cuándo vamos a terminar de verdad?** Cronograma ganado (*Earned Schedule*): el atraso
   medido en días, que no se "recupera" solo al final como el SPI clásico.

Entra un CSV de actividades y un CSV de avance semanal; salen tablas CSV, un libro de Excel
y tres gráficas.

## El caso

Un proveedor automotriz instala una **celda de soldadura robotizada** (23 actividades,
presupuesto de 666,000 USD). El plan, armado con la duración más probable de cada
actividad, termina el **9 de febrero de 2027**, y al cliente se le comprometió el inicio
de producción (SOP) para el **12 de febrero**.

> Proyecto, empresa y cifras son **ficticios**. El avance semanal es sintético y se
> regenera idéntico con `python -m control_proyecto generar` (semilla fija). Ver
> [`demo.py`](src/control_proyecto/demo.py).

### Antes de empezar: la fecha comprometida tenía 20 % de probabilidad

![Distribución de la fecha de término en 10,000 corridas](resultados/distribucion_fin.png)

| Fecha | Probabilidad de terminar a más tardar ese día |
|---|---:|
| Plan (9 feb) | **10 %** |
| Compromiso con el cliente (12 feb) | **20 %** |
| P50 | 23 feb |
| P80 | 3 mar |
| P90 | 9 mar |

El plan no es "conservador ni agresivo": es **sesgado**. Las estimaciones pesimistas están
más lejos de la más probable que las optimistas, y cuando dos rutas se juntan el proyecto
espera a la más lenta. Para comprometer una fecha con 80 % de confianza había que decir
3 de marzo.

La simulación también señala lo que la ruta crítica oculta. La **fabricación del robot**
(T09) tenía 3 días de holgura en el plan y no aparecía como crítica, pero en **33 % de las
corridas** sí lo fue. Es la cuarta actividad con más influencia en la fecha final
(correlación de Spearman 0.29).

### Al corte del 4 de diciembre: 12 días hábiles de atraso y 4.8 % de sobrecosto

![Curva S](resultados/curva_s.png)

| Indicador | Valor | Lectura |
|---|---:|---|
| Avance real / planeado | 80.4 % / 86.5 % | |
| CPI | **0.954** | cada dólar gastado produjo 0.95 de trabajo |
| SPI | 0.930 | parece que se está recuperando (era 0.69 en agosto)… |
| SPI(t) | **0.891** | …pero el atraso en tiempo es estable: **11.8 días hábiles** |
| EAC (BAC / CPI) | 697,799 USD | 31,799 USD sobre el presupuesto |
| TCPI | 1.243 | para cerrar en presupuesto, lo que falta tendría que rendir 24 % más; no es realista |
| Fin pronosticado | **25 feb – 8 mar** | ya no se cumple el 12 de febrero |

El SPI clásico sube conforme el proyecto avanza porque, al final, EV = PV = BAC siempre:
un proyecto que termina tarde reporta SPI = 1.0. El SPI(t) del cronograma ganado no tiene
ese defecto, y aquí muestra que el atraso no se está cerrando.

El rango del pronóstico sale de dos supuestos:

- **25 feb:** el atraso ya acumulado se queda, pero lo que falta avanza como el plan.
- **8 mar:** lo que falta avanza al mismo ritmo que hasta hoy (PD / SPI(t)).

¿De dónde viene? [`estado_tareas.csv`](resultados/estado_tareas.csv) lo ubica:

- **Tiempo:** el robot llegó 12 días tarde. Con eso pasó a la ruta crítica y retrasó la
  instalación mecánica, como la simulación advertía.
- **Costo:** los herramentales costaron 15 % más (−14,250 USD) y el diseño mecánico 10 %
  más (−4,500 USD). Entre los dos suman el 73 % de la variación de costo.

![Gantt](resultados/gantt.png)

**Recomendación del caso:** renegociar el SOP al 3 de marzo, que es el P80 original y cae
dentro del rango del pronóstico, en lugar de prometer recuperar 12 días. Lo que queda depende sobre todo de la
programación del robot (T15) y de la aprobación PPAP del cliente (T22), las dos
actividades restantes con más influencia en la fecha final.

## Cómo funciona

```mermaid
flowchart LR
    A[tareas.csv<br/>predecesoras y<br/>estimaciones o, m, p] --> B[Validación]
    P[proyecto.json<br/>inicio, feriados,<br/>fecha comprometida] --> B
    C[avance.csv<br/>% y costo real<br/>por corte] --> B
    B --> D[CPM<br/>holguras y ruta crítica]
    D --> E[Monte Carlo<br/>PERT-beta, 10,000 corridas]
    D --> F[Línea base PV]
    F --> G[EVM y cronograma ganado]
    E --> H[CSV, JSON, Excel y gráficas]
    G --> H
```

| Módulo | Qué hace |
|---|---|
| [`datos.py`](src/control_proyecto/datos.py) | Lee y valida: ids repetidos, predecesoras inexistentes o circulares, o ≤ m ≤ p, avance o costo que bajan entre cortes. Junta todos los errores en un solo mensaje |
| [`calendario.py`](src/control_proyecto/calendario.py) | Días hábiles de lunes a viernes con feriados |
| [`cpm.py`](src/control_proyecto/cpm.py) | Pasadas hacia adelante y hacia atrás, holgura total y libre. Trabaja sobre una matriz de corridas, así que el plan y la simulación usan **el mismo código** |
| [`montecarlo.py`](src/control_proyecto/montecarlo.py) | Duraciones PERT-beta, percentiles de la fecha de término, índice de criticidad y sensibilidad por tarea |
| [`evm.py`](src/control_proyecto/evm.py) | PV, EV, AC, SV, CV, SPI, CPI, EAC (dos fórmulas), ETC, VAC, TCPI, ES, SPI(t) y dos pronósticos de fin |
| [`reporte.py`](src/control_proyecto/reporte.py) | CSV, `resumen.json` y libro de Excel con formato |
| [`graficas.py`](src/control_proyecto/graficas.py) | Gantt, curva S y distribución de la fecha de término |

Convenciones (documentadas en el código):

- Relaciones fin-inicio sin desfase.
- El presupuesto de cada actividad se reparte en partes iguales entre sus días del plan.
- El avance y el costo real son acumulados. Si una actividad no se reporta en un corte, vale
  su último reporte.
- Un corte mide al cierre de ese día. Si cae en fin de semana o feriado, cuenta hasta el
  último día hábil.

## Uso

```bash
python -m venv .venv
.venv/Scripts/activate          # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

python -m control_proyecto analizar                     # caso de ejemplo → resultados/
python -m control_proyecto analizar --carpeta mi_proyecto --salida salida --corte 2026-11-13
python -m pytest -q
```

Para un proyecto propio, copie [`data/caso/`](data/caso) y reemplace los tres archivos:

```csv
# tareas.csv (predecesoras separadas por ;)
id,nombre,fase,predecesoras,optimista,probable,pesimista,presupuesto,responsable
T05,Diseño mecánico de la celda,Diseño,T03,15,20,30,45000,Integrador

# avance.csv (acumulados)
fecha_corte,id,avance_pct,costo_real
2026-09-04,T05,100,49500
```

Si los datos tienen errores, el programa no calcula nada, sale con código 2 y lista todos
los problemas:

```
Los datos tienen problemas:
- T10: el avance baja en el corte 2026-10-16 (los valores son acumulados)
- avance.csv fila 88: la tarea 'T99' no existe
```

## Validación

- **Ejemplos a mano** en [`tests/`](tests): una red de libro de texto con holguras conocidas, y una
  red de dos actividades donde PV, EV, CPI, SPI, ES, SPI(t), EAC y TCPI se calculan en papel.
- **Propiedades:** sin incertidumbre (o = m = p), cada corrida de Monte Carlo reproduce el CPM
  exacto. La media de la PERT-beta coincide con (o + 4m + p)/6. Dos rutas paralelas iguales
  son críticas 50 % de las veces. Un proyecto que termina tarde da SPI = 1.0 pero SPI(t) < 1.
- **Reproducibilidad:** en CI (Linux y Windows, Python 3.11 y 3.12) se regeneran los datos y
  resultados desde cero y deben salir idénticos a los del repositorio.

## Referencias

- PMI, *Practice Standard for Earned Value Management*, 2.ª ed.
- W. Lipke, "Schedule is Different", *The Measurable News*, 2003 (cronograma ganado).
- D. Vose, *Risk Analysis: A Quantitative Guide*, 3.ª ed. (distribución PERT-beta).

## Licencia

[MIT](LICENSE)
