"""Плеер из нескольких дорожек: рояль, голос, струнные. Громкость каждой меняется прямо во время игры.

Дорожки сведены заранее и лежат в памяти, поэтому нагрузка одна и та же, хоть играет один рояль, хоть
оркестр с голосом: сложить два-три готовых куска. Звук подаётся из своего потока, и подвисание окна
его не рвёт. Снаружи ведёт себя как QMediaPlayer: те же вызовы и те же сигналы.
Нет звуковой карты или она не берёт наш формат — дорожки сводятся в файл и играет обычный плеер."""
import os
import threading
import time

import numpy as np
from PySide6.QtCore import QMetaObject, QObject, Qt, QThread, QTimer, QUrl, Signal, Slot
from PySide6.QtMultimedia import QAudioFormat, QAudioOutput, QAudioSink, QMediaDevices, QMediaPlayer

RATE = 44100
BUFFER = .24                 # с: запас, который переживает любую паузу окна
EDGE = int(.012 * RATE)      # плавное начало и конец, без щелчка
KNEE = .82


def blend(stems, gains, last, a, size):
    """Кусок смеси (size, 2) float32. Громкость идёт от прежней к новой плавно внутри куска."""
    out = np.zeros((size, 2), np.float32)
    for name, wave in stems.items():
        one, two = last.get(name, gains.get(name, 1.0)), gains.get(name, 1.0)
        piece = wave[a:a + size]
        if not len(piece) or one == two == 0:
            continue
        if one == two:
            out[:len(piece)] += piece * np.float32(two / 32768)
        else:
            ramp = np.linspace(one, two, size, dtype=np.float32)[:len(piece), None] / 32768
            out[:len(piece)] += piece * ramp
    loud = np.abs(out)
    if loud.max(initial=0) > KNEE:              # сделали погромче — мягкий потолок вместо хрипа
        over = loud > KNEE
        out[over] = np.sign(out[over]) * (KNEE + (1 - KNEE) * np.tanh((loud[over] - KNEE) / (1 - KNEE)))
    return out


