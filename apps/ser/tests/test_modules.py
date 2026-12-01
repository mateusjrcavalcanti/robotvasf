import struct
import threading
import time
import unittest
from unittest.mock import Mock

from adapters.contracts import ModuleUnavailable
from adapters.raspberry_pi.spi_modules import SpiModules, encode, decode
from adapters.simulated.modules import SimulatedModules
from runtime.modules.catalog import module_at, CAPABILITY_BITS, SPI_PROTOCOL_VERSION


class ModuleTests(unittest.TestCase):
    def test_physical_descriptor_requires_matching_type_capabilities_and_version(self):
        adapter = SpiModules.__new__(SpiModules)
        for address in (1, 2, 3, 6, 8, 11, 16, 31, 32, 47):
            module = module_at(address)
            descriptor = bytes([module.type_id, SPI_PROTOCOL_VERSION,
                                sum(CAPABILITY_BITS[item] for item in module.capabilities),
                                module.infrared_channels]) + bytes.fromhex('123456789abc')
            adapter.transfer = Mock(return_value=descriptor)
            self.assertEqual(adapter.describe(address).uid, '123456789abc')
            for index in range(4):
                damaged = bytearray(descriptor)
                damaged[index] ^= 1
                adapter.transfer.return_value = bytes(damaged)
                with self.assertRaises(ModuleUnavailable):
                    adapter.describe(address)

    def test_physical_samples_obey_validity_flags_and_module_channels(self):
        adapter = SpiModules.__new__(SpiModules)
        payload = struct.pack('>fffBiBBHB', 24.5, 60, 75, 3, -12, 3, 90, 2, 3)
        self.assertEqual(len(payload), 22)
        adapter.transfer = Mock(return_value=payload)
        sample = adapter.readings(1)
        self.assertEqual(sample['infrared'], [True, True])
        self.assertEqual(sample['step_position'], -12)
        self.assertTrue(sample['stepper_energized'])
        self.assertEqual(sample['servo_degrees'], 90)
        self.assertEqual(sample['sample_age_seconds'], 2)
        self.assertEqual(adapter.readings(8)['infrared'], [True])
        self.assertIsNone(adapter.readings(8)['temperature_c'])
        adapter.transfer.return_value = payload[:-1] + b'\0'
        sample = adapter.readings(1)
        for field in ('temperature_c', 'humidity_percent', 'light_percent', 'sample_age_seconds'):
            self.assertIsNone(sample[field])

    def test_frame_rejects_corruption_and_wrong_recipient(self):
        frame = encode(1, 100, b'hello')
        self.assertEqual(decode(frame, 1, 100), b'hello')
        with self.assertRaises(ModuleUnavailable):
            decode(frame, 2, 100)
        corrupted = bytearray(frame)
        corrupted[5] ^= 1
        with self.assertRaises(ModuleUnavailable):
            decode(bytes(corrupted), 1, 100)

    def test_simulator_supports_all_types_and_validates_sensor_channels(self):
        adapter = SimulatedModules()
        for address in (3, 8, 16, 32):
            adapter.set_present(address, True)
        adapter.configure(3, {'temperature_c': None, 'humidity_percent': 80, 'light_percent': 20})
        self.assertIsNone(adapter.readings(3)['temperature_c'])
        self.assertEqual(adapter.readings(3)['humidity_percent'], 80)
        adapter.configure(8, {'infrared': [True]})
        self.assertEqual(adapter.readings(8)['infrared'], [True])
        self.assertEqual(adapter.readings(16)['infrared'], [])
        for values in ({'infrared': [True, False]}, {'temperature_c': 23}):
            with self.assertRaises(ValueError):
                adapter.configure(8, values)
        with self.assertRaises(ModuleUnavailable):
            adapter.position_servo(16, 90)
        adapter.configure(3, {'fault': 'DHT22 desconectado'})
        with self.assertRaisesRegex(ModuleUnavailable, 'DHT22'):
            adapter.readings(3)

    def test_simulated_stepper_can_be_interrupted_and_is_deenergized(self):
        adapter = SimulatedModules(step_interval=.001)
        errors = []
        def move():
            try:
                adapter.move_steps(1, 10000)
            except ValueError as error:
                errors.append(str(error))
        thread = threading.Thread(target=move)
        thread.start()
        deadline = time.monotonic() + 1
        while adapter.readings(1)['step_position'] < 2 and time.monotonic() < deadline:
            time.sleep(.002)
        adapter.stop_stepper(1)
        thread.join(1)
        self.assertFalse(thread.is_alive())
        sample = adapter.readings(1)
        self.assertFalse(sample['stepper_energized'])
        self.assertFalse(sample['stepper_running'])
        self.assertLess(sample['step_position'], 10000)
        self.assertTrue(errors)


if __name__ == '__main__':
    unittest.main()
