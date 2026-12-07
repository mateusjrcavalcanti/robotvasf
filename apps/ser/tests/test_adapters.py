import asyncio
import os
import struct
import unittest
from unittest.mock import patch, AsyncMock, Mock

from configuration import create_services
from adapters.raspberry_pi.bno055 import Bno055
from adapters.raspberry_pi.connman_wifi import network, ConnmanWifi
from dbus_next import Variant
from adapters.raspberry_pi.imx500_camera import Imx500Camera
from adapters.raspberry_pi.usb_yolo_camera import UsbYoloCamera
from runtime.context import configure
from runtime.modules import ambiental, infravermelho, motor_de_passo, servomotor
from runtime.modules.catalog import module_at
from runtime.native import camera, imu, microphone, speaker


class AdapterTests(unittest.TestCase):
    def test_same_native_library_for_both_simulated_platforms(self):
        for profile, model in (("raspberry_pi_zero_2w", "imx500"), ("raspberry_pi_5", "usb_yolo")):
            with self.subTest(profile=profile), patch.dict(os.environ, {
                "ROBOTVASF_SER_MODE": "simulation", "ROBOTVASF_SER_PLATFORM": profile,
            }):
                services = create_services()
                configure(services.modules, services.display, services.native)
                self.assertEqual(camera.status()["model"], model)
                image = camera.capture()
                self.assertEqual(image[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", image[16:24]), (320, 240))
                self.assertGreater(camera.detect_objects()[0]["confidence"], .5)
                self.assertIn("roll_deg", imu.read())
                self.assertGreater(microphone.capture()["samples"], 0)
                speaker.play_test_tone()

    def test_removable_library_shares_the_selected_adapter(self):
        with patch.dict(os.environ, {"ROBOTVASF_SER_MODE": "simulation"}):
            services = create_services()
        configure(services.modules, services.display, services.native)
        self.assertEqual(ambiental.get_temperature(3), 23.5)
        self.assertEqual(ambiental.get_humidity(3), 58)
        self.assertEqual(ambiental.get_light(3), 65)
        services.modules.configure(9, {'infrared': [True]})
        self.assertTrue(infravermelho.detected(9, 0))
        self.assertEqual(motor_de_passo.move_steps(16, 10), 10)
        motor_de_passo.stop_stepper(16)
        servomotor.position_servo(32, 90)
        self.assertEqual(services.modules.readings(32)["servo_degrees"], 90)
        services.modules.set_present(3, False)
        with self.assertRaises(LookupError):
            ambiental.get_temperature(3)

    def test_profile_selects_physical_camera_without_loading_optional_dependencies(self):
        for profile, adapter in (("raspberry_pi_zero_2w", Imx500Camera), ("raspberry_pi_5", UsbYoloCamera)):
            with patch.dict(os.environ, {"ROBOTVASF_SER_MODE": "raspberry-pi",
                                       "ROBOTVASF_SER_PLATFORM": profile, "ROBOTVASF_SER_SPI": "0"}):
                self.assertIsInstance(create_services().native.camera, adapter)

    def test_physical_imu_uses_bno055(self):
        with patch.dict(os.environ, {
            "ROBOTVASF_SER_MODE": "raspberry-pi",
            "ROBOTVASF_SER_PLATFORM": "raspberry_pi_zero_2w",
            "ROBOTVASF_SER_SPI": "0",
        }):
            self.assertIsInstance(create_services().native.imu, Bno055)

    def test_invalid_profile_is_rejected(self):
        with patch.dict(os.environ, {"ROBOTVASF_SER_PLATFORM": "invalid"}):
            with self.assertRaises(ValueError):
                create_services()

    def test_module_address_boundaries(self):
        for first, last, capability in ((3, 6, "ambiental"), (8, 11, "infravermelho"),
                                        (16, 31, "motor_de_passo"), (32, 47, "servomotor")):
            for address in (first, last):
                self.assertEqual(module_at(address).capabilities, (capability,))
        for address in (0, 1, 2, 7, 12, 15, 48):
            with self.assertRaises(ValueError):
                module_at(address)

    def test_connman_network_contract(self):
        item = network('/net/connman/service/wifi_test', {
            'Name': Variant('s', 'SER:RobotVASF'), 'Strength': Variant('y', 80),
            'Security': Variant('as', ['psk']), 'State': Variant('s', 'online'),
        })
        self.assertEqual(item['ssid'], 'SER:RobotVASF')
        self.assertTrue(item['secured'])
        self.assertTrue(item['connected'])
        self.assertEqual(item['signal'], 80)

    def test_connman_unregisters_password_agent_when_connection_fails(self):
        bus = Mock()
        bus.connect = AsyncMock(return_value=bus)
        path = '/net/connman/service/wifi_robotvasf'
        calls = []
        async def call(_bus, object_path, interface, member, signature='', body=None):
            calls.append(member)
            if member == 'GetServices':
                return [[(path, {'Type': Variant('s', 'wifi'), 'Name': Variant('s', 'RobotVASF')})]]
            if member == 'Connect':
                raise RuntimeError('Senha inválida')
            return []
        adapter = ConnmanWifi()
        with patch('adapters.raspberry_pi.connman_wifi.MessageBus', return_value=bus), \
             patch.object(adapter, '_call', side_effect=call):
            with self.assertRaisesRegex(RuntimeError, 'Senha inválida'):
                asyncio.run(adapter._execute('connect', 'password', 'RobotVASF'))
        self.assertEqual(calls, ['GetServices', 'RegisterAgent', 'Connect', 'UnregisterAgent'])
        agent = bus.export.call_args.args[1]
        self.assertEqual(agent.service, path)
        bus.disconnect.assert_called_once()
