"""The viewer must reserve real space for its header, controls and errors."""
import os
from pathlib import Path
import sys
import unittest

try:
    from PySide6.QtCore import QObject, QTimer, QUrl, QPointF
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    from PySide6.QtQuickControls2 import QQuickStyle
except ImportError:
    QGuiApplication = None

UI = Path(__file__).resolve().parents[1] / 'ui'


@unittest.skipIf(QGuiApplication is None, 'Execute no ambiente Qt do SER')
class QtFileViewerTests(unittest.TestCase):
    def test_controls_and_errors_fit_the_visible_window(self):
        sys.path.insert(0, str(UI))
        from media_audio import register_media_audio
        QQuickStyle.setFallbackStyle('Basic')
        QQuickStyle.setStyle('Style')
        app = QGuiApplication.instance() or QGuiApplication([])
        register_media_audio()
        engine = QQmlApplicationEngine()
        engine.addImportPath(str(UI))
        warnings = []
        engine.warnings.connect(lambda errors: warnings.extend(error.toString() for error in errors))
        engine.loadData(b'''import QtQuick
import QtQuick.Controls
import "screens"
ApplicationWindow {
    visible: true; width: 800; height: 480
    property real textScale: 1
    property real keyboardInset: 0
    font.pixelSize: 14 * textScale
    FileViewer { }
}''', QUrl.fromLocalFile(str(UI / 'viewer-test.qml')))
        self.assertTrue(engine.rootObjects(), warnings)
        window = engine.rootObjects()[0]
        viewer = window.findChild(QObject, 'fileViewer')
        self.assertIsNotNone(viewer)
        media = viewer.findChild(QObject, 'viewerMediaArea')
        controls = viewer.findChild(QObject, 'viewerPlaybackControls')
        error = viewer.findChild(QObject, 'viewerMediaError')
        output = viewer.property('audioStream')
        if hasattr(output, 'toQObject'):
            output = output.toQObject()
        cases = [(width, height, scale, kind, failed)
                 for width, height in ((720, 480), (800, 480), (800, 320))
                 for scale in (1, 1.2, 1.4)
                 for kind in ('audio', 'videos') for failed in (False, True)]
        failures, checked = [], []
        current = [None]
        pending = [False]
        def advance():
            if not cases:
                app.quit()
                return
            current[0] = cases.pop(0)
            width, height, scale, kind, failed = current[0]
            window.resize(width, height)
            window.setProperty('textScale', scale)
            viewer.setProperty('file', {'name': 'Arquivo de teste', 'kind': kind})
            viewer.open()
            output._set_error('Falha de reprodução de teste' if failed else '')
            pending[0] = True
            window.update()
        def check():
            for item in (media, controls, error):
                if not item.isVisible():
                    continue
                point = item.mapToScene(QPointF(0, 0))
                if point.x() < 0 or point.y() < 0 or point.x() + item.width() > window.width() + 1 or point.y() + item.height() > window.height() + 1:
                    failures.append((current[0], item.objectName(), point.x(), point.y(), item.width(), item.height()))
            if media.y() + media.height() > controls.y() + 1:
                failures.append((current[0], 'Mídia sobrepõe os controles'))
            checked.append(current[0])
            destination = os.environ.get('SER_UI_SCREENSHOTS')
            if destination and current[0] == (800, 480, 1.4, 'videos', True):
                Path(destination).mkdir(exist_ok=True, parents=True)
                window.grabWindow().save(str(Path(destination) / 'media-controls.png'))
            QTimer.singleShot(0, advance)
        def frame():
            if pending[0]:
                pending[0] = False
                QTimer.singleShot(0, check)
        window.frameSwapped.connect(frame)
        watchdog = QTimer()
        watchdog.setSingleShot(True)
        watchdog.timeout.connect(app.quit)
        watchdog.start(20000)
        QTimer.singleShot(0, advance)
        app.exec()
        watchdog.stop()
        window.frameSwapped.disconnect(frame)
        viewer.close()
        self.assertEqual(len(checked), 36, 'Nem todos os cenários foram verificados')
        self.assertFalse(failures, failures)
        self.assertFalse(warnings, warnings)
        window.close()
        engine.deleteLater()
