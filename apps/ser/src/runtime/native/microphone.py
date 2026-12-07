from tempfile import TemporaryDirectory
from pathlib import Path

from runtime.context import native

_last = None
_directory = None


def capture():
    return native().audio.capture()


def record(seconds=2, finish=None):
    from runtime.system import cancellation
    global _last, _directory
    if _directory is None:
        _directory = TemporaryDirectory(prefix="robotvasf-audio-")
    target = Path(_directory.name) / 'capture.wav'
    _last = None
    target.unlink(missing_ok=True)
    try:
        if finish is None:
            _last = native().audio.capture(seconds, cancellation(), target)
        else:
            _last = native().audio.capture(None, cancellation(), target, finish=finish)
        if cancellation().is_set():
            raise ValueError("Captura interrompida")
    except Exception:
        target.unlink(missing_ok=True)
        _last = None
        raise
    return _last


def record_while(condition):
    from runtime.recording import RecordingEnd
    return record(None, finish=RecordingEnd(lambda: not condition()))


def play_recording():
    from runtime.native.speaker import play_file
    if _last is None or _directory is None:
        raise ValueError("Grave um áudio nesta execução antes de reproduzir")
    play_file(Path(_directory.name) / 'capture.wav')


def cleanup():
    global _last, _directory
    _last = None
    if _directory is not None:
        _directory.cleanup()
        _directory = None


def peak():
    if _last is None:
        raise ValueError("Capture o microfone antes de consultar o pico")
    return _last['peak']
