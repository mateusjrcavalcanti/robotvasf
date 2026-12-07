"""Transition state shared by the IR executor and exported Python."""
import time
from threading import Lock


class Transition:
    def __init__(self, mode="rising", tolerance=0, stable_seconds=.05, initial=True):
        self.mode, self.tolerance = mode, tolerance
        self.stable_seconds, self.initial = stable_seconds, initial
        self.previous = None
        self.candidate = None
        self.since = None
        self.initialized = False

    def observe(self, value, now=None):
        now = time.monotonic() if now is None else now
        numeric_change = (self.initialized and self.mode == "change" and
                          isinstance(value, (int, float)) and not isinstance(value, bool) and
                          isinstance(self.previous, (int, float)))
        if numeric_change:
            candidate = value != self.previous and abs(value - self.previous) >= self.tolerance
        else:
            candidate = value
        if candidate != self.candidate or self.since is None:
            self.candidate, self.since = candidate, now
        if now - self.since < self.stable_seconds:
            return False
        if not self.initialized:
            self.initialized = True
            self.previous = value
            return self.initial and (bool(value) if self.mode == "rising" else not bool(value) if self.mode == "falling" else True)
        previous = self.previous
        if self.mode in ("rising", "falling"):
            changed = bool(value) != bool(previous)
            self.previous = value
            return changed and (bool(value) if self.mode == "rising" else not bool(value))
        if isinstance(value, (int, float)) and not isinstance(value, bool) and isinstance(previous, (int, float)):
            changed = value != previous and abs(value - previous) >= self.tolerance
        else:
            changed = value != previous
        if changed:
            self.previous = value
        return changed


class Samples:
    """One bounded acquisition per source and cadence, shared between listeners."""
    def __init__(self):
        self._lock = Lock()
        self._items = {}
        self._sources = {}

    def read(self, key, acquire, interval=.05):
        with self._lock:
            source = self._sources.setdefault(key, Lock())
        # Only readers of the same physical source wait for one another.
        with source:
            now = time.monotonic()
            old = self._items.get(key)
            if old is not None and now - old[0] < interval:
                return old[1]
            value = acquire()
            # The freshness window starts when acquisition completes, even on a slow bus.
            self._items[key] = (time.monotonic(), value)
            return value


    def invalidate(self,key):
        with self._lock:
            source=self._sources.setdefault(key,Lock())
        with source:
            self._items.pop(key,None)
