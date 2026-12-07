import os
from pathlib import Path
from typing import Annotated, Literal
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI, HTTPException, WebSocket
import asyncio
import subprocess
import logging
import json
import importlib
import time
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from runtime.executor import Executor, Program, ProgramNotFound
from runtime.release import application_version
from adapters.contracts import ModuleUnavailable
from adapters.simulated.modules import SimulatedModules
from transports.session import SerSession
from transports.pairing import pairing
from runtime.context import configure
from runtime.core_ipc import CoreStateService
from configuration import create_services

ble_state = {"status": "disabled", "error": None}


async def warm_qt_video_decoder():
    """Load the codec while idle so the first video block does not wait for OpenCV."""
    while ((os.environ.get("ROBOTVASF_SER_BLE") == "1" and ble_state["status"] != "ready")
           or executor.status()["status"] == "running"):
        await asyncio.sleep(5)
    await asyncio.sleep(8)
    while executor.status()["status"] == "running":
        await asyncio.sleep(5)
    started = time.monotonic()
    try:
        await asyncio.to_thread(importlib.import_module, "cv2")
        logging.getLogger(__name__).info("Decodificador de vídeo Qt preparado em %.1fs", time.monotonic() - started)
    except ImportError:
        logging.getLogger(__name__).exception("Decodificador de vídeo Qt indisponível")


async def supervise_ble():
    from transports.bluez_gatt import serve
    while True:
        ble_state.update(status="starting", error=None)
        try:
            await serve(SerSession(executor, modules, connectivity, services.native), on_ready=lambda: ble_state.update(status="ready", error=None))
            raise RuntimeError("Servidor BLE encerrou inesperadamente")
        except asyncio.CancelledError:
            raise
        except Exception as error:
            ble_state.update(status="failed", error=str(error))
            logging.getLogger(__name__).exception("Servidor BLE indisponível; nova tentativa em 5 segundos")
            await asyncio.sleep(5)

@asynccontextmanager
async def lifespan(app):
    from runtime.assets import assets
    await asyncio.to_thread(assets.install_defaults)
    from runtime.device_settings import settings
    await asyncio.to_thread(settings.volume)
    task = None
    video_warm_task = None
    core_ipc = await CoreStateService(
        Path(os.environ.get("ROBOTVASF_SER_CORE_SOCKET", f"/run/user/{os.getuid()}/robotvasf-ser-core.sock")),
        ser_status, execution_view, executor.view_changes, executor.timings,
    ).open()
    if mode != "simulation" and os.environ.get("ROBOTVASF_SER_BLE") == "1":
        task = asyncio.create_task(supervise_ble())
    if (mode != "simulation" and os.environ.get("ROBOTVASF_SER_VIDEO_PREWARM", "1") == "1"
            and hasattr(display, "qt_selected") and display.qt_selected()):
        video_warm_task = asyncio.create_task(warm_qt_video_decoder())
    try:
        yield
    finally:
        executor.stop()
        if task:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        if video_warm_task:
            video_warm_task.cancel()
            with suppress(asyncio.CancelledError):
                await video_warm_task
        if modules is not None and hasattr(modules, "close"):
            await asyncio.to_thread(modules.close)
        if hasattr(pi_devices.camera, "close"):
            await asyncio.to_thread(pi_devices.camera.close)
        await core_ipc.close()


from runtime.diagnostics import executions, history

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "[::1]"])
source_dir = Path(__file__).resolve().parent
services = create_services()
mode = services.mode
modules = services.modules
connectivity = services.connectivity
display = services.display
hardware_error = services.hardware_error
configure(modules, display, services.native)
executor = Executor(display, modules)
pi_devices = services.native

def native_status_snapshot():
    return pi_devices.availability(read_orientation=lambda: executor._samples.read('imu', pi_devices.orientation), simulation=mode == 'simulation')

