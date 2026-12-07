"""Preparação e sincronização SER no Raspberry Pi OS Desktop/Lite por SSH."""
import argparse
import json
import io
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time
import tarfile

ROOT = Path(__file__).resolve().parents[3]
SSH = ['ssh', '-F', '/dev/null', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=10']
DIRECTORY = 'robotvasf-ser-dev'
UNIT = 'robotvasf-ser-dev.service'
SYSTEM = 'desktop'
AUDIO = 'i2s'
HEALTH = '''import json, time, urllib.request
deadline = time.monotonic() + 45
while True:
    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/health", timeout=5) as response:
            health = json.load(response)
        if health.get("status") == "ok" or time.monotonic() >= deadline:
            print(json.dumps(health, ensure_ascii=False))
            if health.get("status") != "ok":
                raise SystemExit("SER não ficou saudável; consulte make ser-logs")
            break
    except OSError:
        if time.monotonic() >= deadline:
            raise
    time.sleep(1)
'''


def remote(host, command, **kwargs):
    return subprocess.run([*SSH, host, command], check=kwargs.pop('check', True), **kwargs)


def sync(host):
    remote(host, f'mkdir -p {DIRECTORY}/src {DIRECTORY}/update')
    for source, target in ((ROOT / 'apps/ser/src', 'src'),
                           (ROOT / 'apps/ser/update', 'update'),
                           (ROOT / 'apps/ser/ui', 'ui'),
                           (ROOT / 'apps/ser/storage', 'storage')):
        if not source.is_dir():
            raise ValueError(f'Diretório não preparado: {source}')
        subprocess.run(['rsync', '-az', '--delete', '--exclude=__pycache__/', '--exclude=*.pyc',
                        '-e', shlex.join(SSH), str(source) + '/', f'{host}:{DIRECTORY}/{target}/'], check=True)
    subprocess.run(['rsync', '-az', '-e', shlex.join(SSH), str(ROOT / 'apps/ser/requirements.txt'),
                    f'{host}:{DIRECTORY}/requirements.txt'], check=True)
    metadata = {'version': json.loads((ROOT / 'package.json').read_text())['version']}
    remote(host, f'cat > {DIRECTORY}/release.json', input=json.dumps(metadata).encode())


def system_files(host):
    # O Lite recém-instalado pode não ter rsync; bootstrap usa somente SSH/tar.
    content = io.BytesIO()
    with tarfile.open(fileobj=content, mode='w') as archive:
        for source, target in ((ROOT / 'apps/ser/raspberry-pi-os', 'raspberry-pi-os'),
                               (ROOT / 'apps/ser/hardware/audio', 'raspberry-pi-os/audio')):
            for path in source.rglob('*'):
                if path.is_file() and '__pycache__' not in path.parts and path.suffix != '.pyc':
                    archive.add(path, arcname=f'{target}/{path.relative_to(source)}', recursive=False)
    remote(host, f'mkdir -p {DIRECTORY} && tar -xf - -C {DIRECTORY}', input=content.getvalue())


def configure_audio_volume(host):
    remote(host, f'cd {DIRECTORY}/raspberry-pi-os && python3 -c ' + shlex.quote(
        f'from audio import configure_user; configure_user({AUDIO!r})'))


def dependencies(host, force=False):
    remote(host, f'cd {DIRECTORY} && python3 -c ' + shlex.quote(
        'import hashlib,sys; from pathlib import Path; sys.path.insert(0,"update"); from ser_update import prepare; '
        'stamp=Path(".venv/robotvasf-requirements.sha256"); digest=hashlib.sha256(Path("requirements.txt").read_bytes()).hexdigest(); '
        f'changed={force!r} or not stamp.exists() or stamp.read_text()!=digest; '
        'prepare(Path.cwd()) if changed else None; stamp.write_text(digest) if changed else None'))


def configure_ui(host):
    engine = os.environ.get('SER_UI_ENGINE', 'qt')
    if engine != 'qt':
        raise ValueError('SER_UI_ENGINE deve ser qt')
    launcher = f'{DIRECTORY}/raspberry-pi-os/ui.py'
    remote(host, f'mkdir -p {DIRECTORY}/raspberry-pi-os {DIRECTORY}/state .config/autostart .config/systemd/user')
    remote(host, 'test -x "$HOME/robotvasf-native-ui-venv/bin/python" || '
                 'python3 -m venv "$HOME/robotvasf-native-ui-venv"')
    check = remote(host, '"$HOME/robotvasf-native-ui-venv/bin/python" -c '
                   + shlex.quote('from importlib.metadata import version; '
                                  'assert version("PySide6-Essentials") == "6.12.1"; '
                                  'assert version("PySide6-Addons") == "6.12.1"; '
                                  'assert version("shiboken6") == "6.12.1"'),
                   capture_output=True, check=False)
    if check.returncode:
        remote(host, '"$HOME/robotvasf-native-ui-venv/bin/python" -m pip install --only-binary=:all: '
                     'PySide6-Essentials==6.12.1 PySide6-Addons==6.12.1')
    remote(host, f'cat > {launcher}', input=(ROOT / 'apps/ser/raspberry-pi-os/ui.py').read_bytes())
    if SYSTEM == 'lite':
        return None
    unit = (ROOT / 'apps/ser/raspberry-pi-os/desktop/ui.service').read_text()
    remote(host, 'cat > .config/systemd/user/robotvasf-ser-ui.service', input=unit.encode())
    # XDG autostart é executado pelo labwc/LXSession, depois de abrir a sessão.
    # Importar apenas o ambiente gráfico, nunca variáveis/segredos da sessão SSH.
    entry = (ROOT / 'apps/ser/raspberry-pi-os/desktop/autostart.desktop').read_text()
    remote(host, 'cat > .config/autostart/robotvasf-ser.desktop', input=entry.encode())
    remote(host, 'systemctl --user daemon-reload')


def setup(host):
    sync(host)
    system_files(host)
    dependencies(host, force=True)
    configure_audio_volume(host)
    unit = '''[Unit]
Description=RobotVASF SER development on Raspberry Pi OS
After=bluetooth.target

[Service]
WorkingDirectory=%h/robotvasf-ser-dev/src
Environment=ROBOTVASF_SER_MODE=raspberry-pi
Environment=ROBOTVASF_SER_PLATFORM=raspberry_pi_zero_2w
Environment=ROBOTVASF_SER_ASSETS=%h/robotvasf-ser-dev/state/assets
Environment=ROBOTVASF_SER_WIFI_BACKEND=networkmanager
Environment=ROBOTVASF_SER_SPI=1
Environment=ROBOTVASF_SER_BLE=1
Environment=ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE=@PLAYBACK@
Environment=ROBOTVASF_SER_ALSA_CAPTURE_DEVICE=@CAPTURE@
ExecStart=%h/robotvasf-ser-dev/.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 --no-access-log
Restart=on-failure
RestartSec=5

[Install]
WantedBy=default.target
'''
    unit = unit.replace('@PLAYBACK@', 'ser_playback' if AUDIO == 'i2s' else 'default')
    unit = unit.replace('@CAPTURE@', 'ser_capture' if AUDIO == 'i2s' else 'default')
    remote(host, f'mkdir -p .config/systemd/user && cat > .config/systemd/user/{UNIT}', input=unit.encode())
    remote(host, 'systemctl --user daemon-reload')
    configure_ui(host)
    if SYSTEM == 'lite':
        override = ROOT / 'apps/ser/raspberry-pi-os/lite/backend-native-preview.conf'
        remote(host, f'mkdir -p .config/systemd/user/{UNIT}.d && cat > .config/systemd/user/{UNIT}.d/native-preview.conf',
               input=override.read_bytes())
        remote(host, 'systemctl --user daemon-reload')
        configure_lite(host, force=True)
    print('Aplicação instalada. A preparação completa habilita o serviço no boot.')


def configure_lite(host, force=False):
    directory = remote(host, f'realpath {DIRECTORY}', capture_output=True, text=True).stdout.strip()
    uid = remote(host, 'id -u', capture_output=True, text=True).stdout.strip()
    unit = (ROOT / 'apps/ser/raspberry-pi-os/lite/kiosk.service').read_text()
    for key, value in {'@USER@': host.split('@')[0], '@UID@': uid,
                       '@DIRECTORY@': directory}.items():
        unit = unit.replace(key, value.replace('%', '%%'))
    current = remote(host, 'python3 -c ' + shlex.quote(
        'import sys; from pathlib import Path; p=Path("/etc/systemd/system/robotvasf-ser-kiosk.service"); '
        'print("current" if p.is_file() and p.read_text()==sys.stdin.read() else "changed")'),
        input=unit, capture_output=True, text=True).stdout.strip()
    if force or current != 'current':
        print('Atualizando serviço gráfico Lite; esta alteração de sistema exige sudo.', flush=True)
        script = f'{DIRECTORY}/raspberry-pi-os/prepare.py'
        privileged(host, f'python3 {script} --user "$(id -un)" --os lite --install-lite '
                        f'--directory {shlex.quote(directory)} --audio {AUDIO}')


def privileged(host, command):
    if sys.stdin.isatty():
        subprocess.run([*SSH, '-t', host, 'sudo ' + command], check=True)
    else:
        result = subprocess.run([*SSH, host, 'sudo -n true'], capture_output=True)
        if result.returncode:
            raise ValueError('O sudo do Pi exige sua senha. Execute make ser-prepare no seu terminal; '
                             'a senha será solicitada pelo SSH, sem ser armazenada.')
        remote(host, 'sudo -n ' + command)


def wait_reboot(host, previous_boot, timeout=240):
    deadline = time.monotonic() + timeout
    print('Reinicialização agendada. Aguardando o Pi retornar e iniciar o SER...', flush=True)
    while time.monotonic() < deadline:
        result = subprocess.run([*SSH, host, 'cat /proc/sys/kernel/random/boot_id'], capture_output=True, text=True)
        if result.returncode == 0 and result.stdout.strip() != previous_boot:
            remote(host, 'python3 -c ' + shlex.quote(HEALTH))
            ui_status(host)
            print('Pi reiniciado; backend saudável e serviço gráfico ativo. Confira a tela física.', flush=True)
            return
        time.sleep(3)
    raise ValueError('O Pi não confirmou um novo boot em 240s. Confira alimentação/rede e make ser-status.')


def prepare(host, check=False):
    system_files(host)
    script = f'{DIRECTORY}/raspberry-pi-os/prepare.py'
    remote(host, f'cat > {script}', input=(ROOT / 'apps/ser/raspberry-pi-os/prepare.py').read_bytes())
    if check:
        remote(host, f'python3 {script} --user "$(id -un)" --os {SYSTEM} --audio {AUDIO}')
        return
    privileged(host, f'python3 {script} --user "$(id -un)" --apply --os {SYSTEM} --audio {AUDIO}')
    setup(host)
    remote(host, f'systemctl --user enable {UNIT}')
    remote(host, f'mkdir -p {DIRECTORY}/state && cat > {DIRECTORY}/state/deployment.json',
           input=json.dumps({'os': SYSTEM, 'audio': AUDIO}).encode())
    previous_boot = remote(host, 'cat /proc/sys/kernel/random/boot_id', capture_output=True, text=True).stdout.strip()
    privileged(host, f'python3 {script} --user "$(id -un)" --finish --os {SYSTEM} --audio {AUDIO}')
    wait_reboot(host, previous_boot)


def validate_deployment(host):
    remote(host, 'python3 -c ' + shlex.quote(
        f'from pathlib import Path; import json; p=Path("{DIRECTORY}/state/deployment.json"); '
        f'legacy=not p.exists() and "{SYSTEM}"=="desktop" and "{AUDIO}"=="hdmi" '
        f'and Path.home().joinpath(".config/systemd/user/{UNIT}").exists() '
        'and (Path("/usr/bin/labwc").exists() or Path("/usr/bin/lxsession").exists()); '
        f'p.parent.mkdir(parents=True,exist_ok=True); p.write_text(json.dumps({{"os":"desktop","audio":"hdmi"}})) if legacy else None; '
        f'assert p.is_file() and json.loads(p.read_text())=={{"os":"{SYSTEM}","audio":"{AUDIO}"}}, '
        '"Execute ser-prepare com este SO/áudio antes de sincronizar"'))


def ui_command(action):
    if SYSTEM == 'lite':
        return f'systemctl {action} robotvasf-ser-kiosk.service'
    return f'systemctl --user {action} robotvasf-ser-ui.service'


def ui_status(host):
    check = shlex.split(ui_command('is-active --quiet'))
    remote(host, 'python3 -c ' + shlex.quote(
        'import subprocess,time; deadline=time.monotonic()+90; '
        f'command={check!r}\n'
        'while subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:\n'
        ' if time.monotonic()>=deadline: raise SystemExit("Serviço gráfico não iniciou; consulte ser-logs")\n'
        ' time.sleep(1)'))


def main():
    global SYSTEM, AUDIO
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'prepare-check', 'inventory', 'setup', 'sync', 'start', 'stop', 'status', 'logs', 'tunnel'))
    parser.add_argument('--host', required=True)
    parser.add_argument('--os', choices=('desktop', 'lite'), default='desktop')
    parser.add_argument('--audio', choices=('hdmi', 'i2s'), default='i2s')
    args = parser.parse_args()
    SYSTEM, AUDIO = args.os, args.audio
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*@[A-Za-z0-9][A-Za-z0-9_.-]*', args.host):
        raise ValueError('Use um destino SSH usuario@host válido')
    if args.action in ('prepare', 'prepare-check'):
        prepare(args.host, check=args.action == 'prepare-check')
    elif args.action == 'inventory':
        remote(args.host, 'python3 -', input=(ROOT / 'apps/ser/raspberry-pi-os/inventory.py').read_bytes())
    elif args.action == 'setup':
        setup(args.host)
    elif args.action == 'sync':
        validate_deployment(args.host)
        sync(args.host)
        system_files(args.host)
        dependencies(args.host)
        configure_audio_volume(args.host)
        configure_ui(args.host)
        if SYSTEM == 'lite':
            configure_lite(args.host)
        remote(args.host, f'systemctl --user restart {UNIT}')
        remote(args.host, 'python3 -c ' + shlex.quote(HEALTH))
        remote(args.host, ui_command('restart'))
        ui_status(args.host)
        remote(args.host, 'python3 -c ' + shlex.quote(
            'from pathlib import Path; import shutil; '
            f'root=Path.home()/{DIRECTORY!r}; '
            'obsolete=[root/name for name in ("web", "native-ui", "os-lite")]; '
            '[shutil.rmtree(path) for path in obsolete if path.is_dir() and not path.is_symlink()]; '
            '(root/"raspberry-pi-os/cog.py").unlink(missing_ok=True)'))
    elif args.action in ('start', 'stop'):
        if args.action == 'stop':
            remote(args.host, ui_command('stop'))
        remote(args.host, f'systemctl --user {args.action} {UNIT}')
        if args.action == 'start':
            remote(args.host, 'python3 -c ' + shlex.quote(HEALTH))
            remote(args.host, ui_command('start'))
            ui_status(args.host)
    elif args.action == 'status':
        remote(args.host, f'systemctl --user --no-pager status {UNIT}')
        remote(args.host, ui_command('--no-pager status'))
        remote(args.host, 'python3 -c ' + shlex.quote(HEALTH))
    elif args.action == 'logs':
        if SYSTEM == 'lite':
            remote(args.host, f'journalctl _SYSTEMD_USER_UNIT={UNIT} + _SYSTEMD_UNIT=robotvasf-ser-kiosk.service + SYSLOG_IDENTIFIER=cage -f --no-pager')
        else:
            remote(args.host, f'journalctl --user -u {UNIT} -u robotvasf-ser-ui.service -f --no-pager')
    else:
        print('Abra http://127.0.0.1:8001 no computador. Ctrl+C encerra o túnel.', flush=True)
        subprocess.run([*SSH, '-o', 'ExitOnForwardFailure=yes', '-N', '-L', '127.0.0.1:8001:127.0.0.1:8000', args.host], check=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(str(error)) from None
