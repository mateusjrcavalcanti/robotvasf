"""A single visible detail subscribes to SSE, with bounded cancellation/retry."""
import json
import socket
import urllib.request
from PySide6.QtCore import QThread, Signal


class ResourceFeed(QThread):
    received = Signal(str, dict)
    failed = Signal(str, str)

    def __init__(self, key, path, parent=None):
        super().__init__(parent)
        self.key, self.path = key, path
        self.connection = None

    def stop(self):
        self.requestInterruption()
        connection = self.connection
        if connection is not None:
            try:
                connection.fp.raw._sock.shutdown(socket.SHUT_RDWR)
            except (OSError, AttributeError):
                pass

    def run(self):
        while not self.isInterruptionRequested():
            try:
                with urllib.request.urlopen('http://127.0.0.1:8000' + self.path, timeout=8) as response:
                    self.connection = response
                    for line in response:
                        if self.isInterruptionRequested():
                            return
                        if not line.startswith(b'data: '):
                            continue
                        payload = json.loads(line[6:])
                        if 'error' in payload:
                            self.failed.emit(self.key, str(payload['error']))
                        else:
                            value = payload.get('value', payload.get('orientation'))
                            if isinstance(value, dict):
                                self.received.emit(self.key, value)
            except (OSError, ValueError) as error:
                if not self.isInterruptionRequested():
                    self.failed.emit(self.key, str(error))
                    self.msleep(500)
            finally:
                self.connection = None
