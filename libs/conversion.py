"""Módulo de conversión de cuentas crudas del ADC (10 bits) a unidades físicas.

Implementa las ecuaciones de transferencia según las hojas de datos del
microcontrolador ATmega328P (Arduino UNO) y del sensor de temperatura LM35.
"""

from collections.abc import Callable

VREF: float = 5.0                      # Voltaje de referencia del ADC [V]
ADC_MAX: int = 1023                    # Cuenta máxima para resolución de 10 bits (2^10 - 1)
ADC_MIN: int = 0                       # Cuenta mínima del ADC
LM35_PENDIENTE_C_POR_V: float = 100.0  # Factor de escala LM35: 10 mV/°C -> 100 °C/V


def _validar_cuentas(n: int) -> None:
    """Verifica que la lectura cruda del ADC sea un entero dentro de [0, 1023]."""
    if not isinstance(n, int) or isinstance(n, bool):
        raise TypeError(f"La cuenta del ADC debe ser un entero, se recibió: {type(n).__name__}")
    if not (ADC_MIN <= n <= ADC_MAX):
        raise ValueError(f"Cuenta ADC fuera de rango [{ADC_MIN}..{ADC_MAX}]: {n}")


def cuentas_a_voltaje(n: int) -> float:
    """Convierte cuentas crudas del ADC (0..1023) a voltaje en voltios [V].

    Ecuación (Hoja de datos Microchip ATmega328P, Sección ADC):
        V = n * (VREF / ADC_MAX)
    """
    _validar_cuentas(n)
    return n * (VREF / ADC_MAX)


def voltaje_a_celsius_lm35(v: float) -> float:
    """Convierte un voltaje [V] medido en un sensor LM35 a temperatura [°C].

    Ecuación (Hoja de datos Texas Instruments LM35, sensibilidad 10 mV/°C):
        T = V * 100.0
    """
    return v * LM35_PENDIENTE_C_POR_V


def cuentas_a_celsius_lm35(n: int) -> float:
    """Convierte cuentas crudas del ADC directamente a temperatura LM35 [°C].

    Ecuación:
        T = (n * VREF / ADC_MAX) * 100.0
    """
    return voltaje_a_celsius_lm35(cuentas_a_voltaje(n))


def resolucion(funcion_conversion: Callable[[int], float]) -> float:
    """Calcula la resolución en unidades físicas por cada cuenta del ADC.

    Evalúa la variación entre 1 cuenta y 0 cuentas:
        res = |f(1) - f(0)|
    """
    return abs(funcion_conversion(1) - funcion_conversion(0))


# Asociación de canales analógicos: canal -> (nombre, unidad, función de conversión)
CONFIG_CANALES: dict[str, tuple[str, str, Callable[[int], float]]] = {
    "A0": ("Potenciómetro", "V", cuentas_a_voltaje),
    "A1": ("Temperatura LM35", "°C", cuentas_a_celsius_lm35),
}


def obtener_config_canal(canal: str) -> tuple[str, str, Callable[[int], float]]:
    """Retorna (nombre, unidad, funcion_conversion) para un canal analógico.

    Si el canal no está registrado en CONFIG_CANALES, asigna conversión a voltaje.
    """
    clave = canal.strip().upper()
    return CONFIG_CANALES.get(clave, (f"Canal {clave}", "V", cuentas_a_voltaje))


if __name__ == "__main__":
    assert cuentas_a_voltaje(0) == 0.0
    assert abs(cuentas_a_voltaje(1023) - 5.0) < 1e-9
    assert abs(resolucion(cuentas_a_voltaje) - (5.0 / 1023)) < 1e-9
    
    assert abs(cuentas_a_celsius_lm35(0) - 0.0) < 1e-9
    assert abs(cuentas_a_celsius_lm35(51) - (51 * 500.0 / 1023)) < 1e-9
    assert abs(resolucion(cuentas_a_celsius_lm35) - (500.0 / 1023)) < 1e-9

    print("Pruebas de libs/conversion.py aprobadas correctamente:")
    for ch, (nombre, unidad, fn) in CONFIG_CANALES.items():
        print(f"  {ch} ({nombre}): resolución = {resolucion(fn):.4f} {unidad}/cuenta")