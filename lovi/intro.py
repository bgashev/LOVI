"""Стартовая заставка «Всплеск»."""
import math
import re
import time

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .lettering import DOWNLOADER, LOVI, LOVI_WIDTH, SUB_WIDTH
from .widgets import T, window_shape

LENGTH = 2.55
DROP, WORD, SMALL = 151, 52, 13 * .6


def outline(data) -> QPainterPath:
    """Контур из записи в духе SVG (команды M, L, H, V, Q, C, Z)."""
    path = QPainterPath()
    path.setFillRule(Qt.WindingFill)
    size = {"M": 2, "L": 2, "H": 1, "V": 1, "Q": 4, "C": 6}
    for command, body in re.findall(r"([MLHVQCZ])([^MLHVQCZ]*)", data):
        if command == "Z":
            path.closeSubpath()
            continue
        numbers = [float(n) for n in re.findall(r"-?(?:\d+\.?\d*|\.\d+)", body)]
        step = size[command]
        for i in range(0, len(numbers), step):
            n = numbers[i:i + step]
            here = path.currentPosition()
            if command == "M" and i == 0:
                path.moveTo(n[0], n[1])
            elif command in "ML":
                path.lineTo(n[0], n[1])
            elif command == "H":
                path.lineTo(n[0], here.y())
            elif command == "V":
                path.lineTo(here.x(), n[0])
            elif command == "Q":
                path.quadTo(n[0], n[1], n[2], n[3])
            else:
                path.cubicTo(*n)
    return path


def clamp(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def ease_out(x):
    return 1 - (1 - x) ** 3


def ease_io(x):
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def back(x):
    return 1 + 2.7 * (x - 1) ** 3 + 1.7 * (x - 1) ** 2


def mix(a, b, t):
    return a + (b - a) * t


class Intro(QWidget):
    done = Signal()

    def __init__(self, parent, drop_path):
        super().__init__(parent)
        self.drop_path = drop_path
        self.letters = outline(LOVI)
        self.sub = outline(DOWNLOADER)
        self.t = 0.0
        self.over = False
        self.started = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.timer.start(16)

    def step(self):
        if self.started is None:  # отсчёт с первого кадра, а не с создания окна
            self.started = time.monotonic()
        self.t = time.monotonic() - self.started
        if self.t >= LENGTH:
            self.finish()
        else:
            self.update()

    def finish(self):
        if self.over:
            return
        self.over = True
        self.timer.stop()
        self.hide()
        self.done.emit()
        self.deleteLater()

    def mousePressEvent(self, event):
        if event.position().y() < 56:
            event.ignore()  # за верх окно перетаскивают
        else:
            self.finish()

    def paintEvent(self, _):
        t = self.t
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        p.fillPath(shape, QColor(T["bg"]))
        p.setClipPath(shape)
        w, h = self.width(), self.height()
        # капля, зазор, LOVI и подпись вместе стоят ровно по центру окна
        stack = DROP + 40 + WORD + 16 + SMALL
        x, floor, home = w / 2, (h - stack + DROP) / 2, h * .30
        fall = clamp(t, .05, .7)
        hit = clamp(t, .7, 1.05)
        rise = ease_io(clamp(t, 1.65, 2.3))

        for i in range(3):
            k = clamp(t, .7 + i * .13, 1.7 + i * .13)
            if 0 < k < 1:
                color = QColor(T["ac"])
                color.setAlphaF(.7 * (1 - k))
                p.setPen(QPen(color, 3 - i * .6))
                p.setBrush(Qt.NoBrush)
                radius = 40 + 360 * ease_out(k)
                p.drawEllipse(QPointF(x, floor), radius, radius)

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        if fall < 1:
            f = fall * fall
            p.drawPath(self.drop_path(x, mix(-90, floor, f), 104 - 34 * f, 104 + 60 * f, 1))
        else:
            squash = math.sin(hit * math.pi)
            grow = max(0.0, min(1.2, back(hit)))
            size = 104 * mix(1.45, 1, rise)
            width = size * (1 + .55 * squash * (1 - hit * .5)) * mix(.7, 1, grow)
            height = size * (1 - .42 * squash) * mix(1, 1.08, rise)
            sharp = 1 - hit if hit < 1 else rise
            p.drawPath(self.drop_path(x, mix(floor, home, rise), width, height, sharp))
            for i in range(8):  # брызги
                k = clamp(t, .7, 1.35)
                if 0 < k < 1:
                    angle = math.pi + i / 7 * math.pi
                    far = 210 * ease_out(k)
                    r = 8 * (1 - k) + 1
                    p.drawEllipse(QPointF(x + math.cos(angle) * far,
                                          floor + math.sin(angle) * far * .8 + 150 * k * k), r, r)

        name = ease_out(clamp(t, .95, 1.35)) * (1 - clamp(t, 1.65, 1.95))
        if name > 0:
            top = floor + DROP / 2 + 40
            slide = 1 - name
            p.setOpacity(name)
            for path, width, height, y in (
                    (self.letters, LOVI_WIDTH, WORD, top + 24 * slide),
                    (self.sub, SUB_WIDTH, SMALL, top + WORD + 16 + 34 * slide)):
                scale = height / 100
                p.save()
                p.translate(x - width * scale / 2, y)
                p.scale(scale, scale)
                p.fillPath(path, QColor(T["fg"]))
                p.restore()
