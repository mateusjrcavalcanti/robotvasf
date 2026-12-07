"""Bounded, thread-safe error history available through the local SER API."""
from collections import deque
from datetime import datetime, timezone
from functools import wraps
import logging
from threading import Lock


class ErrorHistory(logging.Handler):
    def __init__(self):
        super().__init__(logging.WARNING)
        self.entries = deque(maxlen=200)
        self.revision = 0
        self.lock_entries = Lock()

    def emit(self, record):
        entry = {
            'time': datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            'level': record.levelname,
            'source': record.name,
            'message': record.getMessage(),
        }
        if record.exc_info:
            entry['traceback'] = logging.Formatter().formatException(record.exc_info)
        with self.lock_entries:
            self.entries.append(entry)
            self.revision += 1

    def snapshot(self):
        with self.lock_entries:
            return list(self.entries)


class ExecutionHistory:
    """Bounded, thread-safe history of received/started/finished programs."""

    def __init__(self, capacity=100):
        self.capacity = capacity
        self.entries = deque(maxlen=capacity)
        self.revision = 0
        self.lock_entries = Lock()

    def record(self, status, **fields):
        entry = {
            'time': datetime.now(timezone.utc).isoformat(),
            'status': status,
            **{key: value for key, value in fields.items() if value is not None},
        }
        with self.lock_entries:
            self.entries.append(entry)
            self.revision += 1
        return entry

    def snapshot(self, limit=50):
        with self.lock_entries:
            return list(reversed(self.entries))[:max(0, min(limit, self.capacity))]


history = ErrorHistory()
logging.getLogger().addHandler(history)
executions = ExecutionHistory()


def diagnose(operation):
    """Record failures at the adapter boundary, including runtime and API calls."""
    def decorate(method):
        @wraps(method)
        def call(*args, **kwargs):
            try:
                return method(*args, **kwargs)
            except Exception:
                device = args[0] if args else None
                logging.getLogger('ser.hardware').exception(
                    '%s falhou (playback=%s, capture=%s)', operation,
                    getattr(device, 'playback_device', None),
                    getattr(device, 'capture_device', None))
                raise
        return call
    return decorate
