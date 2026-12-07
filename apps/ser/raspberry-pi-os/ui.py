"""Abre a interface SER na sessão gráfica Desktop, após o backend responder."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.request


def configure_display_mode():
    """Use a small HDMI mode before launching the software-rendered kiosk."""
    if not os.environ.get('WAYLAND_DISPLAY') or os.environ.get('ROBOTVASF_SER_DISPLAY_MODE') == 'auto':
        return
    local_tool = Path(__file__).resolve().parents[1] / 'runtime/display-tools/usr/bin/wlr-randr'
    tool = shutil.which('wlr-randr') or (str(local_tool) if local_tool.is_file() else None)
    if not tool:
        return
    try:
        output = subprocess.run([tool], capture_output=True, text=True, timeout=5, check=True).stdout
        if not output.startswith('HDMI-A-1 '):
            return
        requested = os.environ.get('ROBOTVASF_SER_DISPLAY_MODE')
        available = {(int(width), int(height)) for width, height in
                     re.findall(r'(?m)^\s+(\d+)x(\d+) px, [0-9.]+ Hz', output)}
        if requested:
            mode = requested
        elif available:
            width, height = min(available, key=lambda size: (
                abs(size[0] - 800) + abs(size[1] - 480),
                abs(size[0] / size[1] - 800 / 480),
                size[0] * size[1]))
            mode = f'{width}x{height}'
        else:
            mode = None
        if mode is None:
            return
        if f'{mode} px,' not in output:
            return
        rates = [float(value) for value in re.findall(rf'(?m)^\s+{re.escape(mode)} px, ([0-9.]+) Hz', output)]
        if not rates:
            return
        rate = min(rates, key=lambda value: abs(value - 60))
        subprocess.run([tool, '--output', 'HDMI-A-1', '--mode', f'{mode}@{rate}'],
                       capture_output=True, text=True, timeout=5, check=True)
        print(f'SER UI: HDMI {mode}', flush=True)
    except (OSError, subprocess.SubprocessError) as error:
        print(f'SER UI: resolução HDMI não alterada: {error}', flush=True)


def main():
    if not os.environ.get('WAYLAND_DISPLAY'):
        raise SystemExit('Interface SER requer sessão Wayland ativa')
    deadline = time.monotonic() + 90
    while True:
        try:
            with urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3) as response:
                if response.status == 200:
                    break
        except OSError:
            pass
        if time.monotonic() >= deadline:
            raise SystemExit('Backend SER indisponível')
        time.sleep(1)
    configure_display_mode()
    root = Path(__file__).resolve().parent
    if root.name == 'raspberry-pi-os':
        root = root.parent
    interface = root / 'ui' / 'main.py'
    if not interface.is_file():
        interface = root / 'native-ui' / 'main.py'
    python = Path(os.environ.get('ROBOTVASF_SER_QT_PYTHON',
                  str(Path.home() / 'robotvasf-native-ui-venv/bin/python')))
    if not interface.is_file() or not python.is_file():
        raise SystemExit('Interface Qt ou ambiente PySide6 ausente')
    os.environ.setdefault('QT_IM_MODULE', 'qtvirtualkeyboard')
    os.environ.setdefault('QT_QUICK_BACKEND', 'software')
    print(f'SER UI: qt, pid={os.getpid()}', flush=True)
    os.execv(str(python), [str(python), str(interface)])


if __name__ == '__main__':
    main()
