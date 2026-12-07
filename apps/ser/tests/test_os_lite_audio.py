"""Preparação offline: serviços Lite e alterações I²S sem acessar o Pi."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

SER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SER / 'raspberry-pi-os'))
import audio
spec = importlib.util.spec_from_file_location('lite_prepare', SER / 'raspberry-pi-os/prepare.py')
prepare = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prepare)


class LitePreparationTests(unittest.TestCase):
    def test_qt_kiosk_uses_same_scoped_service(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / 'home/mateus'
            account = SimpleNamespace(pw_dir=str(home), pw_uid=1000)
            with patch.object(prepare, 'inspect'), patch.object(prepare.os, 'geteuid', return_value=0), \
                 patch.object(prepare.pwd, 'getpwnam', return_value=account), patch.object(prepare, 'run'):
                prepare.install_lite('mateus', SER / 'raspberry-pi-os/lite', home / 'robotvasf-ser-dev', system_root=root)
            unit = (root / 'etc/systemd/system/robotvasf-ser-kiosk.service').read_text()
            self.assertIn('Environment=ROBOTVASF_SER_UI_ENGINE=qt', unit)
            self.assertIn('ExecStart=/usr/bin/cage -- /usr/bin/python3', unit)

    def test_installs_user_kiosk_pam_and_scoped_restart_permission(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            home = root / 'home/mateus'
            directory = home / 'robotvasf-ser-dev'
            account = SimpleNamespace(pw_dir=str(home), pw_uid=1000)
            with patch.object(prepare, 'inspect'), patch.object(prepare.os, 'geteuid', return_value=0), \
                 patch.object(prepare.pwd, 'getpwnam', return_value=account), patch.object(prepare, 'run') as run:
                prepare.install_lite('mateus', SER / 'raspberry-pi-os/lite', directory, system_root=root)
            unit = (root / 'etc/systemd/system/robotvasf-ser-kiosk.service').read_text()
            self.assertIn('User=mateus', unit)
            self.assertIn('Requires=user@1000.service', unit)
            self.assertIn('PAMName=robotvasf-ser-kiosk', unit)
            self.assertIn('/usr/bin/cage -- /usr/bin/python3', unit)
            self.assertIn('ExecStartPre=+/usr/bin/chvt 1', unit)
            self.assertNotIn('ExecStartPost=', unit)
            self.assertIn('Restart=always', unit)
            self.assertNotIn('@DIRECTORY@', unit)
            self.assertNotIn('EnvironmentFile=', unit)
            self.assertTrue((root / 'etc/pam.d/robotvasf-ser-kiosk').is_file())
            rule = (root / 'etc/polkit-1/rules.d/60-robotvasf-ser.rules').read_text()
            self.assertIn('subject.user == "mateus"', rule)
            self.assertIn('action.lookup("unit") == "robotvasf-ser-kiosk.service"', rule)
            self.assertNotIn('daemon-reload', rule)
            self.assertEqual(run.call_args_list[-2].args, ('systemctl', 'enable', 'robotvasf-ser-kiosk.service'))
            self.assertEqual(run.call_args_list[-1].args, ('systemctl', 'reset-failed', 'robotvasf-ser-kiosk.service'))

    def test_rejects_installation_outside_user_home_before_writing(self):
        with patch.object(prepare, 'inspect'), patch.object(prepare.os, 'geteuid', return_value=0), \
             patch.object(prepare.pwd, 'getpwnam', return_value=SimpleNamespace(pw_dir='/home/mateus', pw_uid=1000)), \
             patch.object(prepare, 'run') as run:
            with self.assertRaisesRegex(ValueError, 'diretório do usuário'):
                prepare.install_lite('mateus', SER / 'raspberry-pi-os/lite', Path('/opt/ser'))
            run.assert_not_called()


class AudioPreparationTests(unittest.TestCase):
    def test_managed_boot_block_is_idempotent_and_removable(self):
        original = '[all]\ndtparam=i2c_arm=on\n'
        enabled = audio.boot_configuration(original, True)
        self.assertEqual(audio.boot_configuration(enabled, True), enabled)
        self.assertEqual(audio.boot_configuration(enabled, False).strip(), original.strip())
        self.assertIn('dtparam=i2c_arm=on', enabled)

    def test_invalid_overlay_keeps_boot_and_alsa_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            boot, alsa, backup = (root / name for name in ('boot', 'alsa', 'backup'))
            for path in (boot / 'overlays', alsa, backup):
                path.mkdir(parents=True)
            (boot / 'config.txt').write_text('[all]\ndtparam=spi=on\n')
            (boot / 'bcm2710-rpi-zero-2-w.dtb').touch()
            def command(args, **kwargs):
                if args[0] == 'dtc':
                    Path(args[args.index('-o') + 1]).write_bytes(b'dtbo')
                if args[0] == 'fdtoverlay':
                    raise subprocess.CalledProcessError(1, args)
            with patch.object(audio.subprocess, 'run', side_effect=command):
                with self.assertRaises(subprocess.CalledProcessError):
                    audio.configure('i2s', backup, boot, alsa, SER / 'hardware/audio')
            self.assertEqual((boot / 'config.txt').read_text(), '[all]\ndtparam=spi=on\n')
            self.assertFalse((alsa / '99-robotvasf-ser.conf').exists())
            self.assertFalse((boot / 'robotvasf-ser-audio.txt').exists())

    def test_hdmi_removes_only_managed_configuration(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            boot, alsa, backup = (root / name for name in ('boot', 'alsa', 'backup'))
            for path in (boot, alsa, backup):
                path.mkdir()
            (boot / 'config.txt').write_text(audio.boot_configuration('[all]\ndtparam=spi=on\n', True))
            (boot / 'robotvasf-ser-audio.txt').write_text('dtoverlay=robotvasf-audio\n')
            (alsa / '99-robotvasf-ser.conf').write_text('SER')
            (alsa / '50-existing.conf').write_text('existing')
            audio.configure('hdmi', backup, boot, alsa)
            self.assertEqual((alsa / '50-existing.conf').read_text(), 'existing')
            self.assertFalse((alsa / '99-robotvasf-ser.conf').exists())
            self.assertIn('dtparam=spi=on', (boot / 'config.txt').read_text())
            self.assertTrue((backup / '99-robotvasf-ser.conf').exists())


class LiteSyncTests(unittest.TestCase):
    @staticmethod
    def module():
        spec = importlib.util.spec_from_file_location('lite_deploy', SER / 'raspberry-pi-os/deploy.py')
        deploy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(deploy)
        return deploy

    def test_unchanged_unit_does_not_require_sudo_on_sync(self):
        deploy = self.module()
        replies = [SimpleNamespace(stdout=value) for value in ('/home/mateus/robotvasf-ser-dev', '1000', 'current')]
        with patch.object(deploy, 'remote', side_effect=replies) as remote, patch.object(deploy, 'privileged') as privileged:
            deploy.configure_lite('mateus@192.168.18.26')
            privileged.assert_not_called()
            self.assertIn('ExecStartPre=', remote.call_args.kwargs['input'])
            self.assertNotIn('@UID@', remote.call_args.kwargs['input'])

    def test_changed_unit_is_updated_with_privilege_before_restart(self):
        deploy = self.module()
        replies = [SimpleNamespace(stdout=value) for value in ('/home/mateus/robotvasf-ser-dev', '1000', 'changed')]
        with patch.object(deploy, 'remote', side_effect=replies), patch.object(deploy, 'privileged') as privileged:
            deploy.configure_lite('mateus@192.168.18.26')
            self.assertIn('--install-lite', privileged.call_args.args[1])


class UserAudioVolumeTests(unittest.TestCase):
    def test_user_aliases_are_idempotent_and_preserve_other_devices(self):
        original = 'pcm.other { type null }\n'
        config = (SER / 'hardware/audio/alsa.conf').read_text()
        updated = audio.user_configuration(original, 'i2s', config)
        self.assertEqual(audio.user_configuration(updated, 'i2s', config), updated)
        self.assertEqual(audio.user_configuration(updated, 'hdmi', config), original)
        self.assertIn('pcm.!ser_playback', updated)
        self.assertIn('type softvol', updated)

    def test_install_creates_backup_without_replacing_it_on_repeat(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            path = home / '.asoundrc'
            path.write_text('pcm.other { type null }\n')
            for _ in range(2):
                audio.configure_user('i2s', home, SER / 'hardware/audio')
            self.assertEqual((home / '.asoundrc.robotvasf-backup').read_text(), 'pcm.other { type null }\n')
            self.assertEqual(path.read_text().count(audio.USER_BEGIN), 1)

    def test_incomplete_user_block_is_not_overwritten(self):
        with self.assertRaises(ValueError):
            audio.user_configuration(audio.USER_BEGIN + 'partial', 'i2s', 'new')
