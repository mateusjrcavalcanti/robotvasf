"""Dependências/interfaces e finalização com reboot para o SER no Raspberry Pi OS."""
import argparse
from datetime import datetime, timezone
import grp
import json
import os
from pathlib import Path
import platform
import pwd
import re
import shutil
import subprocess
import sys
from audio import configure as configure_audio

PACKAGES = ('python3', 'python3-venv', 'python3-pip', 'python3-spidev',
            'bluez', 'network-manager', 'alsa-utils', 'i2c-tools', 'rsync',
            'rfkill', 'raspi-config', 'ca-certificates', 'cog',
            'gstreamer1.0-plugins-good', 'gstreamer1.0-libav', 'device-tree-compiler', 'kmod', 'util-linux')


def run(*args, **kwargs):
    return subprocess.run(list(args), check=True, **kwargs)


def bluetooth_configuration(content):
    """Configura o controlador BlueZ somente para BLE, preservando as demais opções."""
    lines = content.splitlines()
    section = re.compile(r'^\s*\[General\]\s*(?:#.*)?$', re.IGNORECASE)
    setting = re.compile(r'^\s*#?\s*ControllerMode\s*=', re.IGNORECASE)
    general = next((index for index, line in enumerate(lines) if section.match(line)), None)
    if general is None:
        if lines and lines[-1].strip():
            lines.append('')
        lines.extend(('[General]', 'ControllerMode = le'))
    else:
        end = next((index for index in range(general + 1, len(lines))
                    if re.match(r'^\s*\[.+\]\s*(?:#.*)?$', lines[index])), len(lines))
        configured = []
        found = False
        for index, line in enumerate(lines):
            if general < index < end and setting.match(line):
                if not found:
                    configured.append('ControllerMode = le')
                    found = True
                continue
            configured.append(line)
        lines = configured
        if not found:
            lines.insert(general + 1, 'ControllerMode = le')
    return '\n'.join(lines).rstrip() + '\n'


def configure_bluetooth(path):
    original = path.read_text() if path.exists() else ''
    configured = bluetooth_configuration(original)
    if configured == original:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(configured)
    return True


def inspect(user, system='desktop', audio='hdmi'):
    model = Path('/proc/device-tree/model').read_text().strip('\0\n')
    if 'Raspberry Pi Zero 2 W' not in model or platform.machine() != 'aarch64':
        raise ValueError('Preparação disponível para Raspberry Pi Zero 2 W com SO 64 bits')
    account = pwd.getpwnam(user)
    if account.pw_uid == 0:
        raise ValueError('Informe o usuário do desktop, não root')
    if not Path('/boot/firmware/config.txt').is_file():
        raise ValueError('Configuração /boot/firmware/config.txt ausente')
    run('systemctl', 'is-active', '--quiet', 'NetworkManager')
    if system == 'lite' and any(Path(path).exists() for path in ('/usr/bin/labwc', '/usr/bin/lxsession')):
        raise ValueError('Detectado Desktop: selecione SER_OS=desktop; Lite requer instalação própria')
    if system == 'desktop' and not any(Path(path).exists() for path in ('/usr/bin/labwc', '/usr/bin/lxsession')):
        raise ValueError('Desktop não encontrado: selecione SER_OS=lite para o sistema Lite')
    if not (3, 12) <= sys.version_info[:2] < (3, 15):
        raise ValueError('A aplicação atual requer Python de 3.12 a 3.14')
    return {'model': model, 'user': user, 'os': system, 'packages': list(PACKAGES) + (['cage', 'libpam-systemd', 'polkitd', 'kbd'] if system == 'lite' else []),
            'interfaces': ['spi', 'i2c_arm'], 'audio': audio,
            'camera': 'deferred'}


