import struct
import threading
import time
import unittest
from dataclasses import replace
from unittest.mock import Mock

from adapters.contracts import ModuleUnavailable
from adapters.raspberry_pi.spi_modules import SpiModules, encode, decode
from adapters.simulated.modules import SimulatedModules
from runtime.modules.catalog import module_at, CAPABILITY_BITS, SPI_PROTOCOL_VERSION


class ModuleTests(unittest.TestCase):
    def test_physical_descriptor_requires_matching_type_capabilities_and_version(self):
        adapter = SpiModules.__new__(SpiModules)
        adapter._boots = {}
        for address in (3, 6, 8, 11, 16, 31, 32, 47):
            module = module_at(address)
            descriptor = bytes([module.type_id, SPI_PROTOCOL_VERSION,
                                sum(CAPABILITY_BITS[item] for item in module.capabilities),
                                module.infrared_channels]) + bytes.fromhex('123456789abc') + (123).to_bytes(4,'big')
            adapter.transfer = Mock(return_value=descriptor)
            self.assertEqual(adapter.describe(address).uid, '123456789abc')
            for index in range(4):
                damaged = bytearray(descriptor)
                damaged[index] ^= 1
                adapter.transfer.return_value = bytes(damaged)
                with self.assertRaises(ModuleUnavailable):
                    adapter.describe(address)

    def test_discovery_accepts_multiple_logical_modules_with_one_physical_uid(self):
        adapter = SpiModules.__new__(SpiModules)
        adapter._boots = {}
        adapter._cache_lock = threading.Lock()
        adapter._closed = threading.Event()
        adapter._present = {}
        adapter._misses = {}
        adapter._errors = {}
        adapter._last_probe = {}
        adapter._last_seen = {}
        adapter._backoff = {}
        adapter._addresses = [3, 8]
        adapter.describe = lambda address: replace(module_at(address), uid='123456789abc')
        scanner = threading.Thread(target=adapter._discover, daemon=True)
        scanner.start()
        try:
            deadline = time.monotonic() + 1
            while len(adapter.inventory()) < 2 and time.monotonic() < deadline:
                time.sleep(.01)
            modules = adapter.inventory()
            self.assertEqual([module['address'] for module in modules], [3, 8])
            self.assertEqual(modules[0]['uid'], modules[1]['uid'])
        finally:
            adapter._closed.set()
            scanner.join(1)

    def test_physical_samples_obey_validity_flags_and_module_channels(self):
        adapter = SpiModules.__new__(SpiModules)
        adapter._boots = {}
        payloads = {
            3: struct.pack('>fffHBH', 24.5, 60, 75, 2, 3, 3071),
            8: b'\x01', 16: struct.pack('>iBHB', -12, 3, 7, 1), 32: b'\x5a',
        }
        adapter.transfer = Mock(side_effect=lambda address, function: payloads[address])
        sample = adapter.readings(16)
        self.assertEqual(sample['infrared'], [])
        self.assertEqual(sample['step_position'], -12)
        self.assertTrue(sample['stepper_energized'])
        self.assertEqual(adapter.readings(32)['servo_degrees'], 90)
        self.assertEqual(adapter.readings(3)['sample_age_seconds'], 2)
        self.assertEqual(adapter.readings(3)['light_raw'], 3071)
        self.assertEqual(adapter.readings(8)['infrared'], [True])
        self.assertIsNone(adapter.readings(8)['temperature_c'])
        payloads[3] = struct.pack('>fffHBH', float('nan'), float('nan'), 75, 65535, 0, 3071)
        sample = adapter.readings(3)
        for field in ('temperature_c', 'humidity_percent', 'light_percent', 'sample_age_seconds'):
            self.assertIsNone(sample[field])

    def test_frame_rejects_corruption_and_wrong_recipient(self):
        frame = encode(3, 100, b'hello', response=True)
        self.assertEqual(decode(frame, 3, 100), b'hello')
        with self.assertRaises(ModuleUnavailable):
            decode(frame, 8, 100)
        corrupted = bytearray(frame)
        corrupted[5] ^= 1
        with self.assertRaises(ModuleUnavailable):
            decode(bytes(corrupted), 3, 100)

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
                adapter.move_steps(16, 10000)
            except ValueError as error:
                errors.append(str(error))
        thread = threading.Thread(target=move)
        thread.start()
        deadline = time.monotonic() + 1
        while adapter.readings(16)['step_position'] < 2 and time.monotonic() < deadline:
            time.sleep(.002)
        adapter.stop_stepper(16)
        thread.join(1)
        self.assertFalse(thread.is_alive())
        sample = adapter.readings(16)
        self.assertFalse(sample['stepper_energized'])
        self.assertFalse(sample['stepper_running'])
        self.assertLess(sample['step_position'], 10000)
        self.assertFalse(errors)

    def test_simulated_reversal_preserves_new_motion_and_reports_each_transition_once(self):
        adapter=SimulatedModules(); adapter.begin_execution(1)
        try:
            left=adapter.start_motion(16,mode='continuous',value=-1)
            adapter.stop_stepper(16)
            right=adapter.start_motion(16,mode='continuous',value=1)
            time.sleep(.02)
            self.assertTrue(adapter.readings(16)['stepper_running'])
            self.assertEqual(adapter.readings(16)['motion_command'],right)
            adapter.stop_stepper(16); time.sleep(.01)
            events=adapter.resource_events()
            self.assertEqual([(e['kind'],e['command']) for e in events],[('motion.started',left),('motion.stopped',left),('motion.started',right),('motion.stopped',right)])
            self.assertFalse(adapter.readings(16)['stepper_running'])
        finally: adapter.end_execution()


if __name__ == '__main__':
    unittest.main()
