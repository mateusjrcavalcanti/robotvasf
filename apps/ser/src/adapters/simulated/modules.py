import math
import time
from dataclasses import asdict, replace
from threading import Event, Lock

from adapters.contracts import ModuleUnavailable
from runtime.modules.catalog import module_at


class SimulatedModules:
    """Mesmo catálogo, limites, estados e cancelamento dos módulos físicos."""

    def __init__(self, step_interval=.004):
        self._lock = Lock()
        self.cancel = Event()
        self.step_interval = step_interval
        self._modules = {}
        self._step_positions = {}
        self._stepper_energized = {}
        self._stepper_running = {}
        self._servo_positions = {}
        self._stop_flags = {}
        self._fixtures = {}
        self._faults = {}
        self._sample_origin = time.monotonic()
        self.set_present(1, True)

    def inventory(self):
        with self._lock:
            return [asdict(self._modules[address]) for address in sorted(self._modules)]

    def set_present(self, address, present):
        definition = module_at(address)
        with self._lock:
            if present and address not in self._modules:
                self._modules[address] = replace(definition, uid=f"02000000{address:04x}")
                self._step_positions[address] = 0
                self._stepper_running[address] = False
                self._stepper_energized[address] = False
                self._servo_positions[address] = None
                self._stop_flags[address] = Event()
                self._fixtures.setdefault(address, {
                    "temperature_c": 23.5, "humidity_percent": 58.0, "light_percent": 65.0,
                    "infrared": [False, True][:definition.infrared_channels],
                })
            elif not present:
                self._modules.pop(address, None)
                self._stop_flags.get(address, Event()).set()
                self._stepper_running[address] = False
                self._stepper_energized[address] = False

    def _require(self, address, capability=None):
        module = self._modules.get(address)
        if module is None or capability and capability not in module.capabilities:
            raise ModuleUnavailable(f"Módulo 0x{address:02X} indisponível para {capability or 'leitura'}")
        if self._faults.get(address):
            raise ModuleUnavailable(self._faults[address])
        return module

    def configure(self, address, values):
        definition = module_at(address)
        allowed = {"temperature_c", "humidity_percent", "light_percent", "infrared", "fault"}
        if set(values) - allowed:
            raise ValueError("Campo de simulação desconhecido")
        for key, value in values.items():
            if key == "fault":
                if value is not None and (not isinstance(value, str) or len(value) > 160):
                    raise ValueError("Falha simulada inválida")
            elif key == "infrared":
                if not isinstance(value, list) or len(value) != definition.infrared_channels or any(type(item) is not bool for item in value):
                    raise ValueError("Quantidade/canais infravermelhos incompatíveis")
            else:
                if "ambiental" not in definition.capabilities:
                    raise ValueError("Módulo não oferece sensores ambientais")
                if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
                    raise ValueError("Leitura simulada inválida")
                if value is not None and not (-40 <= value <= 80 if key == "temperature_c" else 0 <= value <= 100):
                    raise ValueError("Leitura simulada fora da faixa")
        with self._lock:
            if address not in self._modules:
                raise ModuleUnavailable(address)
            for key, value in values.items():
                if key == "fault":
                    self._faults[address] = value
                else:
                    self._fixtures[address][key] = list(value) if isinstance(value, list) else value

    def configuration(self, address):
        with self._lock:
            if address not in self._modules:
                raise ModuleUnavailable(address)
            return {**self._fixtures[address], "fault": self._faults.get(address)}

    def readings(self, address):
        with self._lock:
            module = self._require(address)
            fixture = self._fixtures[address]
            environmental = "ambiental" in module.capabilities
            stepper = "motor_de_passo" in module.capabilities
            return {
                "temperature_c": fixture["temperature_c"] if environmental else None,
                "humidity_percent": fixture["humidity_percent"] if environmental else None,
                "light_percent": fixture["light_percent"] if environmental else None,
                "infrared": list(fixture["infrared"]),
                "step_position": self._step_positions[address] if stepper else None,
                "stepper_running": self._stepper_running[address] if stepper else False,
                "stepper_energized": self._stepper_energized[address] if stepper else False,
                "servo_degrees": self._servo_positions[address] if "servomotor" in module.capabilities else None,
                "sample_age_seconds": (time.monotonic() - self._sample_origin) % 2.1 if environmental else None,
            }

    def move_steps(self, address, steps):
        if type(steps) is not int or abs(steps) > 100000:
            raise ValueError("Passos fora de -100000 a 100000")
        with self._lock:
            self._require(address, "motor_de_passo")
            if self._stepper_running[address]:
                raise ValueError("Motor já está em movimento")
            if not -2147483648 <= self._step_positions[address] + steps <= 2147483647:
                raise ValueError("Posição do motor excede inteiro de 32 bits")
            stop = Event()
            self._stop_flags[address] = stop
            self._stepper_running[address] = True
            self._stepper_energized[address] = bool(steps)
        try:
            direction = 1 if steps >= 0 else -1
            for _ in range(abs(steps)):
                if self.cancel.is_set() or stop.wait(self.step_interval):
                    raise ValueError("Motor interrompido")
                with self._lock:
                    self._require(address, "motor_de_passo")
                    self._step_positions[address] += direction
            with self._lock:
                return self._step_positions[address]
        finally:
            with self._lock:
                self._stepper_running[address] = False
                self._stepper_energized[address] = False

    def stop_stepper(self, address):
        with self._lock:
            module = self._modules.get(address)
            if module is None or "motor_de_passo" not in module.capabilities:
                raise ModuleUnavailable(address)
            self._stop_flags[address].set()
            self._stepper_energized[address] = False

    def position_servo(self, address, degrees):
        if type(degrees) is not int or not 0 <= degrees <= 180:
            raise ValueError("Ângulo fora de 0 a 180 graus")
        with self._lock:
            self._require(address, "servomotor")
            self._servo_positions[address] = degrees
