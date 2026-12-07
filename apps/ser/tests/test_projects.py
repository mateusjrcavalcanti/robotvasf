import hashlib
import json
import tempfile
import unittest
from uuid import uuid4

from runtime.projects import ProjectStore


class ProjectStoreTests(unittest.TestCase):
    def test_project_is_saved_listed_read_and_deleted_in_programs_directory(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = ProjectStore(temporary)
            identifier = str(uuid4())
            project = {'schemaVersion': 1, 'id': identifier, 'name': 'Meu programa',
                       'createdAt': '2026-12-01T00:00:00Z', 'updatedAt': '2026-12-01T00:00:00Z',
                       'workspace': {}, 'generatedPython': '', 'assets': []}
            content = json.dumps(project).encode()
            upload = store.begin(identifier, hashlib.sha256(content).hexdigest(), len(content))
            upload.write(0, content)
            upload.commit()
            self.assertEqual(store.path(identifier).parent.name, 'programs')
            self.assertEqual(store.list()[0]['name'], 'Meu programa')
            self.assertEqual(store.read(identifier), content)
            self.assertEqual(store.chunk(identifier, 0)['total'], len(content))
            store.delete(identifier)
            self.assertEqual(store.list(), [])

    def test_rejects_invalid_identifier_and_content(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = ProjectStore(temporary)
            with self.assertRaises(ValueError):
                store.begin('../x', 'a' * 64, 10)
            identifier = str(uuid4())
            bad = b'not json'
            upload = store.begin(identifier, hashlib.sha256(bad).hexdigest(), len(bad))
            upload.write(0, bad)
            with self.assertRaises(ValueError):
                upload.commit()
            self.assertEqual(store.list(), [])
