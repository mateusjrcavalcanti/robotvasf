from typing import Protocol
from runtime.timing import RevisionSignal
from threading import RLock
from pathlib import Path
import math
import os
import subprocess


class Display(Protocol):
    def show_text(self, text: str, block_id: str | None = None, position: str = "center") -> None: ...
    def clear_texts(self) -> None: ...
    def show_media(self, kind, name, digest, loop=False) -> None: ...
    def show_camera(self, overlay=True, min_confidence=50) -> None: ...
    def hide_camera(self) -> None: ...
    def clear_media(self) -> None: ...
    def set_position(self, position, x=0, y=0) -> None: ...
    def set_size(self, width, height) -> None: ...
    def reset(self) -> None: ...
    def snapshot(self) -> dict: ...


class WebDisplay:
    def __init__(self, native_camera=None) -> None:
        self._lock = RLock()
        self._native_camera = native_camera
        self._native_active = False
        self.text: str | None = None
        self.texts: dict[str, dict[str, str]] = {}
        self.media = None
        self.camera = None
        self.position = {"position": "center", "x": 0, "y": 0}
        self.size = {"width": 800, "height": 480}
        self.revision = 0
        self.changes = RevisionSignal()

    @staticmethod
    def qt_selected() -> bool:
        selected = Path(__file__).resolve().parents[3] / "state" / "ui-engine"
        if selected.is_file():
            return selected.read_text(encoding="utf-8").strip() == "qt"
        return os.environ.get("ROBOTVASF_SER_UI_ENGINE") == "qt"

    def native_eligible(self, program) -> bool:
        if self._native_camera is None or not hasattr(self._native_camera, "ensure_mode"):
            return False
        if self.qt_selected():
            return False
        operations = []
        def collect(value):
            if isinstance(value, dict):
                if "operation" in value:
                    operations.append(value["operation"])
                for item in value.values():
                    collect(item)
            elif isinstance(value, list):
                for item in value:
                    collect(item)
        collect(program.model_dump())
        return bool({"display.show_camera", "display.show_text", "display.show_image",
                     "display.play_video"}.intersection(operations))

    def prepare_native(self) -> bool:
        if self._native_camera is None:
            return False
        try:
            subprocess.run(["systemctl", "--no-ask-password", "stop", "robotvasf-ser-kiosk.service"],
                           check=True, capture_output=True, timeout=20)
        except (OSError, subprocess.SubprocessError):
            return False
        with self._lock:
            self._native_active = True
        return True

    def finish_native(self) -> None:
        with self._lock:
            if not self._native_active:
                return
            self._native_active = False
        try:
            self._native_camera.close()
        finally:
            try:
                subprocess.run(["systemctl", "--no-ask-password", "start", "robotvasf-ser-kiosk.service"],
                               check=True, capture_output=True, timeout=20)
            except (OSError, subprocess.SubprocessError):
                pass

    def show_text(self, text: str, block_id: str | None = None, position: str = "center") -> None:
        with self._lock:
            key = block_id or "__legacy__"
            if text:
                if self.texts.get(key) == {"id": key, "text": text, "position": position}:
                    return
                if key not in self.texts and len(self.texts) >= 16:
                    self.texts.pop(next(iter(self.texts)))
                self.texts[key] = {"id": key, "text": text, "position": position}
            else:
                self.texts.pop(key, None)
            self.text = next(reversed(self.texts.values()))["text"] if self.texts else None
            self.revision += 1
            self.changes.notify()

    def clear_texts(self) -> None:
        with self._lock:
            self.texts.clear()
            self.text = None
            self.revision += 1
            self.changes.notify()

    def show_media(self, kind, name, digest, loop=False):
        with self._lock:
            if not self._native_active:
                self.camera = None
            self.revision += 1
            self.changes.notify()
            self.media = {"kind": kind, "name": name, "sha256": digest, "loop": loop,
                          "revision": self.revision}

    def show_camera(self, overlay=True, min_confidence=50):
        with self._lock:
            overlay = bool(overlay)
            min_confidence = float(min_confidence)
            if not math.isfinite(min_confidence) or not 0 <= min_confidence <= 100:
                raise ValueError("Confiança mínima fora de 0 a 100%")
            if (self.camera is not None and self.camera["overlay"] == overlay
                    and self.camera.get("min_confidence", 50) == min_confidence and self.media is None):
                self.media = None
                return
            self.media = None
            self.revision += 1
            self.changes.notify()
            self.camera = {"overlay": overlay, "min_confidence": min_confidence,
                           "revision": self.revision}

    def hide_camera(self):
        with self._lock:
            if self.camera is not None:
                self.camera = None
                self.revision += 1
                self.changes.notify()

    def clear_media(self):
        with self._lock:
            self.media = None
            self.camera = None
            self.revision += 1
            self.changes.notify()

    def set_position(self, position, x=0, y=0):
        with self._lock:
            self.position = {"position": position, "x": x, "y": y}
            self.revision += 1
            self.changes.notify()

    def set_size(self, width, height):
        with self._lock:
            self.size = {"width": width, "height": height}
            self.revision += 1
            self.changes.notify()

    def reset(self):
        self.finish_native()
        with self._lock:
            self.text = None
            self.texts.clear()
            self.media = None
            self.camera = None
            self.position = {"position": "center", "x": 0, "y": 0}
            self.size = {"width": 800, "height": 480}
            self.revision += 1
            self.changes.notify()

    def snapshot(self):
        with self._lock:
            return {"text": self.text, "texts": list(self.texts.values()), "media": self.media, "camera": self.camera,
                    "revision": self.revision,
                    **self.position, **self.size}


