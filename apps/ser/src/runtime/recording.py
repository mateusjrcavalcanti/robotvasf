"""Live finish condition for temporary microphone recordings."""
import time


class RecordingEnd:
    def __init__(self, predicate):
        self.predicate = predicate

    def is_set(self):
        return bool(self.predicate())

    def wait(self, timeout):
        deadline = time.monotonic() + timeout
        while not self.is_set():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(.02, remaining))
        return True
