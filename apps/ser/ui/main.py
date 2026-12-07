"""Qt Quick interface for the SER kiosk."""

import json
import math
import os
import secrets
import socket
import struct
import time
import sys
import urllib.request
import urllib.error
from pathlib import Path

from PySide6.QtCore import QObject, Property, QSettings, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication


API = "http://127.0.0.1:8000/api"
CORE_SOCKET = os.environ.get("ROBOTVASF_SER_CORE_SOCKET", f"/run/user/{os.getuid()}/robotvasf-ser-core.sock")


def core_request(method="state.snapshot", body=None, timeout=2.5, owner=None):
    deadline=time.monotonic()+timeout
    if owner is not None and owner.isInterruptionRequested(): raise OSError("Espera visual encerrada")
    request_id = secrets.token_hex(8)
    request = json.dumps({"protocol": 1, "request_id": request_id, "target": "core",
                          "method": method, "deadline_ms": min(30000, int(timeout * 1000) - 500), "body": body or {}},
                         separators=(",", ":")).encode("utf-8")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        if owner is not None:
            owner.connection = connection
        connection.settimeout(timeout)
        connection.connect(CORE_SOCKET)
        connection.sendall(struct.pack(">I", len(request)) + request)

        def read_exact(size):
            chunks = bytearray()
            while len(chunks) < size:
                if owner is not None:
                    if owner.isInterruptionRequested(): raise OSError('Espera visual encerrada')
                    remaining=deadline-time.monotonic()
                    if remaining<=0: raise TimeoutError('Prazo visual excedido')
                    connection.settimeout(min(.25,remaining))
                try: part = connection.recv(size - len(chunks))
                except socket.timeout:
                    if owner is not None: continue
                    raise
                if not part:
                    raise OSError("Resposta incompleta do core SER")
                chunks.extend(part)
            return bytes(chunks)

        size = struct.unpack(">I", read_exact(4))[0]
        if not 0 < size <= 65536:
            raise ValueError("Resposta do core SER excede o limite")
        reply = json.loads(read_exact(size))
    if reply.get("request_id") != request_id or not reply.get("ok"):
        raise ValueError("Estado do core SER indisponível")
    if owner is not None:
        owner.connection = None
    return reply.get('body', {})


def core_snapshot(method="state.snapshot"):
    state = core_request(method).get('state')
    if not isinstance(state, dict):
        raise ValueError('Estado do core SER inválido')
    return state


class Poller(QThread):
    received = Signal(dict)
    failed = Signal(str)

    def run(self):
        try:
            try:
                self.received.emit(core_snapshot())
            except (OSError, ValueError, json.JSONDecodeError):
                with urllib.request.urlopen(API + "/status", timeout=2) as response:
                    self.received.emit(json.load(response))
        except (OSError, ValueError) as error:
            self.failed.emit(str(error))


class PresentationReporter(QThread):
    def __init__(self,milliseconds,parent=None):
        super().__init__(parent); self.milliseconds=milliseconds
    def run(self):
        try: core_request('display.presented',{'milliseconds':self.milliseconds},2)
        except (OSError,ValueError): pass


class ViewPoller(QThread):
    received = Signal(dict)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.connection = None

    def stop(self):
        self.requestInterruption()
        connection = self.connection
        if connection is not None:
            try:
                connection.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    def run(self):
        revision, generation = -1, None
        while not self.isInterruptionRequested():
            try:
                result = core_request('display.wait', {'after': revision, 'generation': generation}, 25, self)
                next_revision = result.get('view_revision', -1)
                next_generation = result.get('generation')
                state = result.get('state')
                if not isinstance(state, dict):
                    raise ValueError('Estado visual inválido')
                if next_revision != revision or next_generation != generation:
                    self.received.emit({**state, '_changed_at_ns': result.get('changed_at_ns'), '_view_revision': next_revision})
                revision, generation = next_revision, next_generation
            except (OSError, ValueError):
                self.connection = None
                if not self.isInterruptionRequested():
                    self.msleep(500)  # Recovery only; normal updates wait on a revision.



class StateWatcher(ViewPoller):
    failed = Signal(str)
    def run(self):
        revision, generation = -1, None
        while not self.isInterruptionRequested():
            try:
                result = core_request('state.wait', {'after': revision, 'generation': generation}, 25, self)
                revision, generation = result.get('state_revision', -1), result.get('generation')
                state = result.get('state')
                if not isinstance(state, dict):
                    raise ValueError('Estado geral inválido')
                self.received.emit({**state, '_sampled_at_ns': result.get('sampled_at_ns', 0)})
            except (OSError, ValueError) as error:
                self.connection = None
                if not self.isInterruptionRequested():
                    self.failed.emit(str(error))
                    self.msleep(500)


