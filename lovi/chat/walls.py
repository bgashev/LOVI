"""Обои переписки: 30 тихих рисунков. Цвета берутся из темы и акцента, поэтому у каждого свои."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient)

from ..widgets import T

_cache = {}
FIRST = 1                    # «Точки»: с них начинаем
SEEN, LOW, HIGH = 50, 20, 100        # видимость узора в процентах: 50 — как нарисован


class Ink:
    def __init__(self, p, w, h, k=1.0):
        self.p, self.w, self.h, self.k = p, w, h, k
        self.dark = QColor(T["card"]).lightness() < 128

    def a(self, share):                      # акцент
        c = QColor(T["ac"])
        c.setAlphaF(min(1.0, share * self.k * (.85 if self.dark else 1)))
        return c

    def g(self, share):                      # серый
        c = QColor(T["mu"])
        c.setAlphaF(min(1.0, share * self.k * (.8 if self.dark else 1.15)))
        return c

    def line(self, x0, y0, x1, y1, colour, width=1.0):
        self.p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap))
        self.p.drawLine(QPointF(x0, y0), QPointF(x1, y1))

    def dot(self, x, y, r, colour):
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(colour)
        self.p.drawEllipse(QPointF(x, y), r, r)

    def ring(self, x, y, r, colour, width=1.0):
        self.p.setPen(QPen(colour, width))
        self.p.setBrush(Qt.NoBrush)
        self.p.drawEllipse(QPointF(x, y), r, r)

    def path(self, points, colour=None, fill=None, width=1.0):
        shape = QPainterPath()
        shape.addPolygon(QPolygonF([QPointF(x, y) for x, y in points]))
        self.p.setPen(QPen(colour, width) if colour is not None else Qt.NoPen)
        self.p.setBrush(fill if fill is not None else Qt.NoBrush)
        self.p.drawPath(shape)

    def glow(self, x, y, r, colour):
        grad = QRadialGradient(x, y, r)
        clear = QColor(colour)
        clear.setAlpha(0)
        grad.setColorAt(0, colour)
        grad.setColorAt(1, clear)
        self.p.fillRect(QRectF(0, 0, self.w, self.h), grad)

    def fade(self, x0, y0, x1, y1, first, last):
        grad = QLinearGradient(x0, y0, x1, y1)
        grad.setColorAt(0, first)
        grad.setColorAt(1, last)
        self.p.fillRect(QRectF(0, 0, self.w, self.h), grad)

    def grid(self, step, shift=False):
        row, y = 0, step / 2
        while y < self.h:
            x = step / 2 + (step / 2 if shift and row % 2 else 0)
            while x < self.w:
                yield x, y
                x += step
            y += step
            row += 1


def plain(k):
    pass


def dots(k):
    for x, y in k.grid(18):
        k.dot(x, y, 1.1, k.g(.22))


def chess(k):
    for x, y in k.grid(22, True):
        k.dot(x, y, 1.4, k.a(.2))


def cells(k):
    for x in range(0, int(k.w), 24):
        k.line(x + .5, 0, x + .5, k.h, k.g(.11))
    for y in range(0, int(k.h), 24):
        k.line(0, y + .5, k.w, y + .5, k.g(.11))


def note(k):
    for y in range(26, int(k.h), 26):
        k.line(0, y + .5, k.w, y + .5, k.g(.13))
    k.line(30.5, 0, 30.5, k.h, k.a(.3))


def slant(k):
    for x in range(-int(k.h), int(k.w), 16):
        k.line(x, k.h, x + k.h, 0, k.g(.1))


def crosses(k):
    for x, y in k.grid(32):
        k.line(x - 3, y, x + 3, y, k.a(.28))
        k.line(x, y - 3, x, y + 3, k.a(.28))


def dawn(k):
    k.fade(0, k.h, 0, 0, k.a(.16), k.a(0))


def dusk(k):
    k.fade(0, 0, 0, k.h * .7, k.a(.14), k.a(0))


def corner_fade(k):
    k.fade(0, 0, k.w, k.h, k.a(.15), k.a(.01))


def spots(k):
    k.glow(k.w, k.h * .12, k.w * .8, k.a(.2))
    k.glow(0, k.h * .85, k.w * .8, k.a(.12))


def sun(k):
    k.dot(k.w * .5, k.h, k.w * .42, k.a(.13))


def orbits(k):
    for r in range(40, int(k.h * 1.4), 34):
        k.ring(k.w, 0, r, k.g(.14))


def echo(k):
    for r in range(24, int(k.w), 22):
        k.ring(k.w / 2, k.h / 2, r, k.a(.16 * (1 - r / k.w) + .02))


def _waves(k, colour, gap, high, length):
    y = gap / 2
    while y < k.h + high:
        k.path([(x, y + math.sin(x / length) * high) for x in range(0, int(k.w) + 4, 4)], colour)
        y += gap


def waves(k):
    _waves(k, k.g(.14), 26, 4, 18)


def calm(k):
    _waves(k, k.a(.16), 44, 9, 46)


def hills(k):
    for n, (top, high, share) in enumerate(((.72, 14, .07), (.8, 20, .09), (.89, 12, .12))):
        edge = [(x, k.h * top + math.sin(x / 55 + n * 2) * high) for x in range(0, int(k.w) + 8, 4)]
        k.path([(0, k.h), *edge, (k.w + 4, k.h)], fill=k.a(share))


def horizon(k):
    n, y = 0, k.h * .6
    while y < k.h:
        k.line(0, y, k.w, y, k.a(.22))
        n += 1
        y += 6 + n * 2.4


def contours(k):
    for n in range(12):
        points = []
        for step in range(80):
            t = step * .08
            r = 20 + n * 24 + math.sin(t * 3 + n * .5) * (5 + n) + math.cos(t * 2) * 8
            points.append((k.w * .18 + math.cos(t) * r, k.h * .72 + math.sin(t) * r))
        k.path(points, k.g(.16))


def confetti(k):
    r = random.Random(7)
    for n in range(int(k.w * k.h / 1500)):
        x, y, t = r.random() * k.w, r.random() * k.h, r.random() * 3.14
        k.line(x, y, x + math.cos(t) * 6, y + math.sin(t) * 6, k.g(.2) if n % 4 else k.a(.4), 2)


def stars(k):
    r = random.Random(11)
    for n in range(int(k.w * k.h / 900)):
        colour = k.g(.25 * r.random() + .08) if n % 9 else k.a(.6)
        k.dot(r.random() * k.w, r.random() * k.h, r.random() * 1.3 + .3, colour)


def bubbles(k):
    r = random.Random(5)
    for x, y in k.grid(58):
        dx, dy, size = r.random() * 20 - 10, r.random() * 20 - 10, 5 + r.random() * 9
        k.ring(x + dx, y + dy, size, k.a(.3) if r.random() < .25 else k.g(.16), 1.2)


def scales(k):
    row, y = 0, 0
    while y < k.h + 30:
        for x in range((row % 2) * 15, int(k.w) + 30, 30):
            k.p.setPen(QPen(k.g(.13), 1))
            k.p.setBrush(Qt.NoBrush)
            k.p.drawArc(QRectF(x - 15, y - 15, 30, 30), 0, 180 * 16)
        y += 15
        row += 1


def honey(k):
    side = 16
    tall = side * math.sqrt(3)
    column, x = 0, 0.0
    while x < k.w + side:
        y = (column % 2) * tall / 2
        while y < k.h + tall:
            k.path([(x + side * math.cos(i * math.pi / 3), y + side * math.sin(i * math.pi / 3)) for i in range(7)], k.g(.12))
            y += tall
        x += side * 1.5
        column += 1


def stripes(k):
    for x in range(0, int(k.w), 34):
        k.p.fillRect(QRectF(x, 0, 17, k.h), k.a(.045))


def angle(k):
    for n in range(5, 0, -1):
        k.dot(k.w, k.h, n * 38, k.a(.045))


def frame(k):
    for n in range(5):
        k.p.setPen(QPen(k.a(.26 - n * .045), 1))
        k.p.setBrush(Qt.NoBrush)
        k.p.drawRoundedRect(QRectF(10 + n * 8.5, 10 + n * 8.5, k.w - 20 - n * 17, k.h - 20 - n * 17), 20 - n * 3, 20 - n * 3)


def radar(k):
    for r in range(36, int(k.w), 36):
        k.ring(0, k.h, r * 1.4, k.a(.15))
    k.line(0, k.h, k.w * .8, k.h * .45, k.a(.25))


def mark(k):
    font = QFont(k.p.font())
    font.setPixelSize(11)
    font.setWeight(QFont.ExtraBold)
    k.p.setFont(font)
    k.p.setPen(k.g(.14))
    row, y = 0, 20
    while y < k.h:
        for x in range((row % 2) * 38 - 20, int(k.w), 76):
            k.p.drawText(QPointF(x, y), "LOVI")
        y += 44
        row += 1


def haze(k):
    k.glow(k.w * .15, k.h * .2, k.w * .7, k.a(.12))
    k.glow(k.w * .9, k.h * .5, k.w * .65, k.g(.14))
    k.glow(k.w * .35, k.h * .92, k.w * .75, k.a(.16))


WALLS = (("Чистый", plain), ("Точки", dots), ("Точки в шахмате", chess), ("Клетка", cells), ("Тетрадь", note),
         ("Диагонали", slant), ("Крестики", crosses), ("Рассвет", dawn), ("Закат сверху", dusk),
         ("По диагонали", corner_fade), ("Два пятна", spots), ("Солнце", sun), ("Орбиты", orbits), ("Эхо", echo),
         ("Волны", waves), ("Штиль", calm), ("Холмы", hills), ("Горизонт", horizon), ("Изолинии", contours),
         ("Конфетти", confetti), ("Звёзды", stars), ("Кольца", bubbles), ("Дуги", scales), ("Соты", honey),
         ("Полосы", stripes), ("Угол", angle), ("Рамка", frame), ("Радар", radar), ("Метка LOVI", mark), ("Дымка", haze))


def mix_own():
    """Цвет своего пузыря — тот же, что в переписке."""
    card, ac = QColor(T["card"]), QColor(T["ac"])
    return QColor(*(round(x + (y - x) * .20) for x, y in zip(card.getRgb()[:3], ac.getRgb()[:3]))).name()


def clean(value):
    return value if type(value) is int and 0 <= value < len(WALLS) else FIRST


def strength(value):
    return max(LOW, min(HIGH, value)) if type(value) is int else SEEN


def picture(index, wide, high, ratio=1.0, seen=SEEN):
    """Готовая картинка обоев: рисуется один раз на размер и цвета."""
    key = (index, wide, high, ratio, seen, T["ac"], T["mu"], T["card"])
    found = _cache.get(key)
    if found is None:
        if len(_cache) > 80:
            _cache.clear()
        found = QPixmap(max(1, round(wide * ratio)), max(1, round(high * ratio)))
        found.setDevicePixelRatio(ratio)
        found.fill(Qt.transparent)
        p = QPainter(found)
        p.setRenderHint(QPainter.Antialiasing)
        WALLS[index][1](Ink(p, wide, high, seen / SEEN))
        p.end()
        _cache[key] = found
    return found
