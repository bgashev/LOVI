"""Прощальная анимация «Капля падает»."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .brand import NAME
from .intro import clamp, ease_io, ease_out, mix
from .widgets import T, window_shape

LENGTH = 1.1


class Outro(QWidget):
    """Отдельное окно поверх места программы: само окно уже закрывается,
    а здесь доигрывает его снимок."""

    def __init__(self, source, drop_path):
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(NAME)
        self.setWindowIcon(source.windowIcon())
        self.shot = source.grab()
        self.shape = window_shape(source.rect())
        self.drop_path = drop_path
        self.t = 0.0
        self.started = None
        self.setGeometry(source.geometry())
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)

    def step(self):
        if self.started is None:  # отсчёт с первого тика: уборка перед ним не съест кадры
            self.started = time.monotonic()
        self.t = time.monotonic() - self.started
        if self.t >= LENGTH:
            self.timer.stop()
            self.close()
        else:
            self.update()

    def mousePressEvent(self, _):
        self.timer.stop()
        self.close()

    def paintEvent(self, _):
        t = self.t
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setClipPath(self.shape)
        w, h = self.width(), self.height()
        x, middle, floor = w / 2, h / 2, h - 35
        shrink = ease_io(clamp(t, 0, .45))
        fall = clamp(t, .5, .8) ** 3
        splash = clamp(t, .8, LENGTH)
        accent = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        p.setBrush(accent)

        if shrink < 1:  # окно стягивается в каплю
            big = max(w, h) * 1.7
            drop = self.drop_path(x, mix(middle, middle - 20, shrink), mix(big, 104, shrink),
                                  mix(big, 112, shrink), clamp(shrink, .7, 1))
            p.drawPath(drop)
            p.setClipPath(drop, Qt.IntersectClip)
            p.setOpacity(1 - clamp(shrink, 0, .55))
            p.drawPixmap(QPointF(0, 0), self.shot)
        elif fall < 1:  # падает
            p.drawPath(self.drop_path(x, mix(middle - 20, h - 50, fall), 104 - 36 * fall,
                                      112 + 70 * fall, 1))
        elif splash < 1:  # лужица и круги
            rest = 1 - splash
            p.drawEllipse(QPointF(x, floor), (170 * ease_out(splash) + 40 * rest) / 2,
                          25 * rest)
            p.setBrush(Qt.NoBrush)
            for i in range(2):
                k = clamp(splash, i * .2, 1)
                color = QColor(accent)
                color.setAlphaF(.8 * (1 - k))
                p.setPen(QPen(color, 3))
                radius = 340 * ease_out(k)
                p.drawEllipse(QRectF(x - radius, floor - 32 * ease_out(k), 2 * radius,
                                     64 * ease_out(k)))
