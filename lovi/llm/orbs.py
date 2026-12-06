"""Центр чата у персон: четыре минималистичные фигуры рядом с «Роем».

Все живут в одних координатах (радиус около 72), с одними состояниями: spin — накопленный
поворот, think — доля раздумья, voice — громкость 0…1."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF, QRadialGradient

from ..widgets import T
from .swarm import turn

KINDS = (("swarm", "Рой"), ("ink", "Росчерк"), ("rays", "Камертон"), ("gyro", "Гироскоп"),
         ("drop", "Капля"))
TAU = math.tau
PLUM = "#8d2a52"


def tone(colour, alpha=1.0):
    found = QColor(colour)
    found.setAlphaF(min(1.0, max(0.0, alpha)))
    return found


def pen(colour, wide):
    return QPen(colour, wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)


def closed(points):
    path = QPainterPath(points[0])
    for point in points[1:]:
        path.lineTo(point)
    path.closeSubpath()
    return path


def dot(p, x, y, radius, colour):
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawEllipse(QPointF(x, y), radius, radius)


SP = 96.0   # радиус сферы роя в расчётных единицах, как на сайте


def _shape(kind, q, t, voice):
    """Куда летит искра: те же формулы, что у фигур на сайте. q — (x, y, z, u, r, q) искры."""
    x0, y0, z0, u, r, w = q
    if kind == "ink":
        a = u * TAU * 3 + t * .7
        k = 70 + 46 * math.sin(a * 1.67 + t * .4)
        k *= 1 + voice * .12 * math.sin(a * 5 + t * 9)
        return (math.cos(a) * k + (w - .5) * 6, math.sin(a * 1.33) * k * .8 + (r - .5) * 6,
                math.sin(a) * 50)
    if kind == "rays":
        n = int(u * 48)
        a = n / 48 * TAU
        k = 44 + w * (34 + 46 * abs(math.sin(t * 2.2 + n * .7)))
        k += voice * 26 * abs(math.sin(n * 1.7 - t * 8))
        return math.cos(a) * k, math.sin(a) * k, 0.0
    if kind == "gyro":
        o = int(r * 3) % 3
        a, k = w * TAU + t * .5, (106 - o * 18) * (1 + voice * .1 * math.sin(t * 9 + o * 2))
        return turn(math.cos(a) * k, math.sin(a) * k, 0, o * 1.05 + t * .6, o * .9 + t * (.4 + o * .25))
    x, y, z = turn(x0, y0, z0, .2, t * .3)   # drop
    k = SP * (1 + .16 * math.sin(x * 3 + t * 2.1) * math.sin(y * 3 + t * 1.7)
              + voice * .12 * math.sin(y * 7 - t * 9))
    return x * k, y * k, z * k


class _Flock:
    """Облако искр одной фигуры: каждая плавно летит к своей точке."""

    def __init__(self):
        from .swarm import Cloud
        self.sparks = Cloud(600).sparks
        self.cur = None
        self.kind = ""
        self.last = time.monotonic()
        self.shift = 0.0


_FLOCKS = {}


def paint(kind, p, centre, radius, t, spin, think, voice):
    """Фигура из точек, как на сайте: ink, rays, gyro, drop."""
    from .swarm import ORBITS, spark_colours
    flock = _FLOCKS.get(id(p.device()))
    if flock is None:
        flock = _FLOCKS[id(p.device())] = _Flock()
    now = time.monotonic()
    passed, flock.last = min(.05, now - flock.last), now
    fresh = flock.cur is None
    if fresh or flock.kind != kind:
        flock.kind = kind
        if fresh:
            flock.cur = [[0.0, 0.0, 0.0] for _ in flock.sparks]
    colours = spark_colours()
    bins = {}
    for i, spark in enumerate(flock.sparks):
        goal = _shape(kind, spark, t, voice)
        if think > .001:   # раздумье: все искры уходят на орбиты, как у роя
            x0, y0, z0, u, r, w = spark
            orbit = int(r * 3) % 3
            a, ring = w * TAU + spin * (2.2 + orbit * .5), 128 + (u - .5) * 14
            orb = turn(math.cos(a) * ring, 0, math.sin(a) * ring, ORBITS[orbit][0], spin * .25,
                       ORBITS[orbit][1])
            goal = tuple(g * (1 - think) + o * think for g, o in zip(goal, orb))
        cur = flock.cur[i]
        ease = min(1.0, (.06 + spark[5] * .07) * passed * 60) if not fresh else 1.0
        for k in range(3):
            cur[k] += (goal[k] - cur[k]) * ease
        near = 360 / (360 - cur[2])
        depth = min(1.0, max(0.0, (cur[2] + 130) / 260))
        kind_colour = 0 if spark[4] < .5 else 1 if spark[4] < .8 else 2
        bins.setdefault((kind_colour, int(depth * 4.99)), []).append(
            QPointF(centre.x() + cur[0] * near * .75 * radius / 72,
                    centre.y() + cur[1] * near * .75 * radius / 72))
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    scale = radius / 72
    for (colour, level), points in sorted(bins.items(), key=lambda item: item[0][1]):
        depth = (level + .5) / 5
        paint_colour = QColor(colours[colour])
        paint_colour.setAlphaF(.25 + .75 * depth)
        p.setPen(QPen(paint_colour, (2 + depth * 3.2) * scale, Qt.SolidLine, Qt.RoundCap))
        p.drawPoints(QPolygonF(points))
    p.restore()


DRAW = {"ink": None, "rays": None, "gyro": None, "drop": None}   # фигуры из точек


def voice_of(weight, t):
    """Громкость для «слушаю», когда настоящего звука нет."""
    return weight * max(0.0, .45 + .4 * math.sin(t * 7.3) * math.sin(t * 2.1)
                        + .15 * math.sin(t * 13))
