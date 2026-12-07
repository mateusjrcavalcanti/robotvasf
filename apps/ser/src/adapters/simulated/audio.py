import math
import struct
import wave


class SimulatedAudio:
    def __init__(self):
        self.last_played = None
        self.peak = 1800

    def devices(self):
        return {"playback": {"available": True, "detail": "Saída simulada"},
                "capture": {"available": True, "detail": "Microfone simulado"}}

    def play_tone(self, cancel=None):
        if cancel and cancel.wait(1):
            raise ValueError("Áudio interrompido")

    def capture(self, seconds=2, cancel=None, filename=None, finish=None):
        if seconds is None:
            return self._capture_until(finish, cancel, filename)
        seconds = float(seconds)
        if not math.isfinite(seconds) or not 0 < seconds <= 30:
            raise ValueError("Captura fora de 0 a 30 segundos")
        if cancel and cancel.wait(seconds):
            raise ValueError("Captura interrompida")
        samples = int(seconds * 48000)
        if filename is not None:
            with wave.open(str(filename), 'wb') as output:
                output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
                for first in range(0, samples, 4096):
                    if cancel and cancel.is_set():
                        raise ValueError("Captura interrompida")
                    output.writeframes(b''.join(struct.pack('<ii', *([int(self.peak * 65536 * math.sin(2 * math.pi * 440 * i / 48000))] * 2))
                                               for i in range(first, min(first + 4096, samples))))
        return {"samples": samples, "peak": self.peak, "sample_rate": 48000, "seconds": seconds}

    def _capture_until(self, finish, cancel, filename):
        if finish is None:
            raise ValueError("Informe a condição de fim da gravação")
        count = 0
        with wave.open(str(filename), 'wb') as output:
            output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
            while not finish.wait(.02):
                if cancel and cancel.is_set():
                    raise ValueError("Captura interrompida")
                output.writeframes(struct.pack('<ii', self.peak * 65536, 0) * 960)
                count += 960
        if cancel and cancel.is_set():
            raise ValueError("Captura interrompida")
        return {"samples": count, "peak": self.peak, "sample_rate": 48000, "seconds": count / 48000}

    def play_file(self, filename, cancel=None):
        with wave.open(str(filename), 'rb') as audio:
            seconds = audio.getnframes() / audio.getframerate()
        self.last_played = str(filename)
        if cancel and cancel.wait(seconds):
            raise ValueError("Áudio interrompido")