@app.get("/api/native/status")
def native_status():
    return native_status_snapshot()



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
    except (OSError, ValueError) as error:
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
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/detect")
def camera_detect():
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes de testar a câmera manualmente")
    try:
        return {"detections": pi_devices.camera.detect()}
    except (ImportError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/classify")
def camera_classify(x: float | None = None, y: float | None = None,
                    width: float | None = None, height: float | None = None):
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes de trocar o modelo da câmera")
    try:
        region = (x, y, width, height)
        if any(value is not None for value in region):
            if any(value is None for value in region):
                raise ValueError("Informe x, y, width e height para selecionar a região")
            result = pi_devices.camera.classify_region(*region)
        else:
            result = pi_devices.camera.latest_classifications()
        return {"classifications": result}
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/segment")
def camera_segment():
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes de trocar o modelo da câmera")
    try:
        return {"segments": pi_devices.camera.latest_segments()}
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/poses")
def camera_poses():
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes de trocar o modelo da câmera")
    try:
        return {"poses": pi_devices.camera.latest_poses()}
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/pi/camera/conventional")
def camera_conventional(algorithm: str = "color", metric: str = "area", target: str = "red",
                        x: float = 0, y: float = 0, width: float = 100, height: float = 100):
    if executor.status()["status"] == "running":
        raise HTTPException(status_code=409, detail="Pare o programa antes do diagnóstico da câmera")
    try:
        from runtime.vision.conventional import measure
        return {"value": measure(algorithm, metric, target, (x, y, width, height))}
    except (ImportError, OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.post("/api/simulation/pi/camera")
def simulated_camera(request: ModuleSimulation):
    from adapters.simulated.camera import SimulatedCamera
    if not isinstance(pi_devices.camera, SimulatedCamera):
        raise HTTPException(status_code=404, detail="Simulação indisponível")
    try:
        pi_devices.camera.configure(request.values)
        return pi_devices.camera_capabilities()
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from None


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
    await serve_simulation(socket, mode=mode, executor=executor, modules=modules, connectivity=connectivity, native=services.native)


@app.get("/health")
def health():
    return {"status": "ok" if ble_state["status"] in {"disabled", "ready"} else "degraded", "ble": dict(ble_state),
            "version": application_version()}


@app.get("/")
def home():
    return {"service": "robotvasf-ser", "ui": "qt", "health": "/health"}


@app.get("/api/display")
def display_state():
    return display.snapshot()


CAMERA_STREAM_WIDTH = 480
CAMERA_STREAM_HEIGHT = 360
CAMERA_STREAM_MAX_BYTES = 60_000
CAMERA_STREAM_INTERVAL = 0.12


def _camera_frame():
    camera = pi_devices.camera
    if hasattr(camera, "capture_preview"):
        return camera.capture_preview(CAMERA_STREAM_WIDTH, CAMERA_STREAM_HEIGHT, CAMERA_STREAM_MAX_BYTES)
    # Câmeras USB sem prévia dedicada ainda podem transmitir em PNG.
    return camera.capture(), "image/png"


@app.get("/api/display/camera/stream")
async def camera_stream():
    if not display.snapshot().get("camera"):
        raise HTTPException(status_code=409, detail="Câmera não está sendo exibida")

    async def frames():
        while display.snapshot().get("camera"):
            try:
                frame = await asyncio.to_thread(_camera_frame)
            except Exception:
                frame = None
            if frame is None:
                await asyncio.sleep(0.4)
                continue
            data, mime = frame
            yield (b"--frame\r\nContent-Type: " + mime.encode("ascii") + b"\r\nContent-Length: "
                   + str(len(data)).encode("ascii") + b"\r\n\r\n" + data + b"\r\n")
            await asyncio.sleep(CAMERA_STREAM_INTERVAL)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.get("/api/display/camera/detections")
def camera_detections():
    state = display.snapshot().get("camera")
    if not state or not state.get("overlay"):
        return {"detections": []}
    from runtime.vision.catalog import coco_label_pt
    try:
        camera = pi_devices.camera
        read = getattr(camera, "preview_detections", camera.latest_detections)
        raw = read(max_age=1.5)
    except (AttributeError, ImportError, OSError, RuntimeError, subprocess.SubprocessError):
        return {"detections": []}
    detections = []
    for item in raw[:16]:
        if float(item.get("confidence", 0.0)) * 100 < float(state.get("min_confidence", 50)):
            continue
        box = item.get("box") or {}
        x = min(max(float(box.get("x", 0.0)), 0.0), 1.0)
        y = min(max(float(box.get("y", 0.0)), 0.0), 1.0)
        width = min(max(float(box.get("width", 0.0)), 0.0), 1.0 - x)
        height = min(max(float(box.get("height", 0.0)), 0.0), 1.0 - y)
        class_id = int(item.get("class_id", -1))
        label = coco_label_pt(class_id, item.get("label_pt") or item.get("label"))
        detections.append({
            "label": label,
            "confidence": round(min(max(float(item.get("confidence", 0.0)), 0.0), 1.0) * 100.0, 1),
            "box": {"x": round(x, 4), "y": round(y, 4), "width": round(width, 4), "height": round(height, 4)},
        })
    return {"detections": detections}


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
        return FileResponse(path, media_type=MIME_TYPES[path.suffix.lower()], headers={"X-Content-Type-Options": "nosniff"})
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error)) from None


@app.get("/api/recording")
def program_recording():
    if executor.recording is None or not executor.recording.is_file():
        raise HTTPException(status_code=404, detail="Nenhuma gravação concluída")
    return FileResponse(executor.recording, media_type="audio/wav", filename="ser-capture.wav")


