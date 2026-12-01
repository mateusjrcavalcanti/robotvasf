import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import wave
import time


class AlsaAudio:
    def __init__(self):
        self.playback_device = os.environ.get("ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE", os.environ.get("ROBOTVASF_SER_ALSA_DEVICE", "ser_playback"))
        self.capture_device = os.environ.get("ROBOTVASF_SER_ALSA_CAPTURE_DEVICE", os.environ.get("ROBOTVASF_SER_ALSA_DEVICE", "ser_capture"))

    def devices(self) -> dict:
        def query(command):
            result = subprocess.run(command, capture_output=True, text=True, timeout=5)
            return {"available": result.returncode == 0, "detail": result.stdout or result.stderr}
        return {"playback": query(["aplay", "-l"]), "capture": query(["arecord", "-l"])}

    def play_tone(self, cancel=None) -> None:
        rate = 48000
        with tempfile.TemporaryDirectory(prefix="robotvasf-ser-audio-") as directory:
            filename = Path(directory) / "tone.wav"
            with wave.open(str(filename), "wb") as output:
                output.setparams((2, 4, rate, 0, "NONE", "not compressed"))
                output.writeframes(b"".join(
                    struct.pack("<ii", *([int(1800 * 65536 * math.sin(2 * math.pi * 440 * i / rate))] * 2))
                    for i in range(rate)
                ))
            self.play_file(filename, cancel)

    def _run(self, arguments, cancel=None, timeout=35):
        with subprocess.Popen(arguments, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
            started = time.monotonic()
            try:
                while process.poll() is None:
                    if cancel is not None and cancel.is_set():
                        raise ValueError("Áudio interrompido")
                    if time.monotonic() - started > timeout:
                        raise OSError("Tempo de áudio esgotado")
                    time.sleep(.02)
                if process.returncode:
                    raise OSError(process.stderr.read(4096).decode(errors='replace'))
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(1)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()

    def play_file(self, filename, cancel=None):
        with wave.open(str(filename), 'rb') as audio:
            duration = audio.getnframes() / audio.getframerate()
        self._run(['aplay', '-q', '-D', self.playback_device, str(filename)], cancel, duration + 5)

    def capture(self, seconds=2, cancel=None, filename=None) -> dict:
        seconds = float(seconds)
        if not math.isfinite(seconds) or not 0 < seconds <= 30:
            raise ValueError("Captura fora de 0 a 30 segundos")
        with tempfile.TemporaryDirectory(prefix="robotvasf-ser-audio-") as directory:
            filename = Path(filename) if filename is not None else Path(directory) / "capture.wav"
            self._run(["arecord", "-q", "-D", self.capture_device, "-s", str(int(seconds * 48000)), "-r", "48000", "-c", "2",
                       "-f", "S32_LE", str(filename)], cancel, seconds + 5)
            with wave.open(str(filename), "rb") as recording:
                count, peak = 0, 0
                while data := recording.readframes(4096):
                    for left, _right in struct.iter_unpack('<ii', data):
                        count += 1
                        peak = max(peak, abs(left))
            return {"samples": count, "peak": peak // 65536, "sample_rate": 48000, "seconds": seconds}
