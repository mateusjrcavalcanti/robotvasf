"""Inventário somente leitura para preparar o primeiro teste físico do SER."""
import argparse
import glob
import grp
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


def read(path):
    try:
        return Path(path).read_text().strip('\0\n ')
    except OSError:
        return None


def service(name):
    if not shutil.which('systemctl'):
        return 'unavailable'
    try:
        result = subprocess.run(['systemctl', 'is-active', name], capture_output=True, text=True, timeout=3)
        return result.stdout.strip() or 'unknown'
    except (OSError, subprocess.SubprocessError):
        return 'unknown'


def inventory():
    tools = ('python3', 'bluetoothctl', 'nmcli', 'connmanctl', 'aplay', 'arecord', 'chromium', 'chromium-browser', 'cog', 'cage', 'dtc', 'fdtoverlay', 'raspi-config')
    devices = sorted(set(glob.glob('/dev/spidev*') + glob.glob('/dev/i2c-*') + glob.glob('/dev/snd/*')))
    return {
        'model': read('/proc/device-tree/model'),
        'os_release': read('/etc/os-release'),
        'architecture': platform.machine(),
        'kernel': platform.release(),
        'python': {'version': platform.python_version(), 'executable': sys.executable,
                   'supported_for_current_package': (3, 12) <= sys.version_info[:2] < (3, 15)},
        'session_type': os.environ.get('XDG_SESSION_TYPE'),
        'tools': {tool: shutil.which(tool) for tool in tools},
        'services': {name: service(name) for name in ('bluetooth', 'NetworkManager', 'connman')},
        'groups': sorted(grp.getgrgid(group).gr_name for group in os.getgroups()),
        'devices': [{'path': path, 'readable': os.access(path, os.R_OK), 'writable': os.access(path, os.W_OK)} for path in devices],
        'notes': ['Nenhum pacote, serviço, rede, overlay ou permissão foi alterado.',
                  'A ausência de dispositivo não deve ser substituída por simulação.'],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, help='Salvar também uma cópia JSON no caminho informado')
    args = parser.parse_args()
    content = json.dumps(inventory(), indent=2, ensure_ascii=False) + '\n'
    if args.out:
        args.out.write_text(content)
    print(content, end='')
