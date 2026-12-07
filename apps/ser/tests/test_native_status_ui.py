import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock
spec=importlib.util.spec_from_file_location('ui_native_status',Path(__file__).resolve().parents[1]/'ui/native_status.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class NativeStatusTests(unittest.TestCase):
    def test_uses_shared_read_only_snapshot(self):
        status={'imu':{'available':True},'speaker':{'available':False,'detail':'Ausente'}}
        request=Mock(return_value=status)
        self.assertEqual(module.probe_native_status(request),status)
        request.assert_called_once_with('/native/status')
    def test_unreachable_api_is_unknown_not_a_hardware_failure(self):
        self.assertEqual(module.probe_native_status(Mock(side_effect=OSError())),{})
