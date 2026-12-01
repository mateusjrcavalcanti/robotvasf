from runtime.context import modules


def move_steps(address: int, steps: int, *, adapter=None) -> int:
    return (adapter if adapter is not None else modules()).move_steps(address, steps)


def stop_stepper(address: int, *, adapter=None) -> None:
    (adapter if adapter is not None else modules()).stop_stepper(address)
