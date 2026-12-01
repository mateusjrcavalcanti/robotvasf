"""RobotVASF five-wire prototype transport, mode 0, fixed 32-byte frames."""
import math
import struct
import time
from threading import Event, Lock, Thread
from dataclasses import asdict, replace

from adapters.contracts import ModuleUnavailable
from runtime.modules.catalog import CATALOG, CAPABILITY_BITS, SPI_PROTOCOL_VERSION, module_at


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ (0x07 if crc & 0x80 else 0)) & 255
    return crc


def encode(address: int, function: int, data: bytes = b"") -> bytes:
    if not 1 <= address <= 255 or not 0 <= function <= 255 or len(data) > 28:
        raise ValueError("Quadro SPI inválido")
    body = bytes([address, function, len(data)]) + data
    return (body + bytes([crc8(body)])).ljust(32, b"\0")


def decode(frame: bytes, address: int, function: int) -> bytes:
    if len(frame) != 32 or frame[:2] != bytes([address, function]):
        raise ModuleUnavailable(f"Módulo 0x{address:02X} sem resposta válida")
    size = frame[2]
    if size > 28 or crc8(frame[:3 + size]) != frame[3 + size]:
        raise ModuleUnavailable(f"CRC SPI inválido em 0x{address:02X}")
    return frame[3:3 + size]


class SpiModules:
    def __init__(self, bus: int = 0, device: int = 0):
        import spidev
        self._spi = spidev.SpiDev()
        self._spi.open(bus, device)
        self._spi.no_cs = True
        self._spi.mode = 0
        self._spi.max_speed_hz = 10000
        self._lock = Lock()
        self.cancel = Event()
        self._cache_lock = Lock()
        self._present = {}
        self._misses = {}
        self._last_probe = {}
        self._errors = {}
        self._closed = Event()
        self._addresses = [address for first, last, *_ in CATALOG for address in range(first, last + 1)]
        self._scanner = Thread(target=self._discover, daemon=True, name="ser-spi-discovery")
        self._scanner.start()

    def close(self):
        self._closed.set()
        self._scanner.join(1)
        with self._lock:
            self._spi.close()

    def transfer(self, address: int, function: int, data: bytes = b"") -> bytes:
        with self._lock:
            time.sleep(.02)
            self._spi.xfer2(list(encode(address, function, data)))
            time.sleep(.02)
            response = bytes(self._spi.xfer2([0] * 32))
            time.sleep(.02)
        return decode(response, address, function)

    def _discover(self):
        cursor = 0
        priority = 0
        while not self._closed.is_set():
            now = time.monotonic()
            with self._cache_lock:
                due = [address for address in self._present if now - self._last_probe.get(address, 0) >= .5]
            if due and priority < 2:
                address = min(due, key=lambda item: self._last_probe.get(item, 0))
                priority += 1
            else:
                address = self._addresses[cursor]
                cursor = (cursor + 1) % len(self._addresses)
                priority = 0
            try:
                module = self.describe(address)
                with self._cache_lock:
                    duplicates = [other for other, known in self._present.items() if other != address and known.uid == module.uid]
                    if duplicates:
                        raise ModuleUnavailable("Identidade duplicada em endereços SPI diferentes")
                    self._present[address] = module
                    self._misses[address] = 0
                    self._errors.pop(address, None)
            except (OSError, ValueError, ModuleUnavailable) as error:
                with self._cache_lock:
                    if address in self._present:
                        self._misses[address] = self._misses.get(address, 0) + 1
                        self._errors[address] = str(error)
                        if self._misses[address] >= 2:
                            self._present.pop(address, None)
            finally:
                self._last_probe[address] = time.monotonic()
            self._closed.wait(.01)

    def describe(self, address):
        definition = module_at(address)
        data = self.transfer(address, 254)
        mask = sum(CAPABILITY_BITS[capability] for capability in definition.capabilities)
        if len(data) != 10 or data[:4] != bytes([definition.type_id, SPI_PROTOCOL_VERSION, mask, definition.infrared_channels]):
            raise ModuleUnavailable(f"Descritor/versão SPI incompatível em 0x{address:02X}; atualize o firmware")
        if data[4:] in {bytes(6), bytes([255]) * 6}:
            raise ModuleUnavailable("Identidade do módulo SPI inválida")
        return replace(definition, uid=data[4:].hex())

    def inventory(self):
        with self._cache_lock:
            return [asdict(self._present[address]) for address in sorted(self._present)]

    def diagnostics(self):
        with self._cache_lock:
            return dict(self._errors)

    def readings(self, address):
        module = module_at(address)
        data = self.transfer(address, 100)
        if len(data) != 22:
            raise ModuleUnavailable("Formato de leitura SPI incompatível; atualize o firmware")
        temperature, humidity, light = struct.unpack(">fff", data[:12])
        environmental = "ambiental" in module.capabilities
        stepper = "motor_de_passo" in module.capabilities
        return {
            "temperature_c": temperature if environmental and data[21] & 1 and math.isfinite(temperature) else None,
            "humidity_percent": humidity if environmental and data[21] & 1 and math.isfinite(humidity) else None,
            "light_percent": light if environmental and data[21] & 2 and math.isfinite(light) else None,
            "infrared": [bool(data[12] & (1 << channel)) for channel in range(module.infrared_channels)],
            "step_position": struct.unpack(">i", data[13:17])[0] if stepper else None,
            "stepper_energized": bool(data[17] & 2) if stepper else False,
            "stepper_running": bool(data[17] & 1) if stepper else False,
            "servo_degrees": data[18] if data[18] != 255 and "servomotor" in module.capabilities else None,
            "sample_age_seconds": float(int.from_bytes(data[19:21], "big")) if environmental and data[21] & 1 else None,
        }

    def _action(self, address, function, data=b""):
        if self.transfer(address, function, data) != b"\0":
            raise ValueError("Módulo rejeitou o comando")

    def move_steps(self, address: int, steps: int) -> int:
        if type(steps) is not int or abs(steps) > 100000:
            raise ValueError("Passos fora de -100000 a 100000")
        if "motor_de_passo" not in module_at(address).capabilities:
            raise ModuleUnavailable(address)
        self._action(address, 110, struct.pack(">i", steps))
        while True:
            if self.cancel.is_set():
                self.stop_stepper(address)
                raise ValueError("Motor interrompido")
            state = self.readings(address)
            if not state["stepper_running"]:
                return state["step_position"]
            time.sleep(.05)

    def stop_stepper(self, address: int) -> None:
        if "motor_de_passo" not in module_at(address).capabilities:
            raise ModuleUnavailable(address)
        self._action(address, 111)

    def position_servo(self, address: int, degrees: int) -> None:
        if type(degrees) is not int or not 0 <= degrees <= 180:
            raise ValueError("Ângulo fora de 0 a 180 graus")
        if "servomotor" not in module_at(address).capabilities:
            raise ModuleUnavailable(address)
        self._action(address, 112, bytes([degrees]))
