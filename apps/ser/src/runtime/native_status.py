"""Read-only native health: distinguish observable failures from physical presence."""
from pathlib import Path


def display_status(simulation=False, root=Path('/sys/class/drm')):
    if simulation:
        return {'available': True, 'detail': 'Tela simulada.'}
    states = []
    for path in root.glob('card*-*/status'):
        try:
            value = path.read_text().strip()
            if value in ('connected', 'disconnected'):
                states.append(value)
        except OSError:
            pass
    if 'connected' in states:
        return {'available': True, 'detail': 'Conector de vídeo detectado pelo DRM; não comprova a imagem física do painel.'}
    if states:
        return {'available': False, 'detail': 'Nenhum conector de vídeo ativo foi detectado pelo DRM.'}
    return {'available': None, 'detail': 'Este driver não informa a presença física da tela.'}


def build_native_status(orientation=None, orientation_error=None, vision=None, audio=None, display=None):
    vision = vision if isinstance(vision, dict) else {}
    audio = audio if isinstance(audio, dict) else {}
    def audio_status(key, label):
        state = audio.get(key, {})
        available = state.get('available') if isinstance(state, dict) else None
        return {'available': available, 'detail':
            f'Interface ALSA de {label} disponível. A presença física do componente I²S não pode ser confirmada automaticamente.'
            if available is True else f'Interface ALSA de {label} indisponível.' if available is False else 'Não foi possível verificar a interface ALSA.'}
    return {
        'imu': {'available': isinstance(orientation, dict) and 'roll_deg' in orientation,
                'detail': orientation_error or ('IMU respondeu à leitura.' if isinstance(orientation, dict) and 'roll_deg' in orientation else 'IMU não respondeu à leitura.')},
        'camera': {'available': vision.get('available'), 'detail': vision.get('error') or ('Câmera detectada pelo driver.' if vision.get('available') else 'Câmera não detectada ou indisponível no driver.')},
        'microphone': audio_status('capture', 'captura'),
        'speaker': audio_status('playback', 'reprodução'),
        'display': display or {'available': None, 'detail': 'Presença física da tela não verificada.'},
    }