def apply(user, system='desktop', audio='hdmi'):
    report = inspect(user, system, audio)
    if os.geteuid() != 0:
        raise ValueError('Execute a preparação com sudo')
    state = Path('/var/lib/robotvasf-ser/preparation')
    state.mkdir(parents=True, exist_ok=True)
    backup = state / datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S.%fZ')
    backup.mkdir()
    for source in ('/boot/firmware/config.txt', '/etc/modules', '/etc/modprobe.d/raspi-blacklist.conf',
                   '/etc/bluetooth/main.conf'):
        path = Path(source)
        if path.exists():
            shutil.copy2(path, backup / path.name)
    report['previous_groups'] = subprocess.check_output(['id', '-nG', user], text=True).split()
    print('SER: instalando dependências do SO...', flush=True)
    run('apt-get', 'update')
    packages = (*PACKAGES, 'cage', 'libpam-systemd', 'polkitd', 'kbd') if system == 'lite' else PACKAGES
    run('apt-get', 'install', '-y', '--no-install-recommends', *packages)
    bluetooth_changed = configure_bluetooth(Path('/etc/bluetooth/main.conf'))
    available = {entry.gr_name for entry in grp.getgrall()}
    groups = [group for group in ('spi', 'i2c', 'audio', 'video', 'render', 'gpio', 'netdev', 'bluetooth', 'input') if group in available]
    if groups:
        run('usermod', '-aG', ','.join(groups), user)
    changes = []
    for name in ('spi', 'i2c'):
        current = subprocess.check_output(['raspi-config', 'nonint', 'get_' + name], text=True).strip()
        if current != '0':
            run('raspi-config', 'nonint', 'do_' + name, '0')
            changes.append(name)
    run('modprobe', 'i2c-dev')
    if audio == 'i2s' or Path('/boot/firmware/robotvasf-ser-audio.txt').exists():
        if configure_audio(audio, backup):
            changes.append('audio')
    run('systemctl', 'enable', '--now', 'bluetooth')
    run('/usr/sbin/rfkill', 'unblock', 'bluetooth')
    report.update(changed_interfaces=changes, changed_bluetooth=bluetooth_changed,
                  backup=str(backup),
                  relogin_required=bool(set(groups) - set(report['previous_groups'])),
                  reboot_required=bool(changes or bluetooth_changed
                                       or not Path('/dev/spidev0.0').exists()
                                       or not Path('/dev/i2c-1').exists()))
    (state / 'latest.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    if report['reboot_required']:
        print('SER: configuração do sistema alterada; a etapa final reiniciará o Pi após instalar a aplicação.')
    elif report['relogin_required']:
        print('SER: encerre e abra a sessão do desktop para atualizar os grupos do usuário.')


def finish(user, system='desktop', audio='hdmi'):
    inspect(user, system, audio)
    if os.geteuid() != 0:
        raise ValueError('Execute a finalização com sudo')
    run('loginctl', 'enable-linger', user)
    # O minuto de tolerância permite ao SSH receber sucesso antes do reboot.
    run('shutdown', '-r', '+1', 'Preparação RobotVASF SER concluída')


def install_lite(user, assets, directory, cog, audio='hdmi', system_root=Path('/')):
    inspect(user, 'lite', audio)
    if os.geteuid() != 0:
        raise ValueError('Instalação Lite requer sudo')
    account = pwd.getpwnam(user)
    directory = directory.resolve()
    if not directory.is_relative_to(Path(account.pw_dir).resolve()):
        raise ValueError('A instalação de desenvolvimento deve ficar no diretório do usuário')
    if not all(re.fullmatch(r'[A-Za-z0-9_./-]+', value) for value in (user, str(directory), str(cog))):
        raise ValueError('Usuário/caminho contém caracteres não suportados pela unidade Lite')
    values = {'@USER@': user, '@UID@': str(account.pw_uid), '@DIRECTORY@': str(directory), '@COG@': str(cog)}
    unit = (assets / 'kiosk.service').read_text()
    for key, value in values.items():
        unit = unit.replace(key, value.replace('%', '%%'))
    unit_path = system_root / 'etc/systemd/system/robotvasf-ser-kiosk.service'
    unit_path.parent.mkdir(parents=True, exist_ok=True)
    unit_path.write_text(unit)
    pam = system_root / 'etc/pam.d/robotvasf-ser-kiosk'
    pam.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(assets / 'kiosk.pam', pam)
    # Somente controle deste serviço; não concede daemon-reload ou edição de unidades.
    rule = '''polkit.addRule(function(action, subject) {
 if (action.id == "org.freedesktop.systemd1.manage-units" && subject.user == @USER@
     && action.lookup("unit") == "robotvasf-ser-kiosk.service"
     && ["start", "stop", "restart"].indexOf(action.lookup("verb")) >= 0) return polkit.Result.YES;
});\n'''.replace('@USER@', json.dumps(user))
    policy = system_root / 'etc/polkit-1/rules.d/60-robotvasf-ser.rules'
    policy.parent.mkdir(parents=True, exist_ok=True)
    policy.write_text(rule)
    run('systemctl', 'daemon-reload')
    run('systemctl', 'enable', 'robotvasf-ser-kiosk.service')
    run('systemctl', 'reset-failed', 'robotvasf-ser-kiosk.service')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--user', required=True)
    parser.add_argument('--os', choices=('desktop', 'lite'), default='desktop')
    parser.add_argument('--audio', choices=('hdmi', 'i2s'), default='hdmi')
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--cog', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--finish', action='store_true')
    mode.add_argument('--install-lite', action='store_true')
    args = parser.parse_args()
    try:
        if args.install_lite:
            if not args.directory or not args.cog:
                raise ValueError('Informe diretório e runtime Cog')
            install_lite(args.user, Path(__file__).parent.parent / 'os-lite', args.directory, args.cog, args.audio)
        elif args.finish:
            finish(args.user, args.os, args.audio)
        elif args.apply:
            apply(args.user, args.os, args.audio)
        else:
            print(json.dumps(inspect(args.user, args.os, args.audio), indent=2))
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        raise SystemExit(f'Preparação SER interrompida: {error}') from None
