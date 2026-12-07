import importlib.util
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location('desktop_ui', Path(__file__).resolve().parents[1] / 'raspberry-pi-os/ui.py')
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


class DesktopUiTests(unittest.TestCase):
    def test_hdmi_mode_prefers_small_supported_resolution(self):
        modes = MagicMock(stdout='HDMI-A-1 monitor\n  1280x720 px, 60 Hz\n  800x480 px, 60 Hz\n')
        with patch.dict(ui.os.environ, {'WAYLAND_DISPLAY': 'wayland-0'}), \
             patch.object(ui.shutil, 'which', return_value='/usr/bin/wlr-randr'), \
             patch.object(ui.subprocess, 'run', return_value=modes) as run:
            ui.configure_display_mode()
        self.assertEqual(run.call_args.args[0], ['/usr/bin/wlr-randr', '--output', 'HDMI-A-1', '--mode', '800x480@60.0'])

    def test_qt_waits_for_backend_health(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        with patch.dict(ui.os.environ, {'WAYLAND_DISPLAY': 'wayland-0'}), \
             patch.object(ui.urllib.request, 'urlopen', side_effect=[OSError('starting'), response]) as request, \
             patch.object(ui.time, 'sleep'), patch.object(ui, 'configure_display_mode'), \
             patch.object(ui.os, 'execv') as execute, patch.object(ui.Path, 'is_file', return_value=True):
            ui.main()
        self.assertEqual(request.call_count, 2)
        self.assertEqual(request.call_args.args[0], 'http://127.0.0.1:8000/health')
        self.assertTrue(execute.call_args.args[1][-1].endswith('/ui/main.py'))

    def test_requires_wayland(self):
        with patch.dict(ui.os.environ, {'WAYLAND_DISPLAY': ''}):
            with self.assertRaisesRegex(SystemExit, 'Wayland'):
                ui.main()
