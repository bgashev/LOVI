"""Капсула экспорта: пока ролик собирается, стоит на месте кнопки «Сохранить».

Текст лежит на чистом фоне, ход — полоской снизу. У каждой цифры своя ячейка: капсула не шевелится, меняется только сама цифра."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace
from ..hotkey.board import blend
from ..studio import face, text
from ..widgets import T, reduced_motion
from .theme import CORNER, dark

HIGH, HOLD, SLANT = 38, 1.4, 3
WIDE, CROSS = 112, 28


def cells(p, right, value, size, color, weight):
    """Число по ячейкам, прижатое к правому краю: «11» и «44» занимают одно и то же место."""
    font = face(size, weight, True)
    metrics = QFontMetricsF(font)
    digit = max(metrics.horizontalAdvance(c) for c in "0123456789")
    p.setFont(font)
    p.setPen(QColor(color))
    for char in reversed(value):
        wide = digit if char.isdigit() else metrics.horizontalAdvance(char)
        right -= wide
        p.drawText(QRectF(right - 2, 0, wide + 4, HIGH - 2), Qt.AlignCenter, char)


def room(value, size, weight):
    metrics = QFontMetricsF(face(size, weight, True))
    digit = max(metrics.horizontalAdvance(c) for c in "0123456789")
    return math.ceil(sum(digit if c.isdigit() else metrics.horizontalAdvance(c) for c in value))


class ExportPill(QWidget):
    def __init__(self, parent, stop, done):
        super().__init__(parent)
        self.stop, self.done = stop, done
        self.busy, self.ready, self.hot = False, False, False
        self.share = self.shown = 0.0
        self.born = self.finished = 0.0
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.setMouseTracking(True)
        self.setAccessibleName("Экспорт")
        self.setFixedSize(WIDE, HIGH)
        self.hide()

    def start(self):
        self.busy, self.ready, self.hot = True, False, False
        self.share = self.shown = 0.0
        self.born = time.monotonic()
        self.clock.start()

    def set(self, share):
        self.share = max(self.share, min(1.0, float(share)))
        self.setAccessibleName(f"Экспорт, {round(self.share * 100)}%")

    def finish(self, ok):
        """Собралось — миг показываем «Готово»; остановили или ошибка — уходим сразу."""
        if not ok:
            return self.leave()
        self.ready, self.share, self.finished = True, 1.0, time.monotonic()
        self.setCursor(Qt.ArrowCursor)
        self.update()

    def leave(self):
        self.clock.stop()
        self.busy = False
        self.hide()
        self.done()

    def step(self):
        before = self.shown
        self.shown = self.share if reduced_motion() else self.shown + (self.share - self.shown) * .18
        if self.ready and time.monotonic() - self.finished > HOLD:
            return self.leave()
        if abs(self.shown - before) > .0004 or time.monotonic() - self.born < .4 or self.ready:
            self.update()

    def cross(self):
        return QRectF(self.width() - CROSS - 5, 5, CROSS, CROSS)

    def mouseMoveEvent(self, event):
        hot = not self.ready and self.cross().contains(event.position())
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip("Остановить экспорт" if hot else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = False
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and not self.ready and self.cross().contains(event.position()):
            self.stop()

    def paintEvent(self, _):
        with dark():
            p = QPainter(self)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            p.setOpacity(1.0 if reduced_motion() else min(1.0, .2 + (time.monotonic() - self.born) / .25))
            box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
            shell = QPainterPath()
            shell.addRoundedRect(box, CORNER, CORNER)
            p.fillPath(shell, QColor(T["card"]))
            p.setPen(QPen(QColor(T["ok"] if self.ready else T["line"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shell)
            # ход: полоска по нижнему краю, конец срезан наискось, как в знаке Cut
            p.save()
            p.setClipPath(shell)
            low, edge = HIGH - 3.5, (self.width() + SLANT) * self.shown
            p.fillRect(QRectF(0, low, self.width(), 3.5), QColor(T["soft"]))
            bar = QPainterPath()
            bar.addPolygon([QPointF(-1, low), QPointF(edge, low), QPointF(edge - SLANT, HIGH), QPointF(-1, HIGH)])
            p.fillPath(bar, QColor(T["ok" if self.ready else "fg"]))
            p.restore()
            if self.ready:
                text(p, QRectF(0, 0, self.width(), HIGH - 2), "Готово", 13, T["fg"], 700, True)
                return
            value = f"{min(99, round(self.share * 100))}%"            # посередине между левым краем и «стоп»
            cells(p, (self.cross().left() + room(value, 15, 800)) / 2, value, 15, T["fg"], 800)
            button = self.cross()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]) if self.hot else QColor(T["soft"]))
            p.drawRoundedRect(button, CORNER - 2, CORNER - 2)
            p.setBrush(QColor(T["bg" if self.hot else "fg"]))
            p.drawRoundedRect(QRectF(button.center().x() - 4.5, button.center().y() - 4.5, 9, 9), 2, 2)
