"""Decode an active display video for the Qt execution surface."""

import time
from threading import Event, Lock, Thread


class VideoFrames:
    def __init__(self, assets, display, on_state=None, on_error=None):
        self.on_state, self.on_error = on_state, on_error
        self.assets = assets
        self.display = display
        self._lock = Lock()
        self._key = None
        self._frame = None
        self._error = None
        self._stop = Event()
        self._thread = None

    def frame(self):
        media = self.display.snapshot().get("media") or {}
        if media.get("kind") != "video":
            raise ValueError("Vídeo não está sendo exibido")
        key = (media.get("sha256"), media.get("name"), media.get("revision"))
        with self._lock:
            if self._key != key:
                self._stop.set()
                self._stop = Event()
                self._key = key
                self._frame = None
                self._error = None
                self._thread = Thread(target=self._decode, args=(key, bool(media.get("loop")), self._stop),
                                      daemon=True, name="ser-qt-video")
                self._thread.start()
            frame = self._frame
            error = self._error
        if error:
            raise RuntimeError(error)
        return frame

    def _decode(self, key, loop, stop):
        try:
            import cv2
            path = str(self.assets.resolve(key[0], key[1]))
            capture = cv2.VideoCapture(path)
            try:
                if not capture.isOpened():
                    raise RuntimeError("Vídeo indisponível")
                fps = capture.get(cv2.CAP_PROP_FPS)
                fps = max(1, min(fps if fps > 0 else 15, 15))
                interval = 1 / fps
                notified = False
                while not stop.is_set():
                    active = self.display.snapshot().get("media") or {}
                    if (active.get("sha256"), active.get("name"), active.get("revision")) != key:
                        break
                    started = time.monotonic()
                    ok, image = capture.read()
                    if not ok:
                        if loop and capture.set(cv2.CAP_PROP_POS_FRAMES, 0):
                            continue
                        if self.on_state is not None:
                            self.on_state(key[2], "completed")
                        break
                    image = cv2.resize(image, (400, 300), interpolation=cv2.INTER_AREA)
                    encoded, buffer = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 70])
                    if not encoded:
                        raise RuntimeError("Falha ao codificar vídeo")
                    with self._lock:
                        if self._key != key:
                            break
                        self._frame = buffer.tobytes()
                    if not notified:
                        notified = True
                        if self.on_state is not None:
                            self.on_state(key[2], "started")
                    stop.wait(max(0, interval - (time.monotonic() - started)))
            finally:
                capture.release()
        except Exception as error:
            with self._lock:
                if self._key == key:
                    self._error = str(error)
            if self.on_error is not None and not stop.is_set():
                self.on_error(key[2])
