"""Script de adquisición continua de sensores analógicos por UART (8N1).

Lee tramas desde un Arduino UNO (o emulador), valida su integridad, convierte
las cuentas del ADC a unidades físicas, despliega una tabla en la terminal y
almacena las mediciones en un archivo CSV con vaciado periódico de búfer.
"""

import argparse
import csv
import statistics
import sys
import time
from pathlib import Path

import serial

# Resolver la raíz del proyecto (lab6/) para importar módulos desde libs/
RAIZ_PROYECTO: Path = Path(__file__).resolve().parent.parent
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from libs.conversion import obtener_config_canal
from libs.protocolo import TramaInvalida, es_encabezado, leer_canales, parsear_linea

TIMEOUT_SERIAL_S: float = 1.0
TIEMPO_REINICIO_ARDUINO_S: float = 2.0
INTERVALO_FLUSH_MUESTRAS: int = 10
ESPERA_RECONEXION_S: float = 1.5
CANALES_POR_DEFECTO: list[str] = ["A0", "A1"]
MS_POR_SEGUNDO: float = 1000.0


def leer_argumentos() -> argparse.Namespace:
    """Define y valida los argumentos de línea de comandos."""
    parser = argparse.ArgumentParser(
        description="Adquisición continua de sensores analógicos por UART"
    )
    parser.add_argument(
        "--puerto",
        required=True,
        help="Puerto serie o URL (ej. COM3, COM6 o socket://localhost:7777)",
    )
    parser.add_argument(
        "--baudios",
        type=int,
        default=9600,
        choices=[9600, 57600, 115200],
        help="Velocidad de transmisión en baudios (por defecto: 9600)",
    )
    parser.add_argument(
        "--duracion",
        type=float,
        default=60.0,
        help="Duración máxima de la adquisición en segundos (por defecto: 60.0)",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        default=Path("datos/medicion.csv"),
        help="Ruta del archivo CSV de salida (por defecto: datos/medicion.csv)",
    )

    args = parser.parse_args()
    if args.duracion <= 0:
        parser.error("La duración (--duracion) debe ser mayor que 0 segundos.")
    return args


def construir_encabezados_tabla_y_csv(
    canales: list[str],
) -> tuple[str, list[str]]:
    """Genera el encabezado formateado para consola y las columnas del CSV."""
    columnas_tabla = [" t [s] "]
    columnas_csv = ["t_ms", "t_s"]

    for ch in canales:
        nombre, unidad, _ = obtener_config_canal(ch)
        etiqueta_corta = f"{nombre.split()[0]} [{unidad}]"
        columnas_tabla.append(f"{etiqueta_corta:^11}")
        columnas_csv.append(f"{ch}_raw")
        columnas_csv.append(f"{ch} [{unidad}]")

    encabezado_tabla = " | ".join(columnas_tabla)
    return encabezado_tabla, columnas_csv


def convertir_lecturas(canales: list[str], cuentas: list[int]) -> list[float]:
    """Convierte una lista de cuentas crudas del ADC a sus unidades físicas."""
    valores_fisicos: list[float] = []
    for ch, cuenta in zip(canales, cuentas):
        _, _, funcion_conv = obtener_config_canal(ch)
        valores_fisicos.append(funcion_conv(cuenta))
    return valores_fisicos


def formatear_fila_tabla(t_s: float, valores_fisicos: list[float]) -> str:
    """Da formato alineado a una fila de datos físicos para la terminal."""
    celdas = [f"{t_s:7.2f}"]
    for val in valores_fisicos:
        celdas.append(f"{val:11.3f}")
    return " | ".join(celdas)


def calcular_fs_real(tiempos_ms: list[int]) -> float | None:
    """Calcula la frecuencia de muestreo real [Hz] usando la mediana de dt_ms."""
    if len(tiempos_ms) < 2:
        return None
    deltas = [
        t2 - t1 for t1, t2 in zip(tiempos_ms[:-1], tiempos_ms[1:]) if (t2 - t1) > 0
    ]
    if not deltas:
        return None
    mediana_dt = statistics.median(deltas)
    return MS_POR_SEGUNDO / mediana_dt


def abrir_puerto_serial(puerto: str, baudios: int) -> serial.Serial:
    """Abre el enlace UART 8N1, espera el reinicio del Arduino y limpia el búfer."""
    conexion = serial.serial_for_url(
        puerto,
        baudrate=baudios,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        timeout=TIMEOUT_SERIAL_S,
    )
    time.sleep(TIEMPO_REINICIO_ARDUINO_S)
    conexion.reset_input_buffer()
    return conexion


