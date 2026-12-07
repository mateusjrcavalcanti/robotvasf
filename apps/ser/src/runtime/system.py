"""Suporte à exportação Python, com tempo relativo e esperas canceláveis."""
import asyncio
import math
import time
from threading import Event

from runtime import context

_cancel = Event()
_started = 0.0


class StopProgram(Exception):
    pass


def prepare():
    global _started
    if not context.configured():
        from configuration import create_services
        services = create_services()
        context.configure(services.modules, services.display, services.native)
    from runtime.data import _exported
    _exported.start(1)
    from runtime.learning import reset_exported_heading
    reset_exported_heading()
    _cancel.clear()
    _started = time.monotonic()
    try:
        adapter = context.modules()
        if hasattr(adapter, "cancel"):
            adapter.cancel.clear()
    except LookupError:
        pass


def elapsed():
    return time.monotonic() - _started


def cancellation():
    return _cancel


async def invoke(function, *args, **kwargs):
    if _cancel.is_set():
        raise StopProgram()
    return await asyncio.to_thread(function, *args, **kwargs)


async def wait(seconds):
    seconds = float(seconds)
    if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
        raise ValueError("Espera fora de 0 a 86400 segundos")
    deadline = time.monotonic() + seconds
    while True:
        if _cancel.is_set():
            raise StopProgram()
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            await asyncio.sleep(0)
            return
        await asyncio.sleep(min(.02, remaining))


def stop():
    _cancel.set()
    raise StopProgram()


def cleanup():
    from runtime.native.microphone import cleanup as clear_recording
    clear_recording()
    from runtime.data import _exported
    _exported.finish(discard=True)
    _cancel.set()
    try:
        adapter = context.modules()
    except LookupError:
        return
    if hasattr(adapter, "cancel"):
        adapter.cancel.set()
    failures = []
    for module in adapter.inventory():
        if "motor_de_passo" in module["capabilities"]:
            try:
                adapter.stop_stepper(module["address"])
            except (ValueError, LookupError, OSError) as error:
                failures.append(str(error))
    if failures:
        raise RuntimeError("Falha ao parar motores: " + "; ".join(failures))


async def execute_program(document):
    """Exported event programs use the same validated interpreter as BLE uploads."""
    from runtime.executor import Executor
    from runtime.program import Program
    prepare()
    executor = Executor(context.display(), context.modules())
    try:
        await asyncio.to_thread(executor.start, executor.upload(Program.model_validate(document)))
    finally:
        executor.stop()
        cleanup()
