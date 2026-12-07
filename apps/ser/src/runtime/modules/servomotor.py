from runtime.context import modules


def position_servo(address: int, degrees: int, *, adapter=None) -> None:
    (adapter if adapter is not None else modules()).position_servo(address, degrees)
