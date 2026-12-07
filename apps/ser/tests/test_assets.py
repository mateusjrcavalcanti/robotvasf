import asyncio
import base64
import hashlib
import tempfile
import threading
import time
import unittest

from runtime.assets import AssetStore
from runtime.executor import Executor, Program
from runtime.native.display import WebDisplay
from transports.session import SerSession
from transports.pairing import pairing
from transports.framing import frames, Receiver

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII=')


class AssetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.store = AssetStore(self.directory.name)
        self.digest = hashlib.sha256(PNG).hexdigest()

    def test_bundled_media_is_available_without_upload_and_preserves_user_files(self):
        self.store.install_defaults()
        self.assertEqual([item['name'] for item in self.store.list()],
                         ['fase-tigrun-qubodup.wav', 'menu-tiggo-qubodup.wav',
                          'tema-titulo-beardalaxy.wav', 'logo.png', 'logo_quadrada.png'])
        for item in self.store.list():
            path = self.store.resolve(item['sha256'], item['name'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), item['sha256'])
        upload = self.store.begin(self.digest, 'logo.png', len(PNG))
        upload.write(0, PNG)
        upload.commit()
        self.store.install_defaults()
        self.assertEqual(self.store.resolve(self.digest, 'logo.png').read_bytes(), PNG)
        self.assertEqual(len(self.store.list()), 5)

    def test_asset_paths_hash_order_size_and_format_are_validated(self):
        for name in ('../image.png', '/image.png', 'image.svg', 'image.png/other', 'á.png'):
            with self.assertRaises(ValueError):
                self.store.begin(self.digest, name, len(PNG))
        upload = self.store.begin(self.digest, 'image.png', len(PNG))
        with self.assertRaises(ValueError):
            upload.write(1, PNG)
        upload.write(0, PNG)
        upload.commit()
        self.assertEqual(self.store.path(self.digest, 'image.png').parent.name, 'images')
        self.assertEqual(self.store.list(), [{'name': 'image.png', 'sha256': self.digest, 'size': len(PNG), 'kind': 'images'}])
        self.assertEqual(self.store.resolve(self.digest, 'image.png').read_bytes(), PNG)
        self.assertIsNone(self.store.begin(self.digest, 'image.png', len(PNG)))
        bad = self.store.begin('0' * 64, 'bad.png', len(PNG))
        bad.write(0, PNG)
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            bad.commit()
        self.assertFalse(bad.temporary.exists())
        content = b'not a png'
        bad = self.store.begin(hashlib.sha256(content).hexdigest(), 'bad.png', len(content))
        bad.write(0, content)
        with self.assertRaisesRegex(ValueError, 'formato'):
            bad.commit()
        content = b'RIFF\x04\x00\x00\x00WAVE'
        bad = self.store.begin(hashlib.sha256(content).hexdigest(), 'broken.wav', len(content))
        bad.write(0, content)
        with self.assertRaisesRegex(ValueError, 'WAV'):
            bad.commit()

    def test_library_replaces_same_name_and_removes_file(self):
        first = self.store.begin(self.digest, 'image.png', len(PNG))
        first.write(0, PNG)
        first.commit()
        changed = PNG + b'new'
        digest = hashlib.sha256(changed).hexdigest()
        replacement = self.store.begin(digest, 'image.png', len(changed))
        replacement.write(0, changed)
        replacement.commit()
        self.assertEqual(self.store.list(), [{'name': 'image.png', 'sha256': digest,
                                               'size': len(changed), 'kind': 'images'}])
        with self.assertRaisesRegex(ValueError, 'não recebido'):
            self.store.resolve(self.digest, 'image.png')
        self.store.delete('image.png')
        self.assertEqual(self.store.list(), [])

    def test_nonblocking_media_survives_wait_and_is_cleared_on_completion(self):
        upload = self.store.begin(self.digest, 'image.png', len(PNG))
        upload.write(0, PNG)
        upload.commit()
        display = WebDisplay()
        executor = Executor(display, asset_store=self.store)
        program = Program.model_validate({'version': 1,
            'assets': [{'name': 'image.png', 'sha256': self.digest}],
            'operations': [{'operation': 'display.size', 'width': 100, 'height': 100},
                           {'operation': 'display.show_image', 'file': 'image.png'},
                           {'operation': 'system.wait', 'seconds': .1}]})
        identifier = executor.upload(program)
        worker = threading.Thread(target=executor.start, args=(identifier,))
        worker.start()
        deadline = time.monotonic() + 1
        while not display.media and time.monotonic() < deadline:
            time.sleep(.001)
        self.assertEqual(display.snapshot()['media']['name'], 'image.png')
        self.assertEqual(display.snapshot()['width'], 100)
        self.assertEqual(executor.status()['status'], 'running')
        worker.join(1)
        self.assertIsNone(display.media)
        self.assertEqual(executor.status()['status'], 'completed')

    def test_same_framed_session_transfers_assets_and_cleans_interrupted_upload(self):
        async def scenario():
            executor = Executor(WebDisplay(), asset_store=self.store)
            session = SerSession(executor, None)
            receiver = Receiver()
            identifier = 0
            async def command(kind, payload):
                nonlocal identifier
                identifier += 1
                result = None
                for frame in frames({'version': 1, 'id': identifier, 'type': kind, 'payload': payload}, identifier):
                    for packet in await session.write(frame):
                        message = receiver.accept(packet)
                        if message: result = message
                return result
            try:
                await command('hello', {})
                await command('authorize', {'pin': pairing.pin})
                result = await command('asset.begin', {'name': 'image.png', 'sha256': self.digest, 'size': len(PNG)})
                self.assertEqual(result['type'], 'asset.ready')
                await command('asset.chunk', {'offset': 0, 'data': base64.b64encode(PNG).decode()})
                self.assertEqual((await command('asset.commit', {}))['type'], 'asset.accepted')
                self.assertEqual((await command('asset.list', {}))['assets'][0]['kind'], 'images')
                await command('asset.begin', {'name': 'other.png', 'sha256': '1' * 64, 'size': len(PNG)})
                temporary = session.asset_upload.temporary
                session.disconnect()
                self.assertFalse(temporary.exists())
            finally:
                await session.close()
        asyncio.run(scenario())

    def test_stale_media_failure_is_ignored_and_current_failure_stops_program(self):
        upload = self.store.begin(self.digest, 'image.png', len(PNG))
        upload.write(0, PNG)
        upload.commit()
        display = WebDisplay()
        executor = Executor(display, asset_store=self.store)
        identifier = executor.upload(Program.model_validate({'version': 1,
            'assets': [{'name': 'image.png', 'sha256': self.digest}],
            'operations': [{'operation': 'display.show_image', 'file': 'image.png'},
                           {'operation': 'system.wait', 'seconds': 30}]}))
        errors = []
        def run():
            try:
                executor.start(identifier)
            except ValueError as error:
                errors.append(str(error))
        thread = threading.Thread(target=run)
        thread.start()
        deadline = time.monotonic() + 1
        while display.media is None and time.monotonic() < deadline:
            time.sleep(.001)
        revision = display.media['revision']
        self.assertFalse(executor.media_failed(revision + 1))
        self.assertTrue(executor.media_failed(revision))
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertEqual(executor.status()['status'], 'failed')
        self.assertIn('image.png', executor.status()['error'])
