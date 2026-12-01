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
