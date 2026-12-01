import os
from pathlib import Path
from typing import Annotated, Literal
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, WebSocket
import asyncio
import subprocess
import logging
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from runtime.executor import Executor, Program, ProgramNotFound
from runtime.release import application_version
from adapters.contracts import ModuleUnavailable
from adapters.simulated.modules import SimulatedModules
from transports.session import SerSession
from transports.pairing import pairing
from runtime.context import configure
from configuration import create_services

ble_state = {"status": "disabled", "error": None}


async def supervise_ble():
    from transports.bluez_gatt import serve
    while True:
        ble_state.update(status="starting", error=None)
        try:
            await serve(SerSession(executor, modules), on_ready=lambda: ble_state.update(status="ready", error=None))
            raise RuntimeError("Servidor BLE encerrou inesperadamente")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            executor.stop()
            ble_state.update(status="failed", error=str(error))
            logging.getLogger(__name__).exception("Servidor BLE indisponível; nova tentativa em 5 segundos")
            await asyncio.sleep(5)

@asynccontextmanager
async def lifespan(app):
    task = None
    if mode != "simulation" and os.environ.get("ROBOTVASF_SER_BLE") == "1":
        task = asyncio.create_task(supervise_ble())
    try:
        yield
    finally:
        executor.stop()
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if modules is not None and hasattr(modules, "close"):
            await asyncio.to_thread(modules.close)


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])
source_dir = Path(__file__).resolve().parent
ui_dir = Path(os.environ.get("ROBOTVASF_SER_UI", source_dir.parent / "ui" / "dist"))
services = create_services()
mode = services.mode
modules = services.modules
connectivity = services.connectivity
display = services.display
hardware_error = services.hardware_error
configure(modules, display, services.native)
executor = Executor(display, modules)
pi_devices = services.native


class ModuleAction(BaseModel):
    action: Literal["stepper.move", "stepper.stop", "servo.position"]
    value: Annotated[int, Field(ge=-100000, le=100000)] = 0


class ModulePresence(BaseModel):
    present: bool


class ModuleSimulation(BaseModel):
    values: dict


@app.get("/api/simulation/modules/catalog")
def simulated_catalog():
    from dataclasses import asdict
    from runtime.modules.catalog import CATALOG, module_at
    if not isinstance(modules, SimulatedModules):
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    return {"modules": [asdict(module_at(address)) for first, last, *_ in CATALOG
                        for address in range(first, last + 1)]}


@app.post("/api/simulation/modules/{address}/values")
def simulated_values(address: int, request: ModuleSimulation):
    if not isinstance(modules, SimulatedModules):
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    try:
        modules.configure(address, request.values)
        return modules.configuration(address)
    except (ValueError, ModuleUnavailable) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@app.post("/api/simulation/modules/{address}")
def simulated_presence(address: int, request: ModulePresence):
    if not isinstance(modules, SimulatedModules):
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    try:
        modules.set_present(address, request.present)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {"modules": modules.inventory()}


@app.post("/api/modules/{address}/action")
def module_action(address: int, request: ModuleAction):
    if modules is None:
        raise HTTPException(status_code=503, detail="SPI indisponível")
    if executor.status()["status"] == "running" and request.action != "stepper.stop":
        raise HTTPException(status_code=409, detail="Pare o programa antes de acionar manualmente um módulo")
    try:
        if request.action != "stepper.stop":
            modules.cancel.clear()
        if request.action == "stepper.move":
            result = modules.move_steps(address, request.value)
        elif request.action == "stepper.stop":
            result = modules.stop_stepper(address)
        else:
            result = modules.position_servo(address, request.value)
        return {"result": result}
    except (OSError, ValueError, ModuleUnavailable) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@app.get("/api/pi/orientation")
def pi_orientation():
    try:
        return pi_devices.orientation()
    except OSError as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/simulation/pi/imu")
def simulated_imu(request: ModuleSimulation):
    from adapters.simulated.imu import SimulatedImu
    if not isinstance(pi_devices.imu, SimulatedImu):
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    try:
        pi_devices.imu.configure(request.values)
        return {"configured": True}
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@app.get("/api/pi/camera")
def pi_camera():
    return pi_devices.camera_status()


