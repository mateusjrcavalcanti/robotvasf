"""Empacotamento da aplicação SER; não gera nem substitui o sistema operacional."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import tarfile
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[2]


def version(value):
    if not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', value):
        raise ValueError('Versão deve ter formato X.Y.Z')
    return value


def package(release_version, base_url, destination, root=ROOT):
    version(release_version)
    if urlparse(base_url).scheme != 'https' or not urlparse(base_url).netloc:
        raise ValueError('A URL pública dos artefatos deve usar HTTPS')
    ser = root / 'apps/ser'
    if any(not (ser / name).is_file() for name in
           ('ui/main.py', 'ui/Main.qml', 'ui/ExecutionView.qml', 'ui/assets/wallpaper.png')):
        raise ValueError('Interface Qt do SER incompleta')
    destination.mkdir(parents=True, exist_ok=True)
    artifact = destination / f'robotvasf-ser-{release_version}.tar.gz'
    metadata = {'version': release_version, 'protocolVersion': 1, 'minimumSystemVersion': '0.1.0',
                'pythonMin': [3, 12], 'pythonMaxExclusive': [3, 15],
                'systems': ['os-desktop', 'os-lite'], 'platforms': ['raspberry_pi_zero_2w']}
    # Conteúdo explícito: exclui SDK, cache, SO, firmware, ambientes e credenciais.
    with tarfile.open(artifact, 'w:gz') as archive:
        for directory, prefix in ((ser / 'src', 'src'), (ser / 'ui', 'ui'),
                                  (ser / 'storage', 'storage')):
            for path in sorted(directory.rglob('*')):
                if '__pycache__' in path.parts or path.suffix in ('.pyc', '.md'):
                    continue
                if path.is_symlink():
                    raise ValueError(f'Link simbólico não permitido no pacote: {path}')
                if path.is_file():
                    archive.add(path, arcname=f'{prefix}/{path.relative_to(directory)}', recursive=False)
        archive.add(ser / 'requirements.txt', arcname='requirements.txt')
        import io
        data = json.dumps(metadata, sort_keys=True).encode()
        member = tarfile.TarInfo('release.json')
        member.size = len(data)
        member.mode = 0o644
        archive.addfile(member, io.BytesIO(data))
    with artifact.open('rb') as source:
        digest = hashlib.file_digest(source, 'sha256').hexdigest()
    manifest = {**metadata, 'schemaVersion': 1, 'url': base_url.rstrip('/') + '/' + artifact.name,
                'sha256': digest, 'size': artifact.stat().st_size}
    (destination / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (destination / f'{artifact.name}.sha256').write_text(f'{digest}  {artifact.name}\n')
    return manifest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default=json.loads((ROOT / 'package.json').read_text())['version'], type=version)
    parser.add_argument('--release-base-url', required=True)
    parser.add_argument('--out', type=Path, default=ROOT / 'artifacts/ser')
    args = parser.parse_args()
    print(json.dumps(package(args.version, args.release_base_url, args.out), indent=2))
