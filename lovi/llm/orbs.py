"""Центр чата у персон: четыре минималистичные фигуры рядом с «Роем».

Все живут в одних координатах (радиус около 72), с одними состояниями: spin — накопленный
поворот, think — доля раздумья, voice — громкость 0…1."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRadialGradient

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


def ink(p, t, spin, think, voice):
    """«Росчерк»: три чернильные линии в одно кольцо."""
    lines = ((T["fg"], .9, 2.4, 0.0), (T["ac"], .95, 2.0, 2.1), (T["fg"], .28, 1.2, 4.2))
    for k, (colour, alpha, wide, off) in enumerate(lines):
        points = []
        for i in range(120):
            q = i / 120 * TAU
            r = (66 + math.sin(q * 3 + t * 1.1 + off) * 3.2
                 + math.sin(q * 2 - t * .8 + off * 2) * 2.6
                 + voice * 13 * math.sin(q * 7 + t * 9 + off) - think * 8 * k)
            points.append(QPointF(math.cos(q) * r, math.sin(q) * r))
        p.setPen(pen(tone(colour, alpha * (1 - think * .65)), wide))
        p.setBrush(Qt.NoBrush)
        p.drawPath(closed(points))
        if think > .01:  # кометы
            r, start = 66 - 8 * k, spin * (1.6 + k * .5) + off
            box = QRectF(-r, -r, 2 * r, 2 * r)
            for j in range(18):
                p.setPen(pen(tone(colour, think * alpha * (j + 1) / 18), wide + j * .12))
                p.drawArc(box, int(-math.degrees(start + j * .1) * 16),
                          int(-math.degrees(.11) * 16))
    dot(p, 0, 0, 5 + voice * 6 + math.sin(t * 2) * .8, tone(T["ac"]))


def rays(p, t, spin, think, voice):
    """«Камертон»: круг из капсул."""
    count = 56
    for i in range(count):
        q = i / count * TAU - math.pi / 2
        calm = 7 + 4 * abs(math.sin(i * .45 + t * 1.3))
        loud = voice * 30 * abs(math.sin(i * 1.7 - t * 8) * math.cos(i * .31 + t * 2))
        hot = ((i / count - spin * .32) % 1) ** 5
        long = (calm + loud) * (1 - think) + (5 + 22 * hot) * think
        lit = min(1.0, voice * 1.4 * abs(math.sin(i * 1.7 - t * 8)) + think * hot)
        a = QPointF(math.cos(q) * 48, math.sin(q) * 48)
        b = QPointF(math.cos(q) * (48 + long), math.sin(q) * (48 + long))
        p.setPen(pen(tone(T["fg"], (.85 - .6 * think) * (1 - lit)), 3))
        p.drawLine(a, b)
        if lit > .01:
            p.setPen(pen(tone(T["ac"], lit), 3))
            p.drawLine(a, b)
    p.setPen(QPen(tone(T["fg"], .14), 1))
    p.setBrush(Qt.NoBrush)
    inner = 30 + math.sin(t * 1.8) * 1.2 + voice * 5
    p.drawEllipse(QPointF(0, 0), inner, inner)


def gyro(p, t, spin, think, voice):
    """«Гироскоп»: три тонких обода и бусины на них."""
    for k, (base, tilt_x, tilt_z, colour) in enumerate(((72, 1.15, .2, T["fg"]),
                                                       (58, .35, 1.05, T["ac"]),
                                                       (44, -.75, -1.0, PLUM))):
        r = base * (1 + voice * .12 * math.sin(t * 9 + k * 2))
        ax = tilt_x + spin * (.5 + .35 * k) * (-1 if k % 2 else 1)
        az = tilt_z + spin * .18 * (k + 1)

        def spot(q):
            x, y, z = turn(math.cos(q) * r, 0, math.sin(q) * r, ax, 0, az)
            near = 360 / (360 - z)
            return QPointF(x * near, y * near), z

        before, _ = spot(0)
        for i in range(1, 73):
            point, z = spot(i / 72 * TAU)
            depth = (z / r + 1) / 2
            p.setPen(pen(tone(colour, .2 + .6 * depth), 1 + 1.2 * depth))
            p.drawLine(before, point)
            before = point
        bead, z = spot(spin * (2.2 + k * .7) + k * 2)
        dot(p, bead.x(), bead.y(), 4 + 1.5 * z / r + voice * 3, tone(colour))
    dot(p, 0, 0, 8 + voice * 7 + think * 3 * math.sin(t * 6), tone(T["ac"], .95))


def drop(p, t, spin, think, voice):
    """«Капля»: живая коралловая капля со спутниками."""
    def shape(radius, wob, phase):
        points = []
        for i in range(96):
            q = i / 96 * TAU
            r = radius * (1 + wob * (.05 * math.sin(q * 2 + t * 1.4 + phase)
                                     + .035 * math.sin(q * 3 - t * 1.1 + phase * 2))
                          + voice * .14 * math.sin(q * 4 + t * 7 + phase) * math.sin(q * 2 - t * 3))
            points.append(QPointF(math.cos(q) * r, math.sin(q) * r))
        return closed(points)

    r = 56 * (1 - think * .28)
    p.setPen(Qt.NoPen)
    p.setBrush(tone(T["ac"], .14))
    p.drawPath(shape(r * 1.16, 1.8, 2))
    fill = QRadialGradient(QPointF(0, 0), r * 1.25, QPointF(-r * .4, -r * .45), r * .1)
    fill.setColorAt(0, QColor("#ffc2a6"))
    fill.setColorAt(.55, QColor(T["ac"]))
    fill.setColorAt(1, QColor(PLUM))
    p.setBrush(fill)
    p.drawPath(shape(r, 1, 0))
    p.save()
    p.translate(-r * .34, -r * .42)
    p.rotate(-40)
    p.setBrush(QColor(255, 255, 255, 140))
    p.drawEllipse(QPointF(0, 0), r * .2, r * .12)
    p.restore()
    if think > .01:
        for k in range(4):
            q = spin * (1.3 + k * .18) + k * TAU / 4
            far = r + (26 + 7 * math.sin(t * 2 + k)) * think
            dot(p, math.cos(q) * far, math.sin(q) * far, 7 - k,
                tone(PLUM if k % 2 else T["ac"], think))


DRAW = {"ink": ink, "rays": rays, "gyro": gyro, "drop": drop}


def paint(kind, p, centre, radius, t, spin, think, voice):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(centre)
    p.scale(radius / 72, radius / 72)
    DRAW[kind](p, t, spin, think, voice)
    p.restore()


def voice_of(weight, t):
    """Громкость для «слушаю», когда настоящего звука нет."""
    return weight * max(0.0, .45 + .4 * math.sin(t * 7.3) * math.sin(t * 2.1)
                        + .15 * math.sin(t * 13))