class ApiRequest(QThread):
    completed = Signal(str, object)
    failed = Signal(str, str)

    def __init__(self, key, method, path, body=None, parent=None):
        super().__init__(parent)
        self.key = key
        self.method = method
        self.path = path
        self.body = body

    def run(self):
        try:
            payload = None if self.body is None else json.dumps(self.body).encode()
            request = urllib.request.Request(
                "http://127.0.0.1:8000" + self.path, data=payload, method=self.method,
                headers={"Content-Type": "application/json"} if payload is not None else {},
            )
            with urllib.request.urlopen(request, timeout=180 if self.key == "audio-preview" else 75 if self.key in ("wifi", "wifi-change") else 30 if self.key in ("bluetooth", "bluetooth-change", "audio-capture", "detect-test") else 8) as response:
                content = response.read()
            self.completed.emit(self.key, json.loads(content) if content else {})
        except urllib.error.HTTPError as error:
            try:
                detail = json.loads(error.read()).get("detail", error.reason)
            except (OSError, ValueError):
                detail = error.reason
            self.failed.emit(self.key, str(detail))
        except (OSError, ValueError) as error:
            self.failed.emit(self.key, str(error))


class NativePoller(QThread):
    received = Signal(dict)

    def run(self):
        from native_status import probe_native_status
        def request(path):
            with urllib.request.urlopen(API + path, timeout=3) as response:
                return json.load(response)
        self.received.emit(probe_native_status(request))


