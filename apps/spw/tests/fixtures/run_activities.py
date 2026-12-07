"""Exercise compiled starter programs using simulated devices only."""
import base64
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import wave
from unittest.mock import Mock

from adapters.simulated.modules import SimulatedModules
from adapters.simulated.imu import SimulatedImu
from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from runtime import context
from runtime.assets import AssetStore
from runtime.executor import Executor
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay
from runtime.program import Program


def until(predicate, seconds=4):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.02)
    raise AssertionError('Timed out waiting for activity state')


class Modules(SimulatedModules):
    def __init__(self):
        super().__init__(step_interval=.0001)
        self.movements = []
        self.angles = []
        self.starts = []
        self.stops = 0

    def move_steps(self, address, value, **kwargs):
        self.movements.append(value)
        return super().move_steps(address, value, **kwargs)

    def start_motion(self,address,**kwargs):
        command=super().start_motion(address,**kwargs)
        self.starts.append({'address':address,**kwargs,'command':command})
        return command

    def stop_stepper(self,address):
        if self.readings(address)['stepper_running']: self.stops+=1
        return super().stop_stepper(address)

    def position_servo(self, address, value):
        self.angles.append(value)
        return super().position_servo(address, value)


class Display(WebDisplay):
    def __init__(self):
        super().__init__()
        self.writes = []

    def show_text(self, text, block_id=None, position="center"):
        self.writes.append(text)
        return super().show_text(text, block_id, position)


