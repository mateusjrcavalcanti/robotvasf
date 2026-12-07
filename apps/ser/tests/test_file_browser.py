import hashlib
import json
import tempfile
import unittest
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException
from unittest.mock import Mock, patch

from runtime.assets import AssetStore
from runtime.file_browser import FileBrowser, executable_project
from runtime.local_api import FileAction, create_local_router
from runtime.projects import ProjectStore


class FileBrowserTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.assets = AssetStore(self.temporary.name)
        self.projects = ProjectStore(self.temporary.name)
        self.browser = FileBrowser(self.assets, self.projects)
        data = b'\x89PNG\r\n\x1a\n' + b'fixture'
        self.digest = hashlib.sha256(data).hexdigest()
        upload = self.assets.begin(self.digest, 'image.png', len(data))
        upload.write(0, data)
        upload.commit()
        self.key = self.browser.list('images')['items'][0]['key']
        self.project = {'schemaVersion': 1, 'id': str(uuid4()), 'name': 'Programa',
                        'createdAt': '2026-12-01T00:00:00Z', 'updatedAt': '2026-12-01T00:00:00Z',
                        'workspace': {}, 'generatedPython': '', 'assets': [],
                        'executable': {'version': 1, 'operations': [{'operation': 'system.wait', 'seconds': 0.01}]}}
        self.browser._project_write(self.project)

    def test_rename_preserves_program_hash_references_and_rejects_collisions(self):
        self.browser.action('copy', self.key, destination='images')
        with self.assertRaises(ValueError):
            self.browser.action('rename', self.key, 'image-copia.png')
        with self.assertRaises(ValueError):
            self.browser.action('rename', self.key, 'image.wav')
        self.browser.action('rename', self.key, 'renamed.png')
        self.assertEqual(hashlib.sha256(self.assets.resolve(self.digest, 'image.png').read_bytes()).hexdigest(), self.digest)
        self.assertEqual({item['name'] for item in self.browser.list('images')['items']}, {'renamed.png', 'image-copia.png'})

    def test_cut_paste_persists_and_copy_removes_only_duplicate(self):
        self.browser.action('mkdir', name='Minha pasta', destination='images')
        self.browser.action('move', self.key, destination='images/Minha pasta')
        reloaded = FileBrowser(self.assets, self.projects)
        self.assertEqual(reloaded.list('images')['items'][0]['count'], 1)
        self.assertEqual(reloaded.list('images/Minha pasta')['items'][0]['key'], self.key)
        reloaded.action('copy', self.key, destination='images')
        duplicate = next(item for item in reloaded.list('images')['items'] if item['kind'] != 'folder')
        reloaded.action('delete', duplicate['key'])
        self.assertTrue(self.assets.resolve(self.digest, 'image.png').exists())
        self.assertEqual(len(reloaded.list('images/Minha pasta')['items']), 1)

    def test_folder_rename_copy_move_delete_and_descendant_guard(self):
        self.browser.action('mkdir', name='A', destination='images')
        self.browser.action('mkdir', name='B', destination='images/A')
        self.browser.action('move', self.key, destination='images/A/B')
        with self.assertRaises(ValueError):
            self.browser.action('move', 'folder:images/A', destination='images/A/B')
        self.browser.action('rename', 'folder:images/A', name='C')
        self.assertEqual(self.browser.list('images/C/B')['items'][0]['key'], self.key)
        self.browser.action('copy', 'folder:images/C', destination='images')
        self.assertEqual(len(self.browser.list('images/C-copia/B')['items']), 1)
        self.browser.action('move', 'folder:images/C', destination='videos')
        self.assertEqual(len(self.browser.list('videos/C/B')['items']), 1)
        self.browser.action('delete', 'folder:videos/C')
        self.assertFalse(any(item['name'] == 'image.png' for item in self.assets.list()))
        self.assertEqual(len(self.browser.list('images/C-copia/B')['items']), 1)

    def test_program_rename_copy_and_delete_keep_valid_project(self):
        key = 'program:' + self.project['id']
        self.browser.action('rename', key, 'Novo nome')
        self.assertEqual(json.loads(self.projects.read(self.project['id']))['name'], 'Novo nome')
        self.browser.action('copy', key, destination='programs')
        copies = self.projects.list()
        self.assertEqual(len(copies), 2)
        self.assertNotEqual(copies[0]['id'], copies[1]['id'])
        duplicate = next(item for item in copies if item['id'] != self.project['id'])
        self.assertEqual(json.loads(self.projects.read(duplicate['id']))['executable'], self.project['executable'])
        self.browser.action('delete', 'program:' + duplicate['id'])
        self.assertEqual(len(self.projects.list()), 1)

    def test_invalid_paths_names_protected_roots_and_missing_sources(self):
        for path in ['../outside', '/tmp', 'images/../videos', 'images//x', 'images/']:
            with self.assertRaises(ValueError):
                self.browser.list(path)
        for name in ['../x', '', 'a/b', 'a\\b', '\x00']:
            with self.assertRaises(ValueError):
                self.browser.action('mkdir', name=name)
        for action in ['move', 'rename', 'delete', 'copy']:
            with self.assertRaises(ValueError):
                self.browser.action(action, 'folder:images', name='x')
        with self.assertRaises(ValueError):
            self.browser.action('copy', 'media:missing', destination='images')
        with self.assertRaises(ValueError):
            self.browser.action('move', self.key, destination='missing')

    def test_quota_failure_does_not_create_partial_folder_copy(self):
        self.browser.action('mkdir', name='A', destination='images')
        self.browser.action('move', self.key, destination='images/A')
        with patch.object(self.assets, 'begin', side_effect=ValueError('Sem espaço')):
            with self.assertRaises(ValueError):
                self.browser.action('copy', 'folder:images/A', destination='images')
        self.assertEqual(len(self.browser.list('images/A')['items']), 1)
        with self.assertRaises(ValueError):
            self.browser.list('images/A-copia')

    def test_execution_reads_only_validated_ir_and_legacy_literal(self):
        program = executable_project(self.project)
        self.assertEqual(program.version, 1)
        legacy = {**self.project}
        del legacy['executable']
        legacy['generatedPython'] = 'await system.execute_program(json.loads(' + repr(json.dumps(self.project['executable'])) + '))'
        self.assertEqual(executable_project(legacy).version, 1)
        legacy['generatedPython'] = '__import__("os").system("false")'
        with self.assertRaisesRegex(ValueError, 'novamente'):
            executable_project(legacy)

    def test_executable_media_uses_library_and_survives_rename(self):
        project = {**self.project, 'executable': {'version': 1, 'operations': [
            {'operation': 'display.show_image', 'file': 'image.png'}]}}
        program = executable_project(project, self.assets)
        self.assertEqual(program.assets[0].sha256, self.digest)
        project['assets'] = [{'name': 'image.png', 'sha256': self.digest, 'size': 15}]
        self.browser.action('rename', self.key, 'renamed.png')
        self.assertEqual(executable_project(project, self.assets).assets[0].name, 'image.png')
        self.assets.delete('renamed.png')
        with self.assertRaises(ValueError):
            executable_project(project, self.assets)

    def test_api_lists_mutates_and_reserves_program_execution(self):
        executor = Mock()
        executor.assets = self.assets
        executor.status.return_value = {'status': 'idle'}
        executor.upload.return_value = 1
        executor.prepare_start.return_value = 2
        app = FastAPI()
        with patch('runtime.local_api.context.display', return_value=Mock()):
            app.include_router(create_local_router(executor, 'simulation'))
        routes = {route.path: route.endpoint for route in app.routes if route.path.startswith('/api/local')}
        self.assertEqual(routes['/api/local/browser']('images')['directory'], 'images')
        self.assertTrue(routes['/api/local/browser/action'](FileAction(action='rename', key=self.key, name='new.png'))['ok'])
        tasks = BackgroundTasks()
        response = routes['/api/local/projects/{identifier}/run'](self.project['id'], tasks)
        self.assertEqual(response['execution_id'], 2)
        self.assertEqual(len(tasks.tasks), 1)
        tasks.tasks[0].func(*tasks.tasks[0].args, **tasks.tasks[0].kwargs)
        executor.execute_reserved.assert_called_once_with(2)
        executor.status.return_value = {'status': 'running'}
        with self.assertRaises(HTTPException) as error:
            routes['/api/local/browser/action'](FileAction(action='delete', key=self.key))
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException) as error:
            routes['/api/local/projects/{identifier}/run'](self.project['id'], BackgroundTasks())
        self.assertEqual(error.exception.status_code, 409)
