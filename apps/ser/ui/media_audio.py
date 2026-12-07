"""Send Qt-decoded media PCM to the same ALSA output used by SER programs."""
import os
import shutil

from PySide6.QtCore import QObject, Property, QProcess, QTimer, Signal, Slot
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QMediaPlayer
from PySide6.QtQml import qmlRegisterType


class AlsaMediaOutput(QAudioBufferOutput):
    errorChanged = Signal()
    mutedChanged = Signal()

    def __init__(self, parent=None):
        audio_format = QAudioFormat()
        audio_format.setSampleRate(48000)
        audio_format.setChannelCount(2)
        audio_format.setSampleFormat(QAudioFormat.Int16)
        super().__init__(audio_format, parent)
        self._process = None
        self._muted = False
        self._error = ''
        self.audioBufferReceived.connect(self._receive)

    @Property(str, notify=errorChanged)
    def error(self):
        return self._error

    def _set_error(self, value):
        if value != self._error:
            self._error = value
            self.errorChanged.emit()

    @Property(bool, notify=mutedChanged)
    def muted(self):
        return self._muted

    @muted.setter
    def muted(self, value):
        if value != self._muted:
            self._muted = value
            if value:
                self.stop()
            self.mutedChanged.emit()

    @Slot()
    def stop(self):
        process, self._process = self._process, None
        if process is not None:
            process.kill()
            process.waitForFinished(200)
            process.deleteLater()

    @Slot()
    def finish(self):
        if self._process is not None:
            self._process.closeWriteChannel()

    @Slot()
    def reset(self):
        self.stop()
        self._set_error('')

    def _receive(self, buffer):
        if self._error:
            return
        if not buffer.isValid():
            self.finish()
            return
        if self._muted:
            return
        if self._process is None or self._process.state() == QProcess.NotRunning:
            self.stop()
            executable = shutil.which('aplay')
            if not executable:
                self._set_error('Saída ALSA indisponível')
                return
            self._set_error('')
            process = QProcess(self)
            self._process = process
            process.setProgram(executable)
            device = os.environ.get('ROBOTVASF_SER_ALSA_PLAYBACK_DEVICE', os.environ.get('ROBOTVASF_SER_ALSA_DEVICE', 'ser_playback'))
            process.setArguments(['-q', '-D', device, '-t', 'raw', '-f', 'S16_LE', '-r', '48000', '-c', '2'])
            process.readyReadStandardError.connect(lambda: self._set_error(bytes(process.readAllStandardError()).decode(errors='replace').strip()) if self._process is process else None)
            process.errorOccurred.connect(lambda error: self._set_error(process.errorString()) if self._process is process else None)
            process.start()
        # QProcess buffers writes without blocking the QML/render thread. Bound
        # the queue if the output device stops consuming audio.
        if self._process.bytesToWrite() > 192000:
            self.stop()
            self._set_error('A saída de áudio não está respondendo')
            return
        self._process.write(bytes(buffer.constData()))


class AlsaMediaPlayer(QMediaPlayer):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pcm_output = AlsaMediaOutput(self)
        self.setAudioBufferOutput(self._pcm_output)
        self.playbackStateChanged.connect(self._state_changed)

    @Property(QObject, constant=True)
    def pcmOutput(self):
        return self._pcm_output

    def _state_changed(self, state):
        if state == QMediaPlayer.PlayingState:
            self._pcm_output.reset()
        elif state == QMediaPlayer.StoppedState:
            # Qt can deliver StoppedState before EndOfMedia/position. Wait one
            # event turn so natural completion drains PCM instead of killing it.
            QTimer.singleShot(0, self._finish_stopped)
        else:
            self._pcm_output.stop()

    def _finish_stopped(self):
        if self.playbackState() != QMediaPlayer.StoppedState:
            return
        if self.mediaStatus() == QMediaPlayer.EndOfMedia or self.duration() > 0 and self.position() >= self.duration():
            self._pcm_output.finish()
        else:
            self._pcm_output.stop()


def register_media_audio():
    qmlRegisterType(AlsaMediaPlayer, 'SER.Media', 1, 0, 'AlsaMediaPlayer')
