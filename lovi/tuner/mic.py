"""Микрофон для тюнера: Qt захватывает звук, а мы держим последние четверть секунды."""
import numpy as np
from PySide6.QtCore import QObject, Signal

from . import engine

KINDS = {"UInt8": (np.uint8, 128, 128.0), "Int16": (np.int16, 0, 32768.0),
         "Int32": (np.int32, 0, 2147483648.0), "Float": (np.float32, 0, 1.0)}
WINDOW = 4096


def mono16k(raw, kind, channels, rate):
    dtype, zero, scale = KINDS[kind]
    data = (np.frombuffer(raw, dtype=dtype).astype(np.float32) - zero) / scale
    data = data[:data.size // channels * channels].reshape(-1, channels).mean(axis=1)
    if rate != engine.RATE and data.size:
        count = int(round(data.size * engine.RATE / rate))
        data = np.interp(np.arange(count) * rate / engine.RATE, np.arange(data.size), data)
    return data.astype(np.float32)


class Mic(QObject):
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.pipe = None
        self.buffer = np.zeros(WINDOW, np.float32)
        self.tail = b""
        self.fresh = 0

    @property
    def on(self):
        return self.source is not None

    def start(self):
        if self.source:
            return True
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            self.failed.emit("Микрофон не найден")
            return False
        form = QAudioFormat()
        form.setSampleRate(engine.RATE)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        if not device.isFormatSupported(form):
            form = device.preferredFormat()
        self.form = (form.sampleFormat().name, form.channelCount(), form.sampleRate())
        self.step = form.bytesPerFrame()
        self.source = QAudioSource(device, form, self)
        self.pipe = self.source.start()
        if self.pipe is None:
            self.source = None
            self.failed.emit("Не получилось открыть микрофон")
            return False
        self.pipe.readyRead.connect(self.read)
        self.tail, self.fresh = b"", 0
        return True

    def read(self):
        if not self.source:
            return
        raw = self.tail + bytes(self.pipe.readAll())
        whole = len(raw) // self.step * self.step
        self.tail = raw[whole:]
        chunk = mono16k(raw[:whole], *self.form)
        if chunk.size:
            self.buffer = np.concatenate((self.buffer, chunk))[-WINDOW:]
            self.fresh += chunk.size

    def stop(self):
        if self.source:
            self.source.stop()
            self.source.deleteLater()
            self.source = self.pipe = None
        self.buffer = np.zeros(WINDOW, np.float32)
