from runtime.context import native


def status():
    return native().camera.status()


def capture():
    return native().camera.capture()


def detect_objects():
    return native().camera.detect()
