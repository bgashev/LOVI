"""Рисунки сканера: значки одной линией, живая страница с лучом, мягкие углы контура."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

from ..widgets import T

# значок — ломаные (x, y, …) и круги ("o", x, y, r) на поле 24×24
SIGNS = {
    "left": [(14, 6, 8, 12, 14, 18)], "ok": [(5, 12.5, 9.5, 17, 19, 7.5)], "close": [(6, 6, 18, 18), (18, 6, 6, 18)],
    "plus": [(12, 5, 12, 19), (5, 12, 19, 12)], "next": [(5, 12, 18, 12), (13, 6.5, 18.5, 12, 13, 17.5)],
    "page": [(13.5, 3, 7, 3, 7, 21, 18, 21, 18, 7.5, 13.5, 3, 13.5, 7.5, 18, 7.5), (10, 12, 15, 12), (10, 16, 15, 16)],
    "closer": [(9, 4, 4, 4, 4, 9), (15, 4, 20, 4, 20, 9), (9, 20, 4, 20, 4, 15), (15, 20, 20, 20, 20, 15), (4, 4, 9, 9), (20, 4, 15, 9), (4, 20, 9, 15), (20, 20, 15, 15)],
    "back": [(4, 9, 9, 9, 9, 4), (20, 9, 15, 9, 15, 4), (4, 15, 9, 15, 9, 20), (20, 15, 15, 15, 15, 20)],
    "dark": [("o", 12, 12, 4), (12, 2.5, 12, 4.5), (12, 19.5, 12, 21.5), (2.5, 12, 4.5, 12), (19.5, 12, 21.5, 12), (5.3, 5.3, 6.7, 6.7), (17.3, 17.3, 18.7, 18.7), (5.3, 18.7, 6.7, 17.3), (17.3, 6.7, 18.7, 5.3)],
    "blur": [("o", 12, 12, 8.5), ("o", 12, 12, 3)], "hold": [(4, 8, 4, 4, 8, 4), (16, 4, 20, 4, 20, 8), (20, 16, 20, 20, 16, 20), (8, 20, 4, 20, 4, 16), ("o", 12, 12, 3)],
    "music": [(9, 18, 9, 6, 19, 4, 19, 16), ("o", 6.5, 18, 2.5), ("o", 16.5, 16, 2.5)],
    "scan": [(4, 8, 4, 4, 8, 4), (16, 4, 20, 4, 20, 8), (20, 16, 20, 20, 16, 20), (8, 20, 4, 20, 4, 16), (7, 12, 17, 12)],
    "shield": [(12, 3, 19, 5.5, 19, 11, 17.5, 15.5, 12, 21, 6.5, 15.5, 5, 11, 5, 5.5, 12, 3), (9, 11.5, 11.3, 14, 15.2, 9.5)],
    "tap": [("o", 12, 9, 3), (12, 9, 12, 20), (6.5, 6, 5.5, 9, 6.5, 12), (17.5, 6, 18.5, 9, 17.5, 12)],
    "phone": [(8, 3, 16, 3, 17, 4, 17, 20, 16, 21, 8, 21, 7, 20, 7, 4, 8, 3), (11, 18, 13, 18)],
    "wifi": [(3, 9.5, 7, 6.8, 12, 5.8, 17, 6.8, 21, 9.5), (6.5, 13, 9, 11.4, 12, 10.8, 15, 11.4, 17.5, 13), ("o", 12, 17.5, 1.4)],
    "turn": [(19, 12, 18, 16, 14.5, 18.6, 10, 18.8, 6.5, 16.4, 5, 12.6, 6, 8.4, 9.4, 5.6, 13.6, 5.4, 18.5, 9), (18.8, 4.5, 18.8, 9.2, 14.2, 9.2)],
    "again": [(5, 11, 6.5, 7.6, 10, 5.5, 14, 5.6, 17.4, 7.6, 19.5, 10), (19.5, 5, 19.5, 10, 14.7, 10), (19, 13, 17.5, 16.4, 14, 18.5, 10, 18.4, 6.6, 16.4, 4.5, 14), (4.5, 19, 4.5, 14, 9.3, 14)],
    "bin": [(5, 7, 19, 7), (9.5, 7, 9.5, 4.5, 14.5, 4.5, 14.5, 7), (7, 7, 8, 20, 16, 20, 17, 7), (10.5, 11, 10.5, 16), (13.5, 11, 13.5, 16)],
    "pictures": [(7, 7, 20, 7, 20, 20, 7, 20, 7, 7), (4, 16, 4, 4, 16, 4), (7, 17, 11, 12.5, 14, 16, 16, 14, 20, 18), ("o", 15.5, 10.5, 1.3)],
    "shot": [("o", 12, 12, 9), ("o", 12, 12, 5)], "wait": [("o", 12, 12, 8.5), (12, 7.5, 12, 12, 15, 14)],
    "score": [(4, 7, 20, 7), (4, 11, 20, 11), (4, 15, 20, 15), (14, 15, 14, 4), ("o", 11.6, 16.6, 2.4)],
    "eye": [(3, 12, 7, 7.6, 12, 6, 17, 7.6, 21, 12, 17, 16.4, 12, 18, 7, 16.4, 3, 12), ("o", 12, 12, 2.6)],
}


def sign(p, kind, box, ink, width=1.9):
    p.save()
    p.translate(box.topLeft())
    p.scale(box.width() / 24, box.height() / 24)
    p.setPen(QPen(ink, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    for line in SIGNS[kind]:
        if line[0] == "o":
            p.drawEllipse(QPointF(line[1], line[2]), line[3], line[3])
        else:
            p.drawPolyline([QPointF(line[i], line[i + 1]) for i in range(0, len(line), 2)])
    p.restore()


def near(a, b, far):
    """Точка на отрезке ab в far от a."""
    d = b - a
    size = math.hypot(d.x(), d.y()) or 1
    return a + d * (min(far, size / 2.2) / size)


def soft_polygon(points, radius):
    path = QPainterPath()
    for n, b in enumerate(points):
        a, c = points[n - 1], points[(n + 1) % len(points)]
        path.lineTo(near(b, a, radius)) if n else path.moveTo(near(b, a, radius))
        path.quadTo(b, near(b, c, radius))
    path.closeSubpath()
    return path


def corner(a, b, c, long, radius):
    path = QPainterPath(near(b, a, long))
    path.lineTo(near(b, a, radius))
    path.quadTo(b, near(b, c, radius))
    path.lineTo(near(b, c, long))
    return path


NOTES = ((.28, 0, 4, 0), (.48, 0, 3, .05), (.70, 0, 2, .1), (.36, 1, 3, .33), (.62, 1, 4, .38), (.27, 2, 3, .66), (.52, 2, 4, .7), (.77, 2, 2, .74))


def page(p, box, t):
    """Нотный лист в видоискателе: по нему ходит луч, ноты вспыхивают вслед."""
    p.save()
    p.translate(0, 5 * math.sin(t * 1.3))
    w, h = box.width(), box.height()
    accent, dark = QColor(T["ac"]), QColor(T["bg"]).lightness() < 128
    leaf = box.adjusted(w * .1, h * .06, -w * .1, -h * .06)
    p.setPen(Qt.NoPen)
    for grow, alpha in ((12, 8), (5, 14)):
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawRoundedRect(leaf.adjusted(-grow, -grow + 6, grow, grow + 6), 18 + grow, 18 + grow)
    p.setBrush(QColor(T["card"]))
    p.setPen(QPen(QColor(T["line"]), 1.4))
    p.drawRoundedRect(leaf, 18, 18)
    phase = t * .38 % 2
    beam = (1 - math.cos(math.pi * phase)) / 2
    down = phase < 1
    ink = QColor(T["fg"])
    gap = h * .026
    rows = [leaf.top() + leaf.height() * (.17 + .27 * n) for n in range(3)]
    for y in rows:
        ink.setAlpha(70)
        p.setPen(QPen(ink, 1))
        for k in range(5):
            p.drawLine(QPointF(leaf.left() + w * .09, y + k * gap), QPointF(leaf.right() - w * .09, y + k * gap))
    for x, row, line, _ in NOTES:
        y = rows[row] + line * gap
        behind = beam - (y - leaf.top()) / leaf.height()
        lit = math.exp(-max(0, behind if down else -behind) * 5) if (behind > 0) == down else .0
        tone = QColor(*(round(a + (b - a) * lit) for a, b in zip(ink.getRgb()[:3], accent.getRgb()[:3])))
        tone.setAlphaF(.42 + .58 * lit)
        head = QPointF(box.left() + x * w, y)
        p.save()
        p.translate(head)
        p.setPen(QPen(tone, 1.8, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(gap * .85, -1), QPointF(gap * .85, -gap * 3.8))
        p.rotate(-20)
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        p.drawEllipse(QPointF(0, 0), gap * .95, gap * .72)
        p.restore()
    y = leaf.top() + leaf.height() * beam
    p.save()
    clip = QPainterPath()
    clip.addRoundedRect(leaf, 18, 18)
    p.setClipPath(clip, Qt.IntersectClip)
    tail = leaf.height() * .24 * (-1 if down else 1)
    veil = QLinearGradient(0, y + tail, 0, y)
    soft = QColor(accent)
    soft.setAlpha(0)
    veil.setColorAt(0, soft)
    soft.setAlpha(96 if dark else 74)
    veil.setColorAt(1, soft)
    p.fillRect(QRectF(leaf.left(), min(y, y + tail), leaf.width(), abs(tail)), veil)
    for wide, alpha in ((9, 40), (2.6, 255)):
        soft.setAlpha(alpha)
        p.setPen(QPen(soft, wide))
        p.drawLine(QPointF(leaf.left(), y), QPointF(leaf.right(), y))
    p.restore()
    p.setPen(QPen(accent, 4.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    points = [box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft()]
    for n in range(4):
        p.drawPath(corner(points[n - 1], points[n], points[(n + 1) % 4], w * .17, w * .1))
    p.restore()
