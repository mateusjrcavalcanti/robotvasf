"""Configurações locais do SER acessíveis somente após autorização da sessão."""
import os
import re
import socket
import subprocess

from runtime.software_volume import SoftwareVolume


class DeviceSettings:
    def __init__(self, simulation=False):
        self.simulation = simulation
        self.revision = 0
        self._software_volume = SoftwareVolume()
        self._name = "ser" if simulation else None
        self._volume = 100 if simulation else None

    def identity(self):
        if self.simulation:
            return "simulation-ser"
        from pathlib import Path
        import hashlib
        machine = Path('/etc/machine-id').read_text().strip()
        if not machine:
            raise ValueError('Identidade persistente do SER indisponível')
        return hashlib.sha256(('robotvasf-ser:' + machine).encode()).hexdigest()[:32]

    def hostname(self):
        return self._name if self.simulation else socket.gethostname().split('.')[0]

    def name(self):
        return f"RobotVASF - {self.hostname()}"

    def volume(self):
        if self.simulation:
            return self._volume
        try:
            if self._software_volume.supported():
                return self._software_volume.read()
            result = subprocess.run(['amixer', 'get', 'Master'], capture_output=True, text=True, timeout=5)
        except (OSError, subprocess.SubprocessError):
            return None
        values = re.findall(r'\[(\d+)%\]', result.stdout) if result.returncode == 0 else []
        return int(values[-1]) if values else None

    def snapshot(self):
        return {'name': self.name(), 'hostname': self.hostname(), 'volume': self.volume()}

    def set_volume(self, value):
        if type(value) is not int or not 0 <= value <= 100:
            raise ValueError('Volume deve estar entre 0 e 100')
        if self.simulation:
            self._volume = value
        elif self._software_volume.supported():
            self._software_volume.set(value)
        else:
            subprocess.run(['amixer', 'set', 'Master', f'{value}%'], check=True,
                           capture_output=True, timeout=10)
        self.revision += 1
        return self.snapshot()

    def set_name(self, value):
        if not isinstance(value, str) or len(value) > 16 or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]*[a-z0-9])?', value):
            raise ValueError('Use 1 a 16 letras minúsculas, números ou hífens internos')
        if self.simulation:
            self._name = value
        else:
            subprocess.run(['hostnamectl', 'set-hostname', value], check=True,
                           capture_output=True, timeout=10)
        self.revision += 1
        return self.snapshot()


settings = DeviceSettings(os.environ.get('ROBOTVASF_SER_MODE') == 'simulation')
