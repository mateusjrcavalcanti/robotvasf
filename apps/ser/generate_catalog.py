"""Gera os catálogos Python do SER a partir dos catálogos compartilhados."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / 'shared/modules/catalog.json'
OUTPUT = Path(__file__).resolve().parent / 'src/runtime/modules/generated_catalog.py'
VISION_SOURCE = ROOT / 'shared/vision/catalog.json'
VISION_OUTPUT = Path(__file__).resolve().parent / 'src/runtime/vision/generated_catalog.py'


def render():
    data = json.loads(SOURCE.read_text())
    bits = data['capabilityBits']
    types = data['types']
    catalog = tuple((item['firstAddress'], item['lastAddress'], item['name'],
                     tuple(item['capabilities'])) for item in types)
    type_ids = {item['key']: item['typeId'] for item in types}
    infrared_channels = {item['key']: item['infraredChannels'] for item in types}
    return ('# Gerado por apps/ser/generate_catalog.py; edite shared/modules/catalog.json.\n'
            f'SPI_PROTOCOL_VERSION = {data["spiProtocolVersion"]}\n'
            f'CAPABILITY_BITS = {bits!r}\n'
            f'TYPE_IDS = {type_ids!r}\n'
            f'INFRARED_CHANNELS = {infrared_channels!r}\n'
            f'CATALOG = {catalog!r}\n')


def render_vision():
    data = json.loads(VISION_SOURCE.read_text())
    modes = tuple(item['id'] for item in data['modes'])
    mode_capabilities = {item['id']: item['capability'] for item in data['modes']}
    mode_models = {item['id']: item['model'] for item in data['modes']}
    selection_modes = tuple(item['id'] for item in data['selectionModes'])
    coco_classes = tuple((item['id'], item['en'], item['pt']) for item in data['cocoClasses'])
    coco_keypoints = tuple((item['id'], item['key'], item['pt']) for item in data['cocoKeypoints'])
    voc_classes = tuple((item['id'], item['en'], item['pt']) for item in data['vocClasses'])
    return ('# Gerado por apps/ser/generate_catalog.py; edite shared/vision/catalog.json.\n'
            f'VISION_CATALOG_VERSION = {data["version"]!r}\n'
            f'MODELS_DIR = {data["modelsDir"]!r}\n'
            f'FALLBACK_MODELS_DIR = {data["fallbackModelsDir"]!r}\n'
            f'VISION_MODES = {modes!r}\n'
            f'MODE_CAPABILITIES = {mode_capabilities!r}\n'
            f'MODE_MODELS = {mode_models!r}\n'
            f'SELECTION_MODES = {selection_modes!r}\n'
            f'COCO_CLASSES = {coco_classes!r}\n'
            f'COCO_KEYPOINTS = {coco_keypoints!r}\n'
            f'VOC_CLASSES = {voc_classes!r}\n')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    targets = ((OUTPUT, render()), (VISION_OUTPUT, render_vision()))
    for output, content in targets:
        if args.check:
            if not output.exists() or output.read_text() != content:
                raise SystemExit(f'Catálogo gerado desatualizado: {output}')
        else:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(content)


if __name__ == '__main__':
    main()
