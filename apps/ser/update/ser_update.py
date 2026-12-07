"""Atualização explícita da aplicação SER, com integridade e rollback.

Executado pelo administrador/serviço de atualização, nunca pelo processo da UI.
Não modifica o SO, serviços de rede, overlays ou firmware dos módulos.
"""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.parse import urlparse
from urllib.request import urlopen

MAX_DOWNLOAD = 64 * 1024 * 1024
MAX_UNPACKED = 128 * 1024 * 1024


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)', value):
        raise ValueError('Versão SER inválida')
    return tuple(map(int, value.split('.')))


def https(url):
    parsed = urlparse(url)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.username or parsed.password:
        raise ValueError('Atualizações exigem URL HTTPS sem credenciais')
    return url


def download(url, maximum):
    with urlopen(https(url), timeout=30) as response:
        https(response.url)
        content = response.read(maximum + 1)
        if len(content) > maximum:
            raise ValueError('Download excedeu o limite')
        return content


def manifest(url, system, system_version, platform):
    data = json.loads(download(url, 16384))
    if not isinstance(data, dict) or data.get('schemaVersion') != 1 or data.get('protocolVersion') != 1:
        raise ValueError('Manifesto incompatível')
    version(data.get('version'))
    if version(system_version) < version(data.get('minimumSystemVersion')):
        raise ValueError('A base do sistema precisa ser atualizada manualmente')
    if system not in data.get('systems', []) or platform not in data.get('platforms', []):
        raise ValueError('Pacote incompatível com o SO/plataforma')
    if not tuple(data['pythonMin']) <= sys.version_info[:2] < tuple(data['pythonMaxExclusive']):
        raise ValueError('Python do sistema incompatível com a atualização')
    if not re.fullmatch('[0-9a-f]{64}', data.get('sha256', '')):
        raise ValueError('SHA-256 inválido')
    if type(data.get('size')) is not int or not 0 < data['size'] <= MAX_DOWNLOAD:
        raise ValueError('Tamanho do pacote inválido')
    https(data['url'])
    return data


def unpack(artifact, destination):
    with tarfile.open(artifact, 'r:gz') as archive:
        members = []
        total = 0
        seen = set()
        for item in archive:
            total += item.size
            if len(members) >= 5000 or total > MAX_UNPACKED:
                raise ValueError('Pacote expandido excede os limites')
            path = PurePosixPath(item.name)
            if (path.is_absolute() or '..' in path.parts or not path.parts or
                    path.parts[0] not in {'src', 'ui', 'native-ui', 'storage', 'requirements.txt', 'release.json'} or
                    item.name != path.as_posix() or path.as_posix() in seen or not (item.isfile() or item.isdir())):
                raise ValueError('Arquivo ou link inseguro no pacote')
            seen.add(item.name)
            members.append(item)
        archive.extractall(destination, members=members, filter='data')
    interface = 'ui' if (destination / 'ui/main.py').is_file() else 'native-ui'
    wallpaper = 'assets/wallpaper.png' if interface == 'ui' else 'wallpaper.png'
    for required in ('src/main.py', f'{interface}/main.py', f'{interface}/Main.qml',
                     f'{interface}/ExecutionView.qml', f'{interface}/{wallpaper}',
                     'requirements.txt', 'release.json'):
        if not (destination / required).is_file():
            raise ValueError(f'Pacote incompleto: {required}')


