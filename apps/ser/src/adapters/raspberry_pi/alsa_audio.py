from runtime.diagnostics import diagnose
import signal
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

    @diagnose('ALSA: listar dispositivos')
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

    def _run(self, arguments, cancel=None, timeout=35, finish=None):
        with subprocess.Popen(arguments, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE) as process:
            started = time.monotonic()
            try:
                while process.poll() is None:
                    if cancel is not None and cancel.is_set():
                        raise ValueError("Áudio interrompido")
                    if finish is not None and finish.is_set():
                        process.send_signal(signal.SIGINT)
                        try:
                            process.wait(2)
                        except subprocess.TimeoutExpired:
                            raise OSError("Microfone não finalizou a gravação")
                        return
                    if timeout is not None and time.monotonic() - started > timeout:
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

    @diagnose('ALSA: reprodução')
    def play_file(self, filename, cancel=None):
        with wave.open(str(filename), 'rb') as audio:
            duration = audio.getnframes() / audio.getframerate()
        self._run(['aplay', '-q', '-D', self.playback_device, str(filename)], cancel, duration + 5)

    @diagnose('ALSA: captura do microfone')
    def capture(self, seconds=2, cancel=None, filename=None, finish=None) -> dict:
        seconds = float(seconds) if seconds is not None else None
        if seconds is None and finish is None:
            raise ValueError("Informe a condição de fim da gravação")
        if seconds is not None and (not math.isfinite(seconds) or not 0 < seconds <= 30):
            raise ValueError("Captura fora de 0 a 30 segundos")
        with tempfile.TemporaryDirectory(prefix="robotvasf-ser-audio-") as directory:
            filename = Path(filename) if filename is not None else Path(directory) / "capture.wav"
            command = ["arecord", "-q", "-D", self.capture_device, "-r", "48000", "-c", "2", "-f", "S32_LE"]
            if seconds is not None:
                command.extend(["-s", str(int(seconds * 48000))])
            command.append(str(filename))
            if finish is None:
                self._run(command, cancel, seconds + 5)
            else:
                self._run(command, cancel, None, finish=finish)
            with wave.open(str(filename), "rb") as recording:
                count, peak = 0, 0
                channel_peaks = [0, 0]
                while data := recording.readframes(4096):
                    for left, right in struct.iter_unpack('<ii', data):
                        count += 1
                        peak = max(peak, abs(left), abs(right))
                        channel_peaks[0] = max(channel_peaks[0], abs(left))
                        channel_peaks[1] = max(channel_peaks[1], abs(right))
            # O INMP441 mono ocupa um único slot I²S. Disponibilize esse sinal
            # nos dois canais para o MAX98357A, independentemente do canal escolhido.
            if max(channel_peaks) > 0 and min(channel_peaks) == 0:
                active = 0 if channel_peaks[0] else 1
                normalized = filename.with_suffix('.stereo.wav')
                try:
                    with wave.open(str(filename), 'rb') as source, wave.open(str(normalized), 'wb') as output:
                        output.setparams(source.getparams())
                        while data := source.readframes(4096):
                            if cancel is not None and cancel.is_set():
                                raise ValueError("Captura interrompida")
                            output.writeframes(b''.join(struct.pack('<ii', sample[active], sample[active])
                                                       for sample in struct.iter_unpack('<ii', data)))
                    normalized.replace(filename)
                finally:
                    normalized.unlink(missing_ok=True)
            return {"samples": count, "peak": peak // 65536, "sample_rate": 48000, "seconds": count / 48000}
