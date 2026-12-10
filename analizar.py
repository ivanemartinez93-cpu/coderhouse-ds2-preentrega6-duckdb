"""Análisis reproducible de registros meteorológicos GHCN-Daily."""

import argparse
import csv
import gzip
import hashlib
import json
import shutil
from pathlib import Path
from time import perf_counter
from urllib.request import urlopen

import duckdb


ESTACIONES = {
    "AR000875850": "Buenos Aires Observatorio",
    "AR000087344": "Córdoba Aero",
    "AR000087418": "Mendoza Aero",
}
FUENTE = "https://www.ncei.noaa.gov/pub/data/ghcn/daily/by_station"

CONSULTAS = {
    "promedios_mensuales": """
        SELECT estacion, month(fecha) AS mes, count(*) AS observaciones,
               round(avg(temperatura_c), 2) AS media_maxima_diaria_c
        FROM maximas
        WHERE fecha >= DATE '1991-01-01' AND fecha < DATE '2026-01-01'
        GROUP BY estacion, mes ORDER BY estacion, mes
    """,
    "maximos_por_estacion": """
        SELECT estacion, fecha, temperatura_c AS maxima_historica_c, inicio, fin, observaciones
        FROM (
            SELECT *, min(fecha) OVER (PARTITION BY estacion) AS inicio,
                   max(fecha) OVER (PARTITION BY estacion) AS fin,
                   count(*) OVER (PARTITION BY estacion) AS observaciones,
                   rank() OVER (PARTITION BY estacion ORDER BY temperatura_c DESC) AS puesto
            FROM maximas WHERE fecha < DATE '2026-01-01'
        )
        WHERE puesto = 1 ORDER BY estacion, fecha
    """,
    "dias_calidos": """
        SELECT estacion, year(fecha) AS anio, count(*) AS dias_observados,
               count(*) FILTER (WHERE temperatura_c >= 35) AS dias_desde_35_c,
               round(100.0 * count(*) FILTER (WHERE temperatura_c >= 35) / count(*), 2) AS pct_dias_desde_35_c
        FROM maximas
        WHERE fecha >= DATE '1991-01-01' AND fecha < DATE '2026-01-01'
        GROUP BY estacion, anio HAVING count(*) >= 330 ORDER BY estacion, anio
    """,
    "calidad_datos": """
        SELECT estacion, count(*) AS filas_tmax,
               count(*) FILTER (WHERE fecha IS NULL) AS fechas_invalidas,
               count(*) FILTER (WHERE valor IS NULL OR valor = -9999) AS temperatura_ausente,
               count(*) FILTER (WHERE calidad IS NOT NULL) AS marcadas_noaa,
               count(*) FILTER (WHERE fecha IS NOT NULL AND valor IS NOT NULL
                   AND valor <> -9999 AND calidad IS NULL) AS filas_validas
        FROM entrada_tmax WHERE fecha IS NULL OR fecha < DATE '2026-01-01'
        GROUP BY estacion ORDER BY estacion
    """,
}


def obtener_archivos(carpeta, actualizar):
    carpeta.mkdir(parents=True, exist_ok=True)
    for station, nombre in ESTACIONES.items():
        url = f"{FUENTE}/{station}.csv.gz"
        archivo = carpeta / f"{station}.csv.gz"
        if actualizar or not archivo.is_file():
            temporal = archivo.with_suffix(".part")
            try:
                with urlopen(url, timeout=35) as respuesta, temporal.open("wb") as salida:
                    shutil.copyfileobj(respuesta, salida)
                with gzip.open(temporal, "rt", encoding="utf-8", newline="") as entrada:
                    if next(csv.reader(entrada))[0] != station:
                        raise ValueError(f"El archivo no corresponde a la estación {station}")
                temporal.replace(archivo)
            finally:
                temporal.unlink(missing_ok=True)
        yield archivo, {"id": station, "estacion": nombre, "fuente": url,
                         "sha256_csv_gz": hashlib.sha256(archivo.read_bytes()).hexdigest()}


def escribir_resultados(db, carpeta):
    tiempos = {}
    for nombre, sentencia in CONSULTAS.items():
        inicio = perf_counter()
        resultado = db.execute(sentencia)
        encabezado = [col[0] for col in resultado.description]
        filas = resultado.fetchall()
        tiempos[nombre] = {"filas": len(filas), "ms_consulta_y_lectura": round((perf_counter() - inicio) * 1000, 2)}
        with (carpeta / f"{nombre}.csv").open("w", encoding="utf-8", newline="") as destino:
            writer = csv.writer(destino)
            writer.writerow(encabezado)
            writer.writerows(filas)
    return tiempos


def analizar(data_dir, output_dir, actualizar=False):
    archivos = list(obtener_archivos(data_dir, actualizar))
    output_dir.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(":memory:") as db:
        db.execute("CREATE TEMP TABLE estaciones (id VARCHAR UNIQUE, estacion VARCHAR)")
        db.executemany("INSERT INTO estaciones VALUES (?, ?)", ESTACIONES.items())
        origen = db.read_csv([str(archivo) for archivo, _ in archivos], header=False,
                             columns={"id": "VARCHAR", "dia": "VARCHAR", "elemento": "VARCHAR",
                                      "lectura": "VARCHAR", "mflag": "VARCHAR", "qflag": "VARCHAR",
                                      "sflag": "VARCHAR", "hora": "VARCHAR"}, delimiter=",")
        origen.create_view("csv_noaa")
        db.execute("""
            CREATE TEMP VIEW entrada_tmax AS
            SELECT e.estacion, try_strptime(c.dia, '%Y%m%d')::DATE AS fecha,
                   try_cast(c.lectura AS INTEGER) AS valor, nullif(trim(c.qflag), '') AS calidad
            FROM csv_noaa c JOIN estaciones e USING (id) WHERE c.elemento = 'TMAX'
        """)
        db.execute("""
            CREATE TEMP TABLE maximas AS
            SELECT estacion, fecha, valor / 10.0 AS temperatura_c
            FROM entrada_tmax WHERE fecha IS NOT NULL AND valor <> -9999 AND calidad IS NULL
        """)
        if db.execute("SELECT count(DISTINCT estacion) FROM maximas").fetchone()[0] != len(ESTACIONES):
            raise ValueError("Faltan observaciones válidas de al menos una estación")
        if db.execute("SELECT count(*) <> count(DISTINCT (estacion, fecha)) FROM maximas").fetchone()[0]:
            raise ValueError("Hay más de un valor TMAX válido para una estación y una fecha")
        tiempos = escribir_resultados(db, output_dir)
    evidencia = {"duckdb": duckdb.__version__, "fuentes": [meta for _, meta in archivos], "consultas": tiempos}
    (output_dir / "ejecucion.json").write_text(json.dumps(evidencia, ensure_ascii=False, indent=2) + "\n",
                                             encoding="utf-8")
    print(json.dumps(evidencia, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--datos", type=Path, default=Path("data"))
    parser.add_argument("--salida", type=Path, default=Path("resultados"))
    parser.add_argument("--actualizar", action="store_true")
    args = parser.parse_args()
    analizar(args.datos, args.salida, args.actualizar)
