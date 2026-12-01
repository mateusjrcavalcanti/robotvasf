from runtime.context import modules


def detected(address: int, channel: int = 0, *, adapter=None) -> bool:
    from runtime.modules.catalog import module_at
    if type(channel) is not int or not 0 <= channel < module_at(address).infrared_channels:
        raise ValueError("Canal infravermelho inválido")
    return bool((adapter if adapter is not None else modules()).readings(address)["infrared"][channel])
