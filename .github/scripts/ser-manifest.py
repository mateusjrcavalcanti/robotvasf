"""Publica no site somente o manifesto de um pacote SER já publicado."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess


def github(*arguments):
    return subprocess.check_output(['gh', *arguments], text=True)


def publish(destination, repository):
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Repositório GitHub inválido')
    releases = json.loads(github('api', f'repos/{repository}/releases?per_page=100'))
    for release in releases:
        if release['draft'] or release['prerelease']:
            continue
        assets = release['assets']
        selected = next((asset for asset in assets if asset['name'] == 'manifest.json'), None)
        if selected is None:
            continue
        data = json.loads(github('api', f"repos/{repository}/releases/assets/{selected['id']}",
                                 '-H', 'Accept: application/octet-stream'))
        # Não reaproveitar manifestos legados de SCD/relay nem publicar links privados.
        if data.get('schemaVersion') != 1 or data.get('protocolVersion') != 1:
            continue
        name = f"robotvasf-ser-{data['version']}.tar.gz"
        expected = f"https://github.com/{repository}/releases/download/v{data['version']}/{name}"
        if data.get('url') != expected or not any(asset['name'] == name for asset in assets):
            raise ValueError('Manifesto SER não corresponde aos artefatos publicados')
        target = destination / 'stable/ser/manifest.json'
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2) + '\n')
        print(f"Manifesto SER {data['version']} incluído no Pages")
        return True
    print('Nenhuma release SER compatível publicada; o SPW será publicado sem manifesto de atualização.')
    return False


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    publish(args.destination, os.environ['ROBOTVASF_REPOSITORY'])
