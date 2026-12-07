"""Métricas do Linux em execução; ausência de sensor continua indisponível."""
import time
from pathlib import Path
from threading import Lock


class SystemMetrics:
    def __init__(self, proc=Path('/proc'), temperature=Path('/sys/class/thermal/thermal_zone0/temp'), sample_interval=1):
        self.proc, self.temperature = proc, temperature
        self.sample_interval = sample_interval
        self._cached = None
        self._sampled_at = 0
        self._sample_lock = Lock()
        self._previous = None
        self._previous_cores = {}
        self._lock = Lock()

    def read(self):
        with self._sample_lock:
            now = time.monotonic()
            if self._cached is None or now - self._sampled_at >= self.sample_interval:
                self._cached = self._read()
                self._sampled_at = now
            return dict(self._cached)

    @staticmethod
    def _percent(previous, total, idle):
        if previous and total > previous[0]:
            return round(max(0, min(100, 100 * (1 - (idle - previous[1]) / (total - previous[0])))), 1)
        return None

    def _read(self):
        result = {'cpu': None, 'cpus': [], 'memory': None, 'temperature': None, 'uptime_seconds': None}
        try:
            lines = (self.proc / 'stat').read_text().splitlines()
            counters = list(map(int, lines[0].split()[1:9]))
            total, idle = sum(counters), counters[3] + counters[4]
            with self._lock:
                result['cpu'] = self._percent(self._previous, total, idle)
                self._previous = total, idle
                cores = {}
                for line in lines[1:]:
                    parts = line.split()
                    if not parts or not parts[0].startswith('cpu') or not parts[0][3:].isdigit():
                        break
                    values = list(map(int, parts[1:9]))
                    core_total, core_idle = sum(values), values[3] + values[4]
                    cores[parts[0]] = self._percent(self._previous_cores.get(parts[0]), core_total, core_idle)
                    self._previous_cores[parts[0]] = (core_total, core_idle)
                result['cpus'] = [cores[name] for name in sorted(cores, key=lambda name: int(name[3:]))]
        except (OSError, ValueError, IndexError):
            pass
        try:
            values = {line.split(':')[0]: int(line.split()[1]) for line in (self.proc / 'meminfo').read_text().splitlines()}
            result['memory'] = round(100 * (1 - values['MemAvailable'] / values['MemTotal']), 1)
        except (OSError, ValueError, KeyError, ZeroDivisionError):
            pass
        try:
            result['uptime_seconds'] = int(float((self.proc / 'uptime').read_text().split()[0]))
        except (OSError, ValueError, IndexError):
            pass
        try:
            result['temperature'] = float(self.temperature.read_text()) / 1000
        except (OSError, ValueError):
            pass
        return result


metrics = SystemMetrics()
