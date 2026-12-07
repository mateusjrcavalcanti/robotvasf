"""Touchscreen library: folders organize indexed media without changing asset identities."""
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import PurePosixPath
import tempfile
from threading import RLock
from uuid import uuid4

from runtime.assets import asset_name, ASSET_CHUNK_BYTES, MAX_ASSETS_BYTES
from runtime.projects import MAX_PROJECTS, MAX_PROJECT_BYTES, validate_project
from runtime.program import Program

ROOTS = {'programs': 'Programas', 'images': 'Imagens', 'videos': 'Vídeos', 'audio': 'Áudios'}


def library_revision(root):
    """Directory mtimes invalidate the library without reading project contents."""
    values = []
    for path in [root / name for name in ('images','videos','audio','programs','.file-browser.json')]:
        try:
            values.append(path.stat().st_mtime_ns)
        except FileNotFoundError:
            values.append(0)
    return ':'.join(map(str, values))


def folder_path(value):
    if not isinstance(value, str) or len(value) > 512 or '\\' in value or any(ord(char) < 32 for char in value):
        raise ValueError('Pasta inválida')
    if value and (str(PurePosixPath(value)) != value or any(part in ('.', '..') for part in value.split('/')) or value.startswith('/')):
        raise ValueError('Pasta inválida')
    return value


def display_name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 96 or value in ('.', '..') or any(ord(char) < 32 or char in '/\\' for char in value):
        raise ValueError('Nome inválido (máximo de 96 caracteres, sem barras)')
    return value.strip()


def parent_of(path):
    return path.rpartition('/')[0]


def executable_project(project, assets=None):
    """Read validated IR; never execute or evaluate a saved Python script."""
    document = project.get('executable')
    if document is None:
        # Older event exports contain the same IR as a literal JSON argument.
        try:
            tree = ast.parse(project.get('generatedPython', ''))
            for node in ast.walk(tree):
                if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                        and isinstance(node.func.value, ast.Name) and node.func.value.id == 'system'
                        and node.func.attr == 'execute_program' and len(node.args) == 1):
                    value = node.args[0]
                    if (isinstance(value, ast.Call) and isinstance(value.func, ast.Attribute)
                            and isinstance(value.func.value, ast.Name) and value.func.value.id == 'json'
                            and value.func.attr == 'loads' and len(value.args) == 1
                            and isinstance(value.args[0], ast.Constant) and isinstance(value.args[0].value, str)):
                        document = json.loads(value.args[0].value)
                        break
        except (SyntaxError, ValueError, RecursionError):
            pass
    if document is None:
        raise ValueError('Salve este programa no SER novamente pelo SPW atualizado para habilitar a execução local')
    if not isinstance(document, dict):
        raise ValueError('Formato executável do programa inválido')
    references = set()
    def visit(value):
        if isinstance(value, dict):
            if value.get('operation') in ('audio.play', 'display.show_image', 'display.play_video') and isinstance(value.get('file'), str):
                references.add(value['file'])
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    visit(document)
    saved = {item['name']: item for item in project.get('assets', [])}
    available = {item['name']: item for item in assets.list()} if assets is not None else {}
    selected = []
    for name in sorted(references):
        item = available.get(name) or saved.get(name)
        if item is None:
            raise ValueError(f'Arquivo não recebido no SER: {name}')
        if assets is not None:
            assets.resolve(item['sha256'], name)
        selected.append({key: item[key] for key in ('name', 'sha256')})
    document = {**document, 'assets': selected}
    return Program.model_validate(document)


