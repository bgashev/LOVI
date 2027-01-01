"""Голосовые: запись в WAV (16 кГц, моно) и проигрывание из памяти."""
import io
import wave

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QObject, QTimer, Signal

RATE, LONGEST = 16000, 120


def pack(samples, rate):
    out = io.BytesIO()
    with wave.open(out, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes(samples)
    return out.getvalue()


def bars(data, count=30):
    """Волна для пузыря: count высот 0..1."""
    from ..lazynp import np
    try:
        with wave.open(io.BytesIO(data)) as file:
            sound = np.frombuffer(file.readframes(file.getnframes()), np.int16).astype(np.float32)
    except (wave.Error, EOFError, ValueError):
        sound = np.zeros(0, np.float32)
    if len(sound) < count:
        return [.15] * count
    levels = [float(np.abs(part).mean()) for part in np.array_split(sound, count)]
    top = max(levels) or 1.0
    return [max(.12, level / top) for level in levels]


class Recorder(QObject):
    level = Signal(float)
    full = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.source = None
        self.raw = bytearray()
        self.paused = False

    def start(self):
        """Пусто — пошла запись; иначе почему нет."""
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices
        except ImportError:
            return "Звук недоступен"
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            return "Микрофон не найден"
        form = QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        if not device.isFormatSupported(form):
            form = device.preferredFormat()
        self.kind = {QAudioFormat.UInt8: "u1", QAudioFormat.Int16: "i2", QAudioFormat.Int32: "i4",
                     QAudioFormat.Float: "f4"}.get(form.sampleFormat(), "i2")
        self.rate, self.channels = form.sampleRate(), max(1, form.channelCount())
        self.raw, self.paused = bytearray(), False
        self.source = QAudioSource(device, form, self)
        self.pipe = self.source.start()
        if self.pipe is None:
            self.source = None
            return "Микрофон занят или запрещён в настройках системы"
        self.pipe.readyRead.connect(self.read)
        return ""

    def read(self):
        data = bytes(self.pipe.readAll())
        if self.paused:                 # на паузе микрофон слушаем, но не пишем
            return
        self.raw += data
        sound = self.convert(data)
        if len(sound):
            from ..lazynp import np
            self.level.emit(min(1.0, float(np.abs(sound).mean()) * 9))
        if self.seconds() >= LONGEST:
            self.full.emit()

    def convert(self, data):
        from ..lazynp import np
        size = int(self.kind[1])
        data = data[:len(data) - len(data) % (size * self.channels)]
        sound = np.frombuffer(data, self.kind).astype(np.float32)
        if self.kind == "u1":
            sound = (sound - 128) / 128
        elif self.kind != "f4":
            sound = sound / float(2 ** (size * 8 - 1))
        return sound.reshape(-1, self.channels).mean(axis=1)

    def seconds(self):
        return len(self.raw) / (int(self.kind[1]) * self.channels * self.rate) if self.source else 0

    def stop(self):
        """(wav, секунды). Пустые байты, если записывать было нечего."""
        if not self.source:
            return b"", 0
        from ..lazynp import np
        seconds = self.seconds()
        self.source.stop()
        self.source = None
        sound = self.convert(bytes(self.raw))
        self.raw = bytearray()
        if seconds < .5 or not len(sound):
            return b"", 0
        samples = (np.clip(sound, -1, 1) * 32767).astype(np.int16).tobytes()
        return pack(samples, self.rate), seconds


class Player(QObject):
    moved = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sink, self.playing, self.share = None, None, 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(60)
        self.clock.timeout.connect(self.tick)

    def toggle(self, key, data):
        again = self.playing == key
        self.stop()
        if again:
            return ""
        try:
            from PySide6.QtMultimedia import QAudioFormat, QAudioSink, QMediaDevices
            with wave.open(io.BytesIO(data)) as file:
                rate, frames = file.getframerate(), file.readframes(file.getnframes())
        except (ImportError, wave.Error, EOFError):
            return "Не получилось проиграть"
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            return "Нет устройства вывода звука"
        form = QAudioFormat()
        form.setSampleRate(rate)
        form.setChannelCount(1)
        form.setSampleFormat(QAudioFormat.Int16)
        self.buffer = QBuffer(self)
        self.buffer.setData(QByteArray(frames))
        self.buffer.open(QIODevice.ReadOnly)
        self.total = max(1, len(frames))
        self.sink = QAudioSink(device, form, self)
        self.sink.start(self.buffer)
        self.playing, self.share = key, 0.0
        self.clock.start()
        self.moved.emit()
        return ""

    def tick(self):
        if not self.sink:
            return
        self.share = min(1.0, self.buffer.pos() / self.total)
        if self.buffer.atEnd():
            self.stop()
        self.moved.emit()

    def stop(self):
        self.clock.stop()
        if self.sink:
            self.sink.stop()
            self.sink = None
        self.playing, self.share = None, 0.0
        self.moved.emit()
