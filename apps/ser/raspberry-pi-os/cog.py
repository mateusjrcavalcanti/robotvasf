"""Runtime Cog corrigido e isolado para o SER Desktop ARM64."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import tempfile
from urllib.request import urlopen

VERSION = '0.18.5'
PACKAGE = 'cog_0.18.5-1+b1_arm64.deb'
SHA256 = '98f7c8b3bfa9e7c987e23c03bf1f58aa765b6e6a9d98cb0c7dcf2cf5e8ed535c'
URL = 'https://deb.debian.org/debian/pool/main/c/cog/' + PACKAGE


def environment(binary):
    env = dict(os.environ)
    # O executável, libcogcore e o módulo wl precisam vir da mesma versão.
    libraries = binary.parent.parent / 'lib/aarch64-linux-gnu'
    env['LD_LIBRARY_PATH'] = str(libraries) + (':' + env['LD_LIBRARY_PATH'] if env.get('LD_LIBRARY_PATH') else '')
    env['COG_MODULEDIR'] = str(libraries / 'cog/modules')
    return env


def executable_version(binary, env=None):
    result = subprocess.run([str(binary), '--version'], env=env, capture_output=True, text=True,
                            check=True, timeout=45)
    match = re.search(r'^(\d+)\.(\d+)\.(\d+)', result.stdout)
    if not match:
        raise ValueError('Não foi possível identificar a versão do Cog')
    return tuple(map(int, match.groups()))


def verify_package(content):
    if len(content) > 4 * 1024 * 1024 or hashlib.sha256(content).hexdigest() != SHA256:
        raise ValueError('Pacote Cog não corresponde ao SHA256 fixado pelo SER')


def install(directory):
    directory = directory.resolve()
    prefix = directory / f'cog-{VERSION}'
    binary = prefix / 'usr/bin/cog'
    marker = prefix / 'robotvasf-cog.json'
    if marker.is_file() and binary.is_file() and json.loads(marker.read_text()).get('sha256') == SHA256:
        return binary
    system = shutil.which('cog')
    if system and executable_version(system) >= (0, 18, 5):
        return Path(system)
    if platform.machine() != 'aarch64':
        raise ValueError('O runtime Cog fixado requer ARM64; instale Cog >=0.18.5 no sistema')
    if prefix.exists():
        raise ValueError(f'Runtime Cog incompleto: {prefix}; preserve-o para diagnóstico antes de repetir')
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / PACKAGE
    if archive.exists():
        content = archive.read_bytes()
    else:
        with urlopen(URL, timeout=30) as response:
            content = response.read(4 * 1024 * 1024 + 1)
        verify_package(content)
        partial = archive.with_suffix('.part')
        partial.write_bytes(content)
        partial.replace(archive)
    verify_package(content)
    with tempfile.TemporaryDirectory(prefix='.robotvasf-ser-cog-', dir=directory) as temporary:
        staging = Path(temporary) / 'root'
        subprocess.run(['dpkg-deb', '--extract', str(archive), str(staging)], check=True)
        candidate = staging / 'usr/bin/cog'
        if executable_version(candidate, environment(candidate)) != (0, 18, 5):
            raise ValueError('Versão inesperada no runtime Cog')
        (staging / 'robotvasf-cog.json').write_text(json.dumps({
            'version': VERSION, 'sha256': SHA256, 'url': URL,
            'sourceUrl': 'https://deb.debian.org/debian/pool/main/c/cog/cog_0.18.5.orig.tar.xz',
        }) + '\n')
        staging.rename(prefix)
    return binary


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    try:
        print(install(args.directory))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f'Runtime Cog SER: {error}') from None
