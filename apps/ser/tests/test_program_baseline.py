"""Comportamentos de referência da IR v1 antes de separar o interpretador."""

import unittest
import tempfile
from unittest.mock import Mock

from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from adapters.simulated.imu import SimulatedImu
from adapters.simulated.modules import SimulatedModules
from runtime import context
from runtime.assets import AssetStore
from runtime.executor import Executor
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay
from runtime.program import Program
from transports.session import SerSession


class ProgramBaselineTests(unittest.TestCase):
    def test_looped_audio_repeats_until_audio_stop_without_completion(self):
        import hashlib
        import threading
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as directory:
            assets = AssetStore(directory)
            digest = hashlib.sha256(b"wav fixture").hexdigest()
            path = assets.path(digest, "music.wav")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"wav fixture")
            repeated = threading.Event()
            calls = []
            def play_file(path, cancel):
                calls.append(path)
                if len(calls) >= 2:
                    repeated.set()
                cancel.wait(.01)
            audio = Mock()
            audio.play_file.side_effect = play_file
            context.configure(None, WebDisplay(), NativeDevices(SimulatedImu(), audio, SimulatedCamera("imx500")))
            executor = Executor(WebDisplay(), asset_store=assets)
            program = Program.model_validate({"version": 1, "assets": [{"name": "music.wav", "sha256": digest}], "events": [
                {"event": "start", "body": [{"operation": "audio.play", "file": "music.wav", "loop": True}]},
                {"event": "timer", "seconds": .2, "body": [{"operation": "audio.stop"}]},
            ]})
            executor.start(executor.upload(program))
            self.assertTrue(repeated.is_set())
            self.assertEqual(executor._resource_events.get(("speaker", 0, "completed"), 0), 0)
            self.assertEqual(executor._resource_events.get(("speaker", 0, "stopped")), 1)

    def test_text_blocks_remain_visible_at_independent_positions(self):
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), SimulatedCamera("imx500")))
        executor = Executor(display)
        program = Program.model_validate({"version": 1, "operations": [
            {"operation": "display.show_camera"},
            {"operation": "display.show_text", "block_id": "first", "text": "Primeiro", "position": "top_left"},
            {"operation": "display.show_text", "block_id": "second", "text": "Segundo", "position": "bottom_right"},
        ]})
        executor.start(executor.upload(program))
        self.assertEqual(display.snapshot()["texts"], [
            {"id": "first", "text": "Primeiro", "position": "top_left"},
            {"id": "second", "text": "Segundo", "position": "bottom_right"},
        ])

    def test_camera_labels_and_display_text(self):
        camera = SimulatedCamera("imx500")
        camera.ensure_mode = Mock(wraps=camera.ensure_mode)
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "vision": {"mode": "objects"},
            "operations": [
                {"operation": "display.show_camera", "overlay": True},
                {"operation": "display.show_text", "text": {
                    "operation": "vision.object.list", "min_confidence": 80,
                }},
            ],
        })
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "pessoa")
        self.assertTrue(any(call.args[0] == "objects" for call in camera.ensure_mode.call_args_list))
        self.assertIsNone(camera.capabilities()["active_mode"])
        self.assertEqual(executor.status()["status"], "completed")

    def test_sensor_actuator_and_procedure_keep_their_values(self):
        modules = SimulatedModules()
        display = WebDisplay()
        context.configure(modules, display, NativeDevices(SimulatedImu(), SimulatedAudio(), SimulatedCamera("imx500")))
        executor = Executor(display, modules)
        program = Program.model_validate({
            "version": 1,
            "procedures": [{"name": "dobro", "parameters": ["n"], "returns": True,
                            "return_value": {"operation": "operator", "function": "MULTIPLY",
                                             "values": [{"operation": "variable.get", "name": "n"}, 2]}}],
            "operations": [
                {"operation": "stepper.move", "address": 16, "value": -8},
                {"operation": "servo.position", "address": 32, "value": 90},
                {"operation": "display.show_text", "text": {"operation": "operator", "function": "JOIN",
                    "values": [{"operation": "module.read", "address": 3, "sensor": "temperature_c"},
                               " / ", {"operation": "procedure.value", "name": "dobro", "arguments": [4]}]}},
            ],
        })
        executor.start(executor.upload(program))
        self.assertEqual(display.text, "23.5 / 8")
        self.assertEqual(modules.readings(16)["step_position"], -8)
        self.assertFalse(modules.readings(16)["stepper_energized"])
        self.assertEqual(modules.readings(32)["servo_degrees"], 90)

    def test_ble_session_disconnect_does_not_cancel_local_execution(self):
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), SimulatedCamera("imx500")))
        executor = Executor(display)
        session = SerSession(executor, None)
        program = Program.model_validate({"version": 1, "operations": [
            {"operation": "system.wait", "seconds": 0.08},
            {"operation": "display.show_text", "text": "concluído"},
        ]})
        program_id = executor.upload(program)
        execution_id = executor.prepare_start(program_id)
        session.disconnect()
        executor.execute_reserved(execution_id)
        self.assertEqual(executor.status()["status"], "completed")
        self.assertEqual(display.text, "concluído")

    def test_audio_capture_exposes_peak_to_next_block(self):
        audio = SimulatedAudio()
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), audio, SimulatedCamera("imx500")))
        with tempfile.TemporaryDirectory() as directory:
            executor = Executor(display, asset_store=AssetStore(directory))
            program = Program.model_validate({"version": 1, "operations": [
                {"operation": "audio.capture", "seconds": 0.01},
                {"operation": "display.show_text", "text": {"operation": "native.read", "sensor": "microphone_peak"}},
            ]})
            executor.start(executor.upload(program))
            self.assertEqual(display.text, "1800")
            self.assertEqual(executor.status()["status"], "completed")


if __name__ == "__main__":
    unittest.main()
