import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from adapters.raspberry_pi.imx500_camera import Imx500Camera
from runtime.native.display import WebDisplay


class NativeCompositorTests(unittest.TestCase):
    def test_text_slots_use_independent_screen_positions(self):
        slots = list(Imx500Camera._text_slots({"texts": [
            {"text": "Primeiro", "position": "top_left"},
            {"text": "Segundo", "position": "bottom_right"},
        ]}, 800, 480, 25, 12))
        self.assertEqual(len(slots), 2)
        self.assertLess(slots[0][0], slots[1][0])
        self.assertLess(slots[0][1], slots[1][1])

    def test_display_operations_share_native_renderer(self):
        display = WebDisplay(SimpleNamespace(ensure_mode=Mock()))
        for operation in ("display.show_text", "display.show_image", "display.play_video", "display.show_camera"):
            program = SimpleNamespace(model_dump=lambda operation=operation: {"operations": [{"operation": operation}]})
            self.assertTrue(display.native_eligible(program))
        display._native_active = True
        display.show_camera()
        display.show_media("image", "foto.png", "a" * 64)
        self.assertEqual(display.snapshot()["media"]["kind"], "image")
        display.hide_camera()
        self.assertIsNone(display.snapshot()["camera"])
        display.clear_media()
        self.assertIsNone(display.snapshot()["media"])

    def test_media_error_reports_revision(self):
        camera = Imx500Camera()
        camera._media_resolver = Mock(return_value="/tmp/foto.png")
        camera._media_failed = Mock()
        media = {"kind": "image", "name": "foto.png", "sha256": "a" * 64, "revision": 7}
        with patch.dict(sys.modules, {"cv2": SimpleNamespace(imread=Mock(return_value=None))}), \
             patch("adapters.raspberry_pi.imx500_camera.LOGGER.exception"):
            camera._load_media(media)
            camera._media_worker.join(2)
        self.assertFalse(camera._media_worker.is_alive())
        camera._media_failed.assert_called_once_with(7)
        self.assertEqual(camera._media_error, "Midia indisponivel")

    def test_layout_uses_logical_800_by_480_coordinates(self):
        self.assertEqual(Imx500Camera._display_rect(
            {"width": 400, "height": 240, "position": "center"}, 640, 480),
            (160, 120, 320, 240))
        self.assertEqual(Imx500Camera._display_rect(
            {"width": 200, "height": 120, "position": "custom", "x": 600, "y": 360}, 640, 480),
            (480, 360, 160, 120))


if __name__ == "__main__":
    unittest.main()
