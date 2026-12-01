import fcntl
import os
import struct
import time
from threading import Lock


class Bno055:
    def __init__(self):
        self._bno_initialized = False
        self._lock = Lock()

    def read(self) -> dict:
        with self._lock:
            try:
                return self._read()
            except (struct.error, IndexError) as error:
                raise OSError("Leitura BNO055 incompleta") from error

    def _read(self) -> dict:
        address = int(os.environ.get("ROBOTVASF_SER_BNO055_ADDRESS", "0x28"), 0)
        with open("/dev/i2c-1", "r+b", buffering=0) as bus:
            fcntl.ioctl(bus, 0x0703, address)
            bus.write(b"\x00")
            if bus.read(1) != b"\xa0":
                raise OSError("BNO055 não identificado")
            if not self._bno_initialized:
                bus.write(b"\x3d\x00")
                time.sleep(.025)
                bus.write(b"\x3d\x0c")
                time.sleep(.65)
                self._bno_initialized = True
            bus.write(b"\x08")
            acceleration = [value / 100 for value in struct.unpack("<hhh", bus.read(6))]
            bus.write(b"\x14")
            gyroscope = [value / 16 for value in struct.unpack("<hhh", bus.read(6))]
            bus.write(b"\x1a")
            raw = bus.read(6)
            if len(raw) != 6:
                raise OSError("Leitura BNO055 incompleta")
            heading, roll, pitch = struct.unpack("<hhh", raw)
            bus.write(b"\x35")
            calibration = bus.read(1)[0]
        return {"heading_deg": heading / 16, "roll_deg": roll / 16,
                "pitch_deg": pitch / 16, "calibration": calibration,
                "acceleration_m_s2": acceleration, "gyroscope_deg_s": gyroscope}
