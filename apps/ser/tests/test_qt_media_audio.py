"""Qt runtime check; run with QT_QPA_PLATFORM=offscreen on the SER Qt venv."""
import importlib.util
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

try:
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtMultimedia import QMediaPlayer
except ImportError:
    QGuiApplication = None


@unittest.skipIf(QGuiApplication is None, 'PySide6 disponível no ambiente Qt do SER')
class QtMediaAudioTests(unittest.TestCase):
    def test_decoded_audio_reaches_alsa_pipe_without_playing_on_hardware(self):
        spec = importlib.util.spec_from_file_location('ser_media_audio', Path(__file__).resolve().parents[1] / 'ui/media_audio.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        app = QGuiApplication.instance() or QGuiApplication([])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sink = root / 'sink'
            output_path = root / 'output.pcm'
            sink.write_text('#!' + sys.executable + '\nimport sys\nfrom pathlib import Path\nPath(' + repr(str(output_path)) + ').write_bytes(sys.stdin.buffer.read())\n')
            sink.chmod(0o755)
            source = root / 'source.wav'
            with wave.open(str(source), 'wb') as audio:
                audio.setparams((2, 2, 48000, 0, 'NONE', 'not compressed'))
                audio.writeframes(struct.pack('<hh', 100, -100) * 19200)
            player = module.AlsaMediaPlayer()
            buffers = []
            player.pcmOutput.audioBufferReceived.connect(lambda buffer: buffers.append(buffer.byteCount()) if buffer.isValid() else None)
            with patch.object(module.shutil, 'which', return_value=str(sink)):
                player.setSource(QUrl.fromLocalFile(str(source)))
                player.play()
                QTimer.singleShot(1800, app.quit)
                app.exec()
            player.pcmOutput.stop()
            self.assertEqual(player.error(), QMediaPlayer.NoError)
            self.assertEqual(player.pcmOutput.error, '')
            self.assertEqual(sum(buffers), 76800)
            self.assertEqual(output_path.stat().st_size, 76800)
            player.stop()
