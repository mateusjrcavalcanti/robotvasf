from adapters.contracts import Module
from runtime.modules.generated_catalog import (CATALOG, SPI_PROTOCOL_VERSION, CAPABILITY_BITS,
                                               TYPE_IDS, INFRARED_CHANNELS)


def module_at(address: int) -> Module:
    for first, last, name, capabilities in CATALOG:
        if first <= address <= last:
            key = capabilities[0]
            return Module(address, name, capabilities, type_id=TYPE_IDS[key],
                          infrared_channels=INFRARED_CHANNELS[key])
    raise ValueError(f"Endereço SPI não atribuído: {address}")
