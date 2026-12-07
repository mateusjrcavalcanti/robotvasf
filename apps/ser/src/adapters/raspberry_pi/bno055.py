"""BNO055 with combined register transactions and bounded recovery."""
from runtime.diagnostics import diagnose
import ctypes
import fcntl
import os
import struct
import time
from threading import Lock


class _Message(ctypes.Structure):
    _fields_ = [('address', ctypes.c_uint16), ('flags', ctypes.c_uint16),
                ('length', ctypes.c_uint16), ('buffer', ctypes.c_void_p)]


class _Transaction(ctypes.Structure):
    _fields_ = [('messages', ctypes.POINTER(_Message)), ('count', ctypes.c_uint32)]


class Bno055:
    def __init__(self):
        self._bno_initialized = False
        self._lock = Lock()

    @staticmethod
    def _register(bus, address, register, length):
        pointer = ctypes.create_string_buffer(bytes([register]), 1)
        data = ctypes.create_string_buffer(length)
        messages = (_Message * 2)(
            _Message(address, 0, 1, ctypes.addressof(pointer)),
            _Message(address, 1, length, ctypes.addressof(data)))
        transaction = _Transaction(messages, 2)
        # Repeated START: do not release the bus between pointer and register data.
        result = fcntl.ioctl(bus, 0x0707, transaction)
        if result != 2:
            raise OSError('Leitura BNO055 incompleta')
        return data.raw

    @diagnose('BNO055: leitura I2C')
    def read(self) -> dict:
        with self._lock:
            for attempt in range(3):
                try:
                    return self._read()
                except (OSError, struct.error, IndexError) as error:
                    self._bno_initialized = False
                    if attempt == 2:
                        raise OSError('Falha de comunicação BNO055: ' + str(error)) from error
                    time.sleep(.02)

    def _read(self) -> dict:
        address = int(os.environ.get('ROBOTVASF_SER_BNO055_ADDRESS', '0x28'), 0)
        device = os.environ.get('ROBOTVASF_SER_BNO055_DEVICE', '/dev/i2c-1')
        with open(device, 'r+b', buffering=0) as bus:
            # The backend and executor may own separate driver instances.
            # Serialize initialization as well as reads across both processes.
            fcntl.flock(bus, fcntl.LOCK_EX)
            fcntl.ioctl(bus, 0x0703, address)
            register = lambda index, length=1: self._register(bus, address, index, length)
            if register(0) != b'\xa0':
                raise OSError(f'BNO055 não identificado em {device}, endereço {address:#04x}')
            configured = register(0x3d) == b'\x0c' and register(0x3b) == b'\x00'
            if not self._bno_initialized and not configured:
                bus.write(b'\x07\x00')  # page zero
                bus.write(b'\x3d\x00')  # config mode
                time.sleep(.025)
                bus.write(b'\x3b\x00')  # m/s², degrees/s, degrees
                bus.write(b'\x3d\x0c')  # NDOF fusion
                time.sleep(.65)
            # Corrupted mode/units must not silently produce incorrect values.
            if register(0x3d) != b'\x0c' or register(0x3b) != b'\x00':
                raise OSError('Registradores I2C inconsistentes; confira clock stretching/frequência do barramento')
            self._bno_initialized = True
            raw = register(0x08, 24)
            acceleration = [value / 100 for value in struct.unpack_from('<hhh', raw, 0)]
            gyroscope = [value / 16 for value in struct.unpack_from('<hhh', raw, 12)]
            heading, roll, pitch = struct.unpack_from('<hhh', raw, 18)
            calibration = register(0x35)[0]
        return {'heading_deg': heading / 16, 'roll_deg': roll / 16,
                'pitch_deg': pitch / 16, 'calibration': calibration,
                'acceleration_m_s2': acceleration, 'gyroscope_deg_s': gyroscope}
