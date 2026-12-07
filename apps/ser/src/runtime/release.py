import json
from pathlib import Path

_metadata = Path(__file__).resolve().parents[2] / 'release.json'
_version = json.loads(_metadata.read_text())['version'] if _metadata.is_file() else 'development'

def application_version():
    # Capturada no início do processo, antes de qualquer troca do link current.
    return _version
