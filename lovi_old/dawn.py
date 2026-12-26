"""Смена темы «Рассвет»: светлая встаёт снизу, как утро, тёмная опускается сверху, как вечер, по кромке идёт тёплый свет."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import QWidget

from .widgets import animate, reduced_motion

DURATION, SOFT, AWAY = 1100, 150, 190     # мс; полуширина мягкой кромки; откуда кромка приходит за краем окна
MORNING, EVENING = ("#FFD696", "#FF8A5C"), ("#9A8FD8", "#FF785A")


def _ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


class Dawn(QWidget):
    """Оба вида окна сняты заранее, и живое окно под ними во время показа не перерисовывается: кадр стоит копейки.

    Создаётся до перекраски окна, start() вызывается после."""

    def __init__(self, window):
        super().__init__(window)
        self.t, self.anim, self.done, self.light = 0.0, None, None, True
        self.old, self.new = window.grab(), None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)
        self.setGeometry(window.rect())
        self.hide()

    def start(self, light, done):
        """light — встаёт ли светлая тема."""
        self.light, self.done = light, done
        self.new = self.parentWidget().grab()
        self.band = QPixmap()
        self.show()
        self.raise_()
        self.anim = animate(self, 0.0, 1.0, 180 if reduced_motion() else DURATION, self._step, QEasingCurve.Linear, self.finish)

    def finish(self):
        if self.done is None:
            self.hide()
            return self.deleteLater()
        done, self.done = self.done, None
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        self.hide()
        self.deleteLater()
        done()

    def _step(self, value):
        self.t = value
        self.update()

    def edge(self):
        run = (self.height() + 2 * AWAY) * _ease(self.t)
        return self.height() + AWAY - run if self.light else run - AWAY

    def paintEvent(self, _):
        if self.new is None:
            return
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)       # углы окна прозрачные, их тоже надо перерисовать
        wide, high, scale = self.width(), self.height(), self.old.devicePixelRatio()
        at = self.edge()
        top, low = max(0, math.floor(at - SOFT)), min(high, math.ceil(at + SOFT))

        def piece(shot, a, b):
            if b > a:
                p.drawPixmap(QRectF(0, a, wide, b - a), shot, QRectF(0, a * scale, wide * scale, (b - a) * scale))
        above, below = (self.old, self.new) if self.light else (self.new, self.old)
        piece(above, 0, min(top, high))
        piece(below, max(low, 0), high)
        if low > top:                       # только эта полоса смешивается из двух снимков
            piece(self.new, top, low)
            if self.band.isNull():
                self.band = QPixmap(math.ceil(wide * scale), math.ceil(2 * (SOFT + 2) * scale))
                self.band.setDevicePixelRatio(scale)
            self.band.fill(Qt.transparent)
            q = QPainter(self.band)
            q.drawPixmap(QRectF(0, 0, wide, low - top), self.old, QRectF(0, top * scale, wide * scale, (low - top) * scale))
            veil = QLinearGradient(0, at - SOFT - top, 0, at + SOFT - top)
            for n in range(9):
                k = n / 8
                k = k * k * (3 - 2 * k)
                veil.setColorAt(n / 8, QColor(0, 0, 0, round(255 * (1 - k if self.light else k))))
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
            q.fillRect(QRectF(0, 0, wide, low - top), veil)
            q.end()
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.drawPixmap(QRectF(0, top, wide, low - top), self.band, QRectF(0, 0, wide * scale, (low - top) * scale))
        glow = math.sin(math.pi * self.t)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)   # свет не вылезает за скруглённые углы
        centre = QPointF(wide / 2, at + (60 if self.light else -60))
        first, second = (QColor(c) for c in (MORNING if self.light else EVENING))
        ball = QRadialGradient(centre, max(700, wide * .7))
        for spot, colour, power in ((0, first, .42 if self.light else .2), (.35, second, .2 if self.light else .13), (1, second, 0)):
            colour = QColor(colour)
            colour.setAlphaF(power * glow)
            ball.setColorAt(spot, colour)
        p.fillRect(self.rect(), ball)
        p.end()
