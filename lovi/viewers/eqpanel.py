"""Эквалайзер плеера: семь ручек, соединённых живой линией, и вывод звука через фильтр."""
import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QAudioSink, QMediaDevices
from PySide6.QtWidgets import QMenu, QWidget

from ..parts import font
from ..showcase import glass_lens
from ..toolparts import painter
from ..widgets import T, button, round_menu
from .eqdsp import BANDS, LIMIT, NAMES, PRESETS, Equalizer
from .tonedsp import Shifter

RATE = 48000


class Pipe(QObject):
    """Пока эквалайзер включён, звук идёт: плеер → фильтр → звуковая карта."""

    def __init__(self, player, output):
        super().__init__(player)
        self.player, self.output = player, output
        self.eq = Equalizer(RATE)
        self.shift = Shifter()  # тон и темп
        self.on = False
        self.format = QAudioFormat()
        self.format.setSampleRate(RATE)
        self.format.setChannelCount(2)
        self.format.setSampleFormat(QAudioFormat.Float)
        self.tap = QAudioBufferOutput(self.format, self)
        self.tap.audioBufferReceived.connect(self.take)
        # Отвод подключён всегда, с самого начала: если подключать его посреди песни,
        # плеер FFmpeg перестаёт давать звук до следующей перемотки или файла.
        player.setAudioBufferOutput(self.tap)
        self.sink, self.device, self.pending = None, None, bytearray()
        self.timer = QTimer(self)
        self.timer.setInterval(15)
        self.timer.timeout.connect(self.flush)

    def start(self):
        """False, если звуковая карта не берёт такой поток."""
        if self.on:
            return True
        card = QMediaDevices.defaultAudioOutput()
        if card.isNull() or not card.isFormatSupported(self.format):
            return False
        self.sink = QAudioSink(card, self.format, self)
        self.sink.setBufferSize(RATE * 8 // 8)  # примерно 120 мс
        self.device = self.sink.start()
        if self.device is None:
            return False
        self.on = True
        self.volume()
        self.eq.reset()
        self.shift.reset()
        self.player.setAudioOutput(None)
        self.timer.start()
        return True

    def stop(self):
        if not self.on:
            return
        self.on = False
        self.timer.stop()
        self.player.setAudioOutput(self.output)
        self.sink.stop()
        self.sink.deleteLater()
        self.sink, self.device = None, None
        self.pending.clear()

    def volume(self):
        if self.sink:
            self.sink.setVolume(0.0 if self.output.isMuted() else self.output.volume())

    def clear(self):
        """Перемотка и пауза: старое не доигрываем."""
        self.pending.clear()
        self.eq.reset()
        self.shift.reset()

    def take(self, buffer):
        if not self.on or not buffer.isValid() or buffer.format().sampleFormat() != \
                QAudioFormat.Float:
            return
        data = np.frombuffer(bytes(buffer.constData()), np.float32)
        channels = buffer.format().channelCount()
        if channels != 2 or len(data) % 2:
            return
        # плеер отдаёт звук файла как есть, на скорости темпа: растягиваем сами
        self.shift.set(self.shift.semitones, self.player.playbackRate())
        data = self.shift.process(data.reshape(-1, 2))
        if not self.eq.flat:
            data = self.eq.process(data)
        self.pending += data.astype(np.float32).tobytes()
        del self.pending[:-RATE * 8]  # не копим больше секунды
        self.flush()

    def flush(self):
        if not self.device or not self.pending:
            return
        room = min(self.sink.bytesFree(), len(self.pending))
        room -= room % 8
        if room > 0:
            written = self.device.write(bytes(self.pending[:room]))
            if written > 0:
                del self.pending[:written]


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
