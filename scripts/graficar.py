"""Script de graficación y análisis estadístico desde archivo CSV adquirido por UART.

Carga las mediciones almacenadas por adquisicion.py, genera las figuras PNG
en figuras/ mediante libs/graficos.py y calcula los indicadores requeridos para
el informe técnico IEEE (f_s real, estadísticos, resolución y ocupación UART).
"""

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# Resolver la raíz del proyecto (lab6/) para importar módulos desde libs/
RAIZ_PROYECTO: Path = Path(__file__).resolve().parent.parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from libs.conversion import obtener_config_canal, resolucion
from libs.graficos import (
    detectar_columnas_fisicas,
    graficar_estabilidad_muestreo,
    graficar_sensores,
)

BITS_POR_TRAMA_8N1: int = 10
MS_POR_SEGUNDO: float = 1000.0
BYTES_FIN_LINEA_CRLF: int = 2


def leer_argumentos() -> argparse.Namespace:
    """Define y valida los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Graficación y análisis estadístico de mediciones UART (CSV)"
    )
    parser.add_argument(
        "--entrada",
        type=Path,
        default=Path("datos/medicion.csv"),
        help="Ruta del archivo CSV de entrada (por defecto: datos/medicion.csv)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("figuras"),
        help="Carpeta donde se guardarán las figuras PNG (por defecto: figuras/)",
    )
    parser.add_argument(
        "--baudios",
        type=int,
        default=9600,
        choices=[9600, 57600, 115200],
        help="Baud rate usado en la captura para calcular ocupación UART (default: 9600)",
    )

    args = parser.parse_args()
    if not args.entrada.is_file():
        parser.error(f"No se encontró el archivo CSV de entrada: {args.entrada}")
    return args


def estimar_largo_medio_linea_bytes(df: pd.DataFrame) -> float:
    """Calcula el largo promedio en bytes de cada trama ASCII 't_ms,A0,A1\\r\\n'."""
    columnas_raw = [col for col in df.columns if col.endswith("_raw")]
    if "t_ms" not in df.columns or not columnas_raw:
        return 0.0

    columnas_trama = ["t_ms"] + columnas_raw
    largos = [
        len(",".join(str(int(val)) for val in fila).encode("ascii"))
        + BYTES_FIN_LINEA_CRLF
        for fila in df[columnas_trama].to_numpy()
    ]
    return float(np.mean(largos))


def imprimir_analisis_resultados(df: pd.DataFrame, baudios: int) -> None:
    """Calcula e imprime los indicadores del Paso 6 para el informe IEEE."""
    print("\n" + "=" * 68)
    print("ANÁLISIS DE RESULTADOS PARA EL INFORME IEEE (PASO 6)")
    print("=" * 68)
    print(f"Total de muestras válidas en CSV : {len(df)}")

    fs_real: float | None = None
    if "t_ms" in df.columns and len(df) >= 2:
        dt_ms = np.diff(df["t_ms"].to_numpy(dtype=float))
        dt_positivos = dt_ms[dt_ms > 0]
        if len(dt_positivos) > 0:
            mediana_dt = float(np.median(dt_positivos))
            fs_real = MS_POR_SEGUNDO / mediana_dt
            print(
                f"Periodo de muestreo dt_ms        : mediana = {mediana_dt:.2f} ms "
                f"(mín = {np.min(dt_positivos):.1f} ms, máx = {np.max(dt_positivos):.1f} ms)"
            )
            print(f"Frecuencia de muestreo real (f_s): {fs_real:.2f} Hz")

    largo_linea = estimar_largo_medio_linea_bytes(df)
    if fs_real is not None and largo_linea > 0:
        capacidad_bytes_s = baudios / BITS_POR_TRAMA_8N1
        ocupacion_pct = (largo_linea * fs_real / capacidad_bytes_s) * 100.0
        fs_max_teorica = capacidad_bytes_s / largo_linea
        print(
            f"Largo promedio de trama (L_línea): {largo_linea:.2f} bytes "
            f"(incluyendo \\r\\n)"
        )
        print(
            f"Ocupación UART a {baudios} baudios  : {ocupacion_pct:.2f} % "
            f"(capacidad: {capacidad_bytes_s:.0f} B/s, f_s máx teórica: {fs_max_teorica:.1f} Hz)"
        )

    print("-" * 68)
    print(
        f"{'Sensor':<22} | {'Mín':>8} | {'Máx':>8} | {'Media':>8} | "
        f"{'Desv.Est':>8} | {'Resolución':>11}"
    )
    print("-" * 68)

    for col in detectar_columnas_fisicas(df):
        canal = col.split("[")[0].strip()
        nombre, unidad, fn_conv = obtener_config_canal(canal)
        datos = df[col].to_numpy(dtype=float)

        minimo = float(np.min(datos))
        maximo = float(np.max(datos))
        media = float(np.mean(datos))
        desv = float(np.std(datos, ddof=1)) if len(datos) > 1 else 0.0
        res = resolucion(fn_conv)

        etiqueta = f"{canal} {nombre} [{unidad}]"
        print(
            f"{etiqueta:<22} | {minimo:8.3f} | {maximo:8.3f} | {media:8.3f} | "
            f"{desv:8.3f} | {res:7.4f} {unidad}"
        )

    print("=" * 68)


def main() -> None:
    """Punto de entrada del script de graficación y análisis."""
    args = leer_argumentos()
    df = pd.read_csv(args.entrada, encoding="utf-8")

    ruta_sensores = graficar_sensores(df, args.salida)
    print(f"[OK] Gráfico de sensores guardado en : {ruta_sensores.resolve()}")

    if "t_ms" in df.columns and len(df) >= 2:
        ruta_dt = graficar_estabilidad_muestreo(df, args.salida)
        print(f"[OK] Gráfico de muestreo guardado en : {ruta_dt.resolve()}")

    imprimir_analisis_resultados(df, args.baudios)


if __name__ == "__main__":
    main()