class Bridge(QObject):
    changed = Signal()
    viewChanged = Signal()
    nativeChanged = Signal()
    requestFinished = Signal(str, bool)
    statusChanged = Signal()
    responsesChanged = Signal()
    busyChanged = Signal()
    preferencesChanged = Signal()
    historyChanged = Signal()
    errorChanged = Signal()
    errorsChanged = Signal()
    inventoryChanged = Signal()
    uiTimingsChanged = Signal()

    def __init__(self, camera_view):
        super().__init__()
        self._camera_view = camera_view
        self._status = {}
        self._errors = {}
        self._resource_feed = None
        self._retiring_feeds = set()
        self._state_watcher = None
        self._state_feed_ready = False
        self._last_history_at = 0.0
        self._active_screen = ''
        from collections import defaultdict, deque
        self._ui_samples = defaultdict(lambda: deque(maxlen=128))
        self._error = ""
        self._poll_error = False
        self._responses = {}
        self._busy = {}
        self._requests = set()
        # Manter a chave histórica para preservar as preferências após renomear a pasta.
        self._settings = QSettings("RobotVASF", "SER-native-ui")
        self._preferences = {
            "textScale": float(self._settings.value("textScale", 1.0)),
            "idleMinutes": int(self._settings.value("idleMinutes", 0)),
            "showFps": str(self._settings.value("showFps", False)).lower() in ('true','1'),
        }
        self._history = {"cpu": [[], [], [], []], "memory": [[]], "temperature": [[]]}
        self._native_status = {}
        self._native_poller = None
        self._native_timer = QTimer(self)
        self._native_timer.setInterval(15000)
        self._native_timer.timeout.connect(self.refresh_native)
        self._native_timer.start()
        self.refresh_native()
        self._poller = None
        self._view_poller = None
        self._last_view_at = 0.0
        self._pending_paint = None
        self._presentation_reporter = None
        self._full_request_started = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    @Property("QVariantMap", notify=nativeChanged)
    def nativeStatus(self):
        return self._native_status

    def refresh_native(self):
        if self._state_feed_ready: return
        if self._native_poller is not None: return
        poller = NativePoller(self)
        self._native_poller = poller
        def received(status):
            if self._native_status != status:
                self._native_status = status
                self.nativeChanged.emit()
        def finished():
            self._native_poller = None
            poller.deleteLater()
        poller.received.connect(received)
        poller.finished.connect(finished)
        poller.start()

    @Property("QVariantMap", notify=statusChanged)
    def status(self):
        return self._status

    @Property("QVariantMap", notify=viewChanged)
    def executionView(self):
        return {key: self._status.get(key) for key in ('execution', 'display', 'presenting')}

    @Property(str, notify=errorChanged)
    def error(self):
        return self._error

    @Property("QVariantMap", notify=historyChanged)
    def history(self):
        return {key: [list(series) for series in values] for key, values in self._history.items()}

    @Property("QVariantMap", notify=responsesChanged)
    def responses(self):
        return dict(self._responses)

    @Property("QVariantMap", notify=busyChanged)
    def busy(self):
        return dict(self._busy)

    @Property("QVariantMap", notify=preferencesChanged)
    def preferences(self):
        return dict(self._preferences)

    @Property("QVariantMap", notify=errorsChanged)
    def errors(self): return dict(self._errors)

    @Property(str, notify=errorChanged)
    def connectionError(self): return self._error if self._poll_error else ''

    @Property("QVariantList", notify=inventoryChanged)
    def modules(self): return self._status.get('modules', [])

    @Property("QVariantMap", notify=uiTimingsChanged)
    def uiTimings(self):
        result = {}
        for name, samples in self._ui_samples.items():
            values = sorted(samples)
            if values:
                result[name] = {'count':len(values), 'p50_ms':round(values[max(0,math.ceil(len(values)*.5)-1)],2),
                                'p95_ms':round(values[max(0,math.ceil(len(values)*.95)-1)],2), 'max_ms':round(values[-1],2)}
        return result

    @Slot(str, float)
    def observeUi(self, name, milliseconds):
        if name.startswith('page.' + self._active_screen + '.') and hasattr(self, '_navigation_started'):
            milliseconds = (time.monotonic() - self._navigation_started) * 1000
        if len(name) <= 96 and 0 <= milliseconds <= 180000:
            if name not in self._ui_samples and len(self._ui_samples) >= 96: return
            self._ui_samples[name].append(milliseconds)
            self.uiTimingsChanged.emit()

    @Slot(str)
    def setActiveScreen(self, name):
        self._active_screen = name
        self._navigation_started = time.monotonic()

    @Slot(str, str)
    def watchResource(self, key, path):
        if not path.startswith('/api/') or len(key) > 64: return
        if self._resource_feed is not None and self._resource_feed.key == key: return
        self.unwatchResource('')
        from resource_feed import ResourceFeed
        feed = ResourceFeed(key, path, self)
        self._resource_feed = feed
        feed.received.connect(self._resource_received)
        feed.failed.connect(self._resource_failed)
        def finished():
            self._retiring_feeds.discard(feed)
            if self._resource_feed is feed: self._resource_feed = None
            feed.deleteLater()
        feed.finished.connect(finished)
        feed.start()

    @Slot(str)
    def unwatchResource(self, key):
        feed = self._resource_feed
        if feed is None or key and feed.key != key: return
        self._resource_feed = None
        self._retiring_feeds.add(feed)
        feed.stop()

    def _resource_received(self, key, value):
        if self._resource_feed is None or self._resource_feed.key != key: return
        if self._errors.pop(key, None) is not None: self.errorsChanged.emit()
        if self._responses.get(key) != value:
            self._responses[key] = value
            self.responsesChanged.emit()

    def _resource_failed(self, key, error):
        if self._resource_feed is not None and self._resource_feed.key == key and self._errors.get(key) != error:
            self._errors[key] = error
            self.errorsChanged.emit()

    @Slot(str, "QVariant")
    def setPreference(self, key, value):
        if key == "textScale" and float(value) in (1.0, 1.2, 1.4):
            value = float(value)
        elif key == "idleMinutes" and int(value) in (0, 1, 5, 10):
            value = int(value)
        elif key == "showFps" and isinstance(value, bool):
            pass
        else:
            return
        self._preferences[key] = value
        self._settings.setValue(key, value)
        self.preferencesChanged.emit()

    @Slot()
    def refresh(self):
        self.refresh_view()
        if self._state_watcher is None:
            watcher = StateWatcher(self)
            self._state_watcher = watcher
            watcher.received.connect(self._state_received)
            watcher.failed.connect(self._state_failed)
            watcher.start()
        if self._state_feed_ready: return
        if self._poller is not None and self._poller.isRunning():
            return
        self._full_request_started = time.monotonic()
        self._poller = Poller(self)
        self._poller.received.connect(self._received)
        self._poller.failed.connect(self._failed)
        poller = self._poller
        poller.finished.connect(lambda: self._clear_poller(poller, False))
        poller.finished.connect(poller.deleteLater)
        poller.start()

    def _state_received(self, state):
        self._state_feed_ready = True
        sampled_at = state.pop('_sampled_at_ns', 0)
        self._full_request_started = sampled_at / 1e9 if sampled_at else time.monotonic()
        self._received(state)

    def _state_failed(self, error):
        self._state_feed_ready = False

    def _clear_poller(self, poller, view):
        attribute = '_view_poller' if view else '_poller'
        if getattr(self, attribute) is poller:
            setattr(self, attribute, None)

    @Slot()
    def refresh_view(self):
        if self._view_poller is not None:
            return
        poller = ViewPoller(self)
        self._view_poller = poller
        poller.received.connect(self._view_received)
        poller.finished.connect(lambda: self._clear_poller(poller, True))
        poller.finished.connect(poller.deleteLater)
        poller.start()

    def _update_execution_source(self):
        status = self._status
        execution = status.get('execution') or {}
        display = status.get('display') or {}
        source = None
        if execution.get('status') == 'running':
            if display.get('camera'):
                source = 'camera'
            elif (display.get('media') or {}).get('kind') == 'video':
                source = 'video'
        self._camera_view.set_source(source)

    @Slot()
    def framePresented(self):
        changed,self._pending_paint=self._pending_paint,None
        if changed is None or self._presentation_reporter is not None: return
        milliseconds=(time.monotonic_ns()-changed)/1e6
        if not 0<=milliseconds<=5000: return
        reporter=PresentationReporter(milliseconds,self); self._presentation_reporter=reporter
        def finished():
            self._presentation_reporter=None; reporter.deleteLater()
        reporter.finished.connect(finished); reporter.start()

    def _view_received(self, view):
        if not isinstance(view.get('execution'), dict) or not isinstance(view.get('display'), dict):
            return
        self._last_view_at = time.monotonic()
        self._pending_paint = view.get("_changed_at_ns")
        patch = {key: view[key] for key in ('execution', 'display', 'presenting') if key in view}
        if all(self._status.get(key) == value for key, value in patch.items()):
            return
        self._status = {**self._status, **patch}
        self._update_execution_source()
        self.viewChanged.emit()

    def _received(self, status):
        if self._last_view_at > self._full_request_started:
            status = {**status, **{key:self._status[key] for key in ('execution','display','presenting') if key in self._status}}
        previous = self._status
        self._status = status
        self._update_execution_source()
        if any(previous.get(key) != status.get(key) for key in ('execution','display','presenting')): self.viewChanged.emit()
        if previous != status: self.statusChanged.emit()
        if previous.get('modules') != status.get('modules'): self.inventoryChanged.emit()
        native = status.get('native_devices')
        if isinstance(native, dict) and native != self._native_status:
            self._native_status = native
            self.nativeChanged.emit()
        if self._poll_error:
            self._error = ''
            self._poll_error = False
            self.errorChanged.emit()
        now = time.monotonic()
        if now - self._last_history_at < 2: return
        self._last_history_at = now
        metrics = status.get('metrics') or {}
        cores = metrics.get('cpus') or []
        for index, series in enumerate(self._history['cpu']):
            series.append(cores[index] if index < len(cores) else None)
            del series[:-30]
        for key in ('memory','temperature'):
            series = self._history[key][0]
            series.append(metrics.get(key))
            del series[:-30]
        self.historyChanged.emit()

    def _failed(self, error):
        self._error = error
        self._poll_error = True
        self.errorChanged.emit()

    def close(self):
        self.unwatchResource('')
        for feed in tuple(self._retiring_feeds): feed.wait(8500)
        if self._state_watcher is not None:
            self._state_watcher.stop()
            self._state_watcher.wait(5000)
        self._native_timer.stop()
        if self._native_poller is not None and self._native_poller.isRunning():
            self._native_poller.wait(7000)
        self._timer.stop()
        if self._presentation_reporter is not None and self._presentation_reporter.isRunning():
            self._presentation_reporter.wait(2500)
        if self._view_poller is not None:
            self._view_poller.stop()
        if self._poller is not None and self._poller.isRunning():
            self._poller.wait(5000)
        if self._view_poller is not None and self._view_poller.isRunning():
            self._view_poller.wait(5000)
        if any(request.key == "audio-preview" and request.isRunning() for request in self._requests):
            try:
                request = urllib.request.Request(API + "/local/audio-preview", method="DELETE")
                urllib.request.urlopen(request, timeout=3).close()
            except OSError:
                pass
        for request in tuple(self._requests):
            if request.isRunning():
                request.wait(8500)

    def _request(self, key, method, path, body=None):
        if not path.startswith("/api/") or path.startswith("//"):
            self._failed("Caminho local inválido")
            return
        if self._busy.get(key):
            return
        self._busy[key] = True
        if self._errors.pop(key, None) is not None: self.errorsChanged.emit()
        self._ui_request_times = getattr(self, '_ui_request_times', {})
        self._ui_request_times[key] = time.monotonic()
        self.busyChanged.emit()
        worker = ApiRequest(key, method, path, body, self)
        self._requests.add(worker)
        worker.completed.connect(self._request_completed)
        worker.failed.connect(self._request_failed)
        worker.finished.connect(lambda worker=worker: self._requests.discard(worker))
        worker.finished.connect(worker.deleteLater)
        worker.start()

    def _request_completed(self, key, result):
        self._responses[key] = result
        if key in ('device-save','volume-save') and isinstance(result, dict):
            self._responses['settings'] = {**self._responses.get('settings', {}), **result}
        if key in ("wifi-change", "bluetooth-change", "pairing-cancel") and isinstance(result, dict):
            self._status = {**self._status, **{field: result[field] for field in ('wifi', 'wifi_network', 'bluetooth', 'bluetooth_connected', 'pairing') if field in result}}
        self._busy[key] = False
        self._error = ""
        self._poll_error = False
        self.responsesChanged.emit()
        self.busyChanged.emit()
        self.errorChanged.emit()
        if key in ('wifi-change','bluetooth-change','pairing-cancel'): self.statusChanged.emit()
        started = getattr(self, '_ui_request_times', {}).pop(key, None)
        if started is not None: self.observeUi('request.' + key, (time.monotonic()-started)*1000)
        self.requestFinished.emit(key, True)
        if key in ("stop", "device-save", "volume-save", "wifi-change", "bluetooth-change", "module-action", "delete-project", "delete-file"):
            self.refresh()

    def _request_failed(self, key, error):
        self._busy[key] = False
        self._error = error
        self._poll_error = False
        self._errors[key] = error
        self.errorsChanged.emit()
        self.busyChanged.emit()
        self.errorChanged.emit()
        started = getattr(self, '_ui_request_times', {}).pop(key, None)
        if started is not None: self.observeUi('request.' + key, (time.monotonic()-started)*1000)
        self.requestFinished.emit(key, False)

    @Slot(str, str)
    def fetch(self, key, path):
        self._request(key, "GET", path)

    @Slot(str, str, str, "QVariantMap")
    def mutate(self, key, method, path, body):
        if method not in ("POST", "PATCH", "DELETE"):
            self._failed("Método inválido")
            return
        self._request(key, method, path, dict(body) if body else None)

    @Slot()
    def stopProgram(self):
        self._request("stop", "POST", "/api/local/stop")


