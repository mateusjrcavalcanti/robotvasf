from typing import Protocol
from threading import RLock


class Display(Protocol):
    def show_text(self, text: str) -> None: ...
    def show_media(self, kind, name, digest, loop=False) -> None: ...
    def set_position(self, position, x=0, y=0) -> None: ...
    def set_size(self, width, height) -> None: ...
    def reset(self) -> None: ...
    def snapshot(self) -> dict: ...


class WebDisplay:
    def __init__(self) -> None:
        self._lock = RLock()
        self.text: str | None = None
        self.media = None
        self.position = {"position": "center", "x": 0, "y": 0}
        self.size = {"width": 800, "height": 480}
        self.revision = 0

    def show_text(self, text: str) -> None:
        with self._lock:
            self.text = text
            self.media = None
            self.revision += 1

    def show_media(self, kind, name, digest, loop=False):
        with self._lock:
            self.text = None
            self.revision += 1
            self.media = {"kind": kind, "name": name, "sha256": digest, "loop": loop,
                          "revision": self.revision}

    def set_position(self, position, x=0, y=0):
        with self._lock:
            self.position = {"position": position, "x": x, "y": y}

    def set_size(self, width, height):
        with self._lock:
            self.size = {"width": width, "height": height}

    def reset(self):
        with self._lock:
            self.text = None
            self.media = None
            self.position = {"position": "center", "x": 0, "y": 0}
            self.size = {"width": 800, "height": 480}

    def snapshot(self):
        with self._lock:
            return {"text": self.text, "media": self.media, **self.position, **self.size}


def show_text(text) -> None:
    from runtime.context import display
    display().show_text(str(text))


def clear() -> None:
    from runtime.context import display
    display().show_text("")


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
