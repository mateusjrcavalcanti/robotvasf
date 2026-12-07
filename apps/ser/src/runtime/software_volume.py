"""Persistent software mixer shared by every SER ALSA playback client."""
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from threading import RLock


class SoftwareVolume:
    def __init__(self, state=None):
        self.state = Path(state) if state is not None else Path(__file__).resolve().parents[2] / 'state' / 'volume.json'
        self._ready = False
        self._lock = RLock()

    def supported(self):
        device = os.environ.get('ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE', os.environ.get('ROBOTVASF_SER_ALSA_DEVICE', 'ser_playback'))
        try:
            return device == 'ser_playback' and '[RobotVASF' in Path('/proc/asound/cards').read_text()
        except OSError:
            return False

    def _command(self, *args):
        return subprocess.run(['amixer', '-c', 'RobotVASF', *args], check=True,
                              capture_output=True, text=True, timeout=5)

    def _read(self):
        result = self._command('sget', 'SER')
        values = re.findall(r'\[(\d+)%\]', result.stdout)
        if not values:
            raise OSError('O mixer SER Volume não retornou o volume')
        return int(values[-1])

    def _apply(self, value):
        self._command('sset', 'SER', f'{value}%')

    def _save(self, value):
        self.state.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=self.state.parent, delete=False) as stream:
                temporary = Path(stream.name)
                json.dump({'volume': value}, stream)
            temporary.replace(self.state)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)

    def _create_control(self):
        # Opening and closing the PCM instantiates softvol without writing audio.
        alsa = ctypes.CDLL('libasound.so.2')
        alsa.snd_pcm_open.argtypes = [ctypes.POINTER(ctypes.c_void_p), ctypes.c_char_p, ctypes.c_int, ctypes.c_int]
        alsa.snd_pcm_close.argtypes = [ctypes.c_void_p]
        alsa.snd_strerror.argtypes = [ctypes.c_int]
        alsa.snd_strerror.restype = ctypes.c_char_p
        pcm = ctypes.c_void_p()
        result = alsa.snd_pcm_open(ctypes.byref(pcm), b'ser_playback', 0, 1)
        if result < 0:
            raise OSError('Inicialização do volume ALSA: ' + alsa.snd_strerror(result).decode(errors='replace'))
        alsa.snd_pcm_close(pcm)

    def _initialize(self):
        if self._ready:
            return
        try:
            self._read()
        except subprocess.CalledProcessError:
            self._create_control()
            self._read()
        initial = 60
        if self.state.exists():
            try:
                initial = json.loads(self.state.read_text())['volume']
            except (ValueError, KeyError, TypeError) as error:
                raise OSError('Preferência de volume inválida') from error
            if type(initial) is not int or not 0 <= initial <= 100:
                raise OSError('Preferência de volume fora de 0–100')
        self._apply(initial)
        actual = self._read()
        if actual != initial:
            raise OSError('O mixer não aplicou o volume solicitado')
        self._save(actual)
        self._ready = True

    def read(self):
        with self._lock:
            self._initialize()
            return self._read()

    def set(self, value):
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError('Volume deve estar entre 0 e 100')
        with self._lock:
            self._initialize()
            previous = self._read()
            try:
                self._apply(value)
                if self._read() != value:
                    raise OSError('O mixer não aplicou o volume solicitado')
                self._save(value)
            except (OSError, subprocess.SubprocessError):
                self._apply(previous)
                raise