def run_activity(activity):
    source = activity['program']
    if source.get('module_resources'):
        source['module_bindings'] = {
            item['id']: {'address': (8 if 'esquerdo' in item['name'].lower() else 9) if item['kind'] == 'infravermelho'
                        else {'ambiental': 3, 'motor_de_passo': 16, 'servomotor': 32}[item['kind']], 'channel': 0}
            for item in source['module_resources']}

    modules, imu, audio, camera = Modules(), SimulatedImu(), SimulatedAudio(), SimulatedCamera('imx500')
    modules.configure(8, {'infrared': [False]})
    modules.configure(9, {'infrared': [False]})
    audio.play_file = Mock(wraps=audio.play_file)
    display = Display()
    context.configure(modules, display, NativeDevices(imu, audio, camera))
    with tempfile.TemporaryDirectory() as directory:
        assets = AssetStore(directory)
        wav = io.BytesIO()
        with wave.open(wav, 'wb') as output:
            output.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
            output.writeframes(b'\0' * 1600)
        # Media lifecycle is injected as Qt confirmations; no decoder or speaker is used.
        content = {'example.wav': wav.getvalue(), 'example.png': base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII='), 'example.mp4': b'fixture-video'}
        source['assets'] = []
        for name, data in content.items():
            digest = hashlib.sha256(data).hexdigest()
            path = assets.path(digest, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            source['assets'].append({'name': name, 'sha256': digest})
        if activity['kind'] in ('vision', 'modules', 'recorder'):
            source['events'].append({'event': 'timer', 'seconds': 15 if activity['kind'] in ('modules', 'recorder') else 1.3, 'body': [{'operation': 'system.stop'}]})
        executor = Executor(display, modules, assets)
        program_id = executor.upload(Program.model_validate(source))
        errors = []
        def run():
            try:
                executor.start(program_id)
            except Exception as error:
                errors.append(str(error))
        worker = threading.Thread(target=run, daemon=True)
        worker.start()
        try:
            if activity['kind'] == 'modules':
                until(lambda: executor.variable('pronto') is True)
                until(lambda: audio.play_file.call_count >= 2)
                assert display.snapshot()['media']['kind'] == 'image'
                assert executor._resource_events.get(('speaker', 0, 'completed'), 0) == 0
                assert modules.angles == [90], modules.angles
                labels = ('Temperatura: ', 'Umidade: ', 'Luz: ', 'Roll: ', 'Aceleração X: ', 'Giro Z: ')
                until(lambda: all(any(text.startswith(label) for text in display.writes) for label in labels))
                baseline = {label: sum(text.startswith(label) for text in display.writes) for label in labels}
                assert set(baseline.values()) == {1}, baseline
                modules.configure(8, {'infrared': [True]})
                until(lambda: executor.variable('posicao_servo') == 150)
                until(lambda: len(modules.starts) == 1 and modules.readings(16)['step_position'] < -5)
                assert modules.starts[0]['mode']=='continuous' and modules.starts[0]['value']==-1, modules.starts
                left_position=modules.readings(16)['step_position']
                time.sleep(1.1)  # Longer than the lease: the executor renews, not the blocks.
                assert modules.readings(16)['stepper_running']
                assert modules.readings(16)['step_position'] < left_position
                assert len(modules.starts)==1 and not modules.movements, modules.starts
                modules.configure(8, {'infrared': [False]})
                modules.configure(9, {'infrared': [True]})
                until(lambda: executor.variable('posicao_servo') == 30)
                until(lambda: len(modules.starts)==2)
                assert modules.starts[-1]['value']==1 and modules.starts[-1]['mode']=='continuous',modules.starts
                right_position=modules.readings(16)['step_position']
                until(lambda: modules.readings(16)['step_position'] > right_position+5)
                time.sleep(.2)
                assert len(modules.starts)==2 and modules.stops==1, (modules.starts,modules.stops)
                modules.configure(8, {'infrared': [True]})
                until(lambda: executor.variable('sentido_motor') == 0)
                until(lambda: executor.variable('posicao_servo') == 90)
                until(lambda: not modules.readings(16)['stepper_running'])
                stopped_count = len(modules.starts)
                time.sleep(.2)
                assert len(modules.starts) == stopped_count
                modules.configure(8, {'infrared': [False]})
                modules.configure(9, {'infrared': [False]})
                until(lambda: executor.variable('lado') == 'Nenhum')
                until(lambda: executor.variable('posicao_servo') == 90)
                time.sleep(.2)
                assert len(modules.starts) == stopped_count
                # Also verify centering directly after a one-sided detection.
                modules.configure(9, {'infrared': [True]})
                until(lambda: executor.variable('posicao_servo') == 30)
                modules.configure(9, {'infrared': [False]})
                until(lambda: executor.variable('lado') == 'Nenhum')
                until(lambda: executor.variable('posicao_servo') == 90)
                until(lambda: not modules.readings(16)['stepper_running'])
                assert modules.angles == [90, 150, 30, 90, 30, 90], modules.angles
                assert len(modules.starts)==3, modules.starts
                assert 'Motor: girando' in display.writes and 'Motor: parado' in display.writes,display.writes
                until(lambda: any(item['text']=='Motor: parado' for item in display.snapshot()['texts']))
                slots=[item for item in display.snapshot()['texts'] if item['text'].startswith('Motor: ')]
                assert len(slots)==1 and slots[0]['text']=='Motor: parado',slots
                # No repeated redraws while measurements stay constant.
                assert {label: sum(text.startswith(label) for text in display.writes) for label in labels} == baseline
                modules.configure(3, {'temperature_c': 23.6})
                time.sleep(1.1)
                assert sum(text.startswith('Temperatura: ') for text in display.writes) == 1
                modules.configure(3, {'temperature_c': 24.5})
                imu.configure({'gyroscope_deg_s': [0, 0, 10]})
                until(lambda: 'Temperatura: 24.5 °C' in display.writes and 'Giro Z: 10 °/s' in display.writes)
                for label in ('Umidade: ', 'Luz: ', 'Roll: ', 'Aceleração X: '):
                    assert sum(text.startswith(label) for text in display.writes) == 1, display.writes
                modules.configure(8, {'infrared': [True]})
                until(lambda: modules.readings(16)['stepper_running'] and executor.variable('posicao_servo')==150)
                executor.stop()
            elif activity['kind'] == 'recorder':
                until(lambda: executor.variable('ocupado') is False)
                # Playback before recording gives guidance, without opening a file.
                modules.configure(9, {'infrared': [True]})
                until(lambda: any('Grave primeiro' in text for text in display.writes))
                assert audio.play_file.call_count == 0
                modules.configure(9, {'infrared': [False]})
                time.sleep(.2)
                modules.configure(8, {'infrared': [True]})
                until(lambda: executor.variable('ocupado') is True)
                # A second sensor is ignored while recording.
                modules.configure(9, {'infrared': [True]})
                time.sleep(.6)
                assert audio.play_file.call_count == 0
                assert executor.variable('gravado') is False
                modules.configure(8, {'infrared': [False]})
                until(lambda: executor.variable('gravado') is True)
                until(lambda: executor.variable('ocupado') is False)
                recording = executor.recording
                assert recording is not None and recording.is_file()
                modules.configure(8, {'infrared': [False]})
                modules.configure(9, {'infrared': [False]})
                time.sleep(.2)
                modules.configure(9, {'infrared': [True]})
                until(lambda: audio.play_file.call_count == 1)
                modules.configure(9, {'infrared': [False]})
                time.sleep(.15)
                modules.configure(9, {'infrared': [True]})
                time.sleep(.15)
                assert audio.play_file.call_count == 1
                until(lambda: executor.variable('ocupado') is False)
                assert audio.last_played == str(recording)
                texts = display.snapshot()['texts']
                assert len(texts) == 1 and texts[0]['text'] == 'Use o IR esquerdo para gravar novamente.', texts
                # Holding a sensor does not retrigger playback.
                time.sleep(.2)
                assert audio.play_file.call_count == 1
                modules.configure(9, {'infrared': [False]})
                time.sleep(.2)
                modules.configure(9, {'infrared': [True]})
                until(lambda: audio.play_file.call_count == 2)
                until(lambda: executor.variable('ocupado') is False)
                executor.stop()
            elif activity['kind'] == 'media':
                confirmed = set()
                deadline = time.monotonic() + 8
                while worker.is_alive() and time.monotonic() < deadline:
                    media = display.snapshot().get('media')
                    if media:
                        key = media['revision']
                        if media['kind'] == 'image':
                            executor.media_state(key, 'image', 'completed')
                        elif key not in confirmed:
                            executor.media_state(key, 'video', 'started')
                            executor.media_state(key, 'video', 'completed')
                            confirmed.add(key)
                    time.sleep(.02)
                assert len(confirmed) == 1, confirmed
            worker.join(15)
            assert not worker.is_alive(), activity['name']
            assert not errors, (activity["name"], errors)
            assert executor.status()['status'] in ('completed', 'cancelled'), executor.status()
            assert executor.status()['error'] is None, executor.status()
            if activity['kind'] == 'recorder':
                assert not recording.exists() and not recording.parent.exists()
                assert executor.recording is None
            if activity['kind']=='modules':
                assert not modules.readings(16)['stepper_running'] and not modules.readings(16)['stepper_energized']
        finally:
            executor.stop()
            worker.join(2)
    return activity['name']


print(json.dumps([run_activity(activity) for activity in json.load(sys.stdin)], ensure_ascii=False))
