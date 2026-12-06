"""Эталонный тон: нажал на струну — услышал, как она должна звучать."""
import numpy as np
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

RATE = 44100


def wave(freq, seconds=1.8):
    t = np.arange(int(RATE * seconds)) / RATE
    x = sum(a * np.sin(2 * np.pi * freq * (i + 1) * t) for i, a in enumerate((1, .4, .2, .1)))
    x *= np.exp(-t * 2.2) * np.minimum(1, t * 120) * .35 / 1.7
    return (x * 32767).astype(np.int16)


class Reference(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.sink = self.buffer = None

    def play(self, freq):
        self.stop()
        card = QMediaDevices.defaultAudioOutput()
        form = QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        if card.isNull() or not card.isFormatSupported(form):
            return False
        self.data = QByteArray(wave(freq).tobytes())
        self.buffer = QBuffer(self.data, self)
        self.buffer.open(QIODevice.ReadOnly)
        self.sink = QAudioSink(card, form, self)
        self.sink.start(self.buffer)
        return True

    def stop(self):
        if self.sink:
            self.sink.stop()
            self.sink.deleteLater()
            self.sink = None
