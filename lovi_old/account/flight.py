"""Перелёт роя из окна входа в чат: «Сквозь рой» с финалом «Орбиты».

p от 0 до 1: ныряем внутрь роя (искры проносятся мимо), издалека они по спирали стекаются в
три орбиты, орбиты смыкаются в сферу на месте роя в LOVI AI."""
import math

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (QColor, QImage, QLinearGradient, QPainter, QPen, QPolygonF,
                           QRadialGradient)

from ..llm.swarm import ORBITS, paint_halo, spark_colours, turn
from ..widgets import T

FLIGHT = 3400   # мс на весь перелёт
REVEAL = .8     # с этой доли под роем проявляется чат


def seg(p, a, b):
    return min(1.0, max(0.0, (p - a) / (b - a)))


def out(x):
    return 1 - (1 - x) ** 3


def inout(x):
    return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2


def mix(a, b, k):
    return a + (b - a) * k


class Flight:
    def __init__(self, cloud, start, size, ratio, landing, lands=True):
        """start: (центр, радиус) на входе; landing() даёт (центр, радиус) в чате."""
        self.cloud, self.start, self.landing, self.lands = cloud, start, landing, lands
        self.middle = QPointF(size.width() / 2, size.height() / 2)
        self.p = 0.0
        self.trail = QImage(size * ratio, QImage.Format_ARGB32_Premultiplied)
        self.trail.setDevicePixelRatio(ratio)
        self.trail.fill(Qt.transparent)

    def form_left(self) -> float:
        return 1 - seg(self.p, .03, .2)

    # --- кадр ----------------------------------------------------------------
    def step(self, p):
        passed, self.p = max(0.0, p - self.p) * FLIGHT / 1000, p
        q = QPainter(self.trail)
        q.setRenderHint(QPainter.Antialiasing)
        # шлейф: старый кадр гаснет; к финалу всё быстрее, чтобы последний не щёлкал
        fade = mix(.4, 1.0, seg(p, .84, .98))
        fade = 1 - (1 - fade) ** (passed * 60)
        q.setCompositionMode(QPainter.CompositionMode_DestinationOut)
        q.fillRect(0, 0, self.trail.width(), self.trail.height(),
                   QColor(0, 0, 0, round(255 * min(1.0, fade))))
        q.setCompositionMode(QPainter.CompositionMode_SourceOver)
        self._draw(q)
        q.end()

    def _draw(self, q):
        """Искры этого кадра, разложенные по цвету, яркости и крупности."""
        p, bins = self.p, {}

        def dot(kind, x, y, depth, size, alpha=1.0):
            level = round((.25 + .75 * depth) * alpha * 12)
            if level > 0:
                wide = round((2 + depth * 3.2) * size * 2) / 2
                bins.setdefault((level, kind, wide), []).append(QPointF(x, y))

        if p < .46:
            self._dive(dot)
        if p >= .34:
            self._orbits(dot)
        colours = spark_colours()
        for (level, kind, wide), points in sorted(bins.items()):
            colour = QColor(colours[kind])
            colour.setAlphaF(min(1.0, level / 12))
            q.setPen(QPen(colour, wide, Qt.SolidLine, Qt.RoundCap))
            q.drawPoints(QPolygonF(points))

    def _middle_now(self):
        centre, k = self.start[0], inout(seg(self.p, 0, .27))
        return QPointF(mix(centre.x(), self.middle.x(), k), mix(centre.y(), self.middle.y(), k))

    def _dive(self, dot):
        radius = self.start[1]
        go, mid = seg(self.p, 0, .42) ** 2.2, self._middle_now()
        size, left = math.sqrt(radius / 72), 1 - seg(self.p, .31, .43)
        for spark, (kind, x, y, depth) in zip(self.cloud.sparks, self.cloud.spots(radius)):
            zoom = 1 + go * go * (3 + 30 * depth * depth + spark[4] * 8)
            dot(kind, mid.x() + x * zoom, mid.y() + y * zoom, depth,
                size * min(5.0, 1 + go * zoom * .2), left)

    def _orbits(self, dot):
        p, spin = self.p, self.cloud.spin
        centre, radius = self.landing()
        size, shown = math.sqrt(radius / 72), seg(p, .34, .52)
        for spark, (kind, x, y, depth) in zip(self.cloud.sparks, self.cloud.spots(radius)):
            u, r, q = spark[3:6]
            orbit = int(r * 3) % 3
            angle = q * math.tau + spin * 2 + p * (9 + orbit * 2.5)
            ring = (132 + (u - .5) * 12) * radius / 96
            ox, oy, oz = turn(math.cos(angle) * ring, 0, math.sin(angle) * ring,
                              ORBITS[orbit][0], spin * .25, ORBITS[orbit][1])
            near = 360 / (360 - oz)
            ox, oy = ox * near, oy * near
            come = out(seg(p, .34 + q * .14, .64 + q * .08))  # издалека на орбиту
            fold = inout(seg(p, .7 + u * .1, .86 + u * .12))  # с орбиты в сферу
            far, twist = 1 + (1 - come) * (6 + q * 7), (1 - come) * 2.8
            c, s = math.cos(twist), math.sin(twist)
            sx, sy = (ox * c - oy * s) * far, (ox * s + oy * c) * far
            near_depth = min(1.0, max(0.0, (oz + 70) / 140))
            dot(kind, centre.x() + mix(sx, x, fold), centre.y() + mix(sy, y, fold),
                mix(near_depth, depth, fold), size * (1 + (1 - come) * 1.2),
                shown if self.lands else shown * (1 - seg(p, .86, 1)))

    # --- слои на экране ------------------------------------------------------
    def paint_under(self, p, rect):
        """Фон окна; в конце он мягко уходит сверху вниз и открывает чат."""
        back = QColor(T["bg"])
        k = seg(self.p, REVEAL, 1.0)
        if k <= 0:
            return p.fillRect(rect, back)
        clear = QColor(back)
        clear.setAlpha(0)
        edge, soft = mix(-.35, 1.0, inout(k)), .35
        wipe = QLinearGradient(0, rect.top(), 0, rect.bottom())
        for at in (0.0, edge, edge + soft, 1.0):
            if 0 <= at <= 1:
                share = min(1.0, max(0.0, (at - edge) / soft))
                tint = QColor(back)
                tint.setAlphaF(share)
                wipe.setColorAt(at, tint)
        p.fillRect(rect, wipe)

    def paint(self, p):
        """Ореолы, свечение посадки и сами искры."""
        if self.p < .43:
            p.setOpacity(1 - seg(self.p, .23, .43))
            paint_halo(p, self._middle_now(),
                       self.start[1] * (1 + seg(self.p, 0, .42) ** 2.2 * 5) * 104 / 72)
        centre, radius = self.landing()
        if self.lands:
            p.setOpacity(seg(self.p, .6, .92))
            paint_halo(p, centre, radius * 104 / 72)
        p.setOpacity(1.0)
        warm = .55 * math.sin(math.pi * seg(self.p, .82, 1.0))
        if warm > .01 and self.lands:
            far = radius * 150 / 72
            glow = QRadialGradient(centre, far)
            for at, rgb, share in ((0, (255, 214, 190), 1.0), (.4, (255, 110, 70), .55),
                                   (1, (255, 92, 57), 0.0)):
                glow.setColorAt(at, QColor(*rgb, round(255 * warm * share)))
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(centre, far, far)
        p.drawImage(0, 0, self.trail)
