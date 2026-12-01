from runtime.context import native

_last = None


def capture():
    return native().audio.capture()


def record(seconds=2):
    from runtime.assets import assets
    from runtime.system import cancellation
    global _last
    directory = assets.root.parent / 'recordings'
    directory.mkdir(parents=True, exist_ok=True)
    _last = native().audio.capture(seconds, cancellation(), directory / 'capture.wav')
    return _last


def peak():
    if _last is None:
        raise ValueError("Capture o microfone antes de consultar o pico")
    return _last['peak']
