import importlib.util
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

try:
    from PySide6.QtGui import QGuiApplication
except ImportError:
    QGuiApplication = None


@unittest.skipIf(QGuiApplication is None, 'Execute no ambiente Qt do SER')
class QtBridgeTests(unittest.TestCase):
    def test_metrics_do_not_rebuild_inventory_or_clear_unrelated_errors(self):
        spec = importlib.util.spec_from_file_location('ser_qt_bridge', Path(__file__).resolve().parents[1]/'ui/main.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        app = QGuiApplication.instance() or QGuiApplication([])
        with patch.object(module.Bridge,'refresh'), patch.object(module.Bridge,'refresh_native'):
            bridge = module.Bridge(SimpleNamespace(set_source=lambda source:None))
        bridge._timer.stop(); bridge._native_timer.stop()
        inventory, responses = [], []
        bridge.inventoryChanged.connect(lambda:inventory.append(1))
        bridge.responsesChanged.connect(lambda:responses.append(1))
        state = {'modules':[{'address':8}], 'execution':{'status':'idle'}, 'display':{}, 'metrics':{'cpu':10}}
        bridge._received(state)
        bridge._received({**state,'modules':[{'address':8}],'metrics':{'cpu':20}})
        self.assertEqual(len(inventory),1)
        self.assertEqual(responses,[])
        bridge._request_failed('wifi-change','Senha incorreta')
        bridge._request_completed('settings',{'volume':50})
        self.assertEqual(bridge.errors['wifi-change'],'Senha incorreta')
        self.assertEqual(bridge.connectionError,'')
        bridge._resource_feed = SimpleNamespace(key='module-9')
        bridge._resource_received('module-8',{'step_position':100})
        self.assertNotIn('module-8',bridge.responses)
        bridge._resource_feed = None
        bridge.observeUi('fixture',50)
        bridge.observeUi('fixture',430)
        self.assertGreaterEqual(bridge.uiTimings['fixture']['p95_ms'],bridge.uiTimings['fixture']['p50_ms'])
        self.assertEqual(bridge.uiTimings['fixture']['p95_ms'],430)
        bridge.close()