class Feeder(QObject):
    """Живёт в своём потоке: держит звуковую карту и подливает ей смесь."""
    ended = Signal()
    broken = Signal()

    def __init__(self):
        super().__init__()
        self.stems, self.gains, self.last = {}, {}, {}
        self.length = 0
        self.lock = threading.Lock()
        self.goal, self.at, self.start_at = 0, 0, 0
        self.heard, self.mark, self.on = 0, 0.0, False
        self.sink = self.device = self.timer = None
        self.first = False

    @Slot()
    def go(self):
        self.drop()
        card, form = QMediaDevices.defaultAudioOutput(), QAudioFormat()
        form.setSampleRate(RATE)
        form.setChannelCount(2)
        form.setSampleFormat(QAudioFormat.Int16)
        if card.isNull() or not card.isFormatSupported(form):
            self.on = False
            return self.broken.emit()
        self.sink = QAudioSink(card, form, self)
        self.sink.setBufferSize(int(RATE * BUFFER) * 4)
        self.device = self.sink.start()
        if self.device is None:
            self.on = False
            self.drop()
            return self.broken.emit()
        self.at = self.start_at = self.goal
        self.first, self.last = True, dict(self.gains)
        self.heard, self.mark = self.goal, time.perf_counter()
        if self.timer is None:
            self.timer = QTimer(self)
            self.timer.setTimerType(Qt.PreciseTimer)
            self.timer.setInterval(12)
            self.timer.timeout.connect(self.pour)
        self.timer.start()
        self.pour()

    @Slot()
    def halt(self):
        if self.sink and self.timer and self.timer.isActive():
            for level in (.5, .2, 0):
                self.sink.setVolume(level)
                QThread.msleep(4)
        self.drop()

    def drop(self):
        if self.timer:
            self.timer.stop()
        if self.sink:
            self.sink.reset()
            self.sink.deleteLater()
        self.sink = self.device = None

    @Slot()
    def close(self):
        self.drop()
        self.thread().quit()

    def pour(self):
        if not self.device or not self.on:
            return
        size = self.sink.bytesFree() // 4
        if size >= 256 and self.at < self.length + RATE // 2:
            with self.lock:
                out = blend(self.stems, self.gains, self.last, self.at, size)
                self.last = dict(self.gains)
            if self.first:
                edge = min(EDGE, size)
                out[:edge] *= np.linspace(0, 1, edge, dtype=np.float32)[:, None]
                self.first = False
            self.device.write((out * 32767).astype("<i2").tobytes())
            self.at += size
        # слышно то, что уже ушло из запаса карты: так точнее, чем счётчик, у каждой системы свой
        played = max(self.start_at, self.at - max(0, self.sink.bufferSize() - self.sink.bytesFree()) // 4)
        now = time.perf_counter()
        if played != self.heard:
            self.heard, self.mark = min(played, self.at), now
        if self.heard >= self.length:
            self.on = False
            self.ended.emit()


class StemPlayer(QObject):
    """setStems — играть дорожки; setSource — обычный файл (запись)."""
    mediaStatusChanged = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.plain, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.plain.setAudioOutput(self.output)
        self.plain.mediaStatusChanged.connect(lambda status: self.mediaStatusChanged.emit(status))
        self.mode, self.thread_, self.feeder = "plain", None, None
        self.state, self.place, self.spare = QMediaPlayer.StoppedState, 0, ""
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(350)
        self.later.timeout.connect(self.fall_back)

    # --- что играть ---
    def setSource(self, url):
        self.quiet()
        self.mode = "plain"
        self.plain.setSource(url)

    def setStems(self, stems, gains, spare=""):
        """stems — {имя: int16 (N, 2)}; spare — куда свести файлом, если своей картой играть нельзя."""
        self.quiet()
        self.plain.setSource(QUrl())
        self.spare = spare
        self.wake()
        with self.feeder.lock:
            self.feeder.stems = dict(stems)
            self.feeder.gains = dict(gains)
            self.feeder.length = max((len(w) for w in stems.values()), default=0)
        self.place, self.mode = 0, "stems"
        card = QMediaDevices.defaultAudioOutput()
        if card.isNull():
            return self.fall_back()
        QTimer.singleShot(0, self, self.loaded)

    def loaded(self):
        if self.mode == "stems":
            self.mediaStatusChanged.emit(QMediaPlayer.LoadedMedia)

    def wake(self):
        if self.feeder:
            return
        self.thread_, self.feeder = QThread(self), Feeder()
        self.feeder.moveToThread(self.thread_)
        self.feeder.ended.connect(self.over)
        self.feeder.broken.connect(self.fall_back)
        self.thread_.start(QThread.TimeCriticalPriority)

    def setGain(self, name, value):
        if self.feeder:
            with self.feeder.lock:
                self.feeder.gains[name] = float(value)
        if self.mode == "file":           # файл сводится заново, когда ползунок остановился
            self.later.start()

    # --- управление, как у QMediaPlayer ---
    def play(self):
        if self.mode != "stems":
            return self.plain.play()
        if self.state != QMediaPlayer.PlayingState:
            if self.place >= self.feeder.length:
                self.place = 0
            self.state = QMediaPlayer.PlayingState
            self.launch()

    def launch(self):
        feeder = self.feeder
        feeder.goal = feeder.heard = self.place
        feeder.mark, feeder.on = time.perf_counter() + .03, True
        QMetaObject.invokeMethod(feeder, "go", Qt.QueuedConnection)

    def pause(self):
        if self.mode != "stems":
            return self.plain.pause()
        if self.state == QMediaPlayer.PlayingState:
            self.place = self.frame()
            self.state = QMediaPlayer.PausedState
            self.feeder.on = False
            QMetaObject.invokeMethod(self.feeder, "halt", Qt.QueuedConnection)

    def quiet(self):
        if self.mode == "stems":
            self.pause()
        else:
            self.plain.stop()
        self.state = QMediaPlayer.StoppedState

    def frame(self):
        """Отсчёт, который слышно сейчас: карта отвечает шагами, между ними досчитываем."""
        if self.state != QMediaPlayer.PlayingState:
            return self.place
        feeder = self.feeder
        ahead = max(0.0, min(.06, time.perf_counter() - feeder.mark))
        return min(feeder.length, feeder.heard + int(ahead * RATE))

    def position(self):
        return self.plain.position() if self.mode != "stems" else int(self.frame() * 1000 / RATE)

    def setPosition(self, ms):
        if self.mode != "stems":
            return self.plain.setPosition(ms)
        self.place = max(0, min(self.feeder.length, int(ms * RATE / 1000)))
        if self.state == QMediaPlayer.PlayingState:
            self.launch()

    def duration(self):
        return self.plain.duration() if self.mode != "stems" else int(self.feeder.length * 1000 / RATE)

    def playbackState(self):
        return self.plain.playbackState() if self.mode != "stems" else self.state

    def source(self):
        return self.plain.source()

    def over(self):
        if self.mode == "stems" and self.state == QMediaPlayer.PlayingState:
            self.place, self.state = self.feeder.length, QMediaPlayer.StoppedState
            QMetaObject.invokeMethod(self.feeder, "halt", Qt.QueuedConnection)
            self.mediaStatusChanged.emit(QMediaPlayer.EndOfMedia)

    def fall_back(self):
        """Своей картой не вышло: сводим в файл, дальше играет обычный плеер."""
        if self.feeder is None or self.mode != "stems":      # весть опоздала: плеер уже закрыт или уже перешёл на файл
            return
        from .. import voice
        playing = self.playbackState() == QMediaPlayer.PlayingState
        place = self.position()
        with self.feeder.lock:
            stems, gains, length = self.feeder.stems, dict(self.feeder.gains), self.feeder.length
        self.state = QMediaPlayer.StoppedState
        self.mode = "file"
        target = self.spare or os.path.join(os.path.dirname(__file__), "mix.wav")
        self.plain.setSource(QUrl())
        voice.write_audio(blend(stems, gains, gains, 0, length).T, target, "wav")
        self.plain.setSource(QUrl.fromLocalFile(target))
        if place or playing:
            self.plain.setPosition(place)
        if playing:
            self.plain.play()

    def shutdown(self):
        self.later.stop()
        self.quiet()
        if self.thread_:
            QMetaObject.invokeMethod(self.feeder, "close", Qt.QueuedConnection)
            self.thread_.wait(1500)
            self.thread_ = self.feeder = None
