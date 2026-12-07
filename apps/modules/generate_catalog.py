"""Gera o cabeçalho C do firmware a partir do catálogo compartilhado."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'shared/modules/catalog.json'
OUTPUT = Path(__file__).resolve().parent / 'main/modules/generated_catalog.h'


def render():
    data = json.loads(SOURCE.read_text())
    bits = data['capabilityBits']
    types = data['types']
    type_ids = {item['key']: item['typeId'] for item in types}
    c = ['/* Gerado por apps/modules/generate_catalog.py; edite shared/modules/catalog.json. */', '#pragma once',
         f'#define ROBOTVASF_SPI_VERSION {data["spiProtocolVersion"]}',
         f'#define ROBOTVASF_MAX_LOGICAL_MODULES {sum(item["maxPerBoard"] for item in types)}',
         f'#define ROBOTVASF_INFRARED_TYPE_ID {type_ids["infravermelho"]}']
    for key, bit in bits.items():
        c.append(f'#define ROBOTVASF_CAP_{key.upper()} {bit}')
    rows = []
    for item in types:
        mask = sum(bits[capability] for capability in item['capabilities'])
        rows.append(f'    {{{item["typeId"]}, {item["firstAddress"]}, {item["lastAddress"]}, '
                    f'{mask}, {item["infraredChannels"]}, "{item["key"]}", {item["maxPerBoard"]}}}')
    c.append('#define ROBOTVASF_CATALOG_ROWS \\')
    c.append(', \\\n'.join(rows))
    return '\n'.join(c) + '\n'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    content = render()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text() != content:
            raise SystemExit(f'Catálogo gerado desatualizado: {OUTPUT}')
    else:
        OUTPUT.write_text(content)


if __name__ == '__main__':
    main()
