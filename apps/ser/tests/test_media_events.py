import types
import unittest
from unittest.mock import patch
from runtime.executor import Executor
from runtime.native.display import WebDisplay
from runtime.video_frames import VideoFrames


class MediaEventsTests(unittest.TestCase):
    def test_video_started_on_first_frame_and_completed_on_eof(self):
        display = WebDisplay()
        display.show_media('video', 'test.mp4', 'hash')
        revision = display.media['revision']
        events = []
        class Capture:
            remaining = 1
            released = False
            def isOpened(self): return True
            def get(self, key): return 15
            def read(self):
                if not self.remaining: return False, None
                self.remaining -= 1
                return True, object()
            def release(self): self.released = True
        capture = Capture()
        fake = types.SimpleNamespace(VideoCapture=lambda path: capture, CAP_PROP_FPS=1, INTER_AREA=2,
            resize=lambda image, size, interpolation: image,
            imencode=lambda *args: (True, types.SimpleNamespace(tobytes=lambda: b'jpeg')),
            IMWRITE_JPEG_QUALITY=3)
        assets = types.SimpleNamespace(resolve=lambda digest, name: '/fixture/test.mp4')
        frames = VideoFrames(assets, display, on_state=lambda rev, state: events.append((rev, state)))
        key = ('hash', 'test.mp4', revision)
        frames._key = key
        with patch.dict('sys.modules', {'cv2': fake}):
            frames._decode(key, False, frames._stop)
        self.assertEqual(events, [(revision, 'started'), (revision, 'completed')])
        self.assertEqual(frames._frame, b'jpeg')
        self.assertTrue(capture.released)

    def test_image_notifications_are_deduplicated_and_stale_revisions_ignored(self):
        display = WebDisplay()
        executor = Executor(display)
        executor._running = True
        display.show_media('image', 'one.png', 'hash')
        first = display.media['revision']
        executor.media_state(first, 'image', 'completed')
        executor.media_state(first, 'image', 'completed')
        self.assertEqual(executor._resource_events[('image', 0, 'completed')], 1)
        display.show_media('image', 'two.png', 'hash2')
        second = display.media['revision']
        executor.media_state(first, 'image', 'completed')
        self.assertEqual(executor._resource_events[('image', 0, 'completed')], 1)
        executor.media_state(second, 'image', 'completed')
        self.assertEqual(executor._resource_events[('image', 0, 'completed')], 2)
        self.assertEqual(len(executor._media_notifications), 1)

    def test_video_decode_error_reports_current_revision(self):
        display = WebDisplay()
        display.show_media('video', 'test.mp4', 'hash')
        errors = []
        fake = types.SimpleNamespace(VideoCapture=lambda path: types.SimpleNamespace(isOpened=lambda: False, release=lambda: None))
        frames = VideoFrames(types.SimpleNamespace(resolve=lambda *args: '/fixture'), display, on_error=errors.append)
        key = ('hash', 'test.mp4', display.media['revision'])
        frames._key = key
        with patch.dict('sys.modules', {'cv2': fake}):
            frames._decode(key, False, frames._stop)
        self.assertEqual(errors, [key[2]])
        self.assertIn('indisponível', frames._error)