@app.get("/api/pi/camera/capture")
def camera_capture():
    try:
        return Response(pi_devices.camera.capture(), media_type="image/png")
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/detect")
def camera_detect():
    try:
        return {"detections": pi_devices.camera.detect()}
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/pi/audio")
def pi_audio():
    try:
        return pi_devices.audio_devices()
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/audio/{action}")
def pi_audio_test(action: Literal["tone", "capture"]):
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes de testar o áudio manualmente")
    try:
        return pi_devices.capture() if action == "capture" else {"result": pi_devices.play_tone()}
    except (OSError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.websocket("/simulation/gatt")
async def simulation_gatt(socket: WebSocket):
    from transports.simulated_gatt import simulation_gatt as serve_simulation
    await serve_simulation(socket, mode=mode, executor=executor, modules=modules)


@app.get("/health")
def health():
    return {"status": "ok" if ble_state["status"] in {"disabled", "ready"} else "degraded", "ble": dict(ble_state),
            "version": application_version()}


@app.get("/")
def home():
    if not (ui_dir / "index.html").is_file():
        raise HTTPException(status_code=503, detail="Interface SER não compilada")
    return FileResponse(ui_dir / "index.html", media_type="text/html")


app.mount("/ser-ui", StaticFiles(directory=ui_dir, check_dir=False), name="ser-ui")


@app.get("/api/display")
def display_state():
    return display.snapshot()


class MediaFailure(BaseModel):
    revision: Annotated[int, Field(ge=1)]


@app.post("/api/display/failure")
def display_failure(request: MediaFailure):
    return {"accepted": executor.media_failed(request.revision)}


@app.get("/api/assets/{digest}/{name}")
def program_asset(digest: str, name: str):
    from runtime.assets import MIME_TYPES
    try:
        # A interface local só lê arquivos vinculados à execução atual.
        path = executor.asset_path(digest, name)
        return FileResponse(path, media_type=MIME_TYPES[path.suffix], headers={"X-Content-Type-Options": "nosniff"})
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None


@app.get("/api/recording")
def program_recording():
    if executor.recording is None or not executor.recording.is_file():
        raise HTTPException(status_code=404, detail="Nenhuma gravação concluída")
    return FileResponse(executor.recording, media_type="audio/wav", filename="ser-capture.wav")


@app.get("/api/status")
def ser_status():
    from runtime.metrics import metrics
    radios = connectivity.status() if connectivity else {"wifi": "indisponível", "bluetooth": "indisponível"}
    return {
        "mode": mode,
        "metrics": metrics.read(),
        "platform": services.platform.name,
        "modules": modules.inventory() if modules else [],
        **radios,
        "execution": executor.status(),
        "text": display.text,
        "display": display.snapshot(),
        "recording_available": executor.recording is not None,
        "pairing": pairing.status(),
        "hardware_error": "; ".join(filter(None, [hardware_error, ble_state["error"]])) or None,
        "ble": dict(ble_state),
    }


class WifiConnect(BaseModel):
    action: Literal["wifi.connect"]
    password: Annotated[str, Field(max_length=64)]
    ssid: Annotated[str, Field(max_length=32)] = "RobotVASF"


class ConnectivityAction(BaseModel):
    action: Literal["wifi.disconnect", "bluetooth.accept", "bluetooth.reject", "bluetooth.disconnect"]


@app.get("/api/connectivity/wifi")
def wifi_networks():
    try:
        return {"networks": connectivity.scan_wifi()}
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/connectivity/bluetooth")
def bluetooth_devices():
    try:
        return {"devices": connectivity.bluetooth_devices(),
                "adapter_on": connectivity.status()["bluetooth"] != "indisponível",
                "ble_active": mode == "simulation" or os.environ.get("ROBOTVASF_SER_BLE") == "1"}
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/connectivity")
@app.post("/api/simulation/connectivity")
def change_connectivity(
    request: Annotated[WifiConnect | ConnectivityAction, Field(discriminator="action")],
):
    if connectivity is None:
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    try:
        match request.action:
            case "wifi.connect":
                connectivity.connect_wifi(request.password, request.ssid)
            case "wifi.disconnect":
                connectivity.disconnect_wifi()
            case "bluetooth.accept" | "bluetooth.reject":
                connectivity.authorize_bluetooth(request.action == "bluetooth.accept")
            case "bluetooth.disconnect":
                connectivity.disconnect_bluetooth()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return connectivity.status()


@app.get("/api/modules/{address}/readings")
def module_readings(address: int):
    if modules is None:
        raise HTTPException(status_code=503, detail="SPI ainda não disponível")
    try:
        return modules.readings(address)
    except ModuleUnavailable:
        raise HTTPException(status_code=404, detail="Módulo indisponível") from None
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/programs", status_code=201)
def upload_program(program: Program):
    try:
        return {"program_id": executor.upload(program)}
    except (ValueError, OSError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


@app.post("/api/programs/{program_id}/start")
def start_program(program_id: int):
    try:
        execution_id = executor.start(program_id)
    except ProgramNotFound:
        raise HTTPException(status_code=404, detail="Programa indisponível") from None
    except (ValueError, OSError, LookupError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {"execution_id": execution_id, "status": executor.status()["status"]}
