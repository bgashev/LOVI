"""«Рой искр»: объект в центре чата. Поведение показывает, что сейчас происходит.

idle — сфера дышит; hear — по поверхности идёт волна (человек печатает или говорит);
think — сфера раскрывается в орбиты (модель грузится или читает вопрос).
gather — пока LOVI AI качается: искры разбросаны и по одной слетаются в сферу.
"""
import math
import random
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..accent import shades
from ..widgets import T

STATES = ("idle", "hear", "think")
SPHERE = 96.0   # радиус сферы в расчётных единицах
REACH = 138.0   # дальше орбиты не уходят
ORBITS = ((1.1, 0.2), (0.35, 1.05), (-0.75, -1.0))  # наклон и разворот


def turn(x, y, z, ax, ay, az=0.0):
    c, s = math.cos(ay), math.sin(ay)
    x, z = x * c + z * s, z * c - x * s
    c, s = math.cos(ax), math.sin(ax)
    y, z = y * c - z * s, z * c + y * s
    c, s = math.cos(az), math.sin(az)
    return x * c - y * s, x * s + y * c, z


class Cloud:
    """Искры и их движение; рисуется и крупно, и маленьким значком."""

    def __init__(self, count):
        chance = random.Random(7)
        self.sparks = []
        for i in range(count):
            y = 1 - 2 * (i + .5) / count
            r, a = math.sqrt(1 - y * y), i * 2.39996
            self.sparks.append((math.cos(a) * r, y, math.sin(a) * r, i / count,
                                chance.random(), chance.random()))
        self.weight = {"idle": 1.0, "hear": 0.0, "think": 0.0}
        self.spin = 0.0
        self.last = time.monotonic()
        self.gather = None   # None — рой собран; 0…1 — сколько искр уже слетелось (идёт загрузка)
        self.scatter = []   # где искра ждёт загрузки: рассыпаны облаком вокруг будущей сферы
        for _ in range(count):
            a, far = chance.random() * math.tau, .3 + 1.25 * chance.random() ** .6
            self.scatter.append((math.cos(a) * far, math.sin(a) * far * .82, chance.random()))

    def advance(self, state):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        for name in STATES:
            goal = 1.0 if name == state else 0.0
            self.weight[name] += (goal - self.weight[name]) * min(1.0, passed * 5)
        w = self.weight
        self.spin += passed * (.45 * w["idle"] + .6 * w["hear"] + 1.5 * w["think"] + .01)

    def spots(self, radius):
        """Где сейчас каждая искра относительно центра: (номер цвета, x, y, близость 0…1)."""
        t, spin, w = time.monotonic(), self.spin, self.weight
        scale = radius / SPHERE
        calm, think = w["idle"] + w["hear"], w["think"]
        total = (calm + think) or 1.0
        loud = w["hear"] * max(0.0, .35 + .25 * math.sin(t * 7.3) * math.sin(t * 2.1))
        gather, scatter = self.gather, self.scatter
        for n, (x0, y0, z0, u, r, q) in enumerate(self.sparks):
            x, y, z = turn(x0, y0, z0, .35, spin * .7)
            wave = SPHERE * (1 + loud * .3 * math.sin(y0 * 9 - t * 12)
                             + .03 * math.sin(t * 2 + q * 7))
            x, y, z = x * wave, y * wave, z * wave
            if think > .001:
                orbit = int(r * 3) % 3
                a, ring = q * math.tau + spin * (2.2 + orbit * .5), 128 + (u - .5) * 14
                ox, oy, oz = turn(math.cos(a) * ring, 0, math.sin(a) * ring,
                                  ORBITS[orbit][0], spin * .25, ORBITS[orbit][1])
                x = (x * calm + ox * think) / total
                y = (y * calm + oy * think) / total
                z = (z * calm + oz * think) / total
            near = 360 / (360 - z)
            depth = min(1.0, max(0.0, (z + 130) / 260))
            kind, x, y = 0 if r < .5 else 1 if r < .8 else 2, x * near * scale, y * near * scale
            if gather is not None:   # загрузка: искра ждёт своей доли и летит на место
                sx, sy, order = scatter[n]
                sx = (sx + .03 * math.sin(t * .9 + order * 11)) * radius
                sy = (sy + .03 * math.cos(t * .7 + order * 13)) * radius
                k = min(1.0, max(0.0, (gather * 1.12 - order * .92) * 9))
                e = k * k * (3 - 2 * k)
                x, y = sx + (x - sx) * e, sy + (y - sy) * e
                if k <= 0:
                    kind, depth = 3, .2 + .3 * order
            yield kind, x, y, depth

    def paint(self, p, centre, radius, size=1.0, colours=None):
        bins = {}
        for kind, x, y, depth in self.spots(radius):
            bins.setdefault((kind, int(depth * 4.99)), []).append(
                QPointF(centre.x() + x, centre.y() + y))
        colours = colours or spark_colours()
        for (kind, level), points in sorted(bins.items(), key=lambda item: item[0][1]):
            depth = (level + .5) / 5
            if kind == 3:   # ещё не прилетела: серая и тусклая
                colour = QColor(T["mu"])
                colour.setAlphaF(.16 + .3 * depth)
            else:
                colour = QColor(colours[kind])
                colour.setAlphaF(.25 + .75 * depth)
            p.setPen(QPen(colour, (2 + depth * 3.2) * size, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints(QPolygonF(points))


TINT = ""  # цвет оформления активной персоны; пусто — цвета LOVI


def spark_colours():
    if TINT:
        base = QColor(TINT)
        return base, base.darker(160), base.lighter(135)
    main, soft, deep = shades()
    light = "#ff8c5a" if main == "#ff5c39" else soft
    return QColor(T["ac"]), QColor(deep), QColor(light)


def accent():
    """Главный цвет: у персоны со своим оформлением — он, иначе фирменный."""
    return QColor(TINT) if TINT else QColor(T["ac"])


def paint_halo(p, centre, radius):
    halo = QRadialGradient(centre, radius)
    near, far = accent(), accent()
    near.setAlphaF(.2)
    far.setAlphaF(0)
    halo.setColorAt(0, near)
    halo.setColorAt(1, far)
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(centre, radius, radius)


class Swarm(QWidget):
    """Рой на пустом экране. mood() подсказывает, что сейчас происходит."""

    def __init__(self, mood=None, zoom=1.0):
        super().__init__()
        self.zoom = zoom
        self.ghost = False
        self.mood = mood or (lambda: "idle")
        self.setFixedSize(round(240 * zoom), round(210 * zoom))
        self.cloud = Cloud(600)
        self.clock = QTimer(self)
        self.clock.setInterval(16)   # 60 к/с; точный таймер: обычный на Windows ходит шагами по ~15 мс
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)

    def showEvent(self, _):
        self.cloud.last = time.monotonic()
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    def step(self):
        self.cloud.advance(self.mood())
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.zoom, self.zoom)
        centre = QPointF(120, 105)
        radius = 72.0
        if self.ghost:  # рой ещё летит с экрана входа
            return p.end()
        gather = self.cloud.gather
        if gather is not None:   # пока рой собирается, свечение разгорается вместе с ним
            p.setOpacity(.2 + .8 * gather)
        paint_halo(p, centre, 104.0)
        p.setOpacity(1)
        self.cloud.paint(p, centre, radius)
        p.end()
