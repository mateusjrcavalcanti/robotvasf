"""Conservative I2C clock for BNO055 clock stretching on BCM2835."""
from pathlib import Path
import argparse
import shutil

SETTING = 'dtparam=i2c_arm_baudrate=10000'


def configuration(content):
    # Last global setting also overrides earlier board-specific baud rates.
    lines = content.rstrip().splitlines()
    if lines[-3:] == ['[all]', '# SER: BNO055 clock stretching', SETTING]:
        return content
    return content.rstrip() + '\n\n[all]\n# SER: BNO055 clock stretching\n' + SETTING + '\n'


def configure(boot=Path('/boot/firmware')):
    path = boot / 'config.txt'
    original = path.read_text()
    updated = configuration(original)
    if updated == original:
        return False
    backup = boot / 'config.txt.ser-i2c.bak'
    if not backup.exists():
        shutil.copy2(path, backup)
    path.write_text(updated)
    return True


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--boot', type=Path, default=Path('/boot/firmware'))
    args = parser.parse_args()
    print('I2C configurado em 10 kHz; reinicie o Pi.' if configure(args.boot) else 'I2C já configurado em 10 kHz.')
