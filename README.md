# Análisis meteorológico con DuckDB

Preentrega 6 de Data Science II. Comparación de temperaturas máximas diarias observadas en Buenos Aires Observatorio, Córdoba Aero y Mendoza Aero. El análisis usa CSV públicos de NOAA GHCN-Daily y DuckDB 1.4.3 en memoria. No requiere un servidor de base de datos. [Datos y metodología de NOAA](https://www.ncei.noaa.gov/products/land-based-station/global-historical-climatology-network-daily) · [Formato CSV por estación](https://www.ncei.noaa.gov/pub/data/ghcn/daily/readme-by_station.txt).

## Reproducir

Desde la raíz del repositorio, con Python 3.11 o superior:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe analizar.py
```

El script descarga los tres CSV comprimidos en `data/` y los consulta directamente desde DuckDB. Reusa los archivos locales en corridas posteriores. Para descargar las versiones que NOAA mantiene en línea, pasá `--actualizar`. En `resultados/` genera cuatro CSV y un registro JSON con URL, SHA-256 de cada CSV comprimido, número de filas y tiempo observado. El repositorio contiene el código y las instrucciones. Los insumos y las salidas se regeneran localmente.

## Consultas y controles

- **Promedios mensuales.** Promedio de las máximas diarias observadas por estación y mes del calendario entre 1991 y 2025. Cada fila incluye el número de observaciones.
- **Máximo histórico observado.** Mayor máxima diaria por estación, con las fechas empatadas, el período cubierto y el número de días válidos. El corte excluye fechas desde el 1 de enero de 2026.
- **Días cálidos.** Conteo y porcentaje de días observados con al menos 35 °C por estación y año, para 1991–2025. Se muestran estaciones-año que tienen al menos 330 observaciones válidas.
- **Calidad de datos.** Conteo de banderas de calidad de NOAA, fechas inválidas y temperaturas ausentes, incluidos los valores centinela. El script comprueba la cobertura de las tres estaciones y la unicidad estación-fecha.

GHCN-Daily registra `TMAX` en décimas de grado Celsius. El análisis conserva fechas válidas y valores informados que carecen de bandera de calidad. Los días ausentes quedan sin imputar.

## Resultados de la corrida

| Estación | Máxima observada | Fecha | Promedio de máximas de enero (1991–2025) |
| --- | ---: | --- | ---: |
| Buenos Aires Observatorio | 43,3 °C | 29/01/1957 | 30,32 °C · 649 días |
| Córdoba Aero | 42,4 °C | 22/12/2011 | 30,40 °C · 724 días |
| Mendoza Aero | 44,4 °C | 30/01/2003 | 33,19 °C · 745 días |

Se conservaron 76.200 máximas diarias válidas hasta 2025 y se excluyeron 27 con bandera de calidad. La consulta de días cálidos encontró 13 años con cobertura suficiente en cada estación. Las series tienen períodos y coberturas diferentes, por lo que los resultados describen los registros observados.

En una corrida local, las cuatro consultas produjeron 36 promedios mensuales en 8,19 ms, tres máximos históricos en 42,75 ms, 39 filas de días cálidos en 8,49 ms y tres filas de calidad en 77,29 ms. Los tiempos incluyen la ejecución de cada consulta y la lectura de su resultado. La descarga y la preparación previa de la tabla temporal quedaron fuera de esa medición. Un cálculo independiente con la biblioteca estándar de Python verificó los máximos, promedios, conteos de calor y banderas de calidad.
