from dataclasses import dataclass

from adapters.contracts import AudioAdapter, CameraAdapter, ImuAdapter


@dataclass
class NativeDevices:
    imu: ImuAdapter
    audio: AudioAdapter
    camera: CameraAdapter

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
