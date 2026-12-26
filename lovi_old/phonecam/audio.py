"""Звук телефона — в выбранный выход компьютера (обычно виртуальный кабель).

Играет в своём потоке; буфер маленький, а что не влезло — выбрасываем: задержка не копится."""
import numpy as np
from PySide6.QtCore import QObject, QThread, Signal, Slot
from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices

CABLES = ("cable input", "blackhole", "voicemeeter input")


def outputs():
    return [(bytes(d.id()).decode("utf-8", "replace"), d.description())
            for d in QMediaDevices.audioOutputs()]


def cable(devices):
    """Номер виртуального кабеля среди выходов или пустая строка."""
    for key, name in devices:
        if any(word in name.lower() for word in CABLES):
            return key
    return ""


def shape(pcm, gain, channels):
    """Громкость и число каналов; ещё уровень 0…1 для индикатора."""
    samples = np.frombuffer(pcm, np.int16).astype(np.float32) * gain
    samples = np.clip(samples, -32768, 32767).astype(np.int16)
    level = float(np.abs(samples.astype(np.int32)).max()) / 32768 if samples.size else 0.0
    if channels > 1:
        samples = np.repeat(samples, channels)
    return samples.tobytes(), level


class _Player(QObject):
    sink = None
    pipe = None
    device = ""
    rate = 0
    buffer_ms = 40
    gain = 1.0
    channels = 1
    level = 0.0

    @Slot(bytes, int)
    def feed(self, pcm, rate):
        if self.device and (self.sink is None or rate != self.rate):
            self.open(rate)
        data, self.level = shape(pcm, self.gain, self.channels)
        if self.pipe is not None and self.sink.bytesFree() >= len(data):
            self.pipe.write(data)

    @Slot()
    def reset(self):
        if self.sink is not None:
            self.sink.stop()
            self.sink = self.pipe = None

    def open(self, rate):
        self.reset()
        self.rate = rate
        found = next((d for d in QMediaDevices.audioOutputs()
                      if bytes(d.id()).decode("utf-8", "replace") == self.device), None)
        if found is None:
            return
        form = QAudioFormat()
        form.setSampleRate(rate)
        form.setSampleFormat(QAudioFormat.Int16)
        for channels in (1, 2):
            form.setChannelCount(channels)
            if found.isFormatSupported(form):
                break
        self.channels = form.channelCount()
        self.sink = QAudioSink(found, form)
        self.sink.setBufferSize(rate * 2 * self.channels * self.buffer_ms // 1000)
        self.pipe = self.sink.start()


class Speaker(QObject):
    sound = Signal(bytes, int)
    restart = Signal()

    def __init__(self):
        super().__init__()
        self.thread_ = QThread()
        self.player = _Player()
        self.player.moveToThread(self.thread_)
        self.sound.connect(self.player.feed)
        self.restart.connect(self.player.reset)
        self.thread_.start(QThread.TimeCriticalPriority)

    def set(self, device, buffer_ms, gain):
        player = self.player
        changed = (device, buffer_ms) != (player.device, player.buffer_ms)
        player.device, player.buffer_ms, player.gain = device, buffer_ms, gain
        if changed:
            self.restart.emit()

    def feed(self, pcm, rate):
        self.sound.emit(pcm, rate)

    def level(self):
        value, self.player.level = self.player.level, self.player.level * .85
        return value

    def close(self):
        if self.thread_.isRunning():
            self.restart.emit()
            self.thread_.quit()
            self.thread_.wait(2000)
