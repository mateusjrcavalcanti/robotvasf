"""Paint camera frames from the SER backend in the persistent Qt execution screen."""

import json
import time
import urllib.request
from threading import Event

from PySide6.QtCore import QObject, Property, QThread, Signal, Slot
from PySide6.QtGui import QImage
from PySide6.QtQml import qmlRegisterType
from PySide6.QtQuick import QQuickPaintedItem


class CameraFrame(QQuickPaintedItem):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image = QImage()

    @Slot(QImage)
    def setFrame(self, image):
        self._image = image
        self.update()

    @Slot()
    def clear(self):
        self._image = QImage()
        self.update()

    def paint(self, painter):
        if not self._image.isNull():
            painter.drawImage(self.boundingRect(), self._image)


def register_camera_frame():
    qmlRegisterType(CameraFrame, "SERCamera", 1, 0, "CameraFrame")


class CameraWorker(QThread):
    frameReady = Signal(str, bytes)
    detectionsReady = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.active = Event()
        self.source = None
        self._last_detections = 0.0

    def run(self):
        while not self.isInterruptionRequested():
            if not self.active.wait(.2):
                continue
            try:
                endpoint = "video" if self.source == "video" else "camera"
                with urllib.request.urlopen(f"http://127.0.0.1:8000/api/local/{endpoint}/frame", timeout=3) as response:
                    self.frameReady.emit(endpoint, response.read(60_000))
            except Exception:
                self.msleep(200)
            now = time.monotonic()
            if self.source == "camera" and now - self._last_detections >= .45:
                self._last_detections = now
                try:
                    with urllib.request.urlopen("http://127.0.0.1:8000/api/display/camera/detections", timeout=2) as response:
                        self.detectionsReady.emit(json.load(response).get("detections", []))
                except Exception:
                    self.detectionsReady.emit([])


class CameraView(QObject):
    changed = Signal()

    def __init__(self, app):
        super().__init__(app)
        self._frame = None
        self._ready = False
        self._detections = []
        self._frame_times = []
        self._worker = CameraWorker(self)
        self._worker.frameReady.connect(self._receive_frame)
        self._worker.detectionsReady.connect(self._receive_detections)
        self._worker.start()
        app.aboutToQuit.connect(self.close)

    def attach(self, root):
        self._frame = root.findChild(CameraFrame, "executionCameraFrame")
        if self._frame is None:
            raise RuntimeError("Tela de execução sem superfície de câmera")

    @Property(bool, notify=changed)
    def ready(self):
        return self._ready

    @Property("QVariantList", notify=changed)
    def detections(self):
        return self._detections

    @Property(float, notify=changed)
    def fps(self):
        now = time.monotonic()
        times = [stamp for stamp in self._frame_times if now - stamp < 2]
        return round((len(times) - 1) / (times[-1] - times[0]), 1) if len(times) > 1 and times[-1] > times[0] else 0.0

    def set_source(self, source):
        if source != self._worker.source:
            self._worker.source = source
            self._ready = False
            self._detections = []
            self._frame_times.clear()
            if self._frame is not None:
                self._frame.clear()
            self.changed.emit()
        if source:
            self._worker.active.set()
        elif self._worker.active.is_set():
            self._worker.active.clear()

    @Slot(str, bytes)
    def _receive_frame(self, source, data):
        if not self._worker.active.is_set() or self._frame is None or self._worker.source != source:
            return
        image = QImage.fromData(data, "JPEG")
        if image.isNull():
            return
        self._frame.setFrame(image)
        self._ready = True
        self._frame_times.append(time.monotonic())
        del self._frame_times[:-30]
        self.changed.emit()

    @Slot(list)
    def _receive_detections(self, detections):
        if self._worker.active.is_set() and self._worker.source == "camera":
            self._detections = detections[:16]
            self.changed.emit()

    def close(self):
        self._worker.requestInterruption()
        self._worker.active.set()
        self._worker.wait(3500)
