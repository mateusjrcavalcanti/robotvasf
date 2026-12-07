import io
from collections import deque
import logging
import math
from pathlib import Path
import re
import shutil
import subprocess
from threading import Event, Lock, Thread
import time
import unicodedata

from runtime.vision.catalog import (
    coco_class_id,
    MODELS_DIR,
    installed_modes,
    normalize_coco_detection_label,
    resolve_model_path,
)

LOGGER = logging.getLogger(__name__)


class Imx500Camera:
    """Adaptador persistente para Raspberry Pi AI Camera (Sony IMX500) via Picamera2."""

    def __init__(self):
        self._lifecycle_lock = Lock()
        self._state_lock = Lock()
        self._mode: str | None = None
        self._loading = False
        self._imx500 = None
        self._camera = None
        self._thread: Thread | None = None
        self._stop_event = Event()
        self._ready_event = Event()
        self._capture_lock = Lock()
        self._capture_call_lock = Lock()
        self._capture_pending: tuple[Event, list, object] | None = None
        self._snapshot: dict | None = None
        self._frame_id = 0
        self._inference_times = deque(maxlen=60)
        self._classification_lock = Lock()
        self._classification_roi: tuple[int, int, int, int] | None = None
        self._classification_roi_ready_after = 0.0
        self._segment_mask = None
        self._lores_enabled = False
        self._lores_frame = None
        self._lores_timestamp = 0.0
        self._error: str | None = None
        self._frame_times = deque(maxlen=60)
        self._startup_timing: dict | None = None
        self._first_preview_at: float | None = None
        self._native_preview = False
        self._display_provider = None
        self._media_resolver = None
        self._media_failed = None
        self._media_key = None
        self._media_frame = None
        self._media_generation = 0
        self._media_error = None
        self._media_scaled = None
        self._media_scaled_key = None
        self._media_lock = Lock()
        self._media_worker: Thread | None = None
        self._media_stop = Event()
        self._display_thread: Thread | None = None
        self._display_stop = Event()
        self._display_failed = None

    def frame_rate(self) -> float:
        with self._state_lock:
            now = time.monotonic()
            recent = [stamp for stamp in self._frame_times if now - stamp <= 2.0]
        return round((len(recent) - 1) / (recent[-1] - recent[0]), 1) if len(recent) > 1 and recent[-1] > recent[0] else 0.0

    @staticmethod
    def _drm_display_size() -> tuple[int, int]:
        """Read the KMS mode after Cage exits; it may differ from its Wayland mode."""
        try:
            result = subprocess.run(["kmsprint"], capture_output=True, text=True, timeout=3, check=True)
            match = re.search(r"(?m)^\s+Crtc\s+\d+\s+\(\d+\)\s+(\d+)x(\d+)@", result.stdout)
            if match:
                return int(match.group(1)), int(match.group(2))
        except (OSError, subprocess.SubprocessError):
            pass
        try:
            width, height = Path("/sys/class/graphics/fb0/virtual_size").read_text().strip().split(",")
            return int(width), int(height)
        except (OSError, ValueError):
            return 800, 480

    @staticmethod
    def _hardware_ready() -> tuple[bool, dict[str, bool], bool]:
        firmware_paths = [Path("/lib/firmware/imx500_loader.fpk"), Path("/lib/firmware/imx500_firmware.fpk")]
        firmware = {path.name: path.is_file() for path in firmware_paths}
        kernel_driver = Path("/sys/bus/i2c/drivers/imx500").exists()
        return kernel_driver and all(firmware.values()), firmware, kernel_driver

    def capabilities(self) -> dict:
        available, _, _ = self._hardware_ready()
        with self._state_lock:
            active_mode = self._mode
            loading = self._loading
            error = self._error
            startup_timing = dict(self._startup_timing) if self._startup_timing is not None else None
            now = time.monotonic()
            frame_times = [stamp for stamp in self._frame_times if now - stamp <= 2]
            result_times = [stamp for stamp in self._inference_times if now - stamp <= 5]
            snapshot = self._snapshot
            frame_id = self._frame_id
        def fps(stamps):
            return round((len(stamps) - 1) / (stamps[-1] - stamps[0]), 1) if len(stamps) > 1 and stamps[-1] > stamps[0] else 0.0
        installed = installed_modes()
        implemented = ["conventional", "objects", "classification", "segmentation", "poses"]
        return {
            "available": available,
            "active_mode": active_mode,
            "loading": loading,
            "camera_fps": fps(frame_times),
            "inference_fps": fps(result_times),
            "frame_id": frame_id,
            "result_age_ms": round((now - snapshot["timestamp"]) * 1000) if snapshot else None,
            "installed_modes": installed,
            "implemented_modes": implemented,
            "ready_modes": [mode for mode in installed if mode in implemented] if available else [],
            "mode_status": {mode: {
                "installed": mode in installed,
                "implemented": mode in implemented,
                "ready": available and mode in installed and mode in implemented,
                "reason": ("Câmera IMX500 indisponível" if not available else
                           "Modelo não instalado" if mode not in installed else
                           "Modo ainda não implementado" if mode not in implemented else None),
            } for mode in ("conventional", "objects", "poses", "classification", "segmentation")},
            "models_dir": MODELS_DIR,
            "error": error,
            "startup_timing": startup_timing,
        }

    def status(self) -> dict:
        _, firmware, kernel_driver = self._hardware_ready()
        caps = self.capabilities()
        return {
            "model": "Raspberry Pi AI Camera IMX500",
            "firmware": firmware,
            "kernel_driver": kernel_driver,
            "rpicam": shutil.which("rpicam-still") is not None,
            **caps,
        }

    def _stop_session_unlocked(self) -> None:
        self._display_provider = None
        self._display_failed = None
        self._display_stop.set()
        display_thread = self._display_thread
        if display_thread is not None and display_thread.is_alive():
            display_thread.join(timeout=2.0)
        self._display_thread = None
        self._media_stop.set()
        worker = self._media_worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=2.0)
        self._media_worker = None
        with self._media_lock:
            self._media_key = None
            self._media_frame = None
            self._media_error = None
            self._media_scaled = None
            self._media_scaled_key = None
        self._stop_event.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        with self._capture_lock:
            pending = self._capture_pending
            self._capture_pending = None
        if pending is not None:
            done_event, result_box, _ = pending
            result_box[:] = [None, "Sessão da câmera encerrada"]
            done_event.set()
        with self._state_lock:
            camera = self._camera
            self._camera = None
            self._imx500 = None
            self._thread = None
            self._mode = None
            self._snapshot = None
            self._frame_id = 0
            self._inference_times.clear()
            self._classification_roi = None
            self._classification_roi_ready_after = 0.0
            self._segment_mask = None
            self._lores_enabled = False
            self._lores_frame = None
            self._lores_timestamp = 0.0
            self._frame_times.clear()
            self._loading = False
            self._native_preview = False
            self._display_provider = None
            self._media_resolver = None
            self._media_failed = None
        if camera is not None:
            try:
                camera.stop()
            except Exception:
                pass
            try:
                camera.stop_preview()
            except Exception:
                pass
            try:
                camera.close()
            except Exception:
                pass

    def close(self) -> None:
        with self._lifecycle_lock:
            self._stop_session_unlocked()

    @staticmethod
    def _display_rect(state, width, height):
        target_width = max(1, min(width, round(float(state.get("width", 800)) * width / 800)))
        target_height = max(1, min(height, round(float(state.get("height", 480)) * height / 480)))
        position = state.get("position", "center")
        x = round(float(state.get("x", 0)) * width / 800) if position == "custom" else (
            0 if position.endswith("left") else width - target_width if position.endswith("right") else (width - target_width) // 2)
        y = round(float(state.get("y", 0)) * height / 480) if position == "custom" else (
            0 if position.startswith("top") else height - target_height if position.startswith("bottom") else (height - target_height) // 2)
        x, y = max(0, min(width - 1, x)), max(0, min(height - 1, y))
        return x, y, min(target_width, width - x), min(target_height, height - y)

    @staticmethod
    def _text_slots(state, width, height, line_height, char_width):
        texts = state.get("texts")
        if texts is None:
            texts = [{"text": state["text"], "position": "center"}] if state.get("text") else []
        slot_width = max(1, (width - 32) // 3)
        max_chars = max(1, (slot_width - 12) // char_width)
        for item in texts:
            words = unicodedata.normalize("NFKD", str(item.get("text", ""))).encode("ascii", "ignore").decode()
            if not words:
                continue
            lines = [words[index:index + max_chars] for index in range(0, len(words), max_chars)][:5]
            box_height = min(height, len(lines) * line_height + 12)
            position = item.get("position", "center")
            x = 8 if position.endswith("left") else width - slot_width - 8 if position.endswith("right") else (width - slot_width) // 2
            y = 8 if position.startswith("top") else height - box_height - 8 if position.startswith("bottom") else (height - box_height) // 2
            yield x, y, slot_width, box_height, lines

    def _load_media(self, media):
        key = (media["kind"], media["sha256"], media["name"], media["revision"])
        with self._media_lock:
            if self._media_key == key:
                return
            self._media_key = key
            self._media_frame = None
            self._media_error = None
            self._media_scaled = None
            self._media_scaled_key = None
        self._media_stop.set()
        worker = self._media_worker
        if worker is not None and worker.is_alive():
            worker.join(timeout=.1)
        self._media_stop = Event()
        stop = self._media_stop
        resolver = self._media_resolver
        if resolver is None:
            return

        def notify(state):
            owner = getattr(self._media_failed, "__self__", None)
            callback = getattr(owner, "media_state", None)
            if callback is not None and not stop.is_set():
                callback(media["revision"], media["kind"], state)

        def decode():
            import cv2
            try:
                path = str(resolver(media["sha256"], media["name"]))
                if media["kind"] == "image":
                    frame = cv2.imread(path)
                    if frame is None:
                        raise RuntimeError(f"Não foi possível abrir a imagem: {media['name']}")
                    if not stop.is_set():
                        with self._media_lock:
                            if self._media_key == key:
                                self._media_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                                self._media_generation += 1
                                self._media_scaled_key = None
                    notify("completed")
                    return
                capture = cv2.VideoCapture(path)
                try:
                    fps = capture.get(cv2.CAP_PROP_FPS)
                    if not math.isfinite(fps) or fps <= 0:
                        fps = 15
                    interval = 1 / max(1, min(fps, 15))
                    if not capture.isOpened():
                        raise RuntimeError(f"Não foi possível abrir o vídeo: {media['name']}")
                    notified = False
                    while not stop.is_set():
                        started = time.monotonic()
                        ok, frame = capture.read()
                        if not ok:
                            if media.get("loop") and capture.get(cv2.CAP_PROP_POS_FRAMES) > 0:
                                if capture.set(cv2.CAP_PROP_POS_FRAMES, 0):
                                    continue
                            notify("completed")
                            break
                        if not notified:
                            notify("started")
                            notified = True
                        with self._media_lock:
                            if self._media_key != key:
                                break
                            self._media_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                            self._media_generation += 1
                            self._media_scaled_key = None
                        stop.wait(max(0, interval - (time.monotonic() - started)))
                finally:
                    capture.release()
            except Exception:
                notify("failed")
                LOGGER.exception("Falha ao decodificar mídia da tela nativa")
                with self._media_lock:
                    if self._media_key == key:
                        self._media_error = "Midia indisponivel"
                if self._media_failed is not None and not stop.is_set():
                    self._media_failed(media["revision"])

        self._media_worker = Thread(target=decode, daemon=True, name="ser-display-media")
        self._media_worker.start()

    def _hide_media(self):
        with self._media_lock:
            if self._media_key is None:
                return
            self._media_key = None
            self._media_frame = None
            self._media_error = None
            self._media_scaled = None
            self._media_scaled_key = None
        self._media_stop.set()

    def _render_native_image(self, image, state, detections) -> None:
        import cv2
        media = state.get("media")
        if media is None:
            self._hide_media()
        loading = not state.get("camera") and media is None
        height, width = image.shape[:2]
        x0, y0, draw_width, draw_height = self._display_rect(state, width, height)
        if media is not None:
            self._load_media(media)
            with self._media_lock:
                media_frame = self._media_frame
                media_error = self._media_error
                scaled_key = (id(media_frame), draw_width, draw_height)
                scaled = self._media_scaled if self._media_scaled_key == scaled_key else None
            image[:] = 0
            if media_frame is not None:
                if scaled is None:
                    scaled = cv2.resize(media_frame, (draw_width, draw_height), interpolation=cv2.INTER_AREA)
                    with self._media_lock:
                        if self._media_frame is media_frame:
                            self._media_scaled = scaled
                            self._media_scaled_key = scaled_key
                image[y0:y0 + draw_height, x0:x0 + draw_width, :3] = scaled[:, :, :3]
            elif media_error:
                cv2.putText(image, media_error, (x0 + 10, y0 + 30),
                            cv2.FONT_HERSHEY_SIMPLEX, .65, (255, 255, 255), 2)
        elif state.get("camera"):
            # The camera remains the DRM source; resize before clearing the full frame.
            if (x0, y0, draw_width, draw_height) != (0, 0, width, height):
                camera_frame = cv2.resize(image, (draw_width, draw_height), interpolation=cv2.INTER_AREA)
                image[:] = 0
                image[y0:y0 + draw_height, x0:x0 + draw_width, :3] = camera_frame[:, :, :3]
        else:
            image[:] = 0
        if loading and self._loading:
            cv2.rectangle(image, (0, 0), (width, 48), (0, 0, 0), -1)
            cv2.putText(image, "Iniciando tela...", (12, 31),
                        cv2.FONT_HERSHEY_SIMPLEX, .65, (255, 255, 255), 2)
            return
        if state.get("camera") and media is None and state["camera"].get("overlay"):
            with self._state_lock:
                segment_mask = self._segment_mask if self._mode == "segmentation" else None
                poses = list(self._snapshot.get("poses", [])) if self._mode == "poses" and self._snapshot else []
            if segment_mask is not None:
                resized_mask = cv2.resize(segment_mask, (draw_width, draw_height),
                                          interpolation=cv2.INTER_NEAREST)
                region = image[y0:y0 + draw_height, x0:x0 + draw_width, :3]
                tinted = region.copy()
                tinted[resized_mask > 0] = (0, 190, 255)
                image[y0:y0 + draw_height, x0:x0 + draw_width, :3] = \
                    cv2.addWeighted(tinted, .32, region, .68, 0)
            limbs = ((5, 6), (5, 7), (7, 9), (6, 8), (8, 10), (5, 11), (6, 12),
                     (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (0, 1), (0, 2),
                     (1, 3), (2, 4))
            for pose in poses:
                points = pose.get("keypoints", [])
                def position(index):
                    if index >= len(points) or float(points[index].get("confidence", 0)) < .3:
                        return None
                    return (x0 + round(float(points[index]["x"]) * draw_width / 100),
                            y0 + round(float(points[index]["y"]) * draw_height / 100))
                for first, second in limbs:
                    a, b = position(first), position(second)
                    if a is not None and b is not None:
                        cv2.line(image, a, b, (0, 255, 255), 2)
                for index in range(min(17, len(points))):
                    at = position(index)
                    if at is not None:
                        cv2.circle(image, at, 3, (255, 255, 0), -1)
            for detection in detections:
                if float(detection.get("confidence", 0.0)) * 100 < float(state["camera"].get("min_confidence", 50)):
                    continue
                box = detection.get("box", {})
                x = x0 + int(float(box.get("x", 0)) * draw_width)
                y = y0 + int(float(box.get("y", 0)) * draw_height)
                right = x0 + int((float(box.get("x", 0)) + float(box.get("width", 0))) * draw_width)
                bottom = y0 + int((float(box.get("y", 0)) + float(box.get("height", 0))) * draw_height)
                cv2.rectangle(image, (x, y), (right, bottom), (0, 255, 0), 2)
                label = f'{detection.get("label", "objeto")} {float(detection.get("confidence", 0)) * 100:.0f}%'
                label = unicodedata.normalize("NFKD", label).encode("ascii", "ignore").decode()
                cv2.putText(image, label, (x + 2, max(18, y - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, .55, (0, 0, 0), 4)
                cv2.putText(image, label, (x + 2, max(18, y - 5)),
                            cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1)
        for x, y, box_width, box_height, lines in self._text_slots(state, width, height, 25, 12):
            if state.get("camera") or media is not None:
                cv2.rectangle(image, (x, y), (x + box_width, y + box_height), (0, 0, 0), -1)
            for index, line in enumerate(lines):
                cv2.putText(image, line, (x + 6, y + 23 + index * 25),
                            cv2.FONT_HERSHEY_SIMPLEX, .65, (255, 255, 255), 2)
        if state.get("camera"):
            cv2.putText(image, f'{self.frame_rate():.1f} FPS', (width - 105, 24),
                        cv2.FONT_HERSHEY_SIMPLEX, .55, (255, 255, 255), 1)

    def _annotate_native_frame(self, request) -> None:
        with self._state_lock:
            if self._first_preview_at is None:
                self._first_preview_at = time.monotonic()
        provider = self._display_provider
        if provider is None:
            return
        from picamera2 import MappedArray
        state = provider()
        with self._state_lock:
            snapshot = self._snapshot
        detections = snapshot.get("detections", []) if snapshot else []
        with MappedArray(request, "main") as frame:
            self._render_native_image(frame.array, state, detections)

    def _display_only_loop(self, ready: Event, errors: list) -> None:
        try:
            import pykms

            card = pykms.Card()
            resources = pykms.ResourceManager(card)
            connector = resources.reserve_connector()
            crtc = resources.reserve_crtc(connector)
            modes = [mode for mode in connector.get_modes()
                     if mode.hdisplay >= 800 and mode.vdisplay >= 480 and mode.vrefresh <= 75]
            mode = min(modes, key=lambda value: (value.hdisplay * value.vdisplay,
                                                 abs(value.vrefresh - 60))) if modes else connector.get_default_mode()
            framebuffer = pykms.DumbFramebuffer(card, mode.hdisplay, mode.vdisplay,
                                                 pykms.PixelFormat.XRGB8888)
            pixels = framebuffer.map(0).cast("B")
            empty = bytes(len(pixels))
            pixels[:] = empty
            framebuffer.flush()
            if crtc.set_mode(connector, framebuffer, mode) != 0:
                raise RuntimeError("Não foi possível iniciar a tela DRM")
            ready.set()
            scale = min(mode.hdisplay / 800, mode.vdisplay / 480)
            output_width, output_height = round(800 * scale), round(480 * scale)
            output_x = (mode.hdisplay - output_width) // 2
            output_y = (mode.vdisplay - output_height) // 2
            previous = None
            while not self._display_stop.wait(.04):
                provider = self._display_provider
                if provider is None:
                    break
                state = provider()
                with self._media_lock:
                    media_generation = self._media_generation
                    media_error = self._media_error
                marker = (state.get("revision"), media_generation, media_error)
                if marker == previous:
                    continue
                previous = marker
                pixels[:] = empty
                x, y, width, height = self._display_rect(state, output_width, output_height)
                x += output_x
                y += output_y
                media = state.get("media")
                if media is not None:
                    self._load_media(media)
                    with self._media_lock:
                        frame = self._media_frame
                        media_error = self._media_error
                    if frame is not None:
                        import cv2
                        picture = cv2.cvtColor(cv2.resize(frame, (width, height),
                                                           interpolation=cv2.INTER_AREA),
                                               cv2.COLOR_RGB2BGRA).tobytes()
                        stride = framebuffer.stride(0)
                        row_bytes = width * 4
                        for row in range(height):
                            pixels[(y + row) * stride + x * 4:(y + row) * stride + (x + width) * 4] = \
                                picture[row * row_bytes:(row + 1) * row_bytes]
                    elif media_error:
                        pykms.draw_text(framebuffer, x + 10, y + 16, media_error, pykms.white)
                for text_x, text_y, _box_width, _box_height, lines in self._text_slots(state, output_width, output_height, 16, 8):
                    for index, line in enumerate(lines):
                        pykms.draw_text(framebuffer, output_x + text_x + 6, output_y + text_y + 10 + index * 16, line, pykms.white)
                framebuffer.flush()
        except Exception as error:
            errors.append(error)
            LOGGER.exception("Falha na tela DRM sem câmera")
            if ready.is_set() and self._display_failed is not None and not self._display_stop.is_set():
                self._display_failed(str(error))
        finally:
            ready.set()

    def start_display_only(self, display_provider, media_resolver=None, media_failed=None,
                           display_failed=None,
                           preserve_camera=False) -> None:
        with self._lifecycle_lock:
            if not preserve_camera:
                self._stop_session_unlocked()
            self._display_provider = display_provider
            self._media_resolver = media_resolver
            self._media_failed = media_failed
            self._display_failed = display_failed
            self._display_stop.clear()
            ready = Event()
            errors = []
            worker = Thread(target=self._display_only_loop, args=(ready, errors),
                            daemon=True, name="ser-display-drm")
            self._display_thread = worker
            worker.start()
            if not ready.wait(12):
                self._stop_session_unlocked()
                raise RuntimeError("Tempo limite ao iniciar a tela DRM")
            if errors:
                self._stop_session_unlocked()
                raise RuntimeError(f"Tela DRM indisponível: {errors[0]}")

    def ensure_mode(self, mode: str, cancel=None, native_preview: bool | None = None, display_provider=None,
                    media_resolver=None, media_failed=None) -> None:
        with self._state_lock:
            switching_model = self._mode is not None and self._mode != mode
        for attempt in range(2 if switching_model else 1):
            try:
                return self._ensure_mode_once(mode, cancel, native_preview, display_provider,
                                              media_resolver, media_failed)
            except RuntimeError as error:
                if (attempt or "sem inferência disponível dentro do tempo limite" not in str(error)
                        or (cancel is not None and cancel.is_set())):
                    raise
                LOGGER.warning("IMX500 sem resposta após trocar para %s; repetindo a carga uma vez", mode)

    def _ensure_mode_once(self, mode: str, cancel=None, native_preview: bool | None = None, display_provider=None,
                          media_resolver=None, media_failed=None) -> None:
        if mode not in {"conventional", "objects", "classification", "segmentation", "poses"}:
            raise ValueError(f"Modo de visão ainda não suportado no hardware: {mode}")
        with self._lifecycle_lock:
            with self._state_lock:
                if (
                    self._mode == mode
                    and self._camera is not None
                    and self._thread is not None
                    and self._thread.is_alive()
                    and self._error is None
                    and (native_preview is None or self._native_preview == native_preview)
                ):
                    return
            self._stop_session_unlocked()
            native_preview = bool(native_preview)
            if cancel is not None and cancel.is_set():
                raise ValueError("Execução interrompida")

            started_at = time.monotonic()
            model_path = None
            if mode != "conventional":
                model_path = resolve_model_path(mode)
                if model_path is None:
                    raise RuntimeError(
                        f"Modelo .rpk para o modo '{mode}' não encontrado em {MODELS_DIR}. "
                        "Execute a preparação do sistema ou configure ROBOTVASF_SER_IMX500_MODEL."
                    )
            resolved_at = time.monotonic()

            from picamera2 import Picamera2
            import_ready_at = time.monotonic()

            with self._state_lock:
                self._loading = True
                self._error = None
            self._stop_event.clear()
            self._ready_event.clear()
            self._first_preview_at = None
            model_ready_at = import_ready_at
            configured_at = import_ready_at
            preview_ready_at = import_ready_at
            capture_started_at = import_ready_at

            imx500 = None
            camera = None
            try:
                if model_path is not None:
                    from picamera2.devices import IMX500

                    imx500 = IMX500(str(model_path))
                    model_ready_at = time.monotonic()
                    if cancel is not None and cancel.is_set():
                        raise ValueError("Execução interrompida")
                    camera = Picamera2(imx500.camera_num)
                    intrinsics = getattr(imx500, "network_intrinsics", None)
                    controls = {}
                    if intrinsics is not None and getattr(intrinsics, "inference_rate", None):
                        controls["FrameRate"] = intrinsics.inference_rate
                    config = camera.create_preview_configuration(
                        main={"size": (640, 480), "format": "RGB888"},
                        lores={"size": (320, 240), "format": "YUV420"},
                        controls=controls,
                        buffer_count=3,
                    )
                else:
                    camera = Picamera2()
                    config = camera.create_preview_configuration(
                        main={"size": (640, 480), "format": "RGB888"},
                        lores={"size": (320, 240), "format": "YUV420"},
                        buffer_count=3,
                    )
                camera.configure(config)
                configured_at = time.monotonic()
                if native_preview:
                    from picamera2 import Preview
                    self._display_provider = display_provider
                    self._media_resolver = media_resolver
                    self._media_failed = media_failed
                    camera.post_callback = self._annotate_native_frame
                    screen_width, screen_height = self._drm_display_size()
                    camera.start_preview(Preview.DRM, x=0, y=0,
                                         width=screen_width, height=screen_height)
                preview_ready_at = time.monotonic()
                camera.start()
                capture_started_at = time.monotonic()
            except Exception as error:
                if camera is not None:
                    try:
                        camera.stop_preview()
                    except Exception:
                        pass
                    try:
                        camera.close()
                    except Exception:
                        pass
                with self._state_lock:
                    self._loading = False
                    self._error = str(error)
                    self._display_provider = None
                    self._media_resolver = None
                    self._media_failed = None
                raise

            thread = Thread(
                target=self._capture_loop,
                args=(mode, imx500, camera),
                daemon=True,
                name="ser-camera-loop",
            )
            with self._state_lock:
                self._mode = mode
                self._imx500 = imx500
                self._camera = camera
                self._native_preview = native_preview
                self._thread = thread
            thread.start()

            deadline = time.monotonic() + 90.0
            while not self._ready_event.is_set():
                if cancel is not None and cancel.is_set():
                    self._stop_session_unlocked()
                    raise ValueError("Execução interrompida")
                message = None
                with self._state_lock:
                    if self._error is not None:
                        message = self._error
                if message is not None:
                    self._stop_session_unlocked()
                    raise RuntimeError(message)
                if time.monotonic() >= deadline:
                    self._stop_session_unlocked()
                    raise RuntimeError("IMX500 sem inferência disponível dentro do tempo limite")
                self._ready_event.wait(0.05)

            message = None
            with self._state_lock:
                if self._error is not None:
                    message = self._error
            if message is not None:
                self._stop_session_unlocked()
                raise RuntimeError(message)

            with self._state_lock:
                self._loading = False
                ready_at = time.monotonic()
                self._startup_timing = {
                    "mode": mode,
                    "native_preview": native_preview,
                    "resolve_ms": round((resolved_at - started_at) * 1000),
                    "import_ms": round((import_ready_at - resolved_at) * 1000),
                    "model_ms": round((model_ready_at - import_ready_at) * 1000),
                    "configure_ms": round((configured_at - model_ready_at) * 1000),
                    "preview_ms": round((preview_ready_at - configured_at) * 1000),
                    "capture_start_ms": round((capture_started_at - preview_ready_at) * 1000),
                    "first_preview_ms": round((self._first_preview_at - started_at) * 1000)
                    if self._first_preview_at is not None else None,
                    "first_result_ms": round((ready_at - capture_started_at) * 1000),
                    "total_ms": round((ready_at - started_at) * 1000),
                }
            LOGGER.info("IMX500 modo %s pronto em %.1fs (prévia DRM=%s)",
                        mode, time.monotonic() - started_at, native_preview)

    def attach_native_preview(self, display_provider, media_resolver=None, media_failed=None) -> None:
        """Switch an active headless camera from NullPreview to DRM without reloading IMX500."""
        from picamera2 import Preview

        with self._lifecycle_lock:
            with self._state_lock:
                camera = self._camera
                previous_thread = self._thread
                mode = self._mode
                imx500 = self._imx500
                active = camera is not None and previous_thread is not None and previous_thread.is_alive()
                if not active or self._error is not None:
                    raise RuntimeError("Câmera não está pronta para a prévia nativa")
                if self._native_preview:
                    return
            self._stop_event.set()
            previous_thread.join(timeout=5)
            if previous_thread.is_alive():
                self._stop_event.clear()
                raise RuntimeError("Captura da câmera não parou para trocar a prévia")
            camera.stop()
            camera.stop_preview()
            self._display_provider = display_provider
            self._media_resolver = media_resolver
            self._media_failed = media_failed
            camera.post_callback = self._annotate_native_frame
            try:
                width, height = self._drm_display_size()
                camera.start_preview(Preview.DRM, x=0, y=0, width=width, height=height)
                camera.start()
            except Exception:
                camera.post_callback = None
                self._display_provider = None
                self._media_resolver = None
                self._media_failed = None
                camera.start_preview(False)
                camera.start()
                self._stop_event.clear()
                thread = Thread(target=self._capture_loop, args=(mode, imx500, camera),
                                daemon=True, name="ser-camera-loop")
                self._thread = thread
                thread.start()
                raise
            self._stop_event.clear()
            thread = Thread(target=self._capture_loop, args=(mode, imx500, camera),
                            daemon=True, name="ser-camera-loop")
            self._thread = thread
            thread.start()
            with self._state_lock:
                self._native_preview = True

    def _extract_objects(self, imx500, camera, metadata) -> list[dict] | None:
        outputs = imx500.get_outputs(metadata, add_batch=True)
        if outputs is None:
            return None
        if len(outputs) < 3:
            raise RuntimeError("Modelo incompatível: esperado detector pós-processado com caixas, scores e classes")
        boxes, scores, classes = outputs[0][0], outputs[1][0], outputs[2][0]
        intrinsics = getattr(imx500, "network_intrinsics", None)
        labels = getattr(intrinsics, "labels", None) if intrinsics is not None else None
        bbox_normalization = bool(getattr(intrinsics, "bbox_normalization", False)) if intrinsics is not None else False
        bbox_order = getattr(intrinsics, "bbox_order", None) if intrinsics is not None else None
        input_h = None
        if bbox_normalization and hasattr(imx500, "get_input_size"):
            input_size = imx500.get_input_size()
            if input_size and len(input_size) >= 2 and input_size[1]:
                input_h = float(input_size[1])
        detections = []
        for box, score, category in zip(boxes, scores, classes):
            conf = float(score)
            if conf < 0.2:
                continue
            model_class_id = int(category)
            raw_label = None
            if labels and 0 <= model_class_id < len(labels):
                raw_label = str(labels[model_class_id])
                if raw_label.strip() == "-":
                    continue
            coords = [float(v) for v in box]
            if input_h:
                coords = [v / input_h for v in coords]
            if bbox_order == "xy":
                coords = [coords[1], coords[0], coords[3], coords[2]]
            x, y, width, height = imx500.convert_inference_coords(coords, metadata, camera)
            label_en, label_pt = normalize_coco_detection_label(model_class_id, raw_label)
            class_id = coco_class_id(raw_label)
            if class_id is None:
                class_id = model_class_id
            detections.append({
                "class_id": class_id,
                "model_class_id": model_class_id,
                "label": label_pt,
                "label_en": label_en,
                "label_pt": label_pt,
                "confidence": conf,
                "box": {
                    "x": x / 640.0,
                    "y": y / 480.0,
                    "width": width / 640.0,
                    "height": height / 480.0,
                },
            })
        return detections

    def _extract_classifications(self, imx500, metadata) -> list[dict] | None:
        outputs = imx500.get_outputs(metadata)
        if outputs is None:
            return None
        if len(outputs) < 1:
            raise RuntimeError("Modelo incompatível: classificação sem vetor de classes")
        scores = [float(value) for value in outputs[0].ravel()]
        if not scores:
            raise RuntimeError("Modelo incompatível: vetor de classificação vazio")
        intrinsics = getattr(imx500, "network_intrinsics", None)
        if bool(getattr(intrinsics, "softmax", False)):
            peak = max(scores)
            weights = [math.exp(value - peak) for value in scores]
            total = sum(weights)
            scores = [value / total for value in weights]
        labels = list(getattr(intrinsics, "labels", None) or [])
        if len(labels) == len(scores) + 1:
            labels = labels[1:]
        if labels and len(labels) != len(scores):
            raise RuntimeError("Modelo incompatível: número de rótulos diferente da saída")
        top = sorted(range(len(scores)), key=lambda index: scores[index], reverse=True)[:5]
        return [{
            "class_id": int(index),
            "label": str(labels[index]).split(":", 1)[-1].strip() if labels else str(index),
            "confidence": float(scores[index]),
        } for index in top]

    def _extract_segments(self, imx500, metadata) -> list[dict] | None:
        """Resume a máscara VOC no processo da câmera, sem enviá-la pelo IPC/BLE."""
        outputs = imx500.get_outputs(metadata)
        if outputs is None:
            return None
        if not outputs:
            raise RuntimeError("Modelo de segmentação sem máscara")
        import numpy as np
        mask = np.asarray(outputs[0])
        if mask.ndim == 3 and mask.shape[0] == 1:
            mask = mask[0]
        if mask.ndim != 2:
            raise RuntimeError(f"Formato de máscara incompatível: {mask.shape}")
        return self._summarize_mask(mask), mask.astype("uint8", copy=True)

    @staticmethod
    def _summarize_mask(mask, roi=(0, 0, 100, 100)) -> list[dict]:
        import numpy as np
        from runtime.vision.catalog import VOC_CLASSES
        x, y, width, height = roi
        x0 = round(x * mask.shape[1] / 100)
        y0 = round(y * mask.shape[0] / 100)
        x1 = max(x0 + 1, round((x + width) * mask.shape[1] / 100))
        y1 = max(y0 + 1, round((y + height) * mask.shape[0] / 100))
        crop = mask[y0:y1, x0:x1]
        labels = {index: (en, pt) for index, en, pt in VOC_CLASSES}
        total = crop.size
        segments = []
        for index in np.unique(crop):
            class_id = int(index)
            if class_id == 0 or class_id not in labels:
                continue
            ys, xs = np.nonzero(crop == class_id)
            if not len(xs):
                continue
            label_en, label_pt = labels[class_id]
            segments.append({"class_id": class_id, "label": label_pt, "label_en": label_en,
                             "area_percent": round(len(xs) * 100 / total, 3),
                             "area_px": int(len(xs)),
                             "x": round((x0 + float(xs.mean()) + .5) * 100 / mask.shape[1], 3),
                             "y": round((y0 + float(ys.mean()) + .5) * 100 / mask.shape[0], 3)})
        return segments

    def _extract_poses(self, imx500, metadata) -> list[dict] | None:
        outputs = imx500.get_outputs(metadata=metadata, add_batch=True)
        if outputs is None:
            return None
        from picamera2.devices.imx500.postprocess_highernet import postprocess_higherhrnet
        keypoints, scores, boxes = postprocess_higherhrnet(
            outputs=outputs, img_size=(480, 640), img_w_pad=(0, 0), img_h_pad=(0, 0),
            detection_threshold=.3, network_postprocess=True)
        if scores is None:
            return []
        poses = []
        for points, score, box in zip(keypoints, scores, boxes):
            if len(points) != 17 * 3:
                raise RuntimeError("Resultado de poses incompatível: esperados 17 pontos com x, y e confiança")
            points = [points[index:index + 3] for index in range(0, len(points), 3)]
            coords = list(box)
            poses.append({
                "confidence": float(score),
                "box": {"x": float(coords[1]) / 640, "y": float(coords[0]) / 480,
                        "width": float(coords[3] - coords[1]) / 640,
                        "height": float(coords[2] - coords[0]) / 480},
                "keypoints": [{"id": index, "x": float(point[0]) * 100 / 640,
                               "y": float(point[1]) * 100 / 480,
                               "confidence": float(point[2])}
                              for index, point in enumerate(points[:17])],
            })
        return poses

    def _capture_loop(self, mode: str, imx500, camera) -> None:
        try:
            while not self._stop_event.is_set():
                request = camera.capture_request()
                try:
                    metadata = request.get_metadata()
                    with self._state_lock:
                        self._frame_times.append(time.monotonic())
                        lores_enabled = self._lores_enabled
                    if lores_enabled:
                        low_resolution = request.make_array("lores").copy()
                        with self._state_lock:
                            self._lores_frame = low_resolution
                            self._lores_timestamp = time.monotonic()
                    detections = []
                    ready = True
                    classifications = []
                    segments = []
                    poses = []
                    if imx500 is not None:
                        if mode == "objects":
                            parsed = self._extract_objects(imx500, camera, metadata)
                            if parsed is None:
                                ready = False
                            else:
                                detections = parsed
                        elif mode == "classification":
                            parsed = self._extract_classifications(imx500, metadata)
                            if parsed is None:
                                ready = False
                            else:
                                classifications = parsed
                        elif mode == "segmentation":
                            parsed = self._extract_segments(imx500, metadata)
                            if parsed is None:
                                ready = False
                            else:
                                segments, segment_mask = parsed
                        elif mode == "poses":
                            parsed = self._extract_poses(imx500, metadata)
                            if parsed is None:
                                ready = False
                            else:
                                poses = parsed
                    if ready:
                        with self._state_lock:
                            stamp = time.monotonic()
                            self._frame_id += 1
                            self._inference_times.append(stamp)
                            self._snapshot = {
                                "timestamp": stamp,
                                "frame_id": self._frame_id,
                                "mode": mode,
                                "detections": detections,
                                "classifications": classifications,
                                "segments": segments,
                                "poses": poses,
                            }
                            if mode == "segmentation":
                                self._segment_mask = segment_mask
                            self._error = None
                        self._ready_event.set()
                    with self._capture_lock:
                        pending = self._capture_pending
                        self._capture_pending = None
                    if pending is not None:
                        done_event, result_box, spec = pending
                        try:
                            if spec == "png":
                                buffer = io.BytesIO()
                                request.save("main", buffer, format="png")
                                data = buffer.getvalue()
                                if data:
                                    result_box[:] = [data, None]
                                else:
                                    result_box[:] = [None, "Falha ao codificar imagem IMX500"]
                            elif isinstance(spec, tuple) and len(spec) == 4 and spec[0] == "jpeg":
                                _, width, height, max_bytes = spec
                                result_box[:] = [self._encode_preview_jpeg(request, width, height, max_bytes), None]
                            else:
                                result_box[:] = [None, "Formato de captura inválido"]
                        except Exception as capture_error:
                            result_box[:] = [None, str(capture_error)]
                        finally:
                            done_event.set()
                finally:
                    request.release()
                self._stop_event.wait(0.05)
        except Exception as error:
            LOGGER.exception("IMX500: falha no processamento do modo %s", mode)
            with self._capture_lock:
                pending = self._capture_pending
                self._capture_pending = None
            if pending is not None:
                done_event, result_box, _ = pending
                result_box[:] = [None, str(error)]
                done_event.set()
            with self._state_lock:
                self._error = str(error)
                self._loading = False
            self._ready_event.set()

    def latest_detections(self, max_age: float = 2.0) -> list[dict]:
        return self.latest_object_snapshot(max_age)["detections"]

    def preview_detections(self, max_age: float = 2.0) -> list[dict]:
        """Read the overlay without starting or switching the camera session."""
        return self.latest_object_snapshot(max_age, start_camera=False)["detections"]

    def latest_object_snapshot(self, max_age: float = 2.0, *, start_camera: bool = True) -> dict:
        if start_camera:
            self.ensure_mode("objects")
        with self._state_lock:
            error = self._error
            snapshot = self._snapshot
        if error:
            raise RuntimeError(error)
        if snapshot is None or snapshot.get("mode") != "objects":
            raise RuntimeError("IMX500 sem inferência disponível")
        age = time.monotonic() - float(snapshot["timestamp"])
        if age > max_age:
            raise RuntimeError("Leitura da câmera desatualizada")
        return {"timestamp": float(snapshot["timestamp"]), "detections": list(snapshot["detections"])}

    def latest_classifications(self, max_age: float = 2.0) -> list[dict]:
        self.ensure_mode("classification")
        with self._state_lock:
            error = self._error
            snapshot = self._snapshot
        if error:
            raise RuntimeError(error)
        if snapshot is None or snapshot.get("mode") != "classification":
            raise RuntimeError("IMX500 sem classificação disponível")
        if time.monotonic() - float(snapshot["timestamp"]) > max_age:
            raise RuntimeError("Classificação da câmera desatualizada")
        return list(snapshot["classifications"])

    def latest_segments(self, max_age: float = 2.0) -> list[dict]:
        self.ensure_mode("segmentation")
        with self._state_lock:
            error = self._error
            snapshot = self._snapshot
        if error:
            raise RuntimeError(error)
        if snapshot is None or snapshot.get("mode") != "segmentation":
            raise RuntimeError("IMX500 sem segmentação disponível")
        if time.monotonic() - float(snapshot["timestamp"]) > max_age:
            raise RuntimeError("Segmentação da câmera desatualizada")
        return list(snapshot["segments"])

    def latest_segment_region(self, roi, max_age: float = 2.0) -> list[dict]:
        self.ensure_mode("segmentation")
        with self._state_lock:
            snapshot = self._snapshot
            mask = self._segment_mask
            error = self._error
        if error:
            raise RuntimeError(error)
        if snapshot is None or mask is None or snapshot.get("mode") != "segmentation":
            raise RuntimeError("IMX500 sem segmentação disponível")
        if time.monotonic() - float(snapshot["timestamp"]) > max_age:
            raise RuntimeError("Segmentação da câmera desatualizada")
        return self._summarize_mask(mask, roi)

    def latest_poses(self, max_age: float = 2.0) -> list[dict]:
        return self.latest_pose_snapshot(max_age)["poses"]

    def latest_pose_snapshot(self, max_age: float = 2.0) -> dict:
        self.ensure_mode("poses")
        with self._state_lock:
            error = self._error
            snapshot = self._snapshot
        if error:
            raise RuntimeError(error)
        if snapshot is None or snapshot.get("mode") != "poses":
            raise RuntimeError("IMX500 sem poses disponíveis")
        if time.monotonic() - float(snapshot["timestamp"]) > max_age:
            raise RuntimeError("Leitura de poses desatualizada")
        return {"timestamp": float(snapshot["timestamp"]), "poses": list(snapshot["poses"])}

    def conventional_frame(self, max_age: float = 2.0):
        if self.capabilities()["active_mode"] is None:
            self.ensure_mode("conventional")
        with self._state_lock:
            self._lores_enabled = True
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            with self._state_lock:
                frame = self._lores_frame
                age = time.monotonic() - self._lores_timestamp
                error = self._error
            if error:
                raise RuntimeError(error)
            if frame is not None and age <= max_age:
                return frame, self._lores_timestamp
            time.sleep(.05)
        raise RuntimeError("Quadro de visão convencional indisponível")

    def classify_region(self, x: float, y: float, width: float, height: float) -> list[dict]:
        """Classifica uma região normalizada da prévia; uso diagnóstico."""
        if any(not math.isfinite(value) for value in (x, y, width, height)) or (
            x < 0 or y < 0 or width <= 0 or height <= 0 or x + width > 1 or y + height > 1
        ):
            raise ValueError("Região de classificação inválida")
        self.ensure_mode("classification")
        with self._classification_lock:
            with self._state_lock:
                imx500 = self._imx500
                camera = self._camera
            sensor_width, sensor_height = camera.sensor_resolution
            roi = (round(x * sensor_width), round(y * sensor_height),
                   max(1, round(width * sensor_width)), max(1, round(height * sensor_height)))
            if roi != self._classification_roi:
                imx500.set_inference_roi_abs(roi)
                self._classification_roi = roi
                # Metadados enfileirados podem pertencer à região anterior.
                self._classification_roi_ready_after = time.monotonic() + 0.25
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline:
                with self._state_lock:
                    snapshot = self._snapshot
                    error = self._error
                if error:
                    raise RuntimeError(error)
                if (snapshot and snapshot.get("mode") == "classification"
                        and snapshot["timestamp"] >= self._classification_roi_ready_after
                        and time.monotonic() - snapshot["timestamp"] <= 2):
                    return list(snapshot["classifications"])
                time.sleep(0.05)
        raise RuntimeError("IMX500 sem classificação atualizada após selecionar a região")

    @staticmethod
    def _encode_preview_jpeg(request, width: int, height: int, max_bytes: int) -> bytes:
        width = min(width, 400)
        height = min(height, 300)
        img = request.make_image("main")
        if getattr(img, "mode", None) != "RGB":
            img = img.convert("RGB")
        if getattr(img, "size", None) != (width, height):
            img = img.resize((width, height))
        best = b""
        for quality in (65, 45, 30):
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=quality, optimize=False)
            data = buffer.getvalue()
            best = data
            if len(data) <= max_bytes:
                break
        if not best:
            raise RuntimeError("Falha ao codificar prévia IMX500")
        return best

    def _capture_from_loop(self, spec) -> bytes | None:
        with self._capture_call_lock:
            with self._state_lock:
                active = (
                    self._camera is not None
                    and self._thread is not None
                    and self._thread.is_alive()
                )
            if not active:
                return None
            done_event = Event()
            result_box: list = [None, None]
            with self._capture_lock:
                self._capture_pending = (done_event, result_box, spec)
            if not done_event.wait(timeout=5.0):
                with self._capture_lock:
                    if self._capture_pending is not None and self._capture_pending[0] is done_event:
                        self._capture_pending = None
                raise RuntimeError("Tempo limite ao capturar imagem IMX500")
            if result_box[1] is not None:
                raise RuntimeError(result_box[1])
            if result_box[0] is None:
                raise RuntimeError("Falha ao capturar imagem IMX500")
            return result_box[0]

    def capture(self) -> bytes:
        data = self._capture_from_loop("png")
        if data is not None:
            return data
        with self._lifecycle_lock:
            result = subprocess.run([
                "rpicam-still", "--nopreview", "--timeout", "2000",
                "--width", "640", "--height", "480", "--encoding", "png", "--output", "-",
            ], capture_output=True, timeout=120, check=True)
            if not result.stdout.startswith(b"\x89PNG"):
                raise RuntimeError("Captura IMX500 não retornou uma imagem PNG")
            return result.stdout

    def capture_preview(self, width: int = 240, height: int = 180, max_bytes: int = 4200) -> tuple[bytes, str] | None:
        data = self._capture_from_loop(("jpeg", width, height, max_bytes))
        if data is None:
            return None
        return data, "image/jpeg"

    def detect(self) -> list[dict]:
        return [item for item in self.latest_detections() if float(item.get("confidence", 0.0)) >= 0.5]
