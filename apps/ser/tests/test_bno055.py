import ctypes
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch

from adapters.raspberry_pi.bno055 import Bno055


class Bno055Tests(unittest.TestCase):
    def test_register_read_uses_repeated_start(self):
        def ioctl(bus, request, transaction):
            self.assertEqual(request, 0x0707)
            self.assertEqual(transaction.count, 2)
            pointer, result = transaction.messages[0], transaction.messages[1]
            self.assertEqual(ctypes.string_at(pointer.buffer, 1), b'\x00')
            self.assertEqual((pointer.address, result.address, result.flags), (0x29, 0x29, 1))
            ctypes.memmove(result.buffer, b'\xa0', 1)
            return 2
        with patch('adapters.raspberry_pi.bno055.fcntl.ioctl', side_effect=ioctl):
            self.assertEqual(Bno055._register(Mock(), 0x29, 0, 1), b'\xa0')

    def test_snapshot_units_offsets_and_calibration(self):
        raw = struct.pack('<hhh', 100, -200, 981) + bytes(6) + struct.pack('<hhh', 16, -32, 48) + struct.pack('<hhh', 1440, -160, 320)
        registers = {0: b'\xa0', 0x3d: b'\x0c', 0x3b: b'\x00', 0x08: raw, 0x35: b'\xff'}
        imu = Bno055()
        with patch('builtins.open'), patch('adapters.raspberry_pi.bno055.fcntl.ioctl'), patch('adapters.raspberry_pi.bno055.fcntl.flock'), patch('adapters.raspberry_pi.bno055.time.sleep'), patch.object(imu, '_register', side_effect=lambda bus, address, index, length: registers[index]):
            value = imu.read()
        self.assertEqual(value['acceleration_m_s2'], [1, -2, 9.81])
        self.assertEqual(value['gyroscope_deg_s'], [1, -2, 3])
        self.assertEqual((value['heading_deg'], value['roll_deg'], value['pitch_deg'], value['calibration']), (90, -10, 20, 255))

    def test_transient_failure_recovers_but_persistent_failure_is_bounded(self):
        imu = Bno055()
        with patch.object(imu, '_read', side_effect=[OSError('I2C'), {'roll_deg': 0}]) as read, patch('adapters.raspberry_pi.bno055.time.sleep'):
            self.assertEqual(imu.read(), {'roll_deg': 0})
            self.assertEqual(read.call_count, 2)
        with patch.object(imu, '_read', side_effect=OSError('I2C')) as read, patch('adapters.raspberry_pi.bno055.time.sleep'):
            with self.assertRaisesRegex(OSError, 'Falha de comunicação BNO055'):
                imu.read()
            self.assertEqual(read.call_count, 3)

    def test_corrupted_mode_is_rejected(self):
        imu = Bno055()
        with patch('builtins.open'), patch('adapters.raspberry_pi.bno055.fcntl.ioctl'), patch('adapters.raspberry_pi.bno055.fcntl.flock'), patch('adapters.raspberry_pi.bno055.time.sleep'), patch.object(imu, '_register', side_effect=lambda bus, address, index, length: b'\xa0' if index == 0 else b'\x8c'):
            with self.assertRaisesRegex(OSError, 'Registradores I2C inconsistentes'):
                imu.read()


class I2cConfigurationTests(unittest.TestCase):
    def test_clock_configuration_preserves_content_backups_and_is_idempotent(self):
        spec = importlib.util.spec_from_file_location('ser_i2c_test', Path(__file__).resolve().parents[1] / 'raspberry-pi-os/i2c.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as directory:
            boot = Path(directory)
            original = '[pi4]\ndtparam=i2c_arm_baudrate=400000\n'
            (boot / 'config.txt').write_text(original)
            self.assertTrue(module.configure(boot))
            self.assertEqual((boot / 'config.txt.ser-i2c.bak').read_text(), original)
            self.assertFalse(module.configure(boot))
            self.assertTrue((boot / 'config.txt').read_text().endswith(module.SETTING + '\n'))