def main():
    os.environ.setdefault("QT_IM_MODULE", "qtvirtualkeyboard")
    from PySide6.QtQuickControls2 import QQuickStyle
    QQuickStyle.setFallbackStyle("Basic")
    QQuickStyle.setStyle("Style")
    app = QApplication(sys.argv)
    app.setApplicationName("SER UI")
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "logo_quadrada.png")))
    from camera_view import CameraView, register_camera_frame
    register_camera_frame()
    from media_audio import register_media_audio
    register_media_audio()
    camera_view = CameraView(app)
    bridge = Bridge(camera_view)
    app.aboutToQuit.connect(bridge.close)
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(Path(__file__).parent))
    engine.rootContext().setContextProperty("ser", bridge)
    engine.rootContext().setContextProperty("cameraView", camera_view)
    wallpaper = Path(__file__).parent / "assets" / "wallpaper.png"
    engine.rootContext().setContextProperty("wallpaperUrl", QUrl.fromLocalFile(str(wallpaper)))
    engine.load(QUrl.fromLocalFile(str(Path(__file__).with_name("Main.qml"))))
    if not engine.rootObjects():
        raise SystemExit("Não foi possível abrir a interface QML")
    root = engine.rootObjects()[0]
    root.frameSwapped.connect(bridge.framePresented)
    camera_view.attach(root)
    raise SystemExit(app.exec())


if __name__ == "__main__":
    main()
