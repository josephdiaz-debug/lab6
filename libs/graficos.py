"""Módulo de generación de gráficos con Matplotlib para sensores adquiridos por UART.

Construye figuras con un subplot por sensor en unidades físicas respecto al tiempo
del microcontrolador y exporta imágenes PNG de alta resolución para el informe IEEE.
"""

from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

from libs.conversion import obtener_config_canal

DPI_EXPORTACION: int = 200
ANCHO_FIGURA_IN: float = 9.0
ALTO_SUBPLOT_IN: float = 3.2
GROSOR_LINEA: float = 1.4
ALPHA_GRILLA: float = 0.55
MS_POR_SEGUNDO: float = 1000.0
COLORES_SERIES: tuple[str, ...] = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd")


def detectar_columnas_fisicas(df: pd.DataFrame) -> list[str]:
    """Retorna las columnas de magnitudes físicas con formato 'A0 [V]'."""
    return [col for col in df.columns if "[" in col and "]" in col]


def graficar_sensores(
    df: pd.DataFrame,
    directorio_salida: Path,
    nombre_archivo: str = "sensores_uart.png",
) -> Path:
    """Genera y guarda una figura con un subplot por cada sensor analógico.

    Parámetros:
        df: DataFrame con columna 't_s' (o 't_ms') y columnas físicas 'Ax [unidad]'.
        directorio_salida: Carpeta de destino (ej. Path('figuras')).
        nombre_archivo: Nombre del archivo PNG de salida.
    """
    columnas_sensores = detectar_columnas_fisicas(df)
    if not columnas_sensores:
        raise ValueError("El CSV no contiene columnas de sensores en unidades físicas.")

    if "t_s" in df.columns:
        tiempo_s = df["t_s"]
    elif "t_ms" in df.columns:
        tiempo_s = df["t_ms"] / MS_POR_SEGUNDO
    else:
        raise ValueError("El CSV no contiene columna de tiempo ('t_s' o 't_ms').")

    directorio_salida.mkdir(parents=True, exist_ok=True)
    ruta_png = directorio_salida / nombre_archivo

    n_sensores = len(columnas_sensores)
    fig, ejes = plt.subplots(
        nrows=n_sensores,
        ncols=1,
        figsize=(ANCHO_FIGURA_IN, ALTO_SUBPLOT_IN * n_sensores),
        sharex=True,
        squeeze=False,
    )

    for idx, col in enumerate(columnas_sensores):
        ax = ejes[idx, 0]
        canal = col.split("[")[0].strip()
        nombre, unidad, _ = obtener_config_canal(canal)
        serie = df[col]
        media_val = float(serie.mean())
        color = COLORES_SERIES[idx % len(COLORES_SERIES)]

        ax.plot(
            tiempo_s,
            serie,
            color=color,
            linewidth=GROSOR_LINEA,
            label=f"{nombre} ({canal})",
        )
        ax.axhline(
            media_val,
            color="#444444",
            linestyle="--",
            linewidth=1.0,
            label=f"Media: {media_val:.3f} {unidad}",
        )
        ax.set_ylabel(f"{nombre} [{unidad}]")
        ax.set_title(f"Canal {canal} — {nombre}")
        ax.grid(True, linestyle="--", alpha=ALPHA_GRILLA)
        ax.legend(loc="best", framealpha=0.9)

    ejes[-1, 0].set_xlabel("Tiempo del Arduino [s]")
    fig.suptitle(
        "Adquisición Continua de Sensores Analógicos por UART (8N1)",
        fontsize=12,
        fontweight="bold",
    )
    fig.tight_layout()
    fig.savefig(ruta_png, dpi=DPI_EXPORTACION, bbox_inches="tight")
    plt.close(fig)
    return ruta_png


def graficar_estabilidad_muestreo(
    df: pd.DataFrame,
    directorio_salida: Path,
    nombre_archivo: str = "estabilidad_dt.png",
) -> Path:
    """Genera y guarda un gráfico del intervalo entre muestras dt_ms vs tiempo."""
    if "t_ms" not in df.columns or len(df) < 2:
        raise ValueError("Se requieren al menos 2 muestras con columna 't_ms'.")

    directorio_salida.mkdir(parents=True, exist_ok=True)
    ruta_png = directorio_salida / nombre_archivo

    dt_ms = df["t_ms"].diff().dropna()
    tiempo_s = df["t_ms"].iloc[1:] / MS_POR_SEGUNDO
    mediana_dt = float(dt_ms.median())

    fig, ax = plt.subplots(figsize=(ANCHO_FIGURA_IN, 3.0))
    ax.plot(
        tiempo_s,
        dt_ms,
        color="#2ca02c",
        linewidth=1.2,
        label=r"Intervalo medido $\Delta t_{\mathrm{ms}}$",
    )
    ax.axhline(
        mediana_dt,
        color="#d62728",
        linestyle="--",
        linewidth=1.1,
        label=f"Mediana: {mediana_dt:.1f} ms ({MS_POR_SEGUNDO / mediana_dt:.2f} Hz)",
    )
    ax.set_title("Estabilidad Temporal del Muestreo en el Microcontrolador")
    ax.set_xlabel("Tiempo del Arduino [s]")
    ax.set_ylabel(r"Periodo $\Delta t$ [ms]")
    ax.grid(True, linestyle="--", alpha=ALPHA_GRILLA)
    ax.legend(loc="best", framealpha=0.9)

    fig.tight_layout()
    fig.savefig(ruta_png, dpi=DPI_EXPORTACION, bbox_inches="tight")
    plt.close(fig)
    return ruta_png