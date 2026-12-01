import math
from threading import Lock


class SimulatedImu:
    def __init__(self):
        self._lock = Lock()
        self._values = {"heading_deg": 0, "roll_deg": 0, "pitch_deg": 0, "calibration": 255,
                        "acceleration_m_s2": [0, 0, 9.81], "gyroscope_deg_s": [0, 0, 0]}
        self._fault = False

    def configure(self, values):
        if set(values) - (set(self._values) | {'fault'}):
            raise ValueError('Campo IMU desconhecido')
        for key, value in values.items():
            if key == 'fault':
                if type(value) is not bool:
                    raise ValueError('Falha IMU inválida')
            elif key in ('acceleration_m_s2', 'gyroscope_deg_s'):
                if not isinstance(value, list) or len(value) != 3 or any(type(item) not in (int, float) or not math.isfinite(item) or abs(item) > 327 for item in value):
                    raise ValueError('Vetor IMU inválido')
            elif key == 'calibration':
                if type(value) is not int or not 0 <= value <= 255:
                    raise ValueError('Calibração fora de 0 a 255')
            elif type(value) not in (int, float) or not math.isfinite(value) or not (-180 <= value <= 360):
                raise ValueError('Orientação inválida')
        with self._lock:
            self._fault = values.get('fault', self._fault)
            self._values.update({key: value for key, value in values.items() if key != 'fault'})

    def read(self):
        with self._lock:
            if self._fault:
                raise OSError('BNO055 indisponível na simulação')
            return {key: list(value) if isinstance(value, list) else value for key, value in self._values.items()}
