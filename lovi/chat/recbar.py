"""Запись голосового: полоса «идёт запись», обрезка краёв перед отправкой и подсказка «вверх — без рук»."""
import io
import math
import time
import wave

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square
from .sound import bars, pack

SHORTEST = .5          # короче полсекунды не обрезаем


def length(data):
    with wave.open(io.BytesIO(data)) as file:
        return file.getnframes() / max(1, file.getframerate())


def cut(data, start, end):
    """Кусок записи от доли start до доли end: (wav, секунды)."""
    with wave.open(io.BytesIO(data)) as file:
        rate, frames = file.getframerate(), file.readframes(file.getnframes())
    total = len(frames) // 2
    a, b = int(total * start), int(total * end)
    return pack(frames[a * 2:b * 2], rate), (b - a) / rate


def clock(seconds):
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


class Wave(QWidget):
    """Живая волна во время записи."""

    def __init__(self, parent):
        super().__init__(parent)
        self.levels, self.began, self.stopped = [], 0.0, None
        self.smooth = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.flow)

    def flow(self):
        goal = self.levels[-1] if self.levels and self.stopped is None else 0.0
        self.smooth += (goal - self.smooth) * .18
        self.update()

    def showEvent(self, _):
        self.smooth = 0.0
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    def passed(self):
        return (self.stopped or time.monotonic()) - self.began

    def hold(self, paused):
        if paused and self.stopped is None:
            self.stopped = time.monotonic()
        elif not paused and self.stopped is not None:
            self.began += time.monotonic() - self.stopped
            self.stopped = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        paused = self.stopped is not None
        p.setBrush(QColor(T["mu" if paused else "ac"]))
        pulse = 7 if paused else 7 + 2 * (int(time.monotonic() * 2) % 2)
        p.drawEllipse(square(18, self.height() / 2, pulse))
        text(p, QRectF(32, 0, 40, self.height()), clock(self.passed()), 13, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        self.ribbon(p, paused)

    def ribbon(self, p, paused):
        """«Лента»: три переливающиеся волны, чем громче голос, тем выше гребни."""
        left, wide, mid = 74.0, self.width() - 90.0, self.height() / 2
        if wide < 20:
            return
        turn = self.passed() * 5
        p.setBrush(Qt.NoBrush)
        base = QColor(T["mu" if paused else "ac"])
        for alpha, waves, shift in ((.35, 2.3, 4.0), (.55, 4.2, 2.0), (.95, 3.0, 0.0)):
            path = QPainterPath()
            for n in range(int(wide // 3) + 1):
                share = n * 3 / wide
                high = math.sin(share * waves * math.tau + turn + shift) * math.sin(math.pi * share)
                point = QPointF(left + share * wide, mid + high * (1.5 + self.smooth * 14))
                path.lineTo(point) if n else path.moveTo(point)
            colour = QColor(base)
            colour.setAlphaF(alpha)
            p.setPen(QPen(colour, 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)


class Trim(QWidget):
    """Готовая запись: тянешь ручки по краям — остаётся то, что между ними."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAccessibleName("Обрезать запись")
        self.setCursor(Qt.SizeHorCursor)
        self.data, self.seconds, self.levels = b"", 0.0, []
        self.start, self.end, self.drag, self.share = 0.0, 1.0, None, None
        self.hide()

    def load(self, data):
        self.data, self.seconds = data, length(data)
        self.levels = bars(data, 64)
        self.start, self.end, self.share = 0.0, 1.0, None
        self.update()

    def track(self):
        return QRectF(16, 5, self.width() - 78, self.height() - 10)

    def x(self, share):
        return self.track().x() + self.track().width() * share

    def result(self):
        """(wav, секунды) того, что осталось."""
        if self.start <= 0 and self.end >= 1:
            return self.data, self.seconds
        return cut(self.data, self.start, self.end)

    def move_to(self, point):
        share = min(1.0, max(0.0, (point - self.track().x()) / max(1.0, self.track().width())))
        room = min(1.0, SHORTEST / max(SHORTEST, self.seconds))
        if self.drag == "start":
            self.start = min(share, self.end - room)
        elif self.drag == "end":
            self.end = max(share, self.start + room)
        self.update()

    def mousePressEvent(self, event):
        x = event.position().x()
        self.drag = "start" if abs(x - self.x(self.start)) <= abs(x - self.x(self.end)) else "end"
        self.move_to(x)

    def mouseMoveEvent(self, event):
        if self.drag:
            self.move_to(event.position().x())

    def mouseReleaseEvent(self, _):
        self.drag = None

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        track = self.track()
        step = track.width() / max(1, len(self.levels))
        for n, level in enumerate(self.levels):
            inside = self.start <= (n + .5) / len(self.levels) <= self.end
            played = self.share is not None and (n + .5) / len(self.levels) <= self.start + (self.end - self.start) * self.share
            p.setBrush(QColor(T["fg" if played else "ac" if inside else "mu"]))
            p.setOpacity(1.0 if inside else .35)
            high = 4 + level * (track.height() - 8)
            p.drawRoundedRect(QRectF(track.x() + n * step, self.height() / 2 - high / 2, max(2.0, step - 2), high), 1, 1)
        p.setOpacity(1.0)
        for share in (self.start, self.end):
            grip = QRectF(self.x(share) - 4, 4, 8, self.height() - 8)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(grip, 4, 4)
            p.setBrush(QColor(T["on"]))
            p.drawRoundedRect(QRectF(grip.center().x() - 1, grip.center().y() - 6, 2, 12), 1, 1)
        text(p, QRectF(self.width() - 52, 0, 44, self.height()), clock(max(1, self.seconds * (self.end - self.start))),
             12, T["fg"], 800)


class Lift(QWidget):
    """Пока держишь микрофон: «потяни вверх — и отпускай»."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(40, 78)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.share = 0.0
        self.hide()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        icon(p, "lock", square(20, 22, 18), T["ac" if self.share >= 1 else "fg"], 2.2)
        bob = 3 * abs((time.monotonic() * 2) % 2 - 1)
        icon(p, "lift", square(20, 54 - bob - 6 * self.share, 18), T["ac"], 2.4)
