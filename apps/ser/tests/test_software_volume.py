import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from runtime.device_settings import DeviceSettings
from runtime.software_volume import SoftwareVolume


class SoftwareVolumeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.state = Path(self.directory.name) / 'state/volume.json'
        self.level = None
        self.commands = []
        self.created = 0
        def create():
            self.created += 1
            self.level = 100
        creator = patch.object(SoftwareVolume, '_create_control', side_effect=create)
        creator.start()
        self.addCleanup(creator.stop)
        self.runner = patch('runtime.software_volume.subprocess.run', side_effect=self.run_command)
        self.runner.start()
        self.addCleanup(self.runner.stop)

    def run_command(self, args, **kwargs):
        self.commands.append(args)
        if args[0] == 'aplay':
            self.assertEqual(args[-1], '/dev/null')
            self.level = 100
        elif args[3] == 'sget':
            if self.level is None:
                raise subprocess.CalledProcessError(1, args)
            return SimpleNamespace(stdout=f'Mono: Playback {self.level} [{self.level}%]')
        elif args[3] == 'sset':
            self.level = int(args[-1].rstrip('%'))
        return SimpleNamespace(stdout='')

    def test_first_open_is_silent_and_selects_conservative_default(self):
        volume = SoftwareVolume(self.state)
        self.assertEqual(volume.read(), 60)
        self.assertEqual(json.loads(self.state.read_text()), {'volume': 60})
        volume.read()
        self.assertEqual(self.created, 1)
        self.assertFalse(any(args[0] == 'aplay' for args in self.commands))

    def test_zero_and_full_volume_persist_and_restore_after_restart(self):
        volume = SoftwareVolume(self.state)
        for level in (0, 100, 37):
            volume.set(level)
            self.assertEqual(volume.read(), level)
            self.level = None  # Mixer lost after a hardware reboot.
            volume = SoftwareVolume(self.state)
            self.assertEqual(volume.read(), level)

    def test_existing_mixer_is_not_reopened_while_playing(self):
        self.level = 23
        self.assertEqual(SoftwareVolume(self.state).read(), 60)
        self.assertEqual(self.created, 0)
        self.assertFalse(any(args[0] == 'aplay' for args in self.commands))

    def test_invalid_saved_volume_is_not_applied(self):
        self.state.parent.mkdir()
        self.state.write_text('{"volume": 1000}')
        self.level = 18
        with self.assertRaises(OSError):
            SoftwareVolume(self.state).read()
        self.assertEqual(self.level, 18)

    def test_save_failure_restores_previous_mixer_and_preference(self):
        volume = SoftwareVolume(self.state)
        volume.set(41)
        with patch.object(volume, '_save', side_effect=OSError('disk full')):
            with self.assertRaises(OSError):
                volume.set(80)
        self.assertEqual(self.level, 41)
        self.assertEqual(json.loads(self.state.read_text())['volume'], 41)

    def test_invalid_inputs_do_not_touch_hardware(self):
        for level in (-1, 101, True, 1.5, '25'):
            with self.assertRaises(ValueError):
                SoftwareVolume(self.state).set(level)
        self.assertEqual(self.commands, [])

    def test_device_settings_reports_real_shared_mixer(self):
        settings = DeviceSettings()
        settings._software_volume = SoftwareVolume(self.state)
        with patch.object(settings._software_volume, 'supported', return_value=True):
            self.assertEqual(settings.set_volume(28)['volume'], 28)
            self.assertEqual(settings.revision, 1)
            with patch.object(settings._software_volume, '_read', side_effect=OSError('missing mixer')):
                self.assertIsNone(settings.volume())

    def test_other_output_device_does_not_use_i2s_mixer(self):
        with patch.dict('os.environ', {'ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE': 'default'}):
            self.assertFalse(SoftwareVolume(self.state).supported())
