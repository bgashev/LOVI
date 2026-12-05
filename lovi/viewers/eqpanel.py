"""Эквалайзер плеера: семь ручек, соединённых живой линией, и вывод звука через фильтр."""
import numpy as np
from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QPainterPath, QPen
from PySide6.QtMultimedia import QAudioBufferOutput, QAudioFormat, QAudioSink, QMediaDevices
from PySide6.QtWidgets import QMenu, QWidget

from ..parts import font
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
    changed = Signal(tuple)

    def __init__(self, gains=(0,) * 7):
        super().__init__()
        self.gains = list(gains)
        self.grab_band = None
        self.setFixedHeight(148)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Эквалайзер")
        self.presets = button("Пресеты ▾", "soft", self.menu)
        self.presets.setParent(self)
        self.presets.setFocusPolicy(Qt.NoFocus)
        self.presets.setStyleSheet("min-height: 28px; max-height: 28px; border-radius: 14px; "
                                   "padding: 0 10px;")
        self.presets.setFixedWidth(112)
        self.note = ""

    def resizeEvent(self, _):
        self.presets.move(self.width() - 128, 8)

    def set(self, gains):
        self.gains = [float(g) for g in gains]
        self.update()
        self.changed.emit(tuple(self.gains))

    def spot(self, i):
        left, right = 40, self.width() - 150
        x = left + (right - left) * i / (len(BANDS) - 1)
        return QPointF(x, 70 - self.gains[i] / LIMIT * 50)

    def menu(self):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(name): gains for name, gains in PRESETS.items()}
        chosen = menu.exec(QCursor.pos())
        if chosen:
            self.set(actions[chosen])

    def drag(self, point):
        if self.grab_band is not None:
            value = (70 - point.y()) / 50 * LIMIT
            self.gains[self.grab_band] = float(round(max(-LIMIT, min(LIMIT, value))))
            self.update()
            self.changed.emit(tuple(self.gains))

    def mousePressEvent(self, event):
        x = event.position().x()
        near = min(range(len(BANDS)), key=lambda i: abs(self.spot(i).x() - x))
        if abs(self.spot(near).x() - x) < 30:
            self.grab_band = near
            self.drag(event.position())

    def mouseMoveEvent(self, event):
        self.drag(event.position())

    def mouseReleaseEvent(self, _):
        self.grab_band = None

    def mouseDoubleClickEvent(self, event):
        x = event.position().x()
        near = min(range(len(BANDS)), key=lambda i: abs(self.spot(i).x() - x))
        self.gains[near] = 0.0
        self.set(self.gains)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(0, 0, 0, -4), 18, 18)
        points = [self.spot(i) for i in range(len(BANDS))]
        for i, point in enumerate(points):
            p.setPen(QPen(QColor(T["line"]), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(point.x(), 20), QPointF(point.x(), 120))
        path = QPainterPath(points[0])
        for a, b in zip(points, points[1:]):
            middle = (a.x() + b.x()) / 2
            path.cubicTo(middle, a.y(), middle, b.y(), b.x(), b.y())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2.5))
        p.drawPath(path)
        p.setFont(font(11, False))
        for i, point in enumerate(points):
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(point, 7, 7)
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(point.x() - 30, 124, 60, 16), Qt.AlignCenter, NAMES[i])
            if self.gains[i]:
                p.setPen(QColor(T["fg"]))
                p.drawText(QRectF(point.x() + 8, point.y() - 18, 34, 14), Qt.AlignLeft,
                           f"{self.gains[i]:+.0f}")
        if self.note:
            p.setPen(QColor(T["mu"]))
            p.drawText(QRectF(self.width() - 132, 46, 120, 70), Qt.TextWordWrap | Qt.AlignHCenter,
                       self.note)
