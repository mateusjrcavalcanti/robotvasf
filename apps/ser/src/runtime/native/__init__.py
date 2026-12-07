from dataclasses import dataclass, field
import time
import subprocess
from threading import Lock

from adapters.contracts import AudioAdapter, CameraAdapter, ImuAdapter


@dataclass
class NativeDevices:
    imu: ImuAdapter
    audio: AudioAdapter
    camera: CameraAdapter
    _availability_lock: Lock = field(default_factory=Lock, init=False, repr=False)
    _availability_at: float = field(default=float('-inf'), init=False, repr=False)
    _availability_cache: dict = field(default_factory=dict, init=False, repr=False)

    def availability(self, read_orientation=None, simulation=False):
        from runtime.native_status import build_native_status, display_status
        with self._availability_lock:
            now = time.monotonic()
            if now - self._availability_at < 5:
                return {key: dict(value) for key, value in self._availability_cache.items()}
            orientation, error = None, None
            try:
                orientation = (read_orientation or self.orientation)()
            except (OSError, ValueError, RuntimeError, LookupError) as failure:
                error = str(failure)[:160]
            try:
                vision = self.camera_capabilities()
            except (OSError, ValueError, RuntimeError, ImportError):
                vision = {'available': False, 'error': 'O driver da câmera não respondeu.'}
            try:
                audio = self.audio_devices()
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                audio = {'capture': {'available': False}, 'playback': {'available': False}}
            self._availability_cache = build_native_status(orientation, error, vision, audio, display_status(simulation))
            self._availability_at = time.monotonic()
            return {key: dict(value) for key, value in self._availability_cache.items()}

    def orientation(self):
        return self.imu.read()

    def audio_devices(self):
        return self.audio.devices()

    def play_tone(self):
        return self.audio.play_tone()

    def capture(self):
        return self.audio.capture()

    def camera_status(self):
        return self.camera.status()

    def camera_capabilities(self):
        if hasattr(self.camera, "capabilities"):
            return self.camera.capabilities()
        return self.camera.status()
