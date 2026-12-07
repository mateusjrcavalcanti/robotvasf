import importlib.util
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'raspberry-pi-os'))

spec = importlib.util.spec_from_file_location('ser_prepare', Path(__file__).resolve().parents[1] / 'raspberry-pi-os/prepare.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)
from i2c import configuration as i2c_configuration


class DesktopPrepareTests(unittest.TestCase):
    def preparation(self, enabled, bluetooth='le'):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def path(value):
                return root / str(value).lstrip('/')
            for name in ('/boot/firmware/config.txt', '/etc/modules', '/etc/modprobe.d/raspi-blacklist.conf'):
                target = path(name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(i2c_configuration('original\n') if enabled and name == '/boot/firmware/config.txt' else 'original\n')
            bluetooth_config = path('/etc/bluetooth/main.conf')
            bluetooth_config.parent.mkdir(parents=True, exist_ok=True)
            bluetooth_config.write_text(f'[General]\nControllerMode = {bluetooth}\n')
            for name in ('/dev/spidev0.0', '/dev/i2c-1'):
                target = path(name)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.touch()
            def output(command, **kwargs):
                return 'audio spi i2c\n' if command[0] == 'id' else ('0\n' if enabled else '1\n')
            groups = [SimpleNamespace(gr_name=name) for name in ('audio', 'spi', 'i2c')]
            with patch.object(prepare, 'inspect', return_value={'user': 'mateus'}), \
                 patch.object(prepare.os, 'geteuid', return_value=0), \
                 patch.object(prepare, 'Path', side_effect=path), \
                 patch.object(prepare.grp, 'getgrall', return_value=groups), \
                 patch.object(prepare.subprocess, 'check_output', side_effect=output), \
                 patch.object(prepare, 'configure_audio', return_value=False) as configure_audio, \
                 patch.object(prepare, 'install_vision_models', return_value=[]) as install_models, \
                 patch.object(prepare, 'run') as run:
                prepare.apply('mateus')
            install_models.assert_called_once()
            self.assertEqual(configure_audio.call_args.args[0], 'i2s')
            import json
            report = json.loads(path('/var/lib/robotvasf-ser/preparation/latest.json').read_text())
            backup = Path(report['backup'])
            self.assertEqual((backup / 'config.txt').read_text(), i2c_configuration('original\n') if enabled else 'original\n')
            self.assertEqual((backup / 'main.conf').read_text(),
                             f'[General]\nControllerMode = {bluetooth}\n')
            self.assertEqual(bluetooth_config.read_text(), '[General]\nControllerMode = le\n')
            self.assertFalse(report['relogin_required'])
            commands = [call.args for call in run.call_args_list]
            membership = next(command for command in commands if command[0] == 'usermod')
            self.assertEqual(membership[1], '-aG')
            self.assertEqual(set(membership[2].split(',')), {'audio', 'spi', 'i2c'})
            self.assertFalse(any(command[0] == 'reboot' for command in commands))
            return report, commands

    def test_enables_missing_interfaces_and_reports_reboot(self):
        report, commands = self.preparation(False)
        self.assertEqual(report['changed_interfaces'], ['spi', 'i2c', 'i2c-clock'])
        self.assertTrue(report['reboot_required'])
        self.assertIn(('raspi-config', 'nonint', 'do_spi', '0'), commands)

    def test_repeat_does_not_reapply_enabled_interfaces(self):
        report, commands = self.preparation(True)
        self.assertEqual(report['changed_interfaces'], [])
        self.assertFalse(report['reboot_required'])
        self.assertFalse(any(command[0] == 'raspi-config' for command in commands))

    def test_initial_configuration_changes_bluez_to_ble_only(self):
        report, _commands = self.preparation(True, bluetooth='dual')
        self.assertTrue(report['changed_bluetooth'])
        self.assertTrue(report['reboot_required'])

    def test_bluetooth_configuration_preserves_other_sections_and_is_idempotent(self):
        original = '[General]\n#ControllerMode = dual\nName = RobotVASF\n\n[Policy]\nAutoEnable=true\n'
        configured = prepare.bluetooth_configuration(original)
        self.assertIn('[General]\nControllerMode = le\nName = RobotVASF', configured)
        self.assertIn('[Policy]\nAutoEnable=true', configured)
        self.assertEqual(prepare.bluetooth_configuration(configured), configured)

    def test_non_root_application_stops_before_package_install(self):
        with patch.object(prepare, 'inspect', return_value={}), \
             patch.object(prepare.os, 'geteuid', return_value=1000), \
             patch.object(prepare, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'sudo'):
                prepare.apply('mateus')
            run.assert_not_called()

    def test_finish_enables_user_service_at_boot_before_scheduling_reboot(self):
        with patch.object(prepare, 'inspect', return_value={}), \
             patch.object(prepare.os, 'geteuid', return_value=0), \
             patch.object(prepare, 'run') as run:
            prepare.finish('mateus')
        self.assertEqual(run.call_args_list[0].args, ('loginctl', 'enable-linger', 'mateus'))
        self.assertEqual(run.call_args_list[1].args[:3], ('shutdown', '-r', '+1'))

    def test_selects_imx500_firmware_and_only_four_permissive_models(self):
        self.assertIn('imx500-firmware', prepare.PACKAGES)
        self.assertIn('python3-picamera2', prepare.PACKAGES)
        self.assertIn('python3-opencv', prepare.PACKAGES)
        self.assertNotIn('imx500-all', prepare.PACKAGES)
        self.assertNotIn('imx500-models', prepare.PACKAGES)
        names = [name for name, _ in prepare.VISION_MODELS]
        self.assertEqual(len(names), 4)
        self.assertFalse(any('yolo' in name.lower() for name in names))

        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary)
            class FakeResponse:
                def __init__(self, payload):
                    self._payload = payload
                def read(self, _limit):
                    return self._payload
                def __enter__(self):
                    return self
                def __exit__(self, *args):
                    return False
            with patch.object(prepare, 'urlopen', return_value=FakeResponse(b'RPK')) as fetch:
                installed = prepare.install_vision_models(target)
                self.assertEqual(fetch.call_count, 4)
                self.assertEqual(len(installed), 4)
                self.assertTrue((target / 'LICENSES.json').is_file())
                # Chamada repetida não baixa novamente arquivos já existentes.
                prepare.install_vision_models(target)
                self.assertEqual(fetch.call_count, 4)
