"""«Портал»: пока над разделом держат файл, к значку стекаются кольца; брошенный файл
схлопывает их во вспышку.

Скорость постоянная и от мыши не зависит: кадры идут по своему таймеру, а движение
курсора ничего не перерисовывает, поэтому анимация не захлёбывается."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .island import GLYPHS, glyph
from .parts import font
from .widgets import T, WINDOW, window_shape

TOP = 48             # ниже шапки окна: сюда не заходит пунктир
RINGS, SPEED = 6, .3  # колец и их кругов в секунду
FADE, SWALLOW = .18, 1.0


def clamp(value):
    return min(max(value, 0.0), 1.0)


def ease(value):
    return 1 - (1 - value) ** 3


class Portal(QWidget):
    def __init__(self, window, shape):
        super().__init__(window)
        self.shape = shape  # фигура значка раздела: (cx, cy, w, h, k)
        self.section, self.wanted, self.level = 1, False, 0.0
        self.born = self.stamp = 0.0
        self.swallowed = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.hide()

    def begin(self, section):
        window = self.parentWidget()
        self.section = section
        self.setGeometry(window.rect())
        if not self.isVisible():
            self.born, self.level = time.monotonic(), 0.0
        self.stamp = time.monotonic()
        self.show()
        self.raise_()
        self.timer.start(33)

    def open(self, section):
        self.wanted, self.swallowed = True, None
        self.begin(section)

    def close_(self):
        """Файл унесли из окна или бросили мимо: портал плавно гаснет."""
        self.wanted = False

    def swallow(self, section):
        self.wanted = False
        self.begin(section)
        self.swallowed = time.monotonic()

    def stop(self):
        self.timer.stop()
        self.swallowed = None
        self.wanted, self.level = False, 0.0
        self.hide()

    def step(self):
        now = time.monotonic()
        passed, self.stamp = now - self.stamp, now
        if self.swallowed is not None:
            if now - self.swallowed >= SWALLOW:
                self.stop()
                return
        else:
            change = passed / FADE
            self.level = clamp(self.level + (change if self.wanted else -change))
            if not self.wanted and self.level <= 0:
                self.stop()
                return
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        window = self.parentWidget()
        width, height = self.width(), self.height()
        p.setClipPath(window_shape(self.rect(), 0 if window.isMaximized() else WINDOW["radius"]))
        now = time.monotonic()
        home = window.drop_home()
        cx, cy = home.x(), home.y()
        drop = 0.0 if self.swallowed is None else clamp((now - self.swallowed) / SWALLOW)
        gather = ease(clamp(drop / .45))         # кольца сходятся в центр
        fade = 1 - clamp((drop - .35) / .65)     # потом открывается то, что под порталом
        level = self.level if self.swallowed is None else fade
        shade = QColor(T["bg"])
        shade.setAlphaF(.84 * level)
        p.fillRect(self.rect(), shade)
        run = (now - self.born) * SPEED
        corner = .9 if self.section == 1 else .56  # квадрат конвертера, круг компрессора
        p.setBrush(Qt.NoBrush)
        rings = 1 - clamp((drop - .3) / .3)
        for number in range(RINGS):
            place = (number / RINGS + run) % 1
            size = (1 - place) * (1 - gather)
            color = QColor(T["ac"])
            color.setAlphaF(clamp(level * place * .6 * rings) if self.swallowed is None
                            else clamp(place * .6 * rings))
            p.setPen(QPen(color, 1 + place * 3))
            w, h = 116 + size * width * .95, 112 + size * height
            p.drawPath(self.shape(cx, cy, w, h, corner))
        edge = level if self.swallowed is None else 1 - gather
        if edge > .01:  # пунктир по краю окна
            color = QColor(T["ac"])
            color.setAlphaF(clamp(edge))
            pen = QPen(color, 2.5)
            pen.setDashPattern([5.6, 4])
            pen.setDashOffset(-(now - self.born) * 20)
            p.setPen(pen)
            inset = 10 + gather * 200
            p.drawRoundedRect(QRectF(inset, TOP + 4 + gather * 150, width - 2 * inset,
                                     max(height - TOP - 14 - gather * 300, 0)), 20, 20)
        if self.swallowed is not None and drop > .35:
            flash = (drop - .35) / .65
            color = QColor("#FFE2D8")
            color.setAlphaF(clamp((1 - flash) ** 2 * .8))
            p.setPen(Qt.NoPen)
            p.setBrush(color)
            radius = 60 + ease(flash) * 420
            p.drawEllipse(QPointF(cx, cy), radius, radius)
        mark = level if self.swallowed is None else 1 - clamp((drop - .6) / .4)
        grown = 1 + .3 * ease(clamp(level))
        if self.swallowed is not None:
            late = max(drop - .35, 0.0)
            grown = 1.3 - .3 * clamp(drop / .45) + math.sin(late * 22) * math.exp(-late * 7) * .3
        p.setOpacity(clamp(mark))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawPath(self.shape(cx, cy, 104 * grown, 100 * grown, corner))
        glyph(p, GLYPHS[self.section], QPointF(cx, cy), 44 * grown, QColor(T["on"]), 2.2)
        if self.swallowed is None:
            p.setFont(font(22))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(0, cy + 146, width, 40), Qt.AlignCenter, "Отпускай!")