@contextmanager
def locked(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'update.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('Outra atualização SER está em andamento') from None
        yield


def current_version(root):
    metadata = root / 'current/release.json'
    return json.loads(metadata.read_text())['version'] if metadata.is_file() else '0.0.0'


def switch(root, release):
    temporary = root / '.current-next'
    temporary.unlink(missing_ok=True)
    temporary.symlink_to(release, target_is_directory=True)
    os.replace(temporary, root / 'current')


def prepare(release):
    subprocess.run([sys.executable, '-m', 'venv', '--system-site-packages', str(release / '.venv')], check=True)
    subprocess.run([str(release / '.venv/bin/python'), '-m', 'pip', 'install', '--only-binary=:all:',
                    '-r', str(release / 'requirements.txt')], check=True)
    # Validar apenas os pacotes do SER; `pip check` falha em metadados Debian sem relação em `--system-site-packages`.
    verify = (
        'import importlib.metadata as m, sys; from pathlib import Path\n'
        'for raw in Path(sys.argv[1]).read_text().splitlines():\n'
        '    line = raw.split("#", 1)[0].strip()\n'
        '    if not line: continue\n'
        '    name, sep, expected = line.partition("==")\n'
        '    actual = m.version(name.strip())\n'
        '    if sep and actual != expected.strip():\n'
        '        raise SystemExit(f"{name.strip()}: esperado {expected.strip()}, obtido {actual}")\n'
    )
    subprocess.run([str(release / '.venv/bin/python'), '-c', verify, str(release / 'requirements.txt')], check=True)


def healthy(url, expected_version):
    # Saúde local HTTP: origem externa de atualização sempre usa HTTPS.
    parsed = urlparse(url)
    if parsed.scheme != 'http' or parsed.hostname not in ('127.0.0.1', 'localhost', '::1'):
        raise ValueError('Healthcheck deve consultar loopback HTTP')
    try:
        with urlopen(url, timeout=3) as response:
            result = json.load(response)
            return result.get('status') == 'ok' and result.get('version') == expected_version
    except (OSError, ValueError):
        return False


def install(root, data, artifact, prepare_release=prepare, restart=None, health=None, timeout=60):
    root = root.resolve()
    with locked(root):
        if (root / 'current').exists() and not (root / 'current').is_symlink():
            raise ValueError('Instalação não gerenciada: current deve ser um link de release')
        if version(data['version']) <= version(current_version(root)):
            return 'already-current'
        if artifact.stat().st_size != data['size']:
            raise ValueError('Tamanho do pacote divergente')
        with artifact.open('rb') as source:
            if hashlib.file_digest(source, 'sha256').hexdigest() != data['sha256']:
                raise ValueError('SHA-256 divergente')
        releases = root / 'releases'
        releases.mkdir(exist_ok=True)
        target = releases / data['version']
        if target.exists():
            raise ValueError('Diretório dessa versão já existe; inspecione a tentativa anterior')
        previous = (root / 'current').resolve() if (root / 'current').is_symlink() else None
        with tempfile.TemporaryDirectory(prefix='.ser-unpack-', dir=root) as staging:
            unpack(artifact, Path(staging))
            metadata = json.loads((Path(staging) / 'release.json').read_text())
            for field in ('version', 'protocolVersion', 'minimumSystemVersion', 'systems', 'platforms', 'pythonMin', 'pythonMaxExclusive'):
                if metadata.get(field) != data.get(field):
                    raise ValueError('Metadados do pacote diferem do manifesto')
            Path(staging).rename(target)
        target.chmod(0o755)
        # O caminho final é usado ao criar venv: scripts guardam caminhos absolutos.
        try:
            prepare_release(target)
        except Exception:
            shutil.rmtree(target)
            raise
        switch(root, target)
        try:
            if restart:
                restart()
            if health:
                deadline = time.monotonic() + timeout
                while not health():
                    if time.monotonic() >= deadline:
                        raise RuntimeError('Saúde falhou após atualização SER')
                    time.sleep(1)
        except Exception:
            if previous is not None:
                switch(root, previous)
                if restart:
                    restart()
            else:
                (root / 'current').unlink(missing_ok=True)
            raise
        return 'updated'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('check', 'apply'))
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--root', type=Path, default=Path('/opt/robotvasf-ser'))
    parser.add_argument('--system', choices=('os-desktop', 'os-lite'), required=True)
    parser.add_argument('--system-version', default='0.1.0')
    parser.add_argument('--platform', default='raspberry_pi_zero_2w')
    args = parser.parse_args()
    data = manifest(args.manifest, args.system, args.system_version, args.platform)
    result = {'current': current_version(args.root), 'available': data['version'],
              'updateAvailable': version(data['version']) > version(current_version(args.root))}
    if args.action == 'apply' and result['updateAvailable']:
        args.root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.ser-download-', dir=args.root) as temporary:
            artifact = Path(temporary) / 'ser.tar.gz'
            artifact.write_bytes(download(data['url'], MAX_DOWNLOAD))
            result['result'] = install(args.root, data, artifact,
                restart=lambda: subprocess.run(['systemctl', 'restart', 'ser-backend.service'], check=True),
                health=lambda: healthy('http://127.0.0.1:8000/health', data['version']))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
