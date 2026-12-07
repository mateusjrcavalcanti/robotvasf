"""Serialize the prototype SPI bus, prioritizing control without starving discovery."""
from contextlib import contextmanager
from threading import Condition
import time


class SpiPriority:
    def __init__(self):
        self._condition = Condition()
        self._waiting = []
        self._busy = False
        self._sequence = 0

    @contextmanager
    def hold(self, priority):
        with self._condition:
            self._sequence += 1
            token = (priority, time.monotonic(), self._sequence)
            self._waiting.append(token)
            try:
                while True:
                    now = time.monotonic()
                    # Promote aged requests so environmental readings/discovery
                    # still progress during continuous motion and presence.
                    best = min(self._waiting, key=lambda item: (0 if now - item[1] >= 1 else item[0], item[2]))
                    if not self._busy and best == token:
                        self._waiting.remove(token)
                        self._busy = True
                        break
                    self._condition.wait(.05)
            except BaseException:
                self._waiting.remove(token)
                self._condition.notify_all()
                raise
        try:
            yield
        finally:
            with self._condition:
                self._busy = False
                self._condition.notify_all()
