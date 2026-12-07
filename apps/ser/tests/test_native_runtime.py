import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import wave
import struct
import sys

from configuration import create_services
from runtime.context import configure
from runtime.executor import Executor, Program
from runtime.assets import AssetStore
from runtime.metrics import SystemMetrics


class NativeRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        with patch.dict(os.environ, {'ROBOTVASF_SER_MODE': 'simulation'}):
            self.services = create_services()
        configure(self.services.modules, self.services.display, self.services.native)
        self.executor = Executor(self.services.display, self.services.modules,
                                 AssetStore(Path(self.directory.name) / 'assets'))

    def test_native_values_recording_file_and_peak_reach_program(self):
        program = Program.model_validate({'version': 1, 'operations': [
            {'operation': 'audio.capture', 'seconds': .01},
            {'operation': 'display.show_text', 'text': {'operation': 'native.read', 'sensor': 'microphone_peak'}},
        ]})
        paths = []
        capture = self.services.native.audio.capture
        def inspect_capture(seconds, cancel, target):
            result = capture(seconds, cancel, target)
            paths.append(target)
            with wave.open(str(target), 'rb') as recording:
                self.assertEqual(recording.getnframes(), 480)
                self.assertEqual(recording.getframerate(), 48000)
                self.assertEqual(recording.getnchannels(), 2)
                self.assertEqual(recording.getsampwidth(), 4)
            return result
        with patch.object(self.services.native.audio, 'capture', side_effect=inspect_capture):
            self.executor.start(self.executor.upload(program))
        self.assertEqual(self.services.display.text, '1800')
        self.assertIsNone(self.executor.recording)
        self.assertFalse(paths[0].exists())
        self.assertFalse(paths[0].parent.exists())
        from runtime.program import NativeReading
        self.assertEqual(self.executor.value(NativeReading(operation='native.read', sensor='acceleration_m_s2', axis=2)), 9.81)

    def test_stop_interrupts_capture_and_does_not_publish_partial_file(self):
        program = Program.model_validate({'version': 1, 'operations': [{'operation': 'audio.capture', 'seconds': 30}]})
        identifier = self.executor.upload(program)
        failures = []
        def run():
            try:
                self.executor.start(identifier)
            except ValueError as error:
                failures.append(str(error))
        thread = threading.Thread(target=run)
        thread.start()
        deadline = time.monotonic() + 1
        while self.executor.status()['status'] != 'running' and time.monotonic() < deadline:
            time.sleep(.001)
        self.executor.stop()
        thread.join(1)
        self.assertFalse(thread.is_alive())
        self.assertIsNone(self.executor.recording)
        self.assertEqual(self.executor.status()['status'], 'cancelled')

    def test_recording_replays_latest_capture_and_is_unavailable_next_run(self):
        program = Program.model_validate({'version': 1, 'operations': [
            {'operation': 'audio.capture', 'seconds': .01},
            {'operation': 'audio.play_recording'},
            {'operation': 'audio.capture', 'seconds': .02},
            {'operation': 'audio.play_recording'},
        ]})
        durations = []
        paths = []
        play = self.services.native.audio.play_file
        def inspect_play(path, cancel):
            paths.append(path)
            with wave.open(str(path), 'rb') as source:
                durations.append(source.getnframes() / source.getframerate())
            return play(path, cancel)
        with patch.object(self.services.native.audio, 'play_file', side_effect=inspect_play):
            self.executor.start(self.executor.upload(program))
        self.assertEqual(durations, [.01, .02])
        self.assertTrue(all(not path.exists() for path in paths))
        self.assertEqual(self.executor.assets.list(), [])
        replay = Program.model_validate({'version': 1, 'operations': [{'operation': 'audio.play_recording'}]})
        with self.assertRaisesRegex(ValueError, 'Grave um áudio nesta execução'):
            self.executor.start(self.executor.upload(replay))

    def test_recording_is_deleted_on_stop_and_failure(self):
        for action in ({'operation': 'system.stop'}, {'operation': 'audio.play', 'file': 'missing.wav'}):
            program = Program.model_validate({'version': 1, 'operations': [
                {'operation': 'audio.capture', 'seconds': .01}, action,
            ]})
            paths = []
            capture = self.services.native.audio.capture
            def inspect_capture(seconds, cancel, target):
                paths.append(target)
                return capture(seconds, cancel, target)
            with patch.object(self.services.native.audio, 'capture', side_effect=inspect_capture):
                try:
                    self.executor.start(self.executor.upload(program))
                except ValueError:
                    self.assertEqual(action['operation'], 'audio.play')
            self.assertFalse(paths[0].exists())
            self.assertFalse(paths[0].parent.exists())
            self.assertIsNone(self.executor.recording)

    def test_presence_capture_stops_with_program_and_deletes_partial_audio(self):
        paths = []
        capture = self.services.native.audio.capture
        entered = threading.Event()
        def inspect_capture(seconds, cancel, target, **kwargs):
            paths.append(target)
            entered.set()
            return capture(seconds, cancel, target, **kwargs)
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'start', 'body': [{'operation': 'audio.capture_while', 'condition': True}]},
        ]})
        failures = []
        def run():
            try:
                self.executor.start(self.executor.upload(program))
            except ValueError as error:
                failures.append(error)
        with patch.object(self.services.native.audio, 'capture', side_effect=inspect_capture):
            worker = threading.Thread(target=run)
            worker.start()
            self.assertTrue(entered.wait(1))
            self.executor.stop()
            worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertEqual(failures, [])
        self.assertIsNone(self.executor.recording)
        self.assertFalse(paths[0].parent.exists())
        self.assertEqual(self.executor.status()['status'], 'cancelled')

    def test_alsa_presence_capture_uses_graceful_finish_without_duration(self):
        from adapters.raspberry_pi.alsa_audio import AlsaAudio
        adapter = AlsaAudio()
        finish = threading.Event()
        def record(arguments, cancel, timeout, **kwargs):
            self.assertNotIn('-s', arguments)
            self.assertIsNone(timeout)
            self.assertIs(kwargs['finish'], finish)
            with wave.open(arguments[-1], 'wb') as output:
                output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
                output.writeframes(struct.pack('<ii', 65536, 0) * 480)
        with patch.object(adapter, '_run', side_effect=record):
            result = adapter.capture(None, filename=Path(self.directory.name) / 'presence.wav', finish=finish)
        self.assertEqual(result['seconds'], .01)
        self.assertEqual(result['samples'], 480)

    def test_system_metrics_use_deltas_and_report_unavailable_temperature(self):
        root = Path(self.directory.name)
        (root / 'stat').write_text('cpu 10 0 10 80 0 0 0 0\n')
        (root / 'meminfo').write_text('MemTotal: 1000 kB\nMemAvailable: 250 kB\n')
        (root / 'uptime').write_text('123.4 1\n')
        metrics = SystemMetrics(root, root / 'unavailable', sample_interval=0)
        self.assertIsNone(metrics.read()['cpu'])
        (root / 'stat').write_text('cpu 20 0 20 100 0 0 0 0\n')
        sample = metrics.read()
        self.assertEqual(sample['cpu'], 50)
        self.assertEqual(sample['memory'], 75)
        self.assertEqual(sample['uptime_seconds'], 123)
        self.assertIsNone(sample['temperature'])

    def test_simulated_imu_values_and_faults_use_same_native_library(self):
        from runtime.native.imu import get_value
        with self.assertRaisesRegex(ValueError, 'Leitura IMU inválida'):
            get_value('heading_deg')
        self.services.native.imu.configure({'roll_deg': 90, 'gyroscope_deg_s': [1, 2, 3]})
        self.assertEqual(get_value('roll_deg'), 90)
        self.assertEqual(get_value('gyroscope_deg_s', 2), 3)
        self.services.native.imu.configure({'fault': True})
        with self.assertRaises(OSError):
            get_value('roll_deg')
        self.services.native.imu.configure({'fault': False})
        self.assertEqual(get_value('roll_deg'), 90)

    def test_physical_alsa_uses_distinct_capture_and_playback_and_normalized_peak(self):
        from adapters.raspberry_pi.alsa_audio import AlsaAudio
        with patch.dict(os.environ, {'ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE': 'ser_playback',
                                     'ROBOTVASF_SER_ALSA_CAPTURE_DEVICE': 'ser_capture'}):
            audio = AlsaAudio()
        calls = []
        def run(arguments, cancel=None, timeout=35):
            calls.append(arguments)
            if arguments[0] == 'arecord':
                with wave.open(arguments[-1], 'wb') as output:
                    output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
                    output.writeframes(struct.pack('<ii', -1800 * 65536, 0) * 4)
        with patch.object(audio, '_run', side_effect=run):
            result = audio.capture(.01)
            self.assertEqual(result['peak'], 1800)
            self.assertEqual(result['samples'], 4)
            filename = Path(self.directory.name) / 'tone.wav'
            with wave.open(str(filename), 'wb') as output:
                output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
                output.writeframes(bytes(8))
            audio.play_file(filename)
        self.assertEqual(calls[0][calls[0].index('-D') + 1], 'ser_capture')
        self.assertEqual(calls[1][calls[1].index('-D') + 1], 'ser_playback')

    def test_mono_i2s_capture_plays_in_both_channels_and_preserves_stereo(self):
        from adapters.raspberry_pi.alsa_audio import AlsaAudio
        adapter = AlsaAudio()
        level = 1800 * 65536
        for frame, expected in [((level, 0), (level, level)), ((0, -level), (-level, -level)),
                                ((level, -level), (level, -level)), ((0, 0), (0, 0))]:
            with self.subTest(frame=frame):
                target = Path(self.directory.name) / 'channels.wav'
                def record(arguments, *args, **kwargs):
                    with wave.open(arguments[-1], 'wb') as output:
                        output.setparams((2, 4, 48000, 0, 'NONE', 'not compressed'))
                        output.writeframes(struct.pack('<ii', *frame) * 4)
                with patch.object(adapter, '_run', side_effect=record):
                    metadata = adapter.capture(.01, filename=target)
                with wave.open(str(target), 'rb') as recording:
                    self.assertEqual(list(struct.iter_unpack('<ii', recording.readframes(4))), [expected] * 4)
                self.assertEqual(metadata['samples'], 4)
                self.assertEqual(metadata['peak'], max(abs(value) for value in frame) // 65536)
                self.assertFalse(target.with_suffix('.stereo.wav').exists())

    def test_physical_audio_cancellation_terminates_subprocess(self):
        from adapters.raspberry_pi.alsa_audio import AlsaAudio
        stop = threading.Event()
        stop.set()
        with self.assertRaisesRegex(ValueError, 'interrompido'):
            AlsaAudio()._run([sys.executable, '-c', 'import time; time.sleep(30)'], stop)

    def test_program_allows_capture_and_playback_concurrently(self):
        barrier = threading.Barrier(2)
        class Audio:
            def play_tone(self, cancel=None):
                barrier.wait(1)
            def capture(self, seconds, cancel, filename):
                barrier.wait(1)
                return {'samples': 480, 'peak': 1800}
        self.services.native.audio = Audio()
        program = Program.model_validate({'version': 1, 'events': [
            {'event': 'start', 'body': [{'operation': 'audio.capture', 'seconds': .01}]},
            {'event': 'start', 'body': [{'operation': 'audio.tone'}]},
        ]})
        self.executor.start(self.executor.upload(program))
        self.assertEqual(self.executor.status()['status'], 'completed')
