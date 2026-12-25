"""Запись с микрофона в WAV для ленты."""
import os
import tempfile
import time
import wave

import numpy as np
from PySide6.QtCore import QObject, Signal

from ..tuner.mic import KINDS


class Recorder(QObject):
    done = Signal(str)               # готовый файл
    failed = Signal(str)
    level = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = self.pipe = self.file = None
        self.began, self.path, self.tail = 0.0, "", b""

    @property
    def on(self):
        return self.source is not None

    def seconds(self):
        return time.monotonic() - self.began if self.on else 0.0

    def start(self, folder):
        from ..llm.ears import allowed
        allowed(self, lambda yes: self.begin(folder) if yes else self.failed.emit("Разреши LOVI микрофон в настройках системы"))

    def begin(self, folder):
        if self.on:
            return
        from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return self.failed.emit("Микрофон не найден")
        form = QAudioFormat()
        form.setSampleRate(44100)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        if not device.isFormatSupported(form):
            form = device.preferredFormat()
        self.kind, self.channels, self.step = form.sampleFormat().name, form.channelCount(), form.bytesPerFrame()
        if self.kind not in KINDS:
            return self.failed.emit("Этот микрофон говорит на незнакомом формате")
        handle, self.path = tempfile.mkstemp(prefix="Голос ", suffix=".wav", dir=folder)
        os.close(handle)
        self.file = wave.open(self.path, "wb")
        self.file.setnchannels(1)
        self.file.setsampwidth(2)
        self.file.setframerate(form.sampleRate())
        self.source = QAudioSource(device, form, self)
        self.pipe = self.source.start()
        if self.pipe is None:
            self.stop(False)
            return self.failed.emit("Не получилось открыть микрофон")
        self.pipe.readyRead.connect(self.read)
        self.began, self.tail = time.monotonic(), b""

    def read(self):
        if self.on:
            self.take(bytes(self.pipe.readAll()))

    def take(self, raw):
        raw = self.tail + raw
        whole = len(raw) // self.step * self.step
        self.tail = raw[whole:]
        if not whole:
            return
        kind, zero, scale = KINDS[self.kind]
        line = ((np.frombuffer(raw[:whole], kind).astype(np.float32) - zero) / scale).reshape(-1, self.channels).mean(axis=1)
        self.file.writeframes((np.clip(line, -1, 1) * 32767).astype("<i2").tobytes())
        self.level.emit(float(np.abs(line).max(initial=0)))

    def stop(self, keep=True):
        if self.source is None and self.file is None:
            return
        if self.source is not None:
            if self.pipe is not None:
                self.read()
            self.source.stop()
            self.source.deleteLater()
        self.source = self.pipe = None
        long = self.file.getnframes() / self.file.getframerate()
        self.file.close()
        self.file = None
        if keep and long >= .3:
            self.done.emit(self.path)
        else:
            os.path.exists(self.path) and os.remove(self.path)
            if keep:
                self.failed.emit("Запись слишком короткая")
