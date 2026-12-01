"""Métricas do Linux em execução; ausência de sensor continua indisponível."""
from pathlib import Path
from threading import Lock


class SystemMetrics:
    def __init__(self, proc=Path('/proc'), temperature=Path('/sys/class/thermal/thermal_zone0/temp')):
        self.proc, self.temperature = proc, temperature
        self._previous = None
        self._lock = Lock()

    def read(self):
        result = {'cpu': None, 'memory': None, 'temperature': None, 'uptime_seconds': None}
        try:
            counters = list(map(int, (self.proc / 'stat').read_text().splitlines()[0].split()[1:9]))
            total, idle = sum(counters), counters[3] + counters[4]
            with self._lock:
                if self._previous and total > self._previous[0]:
                    result['cpu'] = round(max(0, min(100, 100 * (1 - (idle - self._previous[1]) / (total - self._previous[0])))), 1)
                self._previous = total, idle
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
