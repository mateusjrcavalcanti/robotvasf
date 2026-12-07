"""Download and install pinned ARM64 Qt for Python wheels into Buildroot."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import shutil
import stat
import urllib.request
import zipfile

WHEELS = {
    'pyside6_essentials-6.12.1-cp310-abi3-manylinux_2_39_aarch64.whl': '4974e608791e40f5280a5f6f001151705be0a3f5624c789b953a54ca56939b55',
    'pyside6_addons-6.12.1-cp310-abi3-manylinux_2_39_aarch64.whl': 'ef4a007254f95fb880a08f68cfe954a9aeb189e0c3483f0f5f0cd6fbea509369',
    'shiboken6-6.12.1-cp310-abi3-manylinux_2_39_aarch64.whl': 'dfaa78c84515c0ca6c960092e0482e92792073020afaa986e6ac5d4e35fb4cab',
}
PACKAGES = {'pyside6_essentials': 'PySide6-Essentials', 'pyside6_addons': 'PySide6-Addons', 'shiboken6': 'shiboken6'}
MAX_WHEEL = 100 * 1024 * 1024


def verify(path, expected):
    if not path.is_file() or path.stat().st_size > MAX_WHEEL:
        raise ValueError(f'Wheel ausente ou grande demais: {path.name}')
    with path.open('rb') as source:
        actual = hashlib.file_digest(source, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'SHA-256 inválido: {path.name}')


def download(directory):
    directory.mkdir(parents=True, exist_ok=True)
    for filename, digest in WHEELS.items():
        destination = directory / filename
        if destination.is_file():
            verify(destination, digest)
            continue
        package = PACKAGES[filename.split('-')[0]]
        with urllib.request.urlopen(f'https://pypi.org/pypi/{package}/6.12.1/json', timeout=30) as response:
            import json
            files = json.load(response)['urls']
        candidate = next((item for item in files if item['filename'] == filename and
                          item['digests']['sha256'] == digest), None)
        if candidate is None or not candidate['url'].startswith('https://files.pythonhosted.org/'):
            raise ValueError(f'Wheel fixada indisponível: {filename}')
        temporary = destination.with_suffix('.part')
        try:
            with urllib.request.urlopen(candidate['url'], timeout=120) as response, temporary.open('wb') as target:
                shutil.copyfileobj(response, target, length=1024 * 1024)
            verify(temporary, digest)
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)


def install(target, directory):
    site = target / 'usr/lib/python3.12/site-packages'
    if not (target / 'usr/bin/python3').exists():
        raise ValueError('Python 3 ausente da imagem Buildroot')
    site.mkdir(parents=True, exist_ok=True)
    for filename, digest in WHEELS.items():
        wheel = directory / filename
        verify(wheel, digest)
        with zipfile.ZipFile(wheel) as archive:
            for entry in archive.infolist():
                path = PurePosixPath(entry.filename)
                if (path.is_absolute() or '..' in path.parts or not path.parts or
                        path.parts[0].endswith('.data') or len(path.parts) > 16 or
                        stat.S_ISLNK(entry.external_attr >> 16)):
                    raise ValueError(f'Entrada inválida em {filename}: {entry.filename}')
                destination = site.joinpath(*path.parts)
                if entry.is_dir():
                    destination.mkdir(parents=True, exist_ok=True)
                else:
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(entry) as source, destination.open('wb') as output:
                        shutil.copyfileobj(source, output)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('download', 'install'))
    parser.add_argument('directory', type=Path)
    parser.add_argument('--target', type=Path)
    args = parser.parse_args()
    if args.action == 'download':
        download(args.directory)
    elif args.target is None:
        parser.error('--target é obrigatório para install')
    else:
        install(args.target, args.directory)