@app.get("/api/execution/view")
def execution_view():
    # Pure in-memory state. Do not query hardware/network on the fast UI path.
    display_state, presenting = executor.display_status()
    return {'execution': executor.status(), 'display': display_state, 'presenting': presenting}


@app.get("/api/status")
def ser_status():
    from runtime.metrics import metrics
    from runtime.file_browser import library_revision
    from runtime.device_settings import settings
    display_state, presenting = executor.display_status()
    radios = connectivity.status() if connectivity else {"wifi": "indisponível", "bluetooth": "indisponível"}
    return {
        "mode": mode,
        "metrics": metrics.read(),
        "platform": services.platform.name,
        "modules": modules.inventory() if modules else [],
        **radios,
        "execution": executor.status(),
        "executions": executions.snapshot(10),
        "execution_revision": executions.revision,
        "errors_revision": history.revision,
        "settings_revision": settings.revision,
        "library_revision": library_revision(executor.assets.root),
        "text": display_state.get("text"),
        "display": display_state,
        "presenting": presenting,
        "recording_available": executor.recording is not None,
        "spw_connected": pairing.active is not None and pairing.active.ready,
        "pairing": pairing.status(),
        "hardware_error": "; ".join(filter(None, [hardware_error, ble_state["error"]])) or None,
        "ble": dict(ble_state),
        "vision": pi_devices.camera_capabilities(),
        "native_devices": native_status_snapshot(),
    }


class WifiConnect(BaseModel):
    action: Literal["wifi.connect"]
    password: Annotated[str, Field(max_length=64)] = ""
    ssid: Annotated[str, Field(max_length=32)] = "RobotVASF"


class ConnectivityAction(BaseModel):
    action: Literal["wifi.disconnect", "bluetooth.accept", "bluetooth.reject", "bluetooth.disconnect", "bluetooth.cancel"]
    device_id: Annotated[str | None, Field(max_length=64)] = None
    ssid: Annotated[str | None, Field(max_length=32)] = None


@app.get("/api/connectivity/wifi")
def wifi_networks():
    try:
        return {"networks": connectivity.scan_wifi()}
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from None


@app.get("/api/connectivity/bluetooth")
def bluetooth_devices():
    try:
        adapter = connectivity.bluetooth_state()
        return {"devices": connectivity.bluetooth_devices(),
                "adapter_on": adapter["powered"],
                "ble_active": mode == "simulation" or os.environ.get("ROBOTVASF_SER_BLE") == "1",
                "adapter": adapter, "accepting": pairing.accepting}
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
                if request.ssid is not None and (connectivity.status().get('wifi_network') or {}).get('ssid') != request.ssid:
                    raise ValueError("A rede ativa mudou; atualize a lista antes de desconectar")
                connectivity.disconnect_wifi()
            case "bluetooth.accept" | "bluetooth.reject":
                connectivity.authorize_bluetooth(request.action == "bluetooth.accept")
            case "bluetooth.cancel":
                pairing.cancel_pending()
                return {"pairing": pairing.status()}
            case "bluetooth.disconnect":
                if request.device_id is None:
                    connectivity.disconnect_bluetooth()
                else:
                    connectivity.disconnect_bluetooth(request.device_id)
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from None
    return {**connectivity.status(), "pairing": pairing.status()}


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


@app.get("/api/diagnostics/timing")
def timing_diagnostics():
    result = {'executor': executor.timings.snapshot(), 'renewal_stalls': executor.renewal_probe.snapshot(),
              'gc_pauses': executor.renewal_probe.gc_snapshot(),
              'scheduler': getattr(executor, '_event_metrics', {})}
    if modules is not None and hasattr(modules, 'timing_status'):
        result['modules'] = modules.timing_status()
    return result


@app.get("/api/diagnostics/errors")
def diagnostic_errors():
    return {"errors": history.snapshot(), "capacity": 200}


@app.get("/api/diagnostics/executions")
def diagnostic_executions():
    return {"items": executions.snapshot(50), "capacity": executions.capacity}


@app.get("/api/pi/orientation/events")
async def orientation_events():
    async def changes():
        previous = None
        last_sent = 0.0
        while True:
            try:
                value = await asyncio.to_thread(pi_devices.orientation)
                event = {"orientation": value}
            except (OSError, ValueError) as error:
                event = {"error": str(error)}
            if event != previous:
                previous = event
                last_sent = time.monotonic()
                yield "data: " + json.dumps(event) + "\n\n"
            elif time.monotonic() - last_sent >= 2:
                last_sent = time.monotonic()
                yield ": keepalive\n\n"
            await asyncio.sleep(.1 if "orientation" in event else 2)
    return StreamingResponse(changes(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


from runtime.local_api import create_local_router
app.include_router(create_local_router(executor, mode))
