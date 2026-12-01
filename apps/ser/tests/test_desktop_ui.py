import importlib.util
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

spec = importlib.util.spec_from_file_location('desktop_ui', Path(__file__).resolve().parents[1] / 'raspberry-pi-os/ui.py')
ui = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ui)


class DesktopUiTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(ui.os.environ, {'ROBOTVASF_SER_UI_ENGINE': 'chromium'})
        environment.start()
        self.addCleanup(environment.stop)

    def test_launches_only_after_http_is_ready_with_private_profile(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        with patch.object(ui.shutil, 'which', return_value='/usr/bin/chromium'), \
             patch.object(ui.urllib.request, 'urlopen', side_effect=[OSError('starting'), response]) as request, \
             patch.object(ui.time, 'sleep'), patch.object(ui.os, 'execv') as execute:
            ui.main()
        self.assertEqual(request.call_count, 2)
        browser, arguments = execute.call_args.args
        self.assertEqual(browser, '/usr/bin/chromium')
        self.assertIn('--kiosk', arguments)
        self.assertIn('--no-memcheck', arguments)
        self.assertTrue(any('robotvasf-ser/chromium' in arg for arg in arguments))
        self.assertEqual(arguments[-1], 'http://127.0.0.1:8000/')

    def test_does_not_open_browser_if_backend_never_becomes_ready(self):
        with patch.object(ui.shutil, 'which', return_value='/usr/bin/chromium'), \
             patch.object(ui.urllib.request, 'urlopen', side_effect=OSError('offline')), \
             patch.object(ui.time, 'monotonic', side_effect=[0, 91]), \
             patch.object(ui.os, 'execv') as execute:
            with self.assertRaisesRegex(SystemExit, 'indisponível'):
                ui.main()
            execute.assert_not_called()

    def test_cog_uses_wayland_fullscreen_and_same_backend(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        with patch.dict(ui.os.environ, {'ROBOTVASF_SER_UI_ENGINE': 'cog', 'ROBOTVASF_SER_UI_RENDERER': 'software', 'WAYLAND_DISPLAY': 'wayland-0'}), \
             patch.object(ui.shutil, 'which', return_value='/usr/bin/cog'), \
             patch.object(ui.urllib.request, 'urlopen', return_value=response), \
             patch.object(ui.os, 'execv') as execute:
            ui.main()
            self.assertEqual(ui.os.environ['COG_PLATFORM_WL_VIEW_FULLSCREEN'], '1')
            self.assertEqual(ui.os.environ['LIBGL_ALWAYS_SOFTWARE'], '1')
            self.assertEqual(ui.os.environ['WEBKIT_SKIA_ENABLE_CPU_RENDERING'], '1')
        self.assertEqual(execute.call_args.args[0], '/usr/bin/cog')
        self.assertIn('--platform=wl', execute.call_args.args[1])
        self.assertEqual(execute.call_args.args[1][-1], 'http://127.0.0.1:8000/')

    def test_missing_cog_does_not_silently_launch_chromium(self):
        with patch.dict(ui.os.environ, {'ROBOTVASF_SER_UI_ENGINE': 'cog'}), \
             patch.object(ui.shutil, 'which', return_value=None), \
             patch.object(ui.os, 'execv') as execute:
            with self.assertRaisesRegex(SystemExit, 'cog ausente'):
                ui.main()
            execute.assert_not_called()

    def test_cog_inspector_is_opt_in_and_loopback_only(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        with patch.dict(ui.os.environ, {'ROBOTVASF_SER_UI_ENGINE': 'cog', 'ROBOTVASF_SER_UI_DEBUG': '1',
                                      'WAYLAND_DISPLAY': 'wayland-0'}), \
             patch.object(ui.shutil, 'which', return_value='/usr/bin/cog'), \
             patch.object(ui.urllib.request, 'urlopen', return_value=response), \
             patch.object(ui.os, 'execv') as execute:
            ui.main()
            self.assertEqual(ui.os.environ['WEBKIT_INSPECTOR_HTTP_SERVER'], '127.0.0.1:9223')
        self.assertIn('--enable-developer-extras=true', execute.call_args.args[1])

    def test_private_cog_does_not_load_old_system_wl_plugin(self):
        response = MagicMock()
        response.__enter__.return_value.status = 200
        binary = '/home/mateus/robotvasf-ser-dev/runtime/cog-0.18.5/usr/bin/cog'
        with patch.dict(ui.os.environ, {'ROBOTVASF_SER_UI_ENGINE': 'cog', 'ROBOTVASF_SER_COG': binary,
                                      'WAYLAND_DISPLAY': 'wayland-0'}), \
             patch.object(ui.urllib.request, 'urlopen', return_value=response), \
             patch.object(ui.os, 'execv') as execute:
            ui.main()
            self.assertIn('cog-0.18.5/usr/lib/', ui.os.environ['COG_MODULEDIR'])
            self.assertEqual(execute.call_args.args[0], binary)

    def test_browser_drops_inherited_capabilities_without_disabling_sandbox(self):
        with patch.object(ui.Path, 'read_text', return_value='CapInh:\t0000000000000400\nCapAmb:\t0000000000000400\n'), \
             patch.object(ui.os, 'execv') as execute:
            ui.exec_browser(['/usr/bin/cog', '--platform=wl', 'http://127.0.0.1:8000/'])
        self.assertEqual(execute.call_args.args[0], '/usr/bin/setpriv')
        self.assertEqual(execute.call_args.args[1][:3], ['setpriv', '--inh-caps=-all', '--ambient-caps=-all'])
        self.assertIn('/usr/bin/cog', execute.call_args.args[1])
        self.assertNotIn('--no-sandbox', execute.call_args.args[1])
