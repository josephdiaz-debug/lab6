"""Módulo de validación y decodificación de tramas UART para sensores analógicos.

Formato esperado desde el Arduino UNO:
    Encabezado : '# t_ms,A0,A1'
    Datos      : '1200,512,49'
"""

import serial

ADC_MIN: int = 0
ADC_MAX: int = 1023
PREFIJO_ENCABEZADO: str = "#"
SEPARADOR_CAMPOS: str = ","


class TramaInvalida(ValueError):
    """Línea recibida que no respeta el formato acordado."""


def es_encabezado(linea: str) -> bool:
    """Retorna True si la línea es informativa (comienza con '#')."""
    return linea.strip().startswith(PREFIJO_ENCABEZADO)


def leer_canales(encabezado: str) -> list[str]:
    """Extrae la lista de nombres de canales desde un encabezado '# t_ms,A0,A1'.

    Ejemplo:
        '# t_ms,A0,A1' -> ['A0', 'A1']
    """
    texto = encabezado.strip()
    if not es_encabezado(texto):
        raise TramaInvalida(f"La línea no es un encabezado válido: {encabezado!r}")

    contenido = texto.lstrip(PREFIJO_ENCABEZADO).strip()
    columnas = [col.strip() for col in contenido.split(SEPARADOR_CAMPOS) if col.strip()]

    if len(columnas) < 2:
        raise TramaInvalida(f"Encabezado sin canales definidos: {encabezado!r}")

    return columnas[1:]


def parsear_linea(linea: str, n_canales: int) -> tuple[int, list[int]]:
    """Valida y decodifica 't_ms,N0,N1,...' -> (t_ms, [N0, N1, ...]).

    Lanza TramaInvalida si:
    - La cantidad de campos es distinta de 1 + n_canales.
    - El tiempo o alguna lectura no puede convertirse a entero.
    - El tiempo es negativo o alguna lectura está fuera de [0, 1023].
    """
    if n_canales <= 0:
        raise TramaInvalida(f"Número de canales inválido: {n_canales}")

    texto = linea.strip()
    if not texto or es_encabezado(texto):
        raise TramaInvalida(f"Línea vacía o de encabezado: {linea!r}")

    partes = [campo.strip() for campo in texto.split(SEPARADOR_CAMPOS)]
    if len(partes) != 1 + n_canales:
        raise TramaInvalida(
            f"Cantidad de campos incorrecta (esperados {1 + n_canales}, recibidos {len(partes)}): {linea!r}"
        )

    try:
        t_ms = int(partes[0])
    except ValueError as exc:
        raise TramaInvalida(f"Marca de tiempo no entera ({partes[0]!r}): {linea!r}") from exc

    if t_ms < 0:
        raise TramaInvalida(f"Marca de tiempo negativa ({t_ms}): {linea!r}")

    lecturas: list[int] = []
    for indice, campo in enumerate(partes[1:], start=1):
        try:
            valor = int(campo)
        except ValueError as exc:
            raise TramaInvalida(
                f"Lectura no entera en canal {indice} ({campo!r}): {linea!r}"
            ) from exc

        if not (ADC_MIN <= valor <= ADC_MAX):
            raise TramaInvalida(
                f"Lectura fuera de rango [{ADC_MIN}..{ADC_MAX}] en canal {indice} ({valor}): {linea!r}"
            )
        lecturas.append(valor)

    return t_ms, lecturas


def _ejecutar_pruebas() -> None:
    """Ejecuta los casos de prueba unitarios y la simulación loopback por pyserial."""
    assert es_encabezado("# t_ms,A0,A1") is True
    assert es_encabezado("1200,512,49") is False
    assert leer_canales("# t_ms,A0,A1") == ["A0", "A1"]
    assert parsear_linea("1200,512,49", 2) == (1200, [512, 49])

    tramas_erroneas = [
        "1200,512",       # faltan campos
        "1200,51x,49",    # campo no numérico
        "1200,1500,49",   # fuera de rango > 1023
        "1200,-1,49",     # fuera de rango < 0
        "",               # línea vacía
    ]
    for trama in tramas_erroneas:
        try:
            parsear_linea(trama, 2)
            raise AssertionError(f"Se esperaba TramaInvalida para: {trama!r}")
        except TramaInvalida:
            pass

    # Prueba de enlace en memoria sin hardware usando loop://
    with serial.serial_for_url("loop://", timeout=0.5) as puerto_loop:
        puerto_loop.write(b"# t_ms,A0,A1\r\n1500,512,51\r\n")
        linea_hdr = puerto_loop.readline().decode("ascii").strip()
        linea_dat = puerto_loop.readline().decode("ascii").strip()

        canales = leer_canales(linea_hdr)
        t_ms, valores = parsear_linea(linea_dat, len(canales))
        assert canales == ["A0", "A1"]
        assert (t_ms, valores) == (1500, [512, 51])


if __name__ == "__main__":
    _ejecutar_pruebas()
    print("Pruebas de libs/protocolo.py (incluyendo loop://) aprobadas correctamente.")