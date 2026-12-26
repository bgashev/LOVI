"""Эквалайзер плеера: семь ручек, соединённых живой линией, и вывод звука через фильтр."""
import threading

import numpy as np
from PySide6.QtCore import QCoreApplication, QMetaObject, QObject, QPointF, QRectF, Qt, QThread, QTimer, Signal, Slot
from PySide6.QtGui import QColor, QCursor
from PySide6.QtMultimedia import QAudioBuffer, QAudioBufferOutput, QAudioFormat, QAudioSink, QMediaDevices, QMediaPlayer, QtAudio
from PySide6.QtWidgets import QMenu, QWidget

from ..parts import font
from ..showcase import glass_lens
from ..toolparts import painter
from ..widgets import T, button, round_menu
from .eqdsp import BANDS, LIMIT, NAMES, PRESETS, Equalizer
from .mixer import LEAD, Mixer
from .tonedsp import Shifter

RATE = 48000


class Pump(QObject):
    """Живёт в своём потоке: рисование окна больше не может задержать звук."""
    broken = Signal()
    AHEAD, IDLE = .08, 3.0          # столько отдаём карте вперёд; столько ждём на паузе, прежде чем её отпустить

    def __init__(self, card, form, mixer, make):
        super().__init__()
        self.card, self.form, self.mixer, self.make = card, form, mixer, make
        self.sink = self.device = self.timer = None
        self.still, self.ready = 0.0, threading.Event()

    @Slot()
    def open(self):
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.tick)
        self.sink = QAudioSink(self.card, self.form, self)
        self.sink.setBufferSize(int(self.mixer.rate * .12) * 8)
        self.wake()
        self.ready.set()

    @Slot()
    def wake(self):
        if self.sink is None:
            return
        self.still = 0.0
        if self.device is None:
            self.device = self.sink.start()
            if self.device is None:
                return self.broken.emit()
        if not self.timer.isActive():
            self.timer.start()
        self.tick()

    @Slot()
    def close(self):
        if self.timer:
            self.timer.stop()
        if self.sink:
            if self.device is not None and not self.mixer.quiet:        # закрыли посреди песни: тоже без щелчка
                self.mixer.hold(False)
                self.device.write(self.mixer.pull(self.mixer.edge).tobytes())
                QThread.msleep(round(self.AHEAD * 1000) + 20)
            self.sink.stop()
            self.sink.deleteLater()
        self.sink = self.device = None

    @Slot(QAudioBuffer)
    def take(self, buffer):
        if not buffer.isValid() or buffer.format().sampleFormat() != QAudioFormat.Float or buffer.format().channelCount() != 2:
            return
        data = np.frombuffer(bytes(buffer.constData()), np.float32)
        if len(data) and len(data) % 2 == 0:
            self.mixer.feed(self.make(data.reshape(-1, 2)))

    @Slot()
    def tick(self):
        if self.device is None:
            return
        if self.sink.state() == QtAudio.State.StoppedState:         # карту выдернули или заняли
            self.timer.stop()
            self.device = None
            return self.broken.emit()
        free = self.sink.bytesFree() // 8
        n = min(free, int(self.mixer.rate * self.AHEAD) - (self.sink.bufferSize() // 8 - free))
        if n > 0:
            self.device.write(self.mixer.pull(n).tobytes())
        if self.mixer.quiet:
            self.still += .01
            if self.still > self.IDLE:
                self.timer.stop()
                self.sink.stop()
                self.device = None
        else:
            self.still = 0.0


class Pipe(QObject):
    """Музыка всегда, а фильм при эквалайзере идут так: плеер → фильтр → запас → звуковая карта."""
    woken = Signal()

    def __init__(self, player, output):
        super().__init__(player)
        self.player, self.output = player, output
        self.eq = Equalizer(RATE)
        self.shift = Shifter()  # тон и темп
        self.on, self.guard = False, threading.Lock()
        self.format = QAudioFormat()
        self.format.setSampleRate(RATE)
        self.format.setChannelCount(2)
        self.format.setSampleFormat(QAudioFormat.Float)
        self.tap = QAudioBufferOutput(self.format, self)
        # Отвод подключён всегда, с самого начала: если подключать его посреди песни,
        # плеер FFmpeg перестаёт давать звук до следующей перемотки или файла.
        player.setAudioBufferOutput(self.tap)
        self.mixer, self.pump, self.thread_ = Mixer(RATE), None, None
        self.cards, self.card = QMediaDevices(self), None
        self.cards.audioOutputsChanged.connect(self.moved)
        app = QCoreApplication.instance()
        if app:
            app.aboutToQuit.connect(self.close)

    @property
    def lag(self):
        """На сколько мс слышимое позади часов плеера."""
        return round((LEAD + Pump.AHEAD) * 1000) if self.on else 0

    def tune(self, gains, semitones, rate):
        with self.guard:
            self.eq.set(gains)
            self.shift.set(semitones, rate)

    def make(self, data):
        with self.guard:
            data = self.shift.process(data)
            return data if self.eq.flat else self.eq.process(data)

    def start(self):
        """False, если звуковая карта не берёт такой поток."""
        if self.on:
            return True
        card = QMediaDevices.defaultAudioOutput()
        if card.isNull() or not card.isFormatSupported(self.format):
            return False
        self.mixer = Mixer(RATE)
        self.volume()
        self.mixer.volume = self.mixer.goal
        with self.guard:
            self.eq.reset()
            self.shift.reset()
        self.card, self.thread_ = card, QThread()
        self.pump = Pump(card, self.format, self.mixer, self.make)
        self.pump.moveToThread(self.thread_)
        self.thread_.started.connect(self.pump.open)
        self.woken.connect(self.pump.wake)
        self.pump.broken.connect(self.lost)
        self.tap.audioBufferReceived.connect(self.pump.take)
        self.on = True
        self.player.setAudioOutput(None)
        self.play(self.player.playbackState() == QMediaPlayer.PlayingState)
        self.thread_.start(QThread.TimeCriticalPriority)
        self.pump.ready.wait(.35)       # карта просыпается первой, иначе начало песни пришлось бы догонять
        return True

    def close(self):
        """Поток и карта; сам плеер не трогаем."""
        if not self.on:
            return
        self.on = False
        self.tap.audioBufferReceived.disconnect(self.pump.take)
        self.woken.disconnect(self.pump.wake)
        QMetaObject.invokeMethod(self.pump, "close", Qt.BlockingQueuedConnection)
        self.thread_.quit()
        self.thread_.wait(2000)
        self.pump = self.thread_ = None

    def stop(self):
        if self.on:
            self.close()
            self.player.setAudioOutput(self.output)

    def lost(self):
        """Карта пропала: пробуем новую по умолчанию, иначе обычным путём."""
        if self.on:
            playing = self.mixer.playing
            self.close()
            if self.start():
                self.play(playing)
            else:
                self.player.setAudioOutput(self.output)

    def moved(self):
        """Подключили наушники: звук уходит туда же, куда у всей системы."""
        if self.on and self.card is not None and QMediaDevices.defaultAudioOutput().id() != self.card.id():
            self.lost()

    def play(self, on, ending=False):
        self.mixer.hold(on, ending)
        if on or ending:
            self.woken.emit()

    def volume(self):
        self.mixer.goal = 0.0 if self.output.isMuted() else float(self.output.volume())

    def clear(self):
        """Перемотка и новый файл: старое не доигрываем."""
        self.mixer.clear()
        with self.guard:
            self.eq.reset()
            self.shift.reset()


class EqPanel(QWidget):
    """Семь вертикальных ползунков «Стекло» на всю высоту панели и пресеты под ними."""
    changed = Signal(tuple)

    def __init__(self, gains=(0,) * 7):
        super().__init__()
        self.gains = list(gains)
        self.grab_band = None
        self.setMinimumHeight(190)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Эквалайзер")
        self.presets = button("Пресеты", "soft", self.menu, menu=True)
        self.presets.setParent(self)
        self.presets.setFocusPolicy(Qt.NoFocus)
        self.presets.setStyleSheet("min-height: 32px; max-height: 32px; border-radius: 14px; "
                                   "padding: 0 12px;")
        self.presets.setFixedWidth(130)
        self.note = ""

    def resizeEvent(self, _):
        self.presets.move((self.width() - 130) // 2, self.height() - 34)

    def set(self, gains):
        self.gains = [float(g) for g in gains]
        self.update()
        self.changed.emit(tuple(self.gains))

    def track(self):
        """Верх и низ хода ручки."""
        return 36.0, min(self.height() - 74.0, 340.0)

    def spot(self, i):
        cell = self.width() / len(BANDS)
        top, low = self.track()
        return QPointF(cell * (i + .5), (top + low) / 2 - self.gains[i] / LIMIT * (low - top) / 2)

    def band(self, x):
        return max(0, min(len(BANDS) - 1, int(x / max(1, self.width() / len(BANDS)))))

    def menu(self):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(name): gains for name, gains in PRESETS.items()}
        chosen = menu.exec(QCursor.pos())
        if chosen:
            self.set(actions[chosen])

    def drag(self, point):
        if self.grab_band is not None:
            top, low = self.track()
            value = ((top + low) / 2 - point.y()) / ((low - top) / 2) * LIMIT
            self.gains[self.grab_band] = float(round(max(-LIMIT, min(LIMIT, value))))
            self.update()
            self.changed.emit(tuple(self.gains))

    def mousePressEvent(self, event):
        self.grab_band = self.band(event.position().x())
        self.drag(event.position())

    def mouseMoveEvent(self, event):
        self.drag(event.position())

    def mouseReleaseEvent(self, _):
        self.grab_band = None

    def mouseDoubleClickEvent(self, event):
        self.gains[self.band(event.position().x())] = 0.0
        self.set(self.gains)

    def paintEvent(self, _):
        p = painter(self)
        top, low = self.track()
        for i in range(len(BANDS)):
            point = self.spot(i)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(point.x() - 11, top - 14, 22, low - top + 28), 11, 11)
            glass_lens(p, QRectF(point.x() - 9, point.y() - 14, 18, 28), 9)
            p.setFont(font(11, False))
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(point.x() - 24, low + 18, 48, 16), Qt.AlignCenter, NAMES[i])
            p.setPen(QColor(T["fg"] if self.gains[i] else T["mu"]))
            p.drawText(QRectF(point.x() - 24, 0, 48, 16), Qt.AlignCenter,
                       f"{self.gains[i]:+.0f}" if self.gains[i] else "0")
        if self.note:
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(0, low + 38, self.width(), 34), Qt.TextWordWrap | Qt.AlignHCenter,
                       self.note)
