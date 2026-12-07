"""Bounded monotonic timing windows; never subtract Pi and MCU clocks."""
from collections import deque
from contextlib import contextmanager
from threading import Condition, Lock
import time


class Timings:
    def __init__(self, window=256, max_stages=32):
        self.window, self.max_stages = window, max_stages
        self._lock = Lock()
        self._stages = {}

    def observe(self, stage, milliseconds):
        if milliseconds < 0 or not milliseconds < 86400000:
            return
        with self._lock:
            if stage not in self._stages:
                if len(self._stages) >= self.max_stages:
                    return
                self._stages[stage] = [0, deque(maxlen=self.window)]
            row = self._stages[stage]
            row[0] += 1
            row[1].append(float(milliseconds))

    @contextmanager
    def measure(self, stage):
        started = time.monotonic_ns()
        try:
            yield
        finally:
            self.observe(stage, (time.monotonic_ns() - started) / 1000000)

    def snapshot(self):
        with self._lock:
            result = {}
            for stage, (count, samples) in self._stages.items():
                values = sorted(samples)
                def percentile(fraction):
                    return round(values[min(len(values)-1, max(0, int((len(values)-1)*fraction)))], 3)
                result[stage] = {'count': count, 'window': len(values), 'mean_ms': round(sum(values)/len(values), 3),
                                 'p50_ms': percentile(.5), 'p95_ms': percentile(.95), 'p99_ms': percentile(.99),
                                 'max_ms': round(values[-1], 3)}
            return result


class RevisionSignal:
    def __init__(self):
        self._condition = Condition()
        self.revision = 0
        self.changed_at_ns = time.monotonic_ns()

    def notify(self):
        with self._condition:
            self.revision += 1
            self.changed_at_ns = time.monotonic_ns()
            self._condition.notify_all()

    def wait(self, after, timeout=20):
        with self._condition:
            self._condition.wait_for(lambda: self.revision != after, timeout)
            return self.revision, self.changed_at_ns
