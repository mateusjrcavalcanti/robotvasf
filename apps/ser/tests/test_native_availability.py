import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from runtime.native_status import build_native_status, display_status
from runtime.native import NativeDevices

class NativeAvailabilityTests(unittest.TestCase):
    def test_independent_failures_and_physical_detection_limits(self):
        result=build_native_status(None,'Falha I2C',{'available':False,'error':'Câmera ausente'},
                                  {'capture':{'available':True},'playback':{'available':False}})
        self.assertFalse(result['imu']['available']);self.assertEqual(result['imu']['detail'],'Falha I2C')
        self.assertFalse(result['camera']['available']);self.assertTrue(result['microphone']['available'])
        self.assertIn('não pode ser confirmada',result['microphone']['detail'])
        self.assertFalse(result['speaker']['available']);self.assertIsNone(result['display']['available'])
    def test_drm_unknown_disconnected_connected(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertIsNone(display_status(root=root)['available'])
            status=root/'card1-HDMI-A-1'/'status';status.parent.mkdir();status.write_text('disconnected')
            self.assertFalse(display_status(root=root)['available'])
            status.write_text('connected');self.assertTrue(display_status(root=root)['available'])
    def test_health_probe_does_not_capture_play_or_reprobe_on_every_poll(self):
        imu,audio,camera=Mock(),Mock(),Mock()
        imu.read.return_value={'roll_deg':0};camera.capabilities.return_value={'available':True}
        audio.devices.return_value={'capture':{'available':True},'playback':{'available':True}}
        native=NativeDevices(imu,audio,camera)
        native.availability(simulation=True);native.availability(simulation=True)
        imu.read.assert_called_once();audio.devices.assert_called_once()
        audio.capture.assert_not_called();audio.play_tone.assert_not_called()
