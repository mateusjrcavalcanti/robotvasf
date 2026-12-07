from contextlib import contextmanager
from pathlib import Path
from threading import Event, Lock

from runtime.context import native

_lock = Lock()
_cancel = Event()


class PlaybackCancellation:
    def is_set(self):
        from runtime.system import cancellation
        return _cancel.is_set() or cancellation().is_set()

    def wait(self, timeout):
        import time
        deadline = time.monotonic() + timeout
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            _cancel.wait(min(.05, remaining))
        return True


@contextmanager
def playback():
    if not _lock.acquire(blocking=False):
        raise ValueError("Saída de áudio ocupada por outro evento")
    try:
        _cancel.clear()
        try:
            yield PlaybackCancellation()
        except ValueError:
            if not _cancel.is_set():
                raise
    finally:
        _lock.release()


def stop_playback():
    _cancel.set()


def play_test_tone():
    with playback() as cancel:
        return native().audio.play_tone(cancel=cancel)


def play_file(filename, loop=False):
    path = Path(filename)
    if path.suffix.lower() != '.wav' or not path.is_file():
        raise ValueError("Arquivo WAV indisponível")
    with playback() as cancel:
        while not cancel.is_set():
            native().audio.play_file(path, cancel)
            if not loop or cancel.wait(.01):
                break
