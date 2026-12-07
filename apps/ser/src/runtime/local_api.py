"""Local touchscreen management endpoints."""
import asyncio
import time
import json
import os
import subprocess
from typing import Literal
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from runtime.device_settings import settings
from runtime.projects import ProjectStore
from runtime.assets import MIME_TYPES
from runtime.file_browser import FileBrowser, executable_project
from runtime.release import application_version
from runtime import context
from runtime.video_frames import VideoFrames


class SettingChange(BaseModel):
    name: str | None = None
    volume: int | None = Field(default=None, ge=0, le=100)


class MediaPresentation(BaseModel):
    revision: int = Field(ge=0)
    state: Literal["completed", "error"]


class FileAction(BaseModel):
    action: Literal["mkdir", "rename", "copy", "move", "delete"]
    key: str = ""
    name: str = ""
    destination: str = ""


class MaintenanceAction(BaseModel):
    action: str


def create_local_router(executor, mode):
    router = APIRouter(prefix="/api/local")
    projects = ProjectStore(executor.assets.root)
    browser = FileBrowser(executor.assets, projects)
    video_frames = VideoFrames(executor.assets, context.display(),
        on_state=lambda revision, state: executor.media_state(revision, "video", state),
        on_error=executor.media_failed)

    def idle():
        if executor.status()["status"] == "running":
            raise HTTPException(409, "Pare a execução antes desta operação")

    def permitted(action):
        if mode == "simulation":
            return True
        try:
            return subprocess.run(["pkcheck", "--action-id", action, "--process", str(os.getpid())],
                                  capture_output=True, timeout=3).returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    @router.post("/media/state")
    def media_state(value: MediaPresentation):
        media = context.display().snapshot().get("media") or {}
        if media.get("kind") != "image" or media.get("revision") != value.revision:
            raise HTTPException(409, "A apresentação da imagem já mudou")
        if value.state == "error":
            executor.media_failed(value.revision)
        else:
            executor.media_state(value.revision, "image", "completed")
        return {"ok": True}

    @router.get("/camera/frame")
    def camera_frame():
        if not context.display().snapshot().get("camera"):
            raise HTTPException(409, "Câmera não está sendo exibida")
        camera = context.native().camera
        try:
            frame = camera.capture_preview(400, 300, 50_000) if hasattr(camera, "capture_preview") else (camera.capture(), "image/png")
        except (OSError, RuntimeError, ValueError) as error:
            raise HTTPException(503, str(error)) from None
        if frame is None:
            raise HTTPException(503, "Quadro da câmera ainda não disponível")
        data, mime = frame
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if hasattr(camera, "frame_rate"):
            headers["X-Camera-Fps"] = str(camera.frame_rate())
        return Response(data, media_type=mime, headers=headers)

    @router.get("/video/frame")
    def video_frame():
        try:
            data = video_frames.frame()
        except ValueError as error:
            raise HTTPException(409, str(error)) from None
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from None
        if data is None:
            raise HTTPException(503, "Preparando vídeo")
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @router.get("/settings")
    def snapshot():
        try:
            ip = subprocess.run(["hostname", "-I"], capture_output=True, text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            ip = ""
        return {**settings.snapshot(), "ip": ip or None, "version": application_version(),
                "reboot_available": permitted("org.freedesktop.login1.reboot"),
                "poweroff_available": permitted("org.freedesktop.login1.power-off"),
                "backlight_available": any(Path("/sys/class/backlight").glob("*/brightness"))}

    @router.patch("/settings")
    def change(value: SettingChange):
        try:
            if value.name is not None:
                settings.set_name(value.name)
            if value.volume is not None:
                settings.set_volume(value.volume)
            return settings.snapshot()
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise HTTPException(400, str(error)) from None

    @router.get("/module-readings/{address}/events")
    def module_reading_events(address: int):
        if not 1 <= address <= 47:
            raise HTTPException(400, "Endereço de módulo inválido")
        async def changes():
            previous = None
            last_sent = 0.0
            while True:
                try:
                    if executor._modules is None:
                        raise ValueError("SPI indisponível")
                    event = {'value': await asyncio.to_thread(executor._modules.readings, address)}
                except (OSError, ValueError, RuntimeError, LookupError) as error:
                    event = {'error': str(error)}
                if event != previous:
                    previous = event
                    last_sent = time.monotonic()
                    yield 'data: ' + json.dumps(event) + '\n\n'
                elif time.monotonic() - last_sent >= 2:
                    last_sent = time.monotonic()
                    yield ': keepalive\n\n'
                await asyncio.sleep(.5)
        return StreamingResponse(changes(), media_type='text/event-stream', headers={'Cache-Control':'no-cache', 'X-Accel-Buffering':'no'})

    @router.get("/browser")
    def browse(directory: str = ""):
        try:
            return browser.list(directory)
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from None

    @router.post("/browser/action")
    def file_action(value: FileAction):
        idle()
        try:
            return browser.action(value.action, value.key, value.name, value.destination)
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from None

    @router.post("/projects/{identifier}/run")
    def run_project(identifier: str, tasks: BackgroundTasks):
        idle()
        try:
            program = executable_project(json.loads(projects.read(identifier)), executor.assets)
            program_id = executor.upload(program)
            execution_id = executor.prepare_start(program_id)
            tasks.add_task(executor.execute_reserved, execution_id)
            return {"execution_id": execution_id, "status": "running"}
        except (ValueError, OSError, LookupError) as error:
            raise HTTPException(400, str(error)) from None

    @router.get("/projects")
    def list_projects():
        return {"items": projects.list()}

    @router.get("/projects/{identifier}")
    def read_project(identifier: str):
        try:
            return json.loads(projects.read(identifier))
        except (ValueError, OSError) as error:
            raise HTTPException(404, str(error)) from None

    @router.delete("/projects/{identifier}")
    def delete_project(identifier: str):
        idle()
        try:
            projects.delete(identifier)
            return {"ok": True}
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from None

    @router.get("/files")
    def list_files():
        return {"items": executor.assets.list()}

    @router.get("/files/{digest}/{name}")
    def read_file(digest: str, name: str):
        try:
            path = executor.assets.resolve(digest, name)
            return FileResponse(path, media_type=MIME_TYPES[path.suffix.lower()],
                                headers={"X-Content-Type-Options": "nosniff"})
        except (ValueError, OSError) as error:
            raise HTTPException(404, str(error)) from None

    @router.get("/video-preview/{digest}/{name}")
    def preview_video_frame(digest: str, name: str, at_ms: int = Query(default=0, ge=0, le=3_600_000)):
        try:
            path = executor.assets.resolve(digest, name)
            if path.suffix.lower() != ".mp4":
                raise ValueError("Selecione um arquivo de vídeo")
            import cv2
            capture = cv2.VideoCapture(str(path))
            if not capture.isOpened():
                raise RuntimeError("Vídeo indisponível")
            try:
                capture.set(cv2.CAP_PROP_POS_MSEC, at_ms)
                ok, image = capture.read()
                if not ok and at_ms:
                    capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                    ok, image = capture.read()
                if not ok:
                    raise RuntimeError("Quadro de vídeo indisponível")
                image = cv2.resize(image, (400, 300), interpolation=cv2.INTER_AREA)
                encoded, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
                if not encoded:
                    raise RuntimeError("Falha ao codificar vídeo")
                return Response(buffer.tobytes(), media_type="image/jpeg", headers={"Cache-Control": "no-store"})
            finally:
                capture.release()
        except (ValueError, OSError) as error:
            raise HTTPException(404, str(error)) from None
        except RuntimeError as error:
            raise HTTPException(503, str(error)) from None

    @router.post("/audio-preview/{digest}/{name}")
    def preview_audio(digest: str, name: str):
        try:
            path = executor.assets.resolve(digest, name)
            if path.suffix.lower() != ".wav":
                raise ValueError("Selecione um arquivo WAV")
            executor.preview_audio(path)
            return {"ok": True}
        except (ValueError, OSError, subprocess.SubprocessError) as error:
            raise HTTPException(400, str(error)) from None

    @router.delete("/audio-preview")
    def stop_audio_preview():
        executor.stop_audio_preview()
        return {"ok": True}

    @router.delete("/files/{name}")
    def delete_file(name: str):
        idle()
        try:
            executor.assets.delete(name)
            return {"ok": True}
        except (ValueError, OSError) as error:
            raise HTTPException(400, str(error)) from None

    @router.post("/stop")
    def stop():
        executor.stop()
        return executor.status()

    @router.post("/maintenance")
    def maintenance(value: MaintenanceAction):
        idle()
        if value.action not in ("reboot", "poweroff"):
            raise HTTPException(400, "Ação inválida")
        if mode == "simulation":
            return {"simulated": True}
        try:
            subprocess.run(["systemctl", value.action], check=True, capture_output=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            raise HTTPException(503, "Sistema não autorizou a operação: " + str(error)) from None
        return {"ok": True}

    return router
