import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location('ser_cog', Path(__file__).resolve().parents[1] / 'raspberry-pi-os/cog.py')
cog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cog)


class DesktopCogTests(unittest.TestCase):
    def test_rejects_package_with_wrong_integrity(self):
        with self.assertRaisesRegex(ValueError, 'SHA256'):
            cog.verify_package(b'corrupted')

    def test_reuses_validated_runtime_without_network(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            prefix = directory / f'cog-{cog.VERSION}'
            binary = prefix / 'usr/bin/cog'
            binary.parent.mkdir(parents=True)
            binary.touch()
            (prefix / 'robotvasf-cog.json').write_text(json.dumps({'sha256': cog.SHA256}))
            with patch.object(cog, 'urlopen') as download:
                self.assertEqual(cog.install(directory), binary)
                download.assert_not_called()

    def test_accepts_fixed_system_cog_without_private_download(self):
        with tempfile.TemporaryDirectory() as temporary, \
             patch.object(cog.shutil, 'which', return_value='/usr/bin/cog'), \
             patch.object(cog, 'executable_version', return_value=(0, 18, 5)), \
             patch.object(cog, 'urlopen') as download:
            self.assertEqual(cog.install(Path(temporary)), Path('/usr/bin/cog'))
            download.assert_not_called()

    def test_private_libraries_and_wl_plugin_are_selected_together(self):
        binary = Path('/home/mateus/robotvasf-ser-dev/runtime/cog-0.18.5/usr/bin/cog')
        env = cog.environment(binary)
        self.assertEqual(env['COG_MODULEDIR'], str(binary.parent.parent / 'lib/aarch64-linux-gnu/cog/modules'))
        self.assertEqual(env['LD_LIBRARY_PATH'].split(':')[0], str(binary.parent.parent / 'lib/aarch64-linux-gnu'))

    def test_corrupted_archive_is_never_extracted_or_executed(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / cog.PACKAGE).write_bytes(b'corrupted')
            with patch.object(cog.shutil, 'which', return_value=None), \
                 patch.object(cog.platform, 'machine', return_value='aarch64'), \
                 patch.object(cog.subprocess, 'run') as run:
                with self.assertRaisesRegex(ValueError, 'SHA256'):
                    cog.install(directory)
                run.assert_not_called()
