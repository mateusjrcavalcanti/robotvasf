from runtime.context import native


def play_test_tone():
    from runtime.system import cancellation
    return native().audio.play_tone(cancel=cancellation())


def play_file(filename):
    from pathlib import Path
    from runtime.system import cancellation
    path = Path(filename)
    if path.suffix.lower() != '.wav' or not path.is_file():
        raise ValueError("Arquivo WAV indisponível")
    return native().audio.play_file(path, cancellation())