class FileBrowser:
    def __init__(self, assets, projects):
        self.assets, self.projects = assets, projects
        self.path = assets.root / '.file-browser.json'
        self.lock = RLock()

    def _state(self):
        if self.path.exists():
            return json.loads(self.path.read_text())
        return {'folders': list(ROOTS), 'locations': {}}

    def _save(self, state):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        descriptor, temporary = tempfile.mkstemp(dir=self.path.parent, prefix='.browser-')
        try:
            with os.fdopen(descriptor, 'w') as stream:
                json.dump(state, stream, ensure_ascii=False)
            os.replace(temporary, self.path)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)

    def _entries(self, state):
        result = []
        for item in self.assets.list():
            key = 'media:' + item['sha256'] + ':' + item['name']
            result.append({**item, 'key': key, 'directory': state['locations'].get(key, item['kind'])})
        for item in self.projects.list():
            key = 'program:' + item['id']
            result.append({**item, 'kind': 'programs', 'key': key, 'directory': state['locations'].get(key, 'programs')})
        return result

    def list(self, directory=''):
        folder_path(directory)
        with self.lock, self.assets._lock, self.projects.lock:
            state = self._state()
            if directory and directory not in state['folders']:
                raise ValueError('Pasta indisponível')
            entries = self._entries(state)
            folders = [{'key': 'folder:' + path, 'path': path, 'name': ROOTS.get(path, path.rsplit('/', 1)[-1]),
                        'kind': 'folder', 'protected': path in ROOTS,
                        'count': sum(item['directory'] == path for item in entries) + sum(parent_of(child) == path for child in state['folders'])}
                       for path in state['folders'] if parent_of(path) == directory]
            return {'directory': directory, 'items': folders + [item for item in entries if item['directory'] == directory]}

    def _project_write(self, project):
        content = json.dumps(project, ensure_ascii=False).encode()
        validate_project(content, project['id'])
        if len(content) > MAX_PROJECT_BYTES:
            raise ValueError('O programa excede 1 MiB')
        upload = self.projects.begin(project['id'], hashlib.sha256(content).hexdigest(), len(content))
        try:
            for offset in range(0, len(content), ASSET_CHUNK_BYTES):
                upload.write(offset, content[offset:offset + ASSET_CHUNK_BYTES])
            upload.commit()
        finally:
            upload.abort()

    def _rename(self, item, name):
        if item['kind'] == 'programs':
            project = json.loads(self.projects.read(item['id']))
            project.update(name=display_name(name), updatedAt=datetime.now(timezone.utc).isoformat())
            self._project_write(project)
            return item['key']
        asset_name(name)
        if PurePosixPath(name).suffix.lower() != PurePosixPath(item['name']).suffix.lower():
            raise ValueError('Mantenha a extensão do arquivo')
        if any(entry['name'] == name and entry['key'] != item['key'] for entry in self._entries(self._state()) if entry['kind'] != 'programs'):
            raise ValueError('Já existe um arquivo com este nome')
        self.assets.resolve(item['sha256'], item['name']).rename(self.assets.path(item['sha256'], name))
        return 'media:' + item['sha256'] + ':' + name

    def _copy(self, item):
        entries = self._entries(self._state())
        existing = {entry['name'] for entry in entries}
        stem = item['name'] if item['kind'] == 'programs' else PurePosixPath(item['name']).stem
        suffix = '' if item['kind'] == 'programs' else PurePosixPath(item['name']).suffix
        index = 1
        while True:
            tail = '-copia' + (str(index) if index > 1 else '') + suffix
            name = stem[:96 - len(tail)] + tail
            if name not in existing:
                break
            index += 1
        if item['kind'] == 'programs':
            project = json.loads(self.projects.read(item['id']))
            project.update(id=str(uuid4()), name=name, createdAt=datetime.now(timezone.utc).isoformat(), updatedAt=datetime.now(timezone.utc).isoformat())
            self._project_write(project)
            return 'program:' + project['id']
        source = self.assets.resolve(item['sha256'], item['name'])
        upload = self.assets.begin(item['sha256'], name, item['size'])
        try:
            with source.open('rb') as stream:
                offset = 0
                while data := stream.read(ASSET_CHUNK_BYTES):
                    offset = upload.write(offset, data)
            upload.commit()
        finally:
            upload.abort()
        return 'media:' + item['sha256'] + ':' + name

    def _delete(self, item):
        if item['kind'] == 'programs':
            self.projects.delete(item['id'])
        else:
            self.assets.delete(item['name'])

    def action(self, action, key='', name='', destination=''):
        folder_path(destination)
        with self.lock, self.assets._lock, self.projects.lock:
            state = self._state()
            if destination and destination not in state['folders']:
                raise ValueError('Pasta de destino indisponível')
            if action == 'mkdir':
                path = (destination + '/' if destination else '') + display_name(name)
                if any(parent_of(part) == destination and ROOTS.get(part, part.rsplit('/', 1)[-1]) == name for part in state['folders']) or any(item['directory'] == destination and item['name'] == name for item in self._entries(state)):
                    raise ValueError('Já existe um item com este nome')
                folder_path(path)
                state['folders'].append(path)
            elif key.startswith('folder:'):
                path = key[7:]
                if path not in state['folders'] or path in ROOTS:
                    raise ValueError('Esta pasta não pode ser alterada')
                if action not in ('rename', 'move', 'copy', 'delete'):
                    raise ValueError('Operação inválida')
                descendants = [part for part in state['folders'] if part == path or part.startswith(path + '/')]
                contents = [item for item in self._entries(state) if item['directory'] in descendants]
                if action == 'delete':
                    for item in contents:
                        self._delete(item)
                        state['locations'].pop(item['key'], None)
                    state['folders'] = [part for part in state['folders'] if part not in descendants]
                else:
                    target = ((parent_of(path) if action == 'rename' else destination) + '/').lstrip('/') + (display_name(name) if action == 'rename' else path.rsplit('/', 1)[-1])
                    if action == 'copy' and target in state['folders']:
                        stem = target
                        index = 1
                        while target in state['folders']:
                            target = stem + '-copia' + (str(index) if index > 1 else '')
                            index += 1
                    if target == path or target in state['folders']:
                        raise ValueError('Já existe uma pasta com este nome')
                    if any(item['directory'] == parent_of(target) and item['name'] == target.rsplit('/', 1)[-1] for item in self._entries(state)):
                        raise ValueError('Já existe um arquivo com este nome no destino')
                    if target.startswith(path + '/'):
                        raise ValueError('Uma pasta não pode ser movida para dentro dela mesma')
                    folder_path(target)
                    if action == 'copy':
                        entries = self._entries(state)
                        media = [item for item in contents if item['kind'] != 'programs']
                        if len(self.projects.list()) + sum(item['kind'] == 'programs' for item in contents) > MAX_PROJECTS:
                            raise ValueError('Limite de 32 programas no SER')
                        if len(self.assets.list()) + len(media) > 32 or sum(item['size'] for item in entries if item['kind'] != 'programs') + sum(item['size'] for item in media) > MAX_ASSETS_BYTES:
                            raise ValueError('Armazenamento de mídia insuficiente para copiar a pasta')
                        created = []
                        try:
                            for item in contents:
                                new_key = self._copy(item)
                                created.append(new_key)
                                state['locations'][new_key] = target + item['directory'][len(path):]
                            state['folders'].extend(target + part[len(path):] for part in descendants)
                        except Exception:
                            for item in self._entries(state):
                                if item['key'] in created:
                                    self._delete(item)
                            raise
                    else:
                        state['folders'] = [target + part[len(path):] if part in descendants else part for part in state['folders']]
                        for item in contents:
                            state['locations'][item['key']] = target + item['directory'][len(path):]
            else:
                item = next((entry for entry in self._entries(state) if entry['key'] == key), None)
                if item is None:
                    raise ValueError('Arquivo indisponível; atualize a pasta')
                if action == 'rename':
                    name = display_name(name)
                    if any(entry['directory'] == item['directory'] and entry['name'] == name and entry['key'] != key for entry in self._entries(state)):
                        raise ValueError('Já existe um item com este nome')
                    folder = (item['directory'] + '/' if item['directory'] else '') + name
                    if folder in state['folders']:
                        raise ValueError('Já existe uma pasta com este nome')
                    new_key = self._rename(item, name)
                    state['locations'].pop(key, None)
                    state['locations'][new_key] = item['directory']
                elif action == 'copy':
                    new_key = self._copy(item)
                    state['locations'][new_key] = destination
                elif action == 'move':
                    if item['directory'] == destination:
                        raise ValueError('O arquivo já está nesta pasta')
                    if any(entry['directory'] == destination and entry['name'] == item['name'] for entry in self._entries(state)):
                        raise ValueError('Já existe um item com este nome no destino')
                    if (destination + '/' if destination else '') + item['name'] in state['folders']:
                        raise ValueError('Já existe uma pasta com este nome no destino')
                    state['locations'][key] = destination
                elif action == 'delete':
                    self._delete(item)
                    state['locations'].pop(key, None)
                else:
                    raise ValueError('Operação inválida')
            self._save(state)
            return {'ok': True}