def ejecutar_adquisicion(args: argparse.Namespace) -> None:
    """Ejecuta el bucle principal de lectura UART, despliegue y guardado CSV."""
    args.salida.parent.mkdir(parents=True, exist_ok=True)

    canales: list[str] = list(CANALES_POR_DEFECTO)
    encabezado_tabla, columnas_csv = construir_encabezados_tabla_y_csv(canales)
    cabecera_csv_escrita: bool = False

    lineas_validas: int = 0
    lineas_invalidas: int = 0
    tiempos_ms: list[int] = []

    puerto_serie: serial.Serial | None = None
    inicio_captura: float = time.monotonic()

    try:
        puerto_serie = abrir_puerto_serial(args.puerto, args.baudios)
        print(f"Puerto {args.puerto} | {args.baudios} 8N1 | Canales: {','.join(canales)}")
        print("-" * len(encabezado_tabla))
        print(encabezado_tabla)
        print("-" * len(encabezado_tabla))

        with args.salida.open(mode="w", newline="", encoding="utf-8") as archivo_csv:
            escritor_csv = csv.writer(archivo_csv)

            while (time.monotonic() - inicio_captura) < args.duracion:
                try:
                    if puerto_serie is None or not puerto_serie.is_open:
                        puerto_serie = abrir_puerto_serial(args.puerto, args.baudios)

                    crudo = puerto_serie.readline()
                except serial.SerialException as err:
                    print(f"[AVISO] Error en enlace serie ({err}). Reintentando...")
                    if puerto_serie is not None and puerto_serie.is_open:
                        puerto_serie.close()
                    puerto_serie = None
                    time.sleep(ESPERA_RECONEXION_S)
                    continue

                if not crudo:
                    print("[AVISO] Timeout esperando datos del dispositivo...")
                    continue

                linea = crudo.decode("ascii", errors="replace").strip()
                if not linea:
                    continue

                if es_encabezado(linea):
                    try:
                        nuevos_canales = leer_canales(linea)
                        if nuevos_canales != canales:
                            canales = nuevos_canales
                            encabezado_tabla, columnas_csv = (
                                construir_encabezados_tabla_y_csv(canales)
                            )
                            print(f"\n[INFO] Canales detectados: {','.join(canales)}")
                            print(encabezado_tabla)
                    except TramaInvalida:
                        lineas_invalidas += 1
                    continue

                try:
                    t_ms, cuentas = parsear_linea(linea, len(canales))
                except TramaInvalida:
                    lineas_invalidas += 1
                    continue

                if not cabecera_csv_escrita:
                    escritor_csv.writerow(columnas_csv)
                    cabecera_csv_escrita = True

                t_s = t_ms / MS_POR_SEGUNDO
                valores_fisicos = convertir_lecturas(canales, cuentas)

                fila_csv: list[int | float | str] = [t_ms, f"{t_s:.3f}"]
                for cuenta, val_fisico in zip(cuentas, valores_fisicos):
                    fila_csv.append(cuenta)
                    fila_csv.append(f"{val_fisico:.4f}")

                escritor_csv.writerow(fila_csv)
                lineas_validas += 1
                tiempos_ms.append(t_ms)

                if lineas_validas % INTERVALO_FLUSH_MUESTRAS == 0:
                    archivo_csv.flush()

                print(formatear_fila_tabla(t_s, valores_fisicos))

            archivo_csv.flush()

    except KeyboardInterrupt:
        print("\n[INFO] Adquisición detenida manualmente por el usuario (Ctrl+C).")
    finally:
        if puerto_serie is not None and puerto_serie.is_open:
            puerto_serie.close()

    total_tramas = lineas_validas + lineas_invalidas
    pct_invalidas = (lineas_invalidas / total_tramas * 100.0) if total_tramas > 0 else 0.0
    fs_real = calcular_fs_real(tiempos_ms)

    print("\n" + "=" * 52)
    print("RESUMEN DE ADQUISICIÓN")
    print("=" * 52)
    print(f"Líneas válidas   : {lineas_validas}")
    print(f"Líneas inválidas : {lineas_invalidas} ({pct_invalidas:.2f} %)")
    if fs_real is not None:
        print(f"f_s real (mediana): {fs_real:.2f} Hz")
    else:
        print("f_s real (mediana): insuficiente número de muestras")
    print(f"Archivo guardado : {args.salida.resolve()}")
    print("=" * 52)


if __name__ == "__main__":
    argumentos = leer_argumentos()
    ejecutar_adquisicion(argumentos)