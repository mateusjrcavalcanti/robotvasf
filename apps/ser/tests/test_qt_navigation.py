"""Full QML smoke/navigation check with fixtures, without touching live hardware."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import unittest

try:
    from PySide6.QtCore import QObject, Property, Signal, Slot, QTimer, QUrl, QMetaObject
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuick import QQuickWindow
    from PySide6.QtQuickControls2 import QQuickStyle
except ImportError:
    QGuiApplication = None

UI = Path(__file__).resolve().parents[1] / 'ui'

if QGuiApplication is not None:
    class FakeBridge(QObject):
        changed = Signal()
        requestFinished = Signal(str, bool)
        def __init__(self):
            super().__init__()
            self._error = ''
            self._busy = {}
            self.commands = []
            self._pairing = {'accepting': True}
            self._peers = []
            self._preferences = {'textScale': 1.0, 'idleMinutes': 0}
            self._responses = {
                'settings': {'hostname': 'ser', 'name': 'RobotVASF - ser', 'ip': '192.0.2.1', 'volume': 60, 'version': 'test', 'reboot_available': True, 'poweroff_available': True},
                'wifi': {'networks': [{'id': 'one', 'ssid': 'Rede de teste com nome comprido', 'signal': 80, 'secured': True, 'saved': False, 'connected': False}]},
                'bluetooth': {'devices': [{'id': 'AA:BB:CC:DD:EE:FF', 'name': 'Notebook de teste', 'connected': True, 'paired': False}], 'adapter': {'powered': True}, 'accepting': True},
                'module-8': {'temperature_c': 23.5, 'humidity_percent': 63, 'light_percent': 42, 'infrared': [True, False], 'step_position': 125, 'stepper_running': False, 'servo_degrees': 85},
                'camera': {'available': True, 'model': 'IMX500', 'active_mode': 'objects', 'installed_modes': ['objects', 'conventional']},
                'orientation': {'roll_deg': 12, 'pitch_deg': -8, 'acceleration_m_s2': [1, 2, 3], 'gyroscope_deg_s': [0, 0, 1]},
                'audio': {'playback': {'available': True, 'detail': 'ALSA'}, 'capture': {'available': True, 'detail': 'ALSA'}},
                'errors': {'errors': [{'message': 'Falha de teste', 'source': 'fixture', 'time': '12:00', 'traceback': 'Detalhe técnico'}]},
                'executions': {'items': [{'status': 'completed', 'time': '12:00', 'program_id': 1}]},
                'browser': {'directory': '', 'items': []},
                'ui-timing': {}, 'timing': {},
            }
        @Property('QVariantMap', notify=changed)
        def responses(self): return self._responses
        @Property('QVariantMap', notify=changed)
        def busy(self): return self._busy
        @Property('QVariantMap', notify=changed)
        def status(self): return {'execution': {'status': 'idle'}, 'platform': 'fixture', 'settings_revision': 0, 'modules': [{'address': 8, 'name': 'Sensor ambiental', 'capabilities': ['ambiental']}], 'pairing': self._pairing, 'ble': {'status': 'ready'}, 'metrics': {'cpu': 10, 'cpus': [10, 20, 30, 40], 'memory': 40, 'temperature': 50}, 'bluetooth_connected': self._peers, 'native_devices': {}}
        @Property('QVariantMap', notify=changed)
        def nativeStatus(self): return {}
        @Property('QVariantMap', notify=changed)
        def executionView(self): return {'execution': {'status': 'idle'}, 'display': {}}
        @Property('QVariantMap', notify=changed)
        def preferences(self): return self._preferences
        @Property('QVariantMap', notify=changed)
        def history(self): return {'cpu': [[0, 10]] * 4, 'memory': [[20, 30]], 'temperature': [[40, 41]]}
        @Property('QVariantList', notify=changed)
        def modules(self): return self.status['modules']
        @Property('QVariantMap', notify=changed)
        def uiTimings(self): return {}
        @Property(str, notify=changed)
        def connectionError(self): return ''
        @Property(str, notify=changed)
        def error(self): return self._error
        @Property('QVariantMap', notify=changed)
        def errors(self): return {}
        @Slot(str, str)
        def fetch(self, key, path):
            if key == 'browser': self._responses['browser'] = {'directory': '', 'items': []}
            QTimer.singleShot(0, lambda: self.requestFinished.emit(key, True))
        @Slot(str, str, str, 'QVariantMap')
        def mutate(self, *args): self.commands.append(args)
        @Slot(str, 'QVariant')
        def setPreference(self, key, value): self._preferences[key] = value; self.changed.emit()
        @Slot()
        def stopProgram(self): pass
        @Slot(str, str)
        def watchResource(self, key, path): pass
        @Slot(str)
        def unwatchResource(self, key): pass
        @Slot(str)
        def setActiveScreen(self, name): pass
        @Slot(str, float)
        def observeUi(self, name, value): pass

    class FakeCamera(QObject):
        @Property(bool, constant=True)
        def ready(self): return False
        @Property('QVariantList', constant=True)
        def detections(self): return []
        @Property(float, constant=True)
        def fps(self): return 0.0


@unittest.skipIf(QGuiApplication is None, 'Execute no ambiente Qt do SER')
class QtNavigationTests(unittest.TestCase):
    def test_all_screens_render_and_back_preserves_edit(self):
        sys.path.insert(0, str(UI))
        from camera_view import register_camera_frame
        from media_audio import register_media_audio
        QQuickStyle.setFallbackStyle('Basic')
        QQuickStyle.setStyle('Style')
        app = QGuiApplication.instance() or QGuiApplication([])
        register_camera_frame(); register_media_audio()
        engine = QQmlApplicationEngine()
        engine.addImportPath(str(UI))
        bridge, camera = FakeBridge(), FakeCamera()
        engine.rootContext().setContextProperty('ser', bridge)
        engine.rootContext().setContextProperty('cameraView', camera)
        engine.rootContext().setContextProperty('wallpaperUrl', QUrl.fromLocalFile(str(UI / 'assets/wallpaper.png')))
        warnings = []
        engine.warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
        engine.load(QUrl.fromLocalFile(str(UI / 'Main.qml')))
        self.assertTrue(engine.rootObjects(), warnings)
        window = engine.rootObjects()[0]
        window.showNormal()
        window.resize(800,480)
        screens = window.findChild(QObject, 'serScreens')
        failures = []
        pending_frame = [None]
        completed = []
        def after_frame(callback, ready=lambda: True):
            pending_frame[0] = (callback, ready)
            window.update()
        def frame_ready():
            pending = pending_frame[0]
            if pending is not None and pending[1]():
                pending_frame[0] = None
                QTimer.singleShot(0, pending[0])
        window.frameSwapped.connect(frame_ready)

        names = ['Início', 'Sistema', 'Wi-Fi', 'Bluetooth', 'Dispositivo', 'Som', 'Tela', 'Módulos', 'Módulo', 'Câmera e IA', 'Orientação', 'Áudio', 'Diagnóstico', 'Falha', 'Execução', 'Execução anterior', 'Sobre', 'Manutenção', 'Arquivos']
        targets = [(name, scale) for scale in (1, 1.2, 1.4) for name in names]
        targets += [('__navigation__', 1)]
        def active_page():
            value = screens.property('activePage')
            return value.toQObject() if hasattr(value, 'toQObject') else value
        def page_ready(name):
            page = active_page()
            return name == 'Início' or page is not None and page.property('routeName') == name
        def advance():
            if not targets:
                app.quit(); return
            name, scale = targets.pop(0)
            bridge.setPreference('textScale', scale)
            window.setProperty('currentScreen', 'Início')
            if name == '__navigation__':
                window.setProperty('currentScreen', 'Sistema')
                window.setProperty('currentScreen', 'Dispositivo')
                after_frame(edit_and_leave, lambda: page_ready('Dispositivo'))
                return
            screens.setProperty('selectedModule', {'address': 8, 'name': 'Módulo de teste', 'capabilities': ['ambiental', 'infravermelho', 'motor_de_passo', 'servomotor']})
            screens.setProperty('selectedError', {'message': 'Falha de teste', 'traceback': 'Detalhes'})
            screens.setProperty('selectedExecution', {'status': 'completed', 'program_id': 1})
            window.setProperty('currentScreen', name)
            after_frame(capture, lambda: page_ready(name))
        def visual_named(item, name):
            if item is None: return None
            if item.objectName() == name: return item
            if hasattr(item, 'childItems'):
                for child in item.childItems():
                    found=visual_named(child,name)
                    if found is not None:return found
            return None
        def capture():
            page = active_page()
            if page is None and window.property('currentScreen') != 'Início':
                after_frame(capture, lambda: page_ready(window.property('currentScreen')))
                return
            if window.property('currentScreen') == 'Início':
                for width in (720, 800):
                    window.resize(width, 480)
                    app.processEvents()
                    legend = window.findChild(QObject, 'cpuLegend')
                    if legend is None:
                        failures.append('Legenda CPU ausente')
                    else:
                        QMetaObject.invokeMethod(legend, 'forceLayout')
                        graph = legend.parentItem()
                        if legend.property('columns') != 2: failures.append('CPU sem duas colunas')
                        if legend.x() < 0 or legend.x() + legend.width() > graph.width(): failures.append('Legenda CPU fora do card')
                        if abs(legend.x() + legend.width() / 2 - graph.width() / 2) > 1: failures.append('Legenda CPU descentralizada')
                bridge._peers = [{'id': '11:22:33:44:55:66', 'name': 'Outro dispositivo'}, {'id': 'AA:BB:CC:DD:EE:FF', 'name': 'Notebook solicitante'}]
                bridge._pairing = {'accepting': True, 'pin': '1234', 'seconds': 120, 'pending_peer': '/org/bluez/hci0/dev_AA_BB_CC_DD_EE_FF'}
                bridge.changed.emit()
                app.processEvents()
                if window.property('pendingPeerLabel') != 'Notebook solicitante': failures.append('PIN identificou o dispositivo incorreto')
                destination = os.environ.get('SER_UI_SCREENSHOTS')
                if destination:
                    Path(destination).mkdir(exist_ok=True, parents=True)
                    window.grabWindow().save(str(Path(destination) / ('PIN-' + str(bridge.preferences['textScale']) + '.png')))
                bridge._pairing['pending_peer'] = '/org/bluez/hci0/dev_00_00_00_00_00_00'
                bridge.changed.emit()
                app.processEvents()
                if window.property('pendingPeerLabel') != '00:00:00:00:00:00': failures.append('PIN não usou endereço quando o nome estava ausente')
                bridge._pairing = {'accepting': True}
                bridge._peers = []
                bridge.changed.emit()
                app.processEvents()
            if window.property('currentScreen') == 'Wi-Fi' and page is not None:
                before = visual_named(page,'wifiRow_one')
                bridge._responses['wifi'] = json.loads(json.dumps(bridge._responses['wifi']))
                bridge.changed.emit()
                app.processEvents()
                if before is None or visual_named(page,'wifiRow_one') != before: failures.append('Atualização idêntica recriou a rede')
                page.connectNetwork(bridge.responses['wifi']['networks'][0])
                app.processEvents()
                dialog=page.property('networkDialog')
                if hasattr(dialog,'toQObject'):dialog=dialog.toQObject()
                field=dialog.findChild(QObject,'wifiPasswordInput') if dialog else None
                if field is None: failures.append('Modal de senha não abriu')
                else:
                    field.setProperty('text','senha-rascunho')
                    bridge._error='Senha incorreta'
                    bridge.requestFinished.emit('wifi-change',False)
                    app.processEvents()
                    if field.property('text') != 'senha-rascunho': failures.append('Erro de Wi-Fi apagou a senha')
                    if dialog.property('y') < 0: failures.append('Modal de senha fora da tela')
                if dialog is not None: dialog.close()
                bridge._error=''
                app.processEvents()
            if window.property('currentScreen') == 'Módulo' and page is not None:
                bridge._busy = {'module-action-8':True}
                bridge.changed.emit()
                stop = page.findChild(QObject,'moduleStop')
                if stop is None or not stop.property('enabled'): failures.append('Parada bloqueada pelo movimento pendente')
                bridge._busy = {}
                bridge.changed.emit()
            destination = os.environ.get('SER_UI_SCREENSHOTS')
            if destination:
                Path(destination).mkdir(exist_ok=True, parents=True)
                window.grabWindow().save(str(Path(destination) / (window.property('currentScreen') + '-' + str(bridge.preferences['textScale']) + '.png')))
            advance()
        def edit_and_leave():
            page = active_page()
            if page is None:
                after_frame(edit_and_leave, lambda: page_ready('Dispositivo'))
                return
            field = page.findChild(QObject, 'deviceNameInput')
            if field is None: failures.append('Campo de nome ausente'); app.quit(); return
            field.setProperty('text', 'rascunho')
            QMetaObject.invokeMethod(field,'textEdited')
            window.setProperty('currentScreen', 'Som')
            after_frame(lambda: return_to_edit(page), lambda: page_ready('Som'))
        def return_to_edit(original):
            screens.back()
            def verify():
                page = active_page()
                if page != original: failures.append('Voltar recriou a página')
                if page is None or page.findChild(QObject, 'deviceNameInput').property('text') != 'rascunho': failures.append('Rascunho perdido')
                completed.append(True)
                app.quit()
            after_frame(verify, lambda: page_ready('Dispositivo'))
        after_frame(advance)
        watchdog = QTimer()
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(app.quit)
        watchdog.start(55000)
        app.exec()
        watchdog.stop()
        window.frameSwapped.disconnect(frame_ready)
        self.assertTrue(completed, 'Verificação de navegação não terminou antes do limite')
        problems = [line for line in warnings if any(token in line for token in ('TypeError', 'ReferenceError', 'Binding loop', 'Cannot', 'unavailable', 'is not a type'))]
        self.assertFalse(targets, 'A verificação não percorreu todas as telas')
        self.assertFalse(failures, failures)
        self.assertFalse(bridge.commands, 'A navegação iniciou um comando físico')
        self.assertFalse(problems, '\n'.join(problems))
        engine.deleteLater()
