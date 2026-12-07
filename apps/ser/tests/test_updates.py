import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ROOT = Path(__file__).resolve().parents[3]
release = load('ser_release', ROOT / 'apps/ser/release.py')
updater = load('ser_update', ROOT / 'apps/ser/update/ser_update.py')
pages = load('ser_pages_manifest', ROOT / 'apps/spw/pages.py')


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        source = self.root / 'source/apps/ser'
        (source / 'src').mkdir(parents=True)
        (source / 'ui').mkdir(parents=True)
        (source / 'ui/assets').mkdir(parents=True)
        (source / 'src/main.py').write_text('app = None\n')
        (source / 'src/README.md').write_text('Not part of release')
        (source / 'ui/main.py').write_text('app = None\n')
        (source / 'ui/Main.qml').write_text('import QtQuick 2.15\nItem {}\n')
        (source / 'ui/ExecutionView.qml').write_text('import QtQuick 2.15\nItem {}\n')
        (source / 'ui/assets/wallpaper.png').write_bytes(b'png')
        (source / 'storage/images').mkdir(parents=True)
        (source / 'storage/images/logo.png').write_bytes(b'default image')
        (source / 'requirements.txt').write_text('')
        self.output = self.root / 'artifacts'
        self.data = release.package('0.1.0', 'https://github.com/test/robotvasf/releases/download/v0.1.0',
                                    self.output, self.root / 'source')
        self.artifact = self.output / 'robotvasf-ser-0.1.0.tar.gz'
        self.installation = self.root / 'installed'

    def previous(self):
        previous = self.installation / 'releases/0.0.1'
        previous.mkdir(parents=True)
        (previous / 'release.json').write_text(json.dumps({'version': '0.0.1'}))
        (self.installation / 'current').symlink_to(previous)
        return previous

    def test_package_contains_application_and_ui_without_build_cache_or_docs(self):
        with tarfile.open(self.artifact) as archive:
            names = archive.getnames()
        self.assertEqual(set(names), {'src/main.py', 'ui/main.py', 'ui/Main.qml', 'ui/ExecutionView.qml', 'ui/assets/wallpaper.png', 'storage/images/logo.png', 'requirements.txt', 'release.json'})
        destination = self.root / 'unpacked'
        updater.unpack(self.artifact, destination)
        self.assertEqual((destination / 'storage/images/logo.png').read_bytes(), b'default image')
        self.assertEqual(hashlib.sha256(self.artifact.read_bytes()).hexdigest(), self.data['sha256'])

    def test_unpack_keeps_older_qt_release_compatible_with_rollback(self):
        older = self.root / 'older.tar.gz'
        with tarfile.open(older, 'w:gz') as archive:
            for name in ('src/main.py', 'native-ui/main.py', 'native-ui/Main.qml',
                         'native-ui/ExecutionView.qml', 'native-ui/wallpaper.png',
                         'requirements.txt', 'release.json'):
                payload = b'old release'
                item = tarfile.TarInfo(name)
                item.size = len(payload)
                archive.addfile(item, io.BytesIO(payload))
        destination = self.root / 'older-unpacked'
        updater.unpack(older, destination)
        self.assertTrue((destination / 'native-ui/main.py').is_file())

    def test_atomic_activation_preserves_shared_data_and_does_not_repeat(self):
        self.previous()
        shared = self.installation / 'shared'
        shared.mkdir()
        (shared / 'settings').write_text('preserved')
        prepared, restarts = [], []
        result = updater.install(self.installation, self.data, self.artifact, prepared.append,
                                 lambda: restarts.append(True), lambda: True)
        self.assertEqual(result, 'updated')
        self.assertEqual(updater.current_version(self.installation), '0.1.0')
        self.assertEqual((shared / 'settings').read_text(), 'preserved')
        self.assertEqual(len(restarts), 1)
        self.assertEqual(updater.install(self.installation, self.data, self.artifact, prepared.append), 'already-current')
        self.assertEqual(len(prepared), 1)
        self.assertEqual(prepared[0].stat().st_mode & 0o777, 0o755)

    def test_failed_health_rolls_back_and_restarts_previous(self):
        previous = self.previous()
        restarts = []
        with self.assertRaisesRegex(RuntimeError, 'Saúde'):
            updater.install(self.installation, self.data, self.artifact, lambda target: None,
                            lambda: restarts.append(True), lambda: False, timeout=0)
        self.assertEqual((self.installation / 'current').resolve(), previous)
        self.assertEqual(len(restarts), 2)

    def test_failed_prepare_and_wrong_hash_leave_current_unchanged(self):
        previous = self.previous()
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            updater.install(self.installation, {**self.data, 'sha256': '0' * 64}, self.artifact)
        with self.assertRaises(RuntimeError):
            updater.install(self.installation, self.data, self.artifact,
                            lambda target: (_ for _ in ()).throw(RuntimeError('dependency failure')))
        self.assertEqual((self.installation / 'current').resolve(), previous)
        self.assertFalse((self.installation / 'releases/0.1.0').exists())

    def test_extract_rejects_traversal_symlinks_and_duplicate_members(self):
        for name, kind in (('../escape', tarfile.REGTYPE), ('/absolute', tarfile.REGTYPE),
                           ('src/linked', tarfile.SYMTYPE), ('src/./main.py', tarfile.REGTYPE)):
            malicious = self.root / 'bad.tar.gz'
            with tarfile.open(malicious, 'w:gz') as archive:
                item = tarfile.TarInfo(name)
                item.type = kind
                item.linkname = '/tmp/escape'
                archive.addfile(item, io.BytesIO(b''))
            with self.assertRaises(ValueError):
                updater.unpack(malicious, self.root / 'unpacked')

    def test_manifest_compatibility_and_https_are_enforced(self):
        with patch.object(updater, 'download', return_value=json.dumps(self.data).encode()):
            self.assertEqual(updater.manifest('https://example.com/manifest.json', 'os-desktop', '0.1.0', 'raspberry_pi_zero_2w')['version'], '0.1.0')
            with self.assertRaises(ValueError):
                updater.manifest('https://example.com/manifest.json', 'buildroot', '0.1.0', 'raspberry_pi_zero_2w')
            with self.assertRaises(ValueError):
                updater.manifest('https://example.com/manifest.json', 'os-desktop', '0.0.1', 'raspberry_pi_zero_2w')
        for url in ('http://example.com/a', 'file:///tmp/a', 'https://user:password@example.com/a'):
            with self.assertRaises(ValueError):
                updater.https(url)

    def test_pages_only_includes_manifest_of_an_existing_matching_release(self):
        assets = [{'name': 'manifest.json', 'id': 1}, {'name': self.artifact.name, 'id': 2}]
        response = [{'draft': False, 'prerelease': False, 'assets': assets}]
        with patch.object(pages, 'github', side_effect=[json.dumps(response), json.dumps(self.data)]):
            self.assertTrue(pages.publish(self.root / 'pages', 'test/robotvasf'))
        published = json.loads((self.root / 'pages/stable/ser/manifest.json').read_text())
        self.assertEqual(published['sha256'], self.data['sha256'])
        with patch.object(pages, 'github', return_value='[]'):
            self.assertFalse(pages.publish(self.root / 'empty', 'test/robotvasf'))

    def test_health_must_match_the_new_application_version(self):
        class Response(io.BytesIO):
            pass
        with patch.object(updater, 'urlopen', side_effect=lambda *args, **kwargs: Response(b'{"status":"ok","version":"0.0.1"}')):
            self.assertFalse(updater.healthy('http://127.0.0.1:8000/health', '0.1.0'))

    def test_running_process_version_does_not_follow_a_changed_current_symlink(self):
        content = (ROOT / 'apps/ser/src/runtime/release.py').read_text()
        for name in ('0.0.1', '0.1.0'):
            runtime = self.installation / f'releases/{name}/src/runtime'
            runtime.mkdir(parents=True)
            (runtime / 'release.py').write_text(content)
            (runtime.parents[1] / 'release.json').write_text(json.dumps({'version': name}))
        updater.switch(self.installation, self.installation / 'releases/0.0.1')
        loaded = load('running_release', self.installation / 'current/src/runtime/release.py')
        updater.switch(self.installation, self.installation / 'releases/0.1.0')
        self.assertEqual(loaded.application_version(), '0.0.1')

    def test_prepare_uses_system_site_packages_and_validates_pinned_requirements_without_global_pip_check(self):
        release_dir = self.root / 'prepare-release'
        release_dir.mkdir()
        (release_dir / 'requirements.txt').write_text('fastapi==0.121.3\n')
        with patch.object(updater.subprocess, 'run') as run:
            updater.prepare(release_dir)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(commands[0][1:4], ['-m', 'venv', '--system-site-packages'])
        self.assertEqual(commands[1][1:4], ['-m', 'pip', 'install'])
        self.assertFalse(any(cmd[1:3] == ['-m', 'pip'] and 'check' in cmd for cmd in commands))
        self.assertEqual(commands[2][1], '-c')
        self.assertEqual(commands[2][3], str(release_dir / 'requirements.txt'))
