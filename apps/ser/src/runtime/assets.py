"""Arquivos do programa, recebidos pelo mesmo protocolo em BLE e simulação."""
import hashlib
import os
from pathlib import Path
import re
import tempfile
from threading import RLock
import wave

MAX_ASSET_BYTES = 32 * 1024 * 1024
MAX_ASSETS_BYTES = 64 * 1024 * 1024
ASSET_CHUNK_BYTES = 4096
MIME_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
              '.mp4': 'video/mp4', '.wav': 'audio/wav'}
ASSET_KINDS = {'.png': 'images', '.jpg': 'images', '.jpeg': 'images',
               '.mp4': 'videos', '.wav': 'audio'}


def asset_name(name):
    if not isinstance(name, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', name):
        raise ValueError('Nome de arquivo inválido: use letras, números, ponto, hífen ou sublinhado')
    if Path(name).suffix.lower() not in MIME_TYPES:
        raise ValueError('Formato permitido: PNG, JPEG, MP4 ou WAV')
    return name


class AssetStore:
    def __init__(self, directory=None):
        root = directory or os.environ.get('ROBOTVASF_SER_ASSETS') or (
            Path(os.environ.get('XDG_STATE_HOME', Path.home() / '.local/state')) / 'robotvasf-ser/assets')
        self.root = Path(root)
        self._lock = RLock()

    def install_defaults(self, directory=None):
        """Disponibiliza a mídia embarcada sem substituir arquivos do usuário."""
        if directory is None:
            # Releases/Desktop usam src/runtime; a imagem Buildroot usa runtime.
            directory = next((parent / 'storage' for parent in Path(__file__).resolve().parents
                              if (parent / 'storage').is_dir()), None)
            if directory is None:
                return
        directory = Path(directory)
        with self._lock:
            names = {item['name'] for item in self.list()}
            sources = sorted(directory.rglob('*'))
            for source in sources:
                if not source.is_file() or source.suffix.lower() not in MIME_TYPES or source.name in names:
                    continue
                data = source.read_bytes()
                upload = self.begin(hashlib.sha256(data).hexdigest(), source.name, len(data))
                if upload is None:
                    continue
                try:
                    for offset in range(0, len(data), ASSET_CHUNK_BYTES):
                        upload.write(offset, data[offset:offset + ASSET_CHUNK_BYTES])
                    upload.commit()
                finally:
                    upload.abort()

    def path(self, digest, name):
        asset_name(name)
        if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
            raise ValueError('SHA-256 inválido')
        return self.root / ASSET_KINDS[Path(name).suffix.lower()] / (digest + '-' + name)

    def list(self):
        with self._lock:
            items = []
            for kind in ('images', 'videos', 'audio'):
                directory = self.root / kind
                if not directory.is_dir():
                    continue
                for path in directory.iterdir():
                    if not path.is_file() or not re.fullmatch(r'[0-9a-f]{64}-[A-Za-z0-9][A-Za-z0-9_.-]{0,95}', path.name):
                        continue
                    digest, name = path.name.split('-', 1)
                    if ASSET_KINDS.get(Path(name).suffix.lower()) != kind:
                        continue
                    items.append({'name': name, 'sha256': digest, 'size': path.stat().st_size, 'kind': kind})
            return sorted(items, key=lambda item: (item['kind'], item['name'].lower()))

    def resolve(self, digest, name):
        path = self.path(digest, name)
        if not path.is_file():
            # Saved programs reference immutable content hashes. A library rename
            # must not invalidate their existing references to the same media.
            with self._lock:
                matches = sorted(path.parent.glob(digest + '-*'))
                path = next((item for item in matches if item.is_file()
                             and item.suffix.lower() == Path(name).suffix.lower()), path)
            if not path.is_file():
                raise ValueError(f'Arquivo não recebido: {name}')
        return path

    def begin(self, digest, name, size):
        target = self.path(digest, name)
        if type(size) is not int or not 1 <= size <= MAX_ASSET_BYTES:
            raise ValueError('Arquivo deve ter entre 1 byte e 32 MiB')
        with self._lock:
            self.root.mkdir(parents=True, exist_ok=True)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.is_file():
                if target.stat().st_size != size:
                    raise ValueError('Tamanho não corresponde ao arquivo recebido anteriormente')
                for item in self.list():
                    if item['name'] == name and item['sha256'] != digest:
                        self.path(item['sha256'], name).unlink(missing_ok=True)
                return None
            items = self.list()
            used = sum(item['size'] for item in items)
            previous = next((item for item in items if item['name'] == name), None)
            if len(items) >= 32 and previous is None:
                raise ValueError('Armazenamento limitado a 32 arquivos')
            if previous:
                used -= previous['size']
            if used + size > MAX_ASSETS_BYTES:
                raise ValueError('Armazenamento de mídia excede 64 MiB')
            descriptor, temporary = tempfile.mkstemp(prefix='.ser-upload-', dir=self.root)
            return AssetUpload(self, Path(temporary), os.fdopen(descriptor, 'wb'), target, digest, size, name)

    def clear(self):
        with self._lock:
            for item in self.list():
                self.path(item['sha256'], item['name']).unlink(missing_ok=True)

    def delete(self, name):
        asset_name(name)
        with self._lock:
            removed = False
            for item in self.list():
                if item['name'] == name:
                    self.path(item['sha256'], name).unlink(missing_ok=True)
                    removed = True
            if removed:
                return
        raise ValueError(f'Arquivo indisponível: {name}')


class AssetUpload:
    def __init__(self, store, temporary, stream, target, digest, size, name):
        self.store, self.temporary, self.stream, self.target = store, temporary, stream, target
        self.digest, self.size, self.name = digest, size, name
        self.offset = 0
        self.hash = hashlib.sha256()

    def write(self, offset, data):
        if type(offset) is not int or offset != self.offset:
            raise ValueError('Posição de transferência de arquivo inválida')
        if not 1 <= len(data) <= ASSET_CHUNK_BYTES or self.offset + len(data) > self.size:
            raise ValueError('Tamanho do fragmento de arquivo inválido')
        self.stream.write(data)
        self.hash.update(data)
        self.offset += len(data)
        return self.offset

    def commit(self):
        self.stream.close()
        try:
            if self.offset != self.size or self.hash.hexdigest() != self.digest:
                raise ValueError('Arquivo incompleto ou SHA-256 divergente')
            header = self.temporary.read_bytes()[:32] if self.size < 32 else self._header()
            suffix = self.target.suffix.lower()
            valid = (suffix == '.png' and header.startswith(b'\x89PNG\r\n\x1a\n') or
                     suffix in ('.jpg', '.jpeg') and header.startswith(b'\xff\xd8\xff') or
                     suffix == '.mp4' and header[4:8] == b'ftyp' or
                     suffix == '.wav' and header[:4] == b'RIFF' and header[8:12] == b'WAVE')
            if not valid:
                raise ValueError('Conteúdo não corresponde ao formato do arquivo')
            if suffix == '.wav':
                try:
                    with wave.open(str(self.temporary), 'rb') as audio:
                        if audio.getcomptype() != 'NONE' or audio.getnchannels() not in (1, 2) or audio.getsampwidth() not in (2, 3, 4):
                            raise ValueError('WAV deve ser PCM mono/estéreo de 16, 24 ou 32 bits')
                except (wave.Error, EOFError):
                    raise ValueError('Cabeçalho WAV inválido ou incompleto') from None
            with self.store._lock:
                for item in self.store.list():
                    if item['name'] == self.name:
                        self.store.path(item['sha256'], self.name).unlink(missing_ok=True)
                self.temporary.replace(self.target)
            return self.target
        finally:
            self.abort()

    def _header(self):
        with self.temporary.open('rb') as stream:
            return stream.read(32)

    def abort(self):
        self.stream.close()
        self.temporary.unlink(missing_ok=True)


assets = AssetStore()
