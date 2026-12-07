import threading
import time
import unittest
from unittest.mock import MagicMock, patch
from fastapi import FastAPI, HTTPException

from adapters.simulated.audio import SimulatedAudio
from adapters.simulated.camera import SimulatedCamera
from adapters.simulated.imu import SimulatedImu
from adapters.raspberry_pi.imx500_camera import Imx500Camera
from runtime import context
from runtime.executor import Executor, Program
from runtime.native import NativeDevices
from runtime.native.display import WebDisplay
from runtime.local_api import create_local_router


class DisplayCameraTests(unittest.TestCase):
    def test_qt_execution_releases_camera_on_completion_cancellation_and_failure(self):
        for outcome in ("completed", "cancelled", "failed"):
            with self.subTest(outcome=outcome):
                camera = MagicMock()
                display = WebDisplay(camera)
                context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
                executor = Executor(display)
                program = Program.model_validate({"version": 1, "operations": [
                    {"operation": "display.show_camera", "overlay": False},
                ]})
                def run(_operations):
                    if outcome == "cancelled":
                        executor.stop()
                    elif outcome == "failed":
                        raise RuntimeError("test camera failure")
                def close():
                    self.assertEqual(executor.status()["status"], "running")
                camera.close.side_effect = close
                with patch.object(display, "qt_selected", return_value=True), \
                     patch.object(executor, "run", side_effect=run):
                    if outcome == "failed":
                        with self.assertRaisesRegex(RuntimeError, "test camera failure"):
                            executor.start(executor.upload(program))
                    else:
                        executor.start(executor.upload(program))
                camera.close.assert_called_once()
                self.assertEqual(executor.status()["status"], outcome)
                self.assertIsNone(display.snapshot()["camera"])

    def test_overlay_read_does_not_restart_closed_camera(self):
        camera = Imx500Camera()
        with patch.object(camera, "ensure_mode") as ensure:
            with self.assertRaisesRegex(RuntimeError, "sem inferência"):
                camera.preview_detections()
        ensure.assert_not_called()

    def test_camera_confidence_threshold_is_kept_in_display_state(self):
        display = WebDisplay()
        display.show_camera(overlay=True, min_confidence=80)
        self.assertEqual(display.snapshot()["camera"]["min_confidence"], 80)
        with self.assertRaisesRegex(ValueError, "Confiança mínima"):
            display.show_camera(min_confidence=101)

    def test_native_renderer_failure_stops_program(self):
        executor = Executor(WebDisplay())
        executor._running = True
        self.assertTrue(executor.display_failed("DRM indisponível"))
        self.assertTrue(executor._stop.is_set())
        self.assertIn("DRM indisponível", executor.status()["error"])

    def test_native_display_keeps_media_and_clear_on_same_preview(self):
        display = WebDisplay(MagicMock())
        display._native_active = True
        display.show_camera()
        with patch.object(display, "finish_native") as finish:
            display.show_media("image", "foto.png", "a" * 64)
            self.assertEqual(display.snapshot()["media"]["kind"], "image")
            display.clear_media()
            finish.assert_not_called()
        self.assertIsNone(display.snapshot()["media"])
        self.assertIsNone(display.snapshot()["camera"])

    def test_all_display_programs_can_use_native_preview(self):
        display = WebDisplay(MagicMock())
        for operation in ({"operation": "display.show_text", "text": "Olá"},
                          {"operation": "display.show_image", "file": "foto.png"},
                          {"operation": "display.play_video", "file": "filme.mp4"},
                          {"operation": "display.show_camera"}):
            with self.subTest(operation=operation["operation"]):
                program = Program.model_validate({"version": 1, "operations": [operation]})
                self.assertTrue(display.native_eligible(program))

    def test_hide_camera_keeps_native_renderer_active(self):
        display = WebDisplay(MagicMock())
        display._native_active = True
        display.show_camera()
        with patch.object(display, "finish_native") as finish:
            display.hide_camera()
            finish.assert_not_called()
        self.assertIsNone(display.snapshot()["camera"])

    def test_native_display_rect_uses_800_by_480_coordinates(self):
        rect = Imx500Camera._display_rect
        self.assertEqual(rect({"width": 400, "height": 240, "position": "center"}, 640, 480),
                         (160, 120, 320, 240))
        self.assertEqual(rect({"width": 200, "height": 120, "position": "custom", "x": 600, "y": 360}, 640, 480),
                         (480, 360, 160, 120))

    def test_camera_block_uses_native_preview_and_restores_display(self):
        camera = MagicMock()
        camera.capabilities.return_value = {"available": True, "active_mode": "objects",
                                            "installed_modes": ["objects"]}
        display = WebDisplay(camera)
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "display.show_camera", "overlay": True},
                           {"operation": "system.wait", "seconds": 0.01}],
        })
        with patch.object(display, "prepare_native", return_value=True), \
             patch.object(display, "finish_native") as finish:
            executor.start(executor.upload(program))
        native = [call for call in camera.ensure_mode.call_args_list if call.kwargs.get("native_preview")]
        self.assertEqual(len(native), 1)
        self.assertEqual(native[0].args[0], "objects")
        finish.assert_called()

    def test_start_event_shows_raw_camera_before_first_inference(self):
        camera = MagicMock()
        camera.capabilities.return_value = {"available": True, "active_mode": "objects",
                                            "installed_modes": ["objects"]}
        display = WebDisplay(camera)
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({"version": 1, "vision": {"mode": "objects"}, "events": [
            {"event": "start", "body": [{"operation": "display.show_camera", "overlay": True}]},
            {"event": "condition", "condition": {"operation": "camera.sees", "label": "pessoa"},
             "body": [{"operation": "display.show_text", "text": "pessoa"}]},
        ]})
        self.assertTrue(executor.initial_camera_overlay(program))
        camera.ensure_mode.side_effect = lambda *_args, **_kwargs: self.assertEqual(
            display.snapshot()["camera"]["overlay"], True)
        with patch.object(display, "prepare_native", return_value=True), \
             patch.object(display, "finish_native"):
            execution_id = executor.prepare_start(executor.upload(program))
            worker = threading.Thread(target=executor.execute_reserved, args=(execution_id,))
            worker.start()
            time.sleep(.05)
            executor.stop()
            worker.join(2)
        self.assertFalse(worker.is_alive())

    def test_text_only_program_starts_native_display(self):
        camera = MagicMock()
        display = WebDisplay(camera)
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "display.show_text", "text": "Olá"}],
        })
        with patch.object(display, "prepare_native", return_value=True), \
             patch.object(display, "finish_native"):
            executor.start(executor.upload(program))
        camera.start_display_only.assert_called_once()
        camera.ensure_mode.assert_not_called()

    def test_local_camera_frame_returns_single_image_only_while_displayed(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        app = FastAPI()
        app.include_router(create_local_router(executor, "simulation"))
        frame = next(route.endpoint for route in app.routes if route.path == "/api/local/camera/frame")
        with self.assertRaises(HTTPException) as error:
            frame()
        self.assertEqual(error.exception.status_code, 409)
        display.show_camera(overlay=True)
        response = frame()
        self.assertEqual(response.headers["content-type"], "image/png")
        self.assertTrue(response.body.startswith(b"\x89PNG"))

    def test_camera_and_text_share_the_display_but_media_replaces_camera(self):
        display = WebDisplay()
        display.show_camera(overlay=True)
        revision = display.camera["revision"]

        display.show_text("pessoa")
        self.assertEqual(display.text, "pessoa")
        self.assertTrue(display.camera["overlay"])
        self.assertEqual(display.camera["revision"], revision)
        self.assertIsNone(display.media)

        display.show_camera(overlay=True)
        self.assertEqual(display.camera["revision"], revision)

        display.show_camera(overlay=False)
        self.assertFalse(display.camera["overlay"])
        self.assertNotEqual(display.camera["revision"], revision)

        display.show_media("image", "foto.png", "a" * 64)
        self.assertIsNone(display.camera)
        self.assertEqual(display.text, "pessoa")

        display.show_camera(overlay=True)
        display.hide_camera()
        self.assertIsNone(display.camera)

    def test_text_blocks_keep_independent_positions_and_clear_together(self):
        display = WebDisplay()
        display.show_camera()
        display.show_text("primeiro", "bloco-a", "top_left")
        display.show_text("segundo", "bloco-b", "bottom_right")
        display.show_text("atualizado", "bloco-a", "top_left")
        self.assertEqual(display.snapshot()["texts"], [
            {"id": "bloco-a", "text": "atualizado", "position": "top_left"},
            {"id": "bloco-b", "text": "segundo", "position": "bottom_right"},
        ])
        self.assertIsNotNone(display.snapshot()["camera"])
        display.clear_texts()
        self.assertEqual(display.snapshot()["texts"], [])
        self.assertIsNone(display.text)

    def test_executor_starts_camera_session_and_keeps_text_as_caption(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "operations": [
                {"operation": "display.show_camera", "overlay": True},
                {"operation": "display.show_text", "text": "pessoa 95%"},
                {"operation": "system.wait", "seconds": 0.3},
            ],
        })
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),))
        worker.start()
        deadline = time.monotonic() + 2
        while display.camera is None and time.monotonic() < deadline:
            time.sleep(0.001)

        self.assertIsNotNone(display.camera)
        self.assertTrue(display.camera["overlay"])
        self.assertEqual(display.text, "pessoa 95%")
        self.assertEqual(camera.capabilities()["active_mode"], "objects")

        worker.join(2)
        self.assertEqual(executor.status()["status"], "completed")
        self.assertIsNone(display.camera)

    def test_plain_camera_keeps_an_existing_object_session(self):
        camera = SimulatedCamera("imx500")
        camera.ensure_mode("objects")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "operations": [{"operation": "display.show_camera", "overlay": False}],
        })
        run = executor.run
        def check_mode(operations):
            run(operations)
            self.assertEqual(camera.capabilities()["active_mode"], "objects")
        with patch.object(executor, "run", side_effect=check_mode):
            executor.start(executor.upload(program))
        self.assertIsNone(camera.capabilities()["active_mode"])
        self.assertIsNone(display.camera)

    def test_hide_camera_operation(self):
        camera = SimulatedCamera("imx500")
        display = WebDisplay()
        context.configure(None, display, NativeDevices(SimulatedImu(), SimulatedAudio(), camera))
        executor = Executor(display)
        program = Program.model_validate({
            "version": 1,
            "operations": [
                {"operation": "display.show_camera", "overlay": False},
                {"operation": "display.hide_camera"},
                {"operation": "system.wait", "seconds": 0.2},
            ],
        })
        worker = threading.Thread(target=executor.start, args=(executor.upload(program),))
        hidden = threading.Event()
        original_hide = display.hide_camera
        def hide():
            original_hide()
            hidden.set()
        with patch.object(display, 'show_camera', wraps=display.show_camera) as show, patch.object(display, 'hide_camera', side_effect=hide):
            worker.start()
            self.assertTrue(hidden.wait(1), 'Comando de ocultar câmera não ocorreu')
            worker.join(2)
            show.assert_called()
        self.assertFalse(worker.is_alive(), 'Programa de câmera não terminou')
        self.assertEqual(executor.status()['status'], 'completed')
        self.assertIsNone(display.camera)



if __name__ == "__main__":
    unittest.main()
