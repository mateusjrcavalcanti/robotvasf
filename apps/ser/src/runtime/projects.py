"""Projetos SPW persistidos no diretório programs do SER."""
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
from threading import RLock
from uuid import UUID

MAX_PROJECT_BYTES = 1024 * 1024
MAX_PROJECTS = 32
CHUNK_BYTES = 4096


def project_id(value):
    if not isinstance(value, str):
        raise ValueError('Identificador de programa inválido')
    try:
        parsed = UUID(value)
    except ValueError as error:
        raise ValueError('Identificador de programa inválido') from error
    if str(parsed) != value:
        raise ValueError('Identificador de programa inválido')
    return value


def validate_project(content, expected_id):
    try:
        project = json.loads(content)
    except (ValueError, UnicodeError) as error:
        raise ValueError('Programa JSON inválido') from error
    if not isinstance(project, dict) or project.get('schemaVersion') != 1 or project.get('id') != expected_id:
        raise ValueError('Formato ou identificador do programa inválido')
    if not isinstance(project.get('name'), str) or not 1 <= len(project['name'].strip()) <= 96:
        raise ValueError('Nome do programa inválido')
    if not isinstance(project.get('workspace'), dict) or not isinstance(project.get('generatedPython'), str):
        raise ValueError('Conteúdo do programa inválido')
    if not isinstance(project.get('createdAt'), str) or not isinstance(project.get('updatedAt'), str):
        raise ValueError('Datas do programa inválidas')
    if not isinstance(project.get('assets', []), list) or len(project.get('assets', [])) > 32:
        raise ValueError('Lista de arquivos do programa inválida')
    return project


class ProjectStore:
    def __init__(self, root):
        self.root = Path(root) / 'programs'
        self.lock = RLock()

    def path(self, identifier):
        return self.root / (project_id(identifier) + '.json')

    def read(self, identifier):
        with self.lock:
            try:
                content = self.path(identifier).read_bytes()
            except FileNotFoundError as error:
                raise ValueError('Programa indisponível no SER') from error
            validate_project(content, identifier)
            return content

    def list(self):
        with self.lock:
            if not self.root.is_dir():
                return []
            projects = []
            for path in self.root.glob('*.json'):
                try:
                    identifier = path.stem
                    content = path.read_bytes()
                    project = validate_project(content, identifier)
                    projects.append({'id': identifier, 'name': project['name'],
                                     'updatedAt': project['updatedAt'], 'size': len(content)})
                except (OSError, ValueError):
                    continue
            return sorted(projects, key=lambda item: item['updatedAt'], reverse=True)

    def begin(self, identifier, digest, size):
        target = self.path(identifier)
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in '0123456789abcdef' for char in digest):
            raise ValueError('SHA-256 inválido')
        if type(size) is not int or not 1 <= size <= MAX_PROJECT_BYTES:
            raise ValueError('Programa deve ter de 1 byte a 1 MiB')
        with self.lock:
            self.root.mkdir(parents=True, exist_ok=True)
            if not target.exists() and len(self.list()) >= MAX_PROJECTS:
                raise ValueError('Limite de 32 programas no SER')
            descriptor, temporary = tempfile.mkstemp(prefix='.project-upload-', dir=self.root)
            return ProjectUpload(self, Path(temporary), os.fdopen(descriptor, 'wb'), target, identifier, digest, size)

    def chunk(self, identifier, offset):
        content = self.read(identifier)
        if type(offset) is not int or not 0 <= offset <= len(content):
            raise ValueError('Posição de leitura inválida')
        data = content[offset:offset + CHUNK_BYTES]
        return {'id': identifier, 'offset': offset + len(data), 'total': len(content),
                'data': base64.b64encode(data).decode('ascii')}

    def delete(self, identifier):
        with self.lock:
            path = self.path(identifier)
            if not path.is_file():
                raise ValueError('Programa indisponível no SER')
            path.unlink()


class ProjectUpload:
    def __init__(self, store, temporary, stream, target, identifier, digest, size):
        self.store, self.temporary, self.stream, self.target = store, temporary, stream, target
        self.identifier, self.digest, self.size = identifier, digest, size
        self.offset = 0
        self.hash = hashlib.sha256()

    def write(self, offset, data):
        if type(offset) is not int or offset != self.offset:
            raise ValueError('Posição de transferência inválida')
        if not 1 <= len(data) <= CHUNK_BYTES or self.offset + len(data) > self.size:
            raise ValueError('Fragmento de programa inválido')
        self.stream.write(data)
        self.hash.update(data)
        self.offset += len(data)
        return self.offset

    def commit(self):
        self.stream.close()
        try:
            if self.offset != self.size or self.hash.hexdigest() != self.digest:
                raise ValueError('Programa incompleto ou SHA-256 divergente')
            validate_project(self.temporary.read_bytes(), self.identifier)
            with self.store.lock:
                self.temporary.replace(self.target)
        finally:
            self.abort()

    def abort(self):
        self.stream.close()
        self.temporary.unlink(missing_ok=True)
