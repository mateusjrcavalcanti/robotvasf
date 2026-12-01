from runtime.context import modules


def _read(address: int, key: str, adapter=None) -> float:
    value = (adapter if adapter is not None else modules()).readings(address)[key]
    if value is None:
        raise ValueError(f"Leitura {key} indisponível no módulo 0x{address:02X}")
    return float(value)


def get_temperature(address: int, *, adapter=None) -> float:
    return _read(address, "temperature_c", adapter)


def get_humidity(address: int, *, adapter=None) -> float:
    return _read(address, "humidity_percent", adapter)


def get_light(address: int, *, adapter=None) -> float:
    return _read(address, "light_percent", adapter)
