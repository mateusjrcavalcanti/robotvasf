"""Standalone runner process for simulation and IPC contract verification.

Hardware mode is intentionally disabled until camera, display, SPI and audio
have explicit owners; starting a second hardware adapter would be unsafe.
"""

import asyncio
import os
from pathlib import Path
import signal

from configuration import create_services
from runtime.context import configure
from runtime.executor import Executor
from runtime.runner_ipc import RunnerService


async def serve(path: Path):
    if os.environ.get("ROBOTVASF_SER_MODE") != "simulation":
        raise RuntimeError("Runner separado requer modo de simulação nesta etapa")
    services = create_services()
    configure(services.modules, services.display, services.native)
    runner = await RunnerService(Executor(services.display, services.modules), path).open()
    stopped = asyncio.Event()
    loop = asyncio.get_running_loop()
    for signum in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(signum, stopped.set)
    try:
        await stopped.wait()
    finally:
        await runner.close()
        if services.modules is not None and hasattr(services.modules, "close"):
            await asyncio.to_thread(services.modules.close)
        if hasattr(services.native.camera, "close"):
            await asyncio.to_thread(services.native.camera.close)


if __name__ == "__main__":
    from sys import argv
    if len(argv) != 2:
        raise SystemExit("Uso: python -m runtime.runner_service CAMINHO_DO_SOCKET")
    asyncio.run(serve(Path(argv[1])))
