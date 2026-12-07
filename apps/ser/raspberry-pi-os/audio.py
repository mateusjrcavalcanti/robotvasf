"""Instalação I²S do Zero 2 W com validação contra o DTB do SO."""
from pathlib import Path
import shutil
import subprocess
import tempfile

BEGIN = '# BEGIN ROBOTVASF SER AUDIO\n'
END = '# END ROBOTVASF SER AUDIO\n'


def boot_configuration(original, enabled):
    if BEGIN in original:
        before, rest = original.split(BEGIN, 1)
        if END not in rest:
            raise ValueError('Bloco de áudio SER incompleto no config.txt')
        original = before + rest.split(END, 1)[1]
    if not enabled:
        return original
    return original.rstrip() + '\n\n' + BEGIN + '[all]\ninclude robotvasf-ser-audio.txt\n' + END


def configure(mode, backup, boot=Path('/boot/firmware'), alsa=Path('/etc/alsa/conf.d'), assets=None):
    if mode not in ('hdmi', 'i2s'):
        raise ValueError('Áudio deve ser hdmi ou i2s')
    config = boot / 'config.txt'
    original = config.read_text()
    include = boot / 'robotvasf-ser-audio.txt'
    aliases = alsa / '99-robotvasf-ser.conf'
    for path in (include, aliases, boot / 'overlays/robotvasf-audio.dtbo'):
        if path.exists():
            shutil.copy2(path, backup / path.name)
    if mode == 'i2s':
        base = boot / 'bcm2710-rpi-zero-2-w.dtb'
        if not base.is_file():
            raise ValueError('DTB do Zero 2 W ausente: áudio I²S não foi aplicado')
        for driver in ('snd-soc-bcm2835-i2s', 'snd-soc-max98357a', 'snd-soc-ics43432', 'snd-soc-simple-card'):
            subprocess.run(['modinfo', driver], check=True, stdout=subprocess.DEVNULL)
        assets = assets or Path(__file__).parent / 'audio'
        with tempfile.TemporaryDirectory(prefix='robotvasf-ser-audio-') as temporary:
            dtbo = Path(temporary) / 'audio.dtbo'
            subprocess.run(['dtc', '-@', '-I', 'dts', '-O', 'dtb', '-o', str(dtbo), str(assets / 'overlay.dts')], check=True)
            subprocess.run(['fdtoverlay', '-i', str(base), '-o', str(Path(temporary) / 'validated.dtb'), str(dtbo)], check=True)
            shutil.copy2(dtbo, boot / 'overlays/robotvasf-audio.dtbo')
        alsa.mkdir(parents=True, exist_ok=True)
        shutil.copy2(assets / 'alsa.conf', aliases)
        include.write_text('dtoverlay=robotvasf-audio\n')
    else:
        include.unlink(missing_ok=True)
        aliases.unlink(missing_ok=True)
    updated = boot_configuration(original, mode == 'i2s')
    config.write_text(updated)
    return updated != original

USER_BEGIN = '# BEGIN ROBOTVASF SER SOFTWARE VOLUME\n'
USER_END = '# END ROBOTVASF SER SOFTWARE VOLUME\n'


def user_configuration(original, mode, configuration):
    """Override only SER PCM names, preserving the user's other ALSA devices."""
    if mode not in ('i2s', 'hdmi'):
        raise ValueError('Áudio deve ser hdmi ou i2s')
    if USER_BEGIN in original:
        before, rest = original.split(USER_BEGIN, 1)
        if USER_END not in rest:
            raise ValueError('Bloco de volume SER incompleto no .asoundrc')
        original = before + rest.split(USER_END, 1)[1]
    if mode == 'hdmi':
        return original
    return original + USER_BEGIN + configuration.rstrip() + '\n' + USER_END


def configure_user(mode, home=None, assets=None):
    home = Path.home() if home is None else Path(home)
    assets = Path(__file__).parent / 'audio' if assets is None else Path(assets)
    path = home / '.asoundrc'
    original = path.read_text() if path.exists() else ''
    configuration = (assets / 'alsa.conf').read_text() if mode == 'i2s' else ''
    updated = user_configuration(original, mode, configuration)
    if updated != original:
        backup = home / '.asoundrc.robotvasf-backup'
        if path.exists() and not backup.exists():
            shutil.copy2(path, backup)
        temporary = home / '.asoundrc.robotvasf-tmp'
        temporary.write_text(updated)
        temporary.replace(path)
