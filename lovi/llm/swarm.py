"""«Рой искр»: объект в центре чата. Поведение показывает, что сейчас происходит.

idle — сфера дышит; hear — по поверхности идёт волна (человек печатает или говорит);
think — сфера раскрывается в орбиты (модель грузится или читает вопрос).
"""
import math
import random
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget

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
        for x0, y0, z0, u, r, q in self.sparks:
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
            yield 0 if r < .5 else 1 if r < .8 else 2, x * near * scale, y * near * scale, depth

    def paint(self, p, centre, radius, size=1.0, colours=None):
        bins = {}
        for kind, x, y, depth in self.spots(radius):
            bins.setdefault((kind, int(depth * 4.99)), []).append(
                QPointF(centre.x() + x, centre.y() + y))
        colours = colours or spark_colours()
        for (kind, level), points in sorted(bins.items(), key=lambda item: item[0][1]):
            depth = (level + .5) / 5
            colour = QColor(colours[kind])
            colour.setAlphaF(.25 + .75 * depth)
            p.setPen(QPen(colour, (2 + depth * 3.2) * size, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints(QPolygonF(points))


TINT = ""  # цвет оформления активной персоны; пусто — цвета LOVI


def spark_colours():
    if TINT:
        base = QColor(TINT)
        return base, base.darker(160), base.lighter(135)
    return QColor(T["ac"]), QColor("#8d2a52"), QColor("#ff8c5a")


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
    """Крупный рой на пустом экране. mood() подсказывает, что сейчас происходит.

    kind() — какую фигуру выбрала персона (orbs.KINDS)."""

    def __init__(self, mood=None, kind=None, zoom=1.0):
        super().__init__()
        self.zoom = zoom
        self.ghost = False
        self.mood = mood or (lambda: "idle")
        self.kind = kind or (lambda: "swarm")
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
        paint_halo(p, centre, 104.0)
        from . import orbs
        kind = self.kind()
        if kind in orbs.DRAW:
            t, w = time.monotonic(), self.cloud.weight
            orbs.paint(kind, p, centre, radius, t, self.cloud.spin, w["think"],
                       orbs.voice_of(w["hear"], t))
        else:
            self.cloud.paint(p, centre, radius)
        p.end()
