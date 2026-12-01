from adapters.contracts import Module


CATALOG = (
    (1, 2, "Padrão", ("ambiental", "infravermelho", "motor_de_passo", "servomotor")),
    (3, 6, "Ambiental", ("ambiental",)),
    (8, 11, "Infravermelho", ("infravermelho",)),
    (16, 31, "Motor de passo", ("motor_de_passo",)),
    (32, 47, "Servomotor", ("servomotor",)),
)

SPI_PROTOCOL_VERSION = 2
CAPABILITY_BITS = {"ambiental": 1, "infravermelho": 2, "motor_de_passo": 4, "servomotor": 8}


def module_at(address: int) -> Module:
    for type_id, (first, last, name, capabilities) in enumerate(CATALOG, start=1):
        if first <= address <= last:
            channels = 2 if type_id == 1 else 1 if type_id == 3 else 0
            return Module(address, name, capabilities, type_id=type_id, infrared_channels=channels)
    raise ValueError(f"Endereço SPI não atribuído: {address}")