def show_text(text, position="center", key=None) -> None:
    from runtime.context import display
    display().show_text(str(text), block_id=key, position=position)


def show_camera(overlay=True, min_confidence=50) -> None:
    from runtime.context import display
    display().show_camera(overlay, min_confidence)


def hide_camera() -> None:
    from runtime.context import display
    display().hide_camera()


def clear(scope="all", key="") -> None:
    from runtime.context import display
    target = display()
    if scope == "text":
        if not key:
            raise ValueError("Selecione o texto a remover")
        target.show_text("", key)
    if scope in ("all", "texts"):
        target.clear_texts()
    if scope in ("all", "media") and hasattr(target, "clear_media"):
        target.clear_media()


def _show_file(filename, kind, loop=False):
    import hashlib
    from pathlib import Path
    from runtime.assets import assets
    from runtime.context import display
    path = Path(filename)
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    upload = assets.begin(digest, path.name, len(data))
    if upload:
        try:
            for offset in range(0, len(data), 4096):
                upload.write(offset, data[offset:offset + 4096])
            upload.commit()
        finally:
            upload.abort()
    expected = ('.png', '.jpg', '.jpeg') if kind == 'image' else ('.mp4',)
    if path.suffix.lower() not in expected:
        raise ValueError("Formato de mídia incompatível com o bloco")
    display().show_media(kind, path.name, digest, loop)


def show_image(filename):
    _show_file(filename, 'image')


def play_video(filename, loop=False):
    _show_file(filename, 'video', loop)


def set_position(position, x=0, y=0):
    from runtime.context import display
    presets = {'superior_esquerdo': 'top_left', 'superior_centro': 'top_center', 'superior_direito': 'top_right',
               'meio_esquerdo': 'middle_left', 'centro': 'center', 'meio_direito': 'middle_right',
               'inferior_esquerdo': 'bottom_left', 'inferior_centro': 'bottom_center', 'inferior_direito': 'bottom_right', 'livre': 'custom'}
    if position not in presets or not 0 <= x <= 800 or not 0 <= y <= 480:
        raise ValueError("Posição inválida na tela de 800×480")
    display().set_position(presets[position], x, y)


def set_size(width, height):
    from runtime.context import display
    if not 1 <= width <= 800 or not 1 <= height <= 480:
        raise ValueError("Tamanho inválido na tela de 800×480")
    display().set_size(width, height)


def camera_action(action, overlay=True, min_confidence=50):
    if action == "hide":
        return hide_camera()
    return show_camera(overlay, min_confidence)
