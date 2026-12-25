"""Прощания в конвертере: убранная строка осыпается песком, «Очистить» обрушивает экран."""
import math
import time

from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap, QRegion, QTransform
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import corner, T, window_shape

GRAIN, SAND_TIME = 6, .9
FALL_TIME = 1.35


def clamp(value):
    return min(max(value, 0.0), 1.0)


def noise(seed):
    value = math.sin(seed * 127.1) * 43758.5453
    return value - math.floor(value)


def snapshot(widget, rect, background=False, radius=0):
    """Кусок виджета отдельной картинкой; radius скругляет углы."""
    ratio = widget.devicePixelRatioF()
    image = QPixmap(max(round(rect.width() * ratio), 1), max(round(rect.height() * ratio), 1))
    image.setDevicePixelRatio(ratio)
    image.fill(Qt.transparent)
    flags = QWidget.DrawChildren
    if background:
        flags |= QWidget.DrawWindowBackground
    widget.render(image, QPoint(), QRegion(rect), flags)
    if not radius:
        return image
    shaped = QPixmap(image.size())
    shaped.setDevicePixelRatio(ratio)
    shaped.fill(Qt.transparent)
    p = QPainter(shaped)
    p.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addRoundedRect(QRectF(0, 0, rect.width(), rect.height()), radius, radius)
    p.setClipPath(path)
    p.drawPixmap(0, 0, image)
    p.end()
    return shaped


def window_clip(widget):
    window = widget.window()
    return window_shape(window.rect(), corner(window))


class Dust(QWidget):
    """Строки, рассыпающиеся справа налево; мышь проходит насквозь."""

    def __init__(self, owner):
        super().__init__(owner)
        self.owner, self.ghosts = owner, []
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        self.hide()

    def busy(self):
        return bool(self.ghosts)

    def add(self, image, place, seed):
        self.ghosts.append((image, place, seed * 999, time.monotonic()))
        self.setGeometry(self.owner.rect())
        self.show()
        self.raise_()
        pace.tune(self.timer).start()

    def step(self):
        now = time.monotonic()
        self.ghosts = [g for g in self.ghosts if now - g[3] < SAND_TIME]
        self.update()
        if not self.ghosts:
            self.stop()
            self.owner.refresh()  # последний файл: теперь можно показать пустой экран

    def stop(self):
        self.ghosts = []
        self.timer.stop()
        self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setClipPath(window_clip(self))
        now = time.monotonic()
        for image, place, seed, born in self.ghosts:
            progress = (now - born) / SAND_TIME
            ratio = image.devicePixelRatio()
            wide, high = round(image.width() / ratio), round(image.height() / ratio)
            for x in range(0, wide, GRAIN):
                w = min(GRAIN, wide - x)
                for y in range(0, high, GRAIN):
                    h = min(GRAIN, high - y)
                    n = seed + x * 31 + y
                    start = (1 - (x + w) / wide) * .5 + noise(n) * .12  # фронт идёт справа налево
                    t = clamp((progress - start) / .38)
                    if t >= 1:
                        continue
                    size = 1 - t * .75
                    left = place.x() + x - t * t * (70 + noise(n + 1) * 150)
                    top = (place.y() + y + math.sin(t * 3 + noise(n + 2) * 6) * t * 26
                           - t * t * noise(n + 3) * 30)
                    p.setOpacity(1 - t * t)
                    extra = .4 if t else 0
                    p.drawPixmap(QRectF(left, top, w * size + extra, h * size + extra), image,
                                 QRectF(x * ratio, y * ratio, w * ratio, h * ratio))


class Piece:
    def __init__(self, image, place, delay=0.0, spin=0.0, falls=True, card=None):
        self.image, self.place, self.card = image, QRectF(place), card
        self.delay, self.spin, self.falls = delay, spin, falls


class Collapse(QWidget):
    """«Обвал»: куски экрана падают под своим весом, сверху опускается пустой экран."""
    TOP = 48

    def __init__(self, window, pieces):
        super().__init__(window)
        self.pieces, self.target, self.born = pieces, None, time.monotonic()
        self.section = window.section
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(window.rect())
        self.setMask(QRegion(window.rect().adjusted(0, self.TOP, 0, 0)))  # шапка окна остаётся
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.step)
        pace.tune(self.timer).start()
        self.show()
        self.raise_()
        island = getattr(window, "island", None)
        if island:
            island.raise_()

    def progress(self):
        return clamp((time.monotonic() - self.born) / FALL_TIME)

    def step(self):
        window = self.parentWidget()
        if (self.progress() >= 1 or window.section != self.section or window.state != "home"
                or window.size() != self.size() or window.section_files(self.section)):
            self.stop()
            return
        if self.target is None and self.progress() >= .45:  # пустой экран уже собрался
            island = getattr(window, "island", None)
            self.hide()
            self.target = window.grab()
            self.show()
            self.raise_()
            if island:
                island.raise_()
        self.update()

    def stop(self):
        self.timer.stop()
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        p.setClipPath(window_clip(self))
        p.fillRect(self.rect(), QColor(T["bg"]))
        now = self.progress()
        arrive = clamp((now - .48) / .52)
        if self.target is not None and arrive > 0:
            over = 1 + 2.7 * (arrive - 1) ** 3 + 1.7 * (arrive - 1) ** 2  # лёгкий перелёт
            p.save()
            p.setClipRect(self.rect().adjusted(2, self.TOP, -2, -2), Qt.IntersectClip)
            p.setOpacity(clamp(arrive * 1.6))
            p.drawPixmap(QPoint(0, round(-(1 - over) * 70)), self.target)
            p.restore()
        for piece in self.pieces:
            t = max(now - piece.delay, 0.0)
            down = t * t * 2400 if piece.falls else 0.0
            if piece.place.top() + down > self.height() + 80:
                continue
            p.save()
            if piece.falls:
                hop = math.sin(clamp(t / .12) * math.pi) * 10  # перед падением чуть подпрыгивает
                centre = piece.place.center()
                p.setTransform(QTransform().translate(centre.x() + t * piece.spin * 60,
                                                      centre.y() + down - hop)
                               .rotateRadians(t * piece.spin)
                               .translate(-centre.x(), -centre.y()))
            else:
                p.setOpacity(1 - clamp(now / .2))
            if piece.card is not None:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["card"]))
                p.drawRoundedRect(piece.place, piece.card, piece.card)
            if piece.image is not None:
                p.drawPixmap(piece.place.topLeft(), piece.image)
            p.restore()
