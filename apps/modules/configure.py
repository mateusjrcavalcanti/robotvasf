"""Valida a lista de módulos lógicos usada no build do ESP32."""
import argparse
import json
import re
from pathlib import Path

CATALOG = json.loads((Path(__file__).resolve().parents[2] / 'shared/modules/catalog.json').read_text())
TYPES = {item['key']: item for item in CATALOG['types']}
MAX_MODULES = sum(item['maxPerBoard'] for item in TYPES.values())


def validate(layout: str) -> str:
    if not layout or not re.fullmatch(r'[a-z_]+:[0-9]+(?:,[a-z_]+:[0-9]+)*', layout):
        raise ValueError('Use tipo:endereço, separados por vírgula, sem espaços')
    entries = layout.split(',')
    if len(entries) > MAX_MODULES:
        raise ValueError(f'Um ESP32 aceita até {MAX_MODULES} módulos lógicos')
    counts = {}
    addresses = set()
    for entry in entries:
        kind, raw = entry.split(':')
        definition = TYPES.get(kind)
        if not definition or not definition['firstAddress'] <= int(raw) <= definition['lastAddress']:
            raise ValueError(f'Tipo/endereço inválido: {entry}')
        address = int(raw)
        if address in addresses:
            raise ValueError('Endereço repetido na mesma placa')
        counts[kind] = counts.get(kind, 0) + 1
        if counts[kind] > definition['maxPerBoard']:
            raise ValueError(f'Recursos {kind} excedem os periféricos da placa')
        addresses.add(address)
    return layout


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('layout')
    args = parser.parse_args()
    try:
        print(f'CONFIG_ROBOTVASF_MODULE_LAYOUT="{validate(args.layout)}"')
    except ValueError as error:
        parser.error(str(error))
