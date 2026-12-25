"""Кисть с памятью: цвет, толщина и прозрачность живут отдельно от фигур. На ней написан рисунок персонажей."""
import functools
import math
import re

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform

from ..studio import face


@functools.lru_cache(maxsize=512)
def colour(words):
    """#rgb, #rrggbb, #rrggbbaa и rgba(…) → QColor."""
    if words.startswith("rgba"):
        r, g, b, a = (float(v) for v in re.findall(r"-?[\d.]+(?:e-?\d+)?", words))
        return QColor(int(r), int(g), int(b), round(255 * max(0.0, min(1.0, a))))
    return QColor("#" + words[7:9] + words[1:7]) if len(words) == 9 else QColor(words)


class Ink:
    def __init__(self, painter):
        self.p, self.path = painter, QPainterPath()
        self.paint = self.ink = "#000"
        self.wide, self.alpha, self.cap, self.kept = 1.0, 1.0, "round", []

    # --- состояние ---
    def save(self):
        self.p.save()
        self.kept.append((self.paint, self.ink, self.wide, self.alpha, self.cap))

    def restore(self):
        self.p.restore()
        self.paint, self.ink, self.wide, self.alpha, self.cap = self.kept.pop()

    def shift(self, x, y):
        self.p.translate(x, y)

    def turn(self, angle):
        self.p.rotate(math.degrees(angle))

    def scale(self, x, y):
        self.p.scale(x or 1e-6, y or 1e-6)

    def bend(self, a, b, c, d, e, f):
        self.p.setTransform(QTransform(a, b, c, d, e, f), True)

    def tone(self, words):
        found = colour(words)
        if self.alpha >= 1:
            return found
        found = QColor(found)
        found.setAlphaF(found.alphaF() * max(0.0, self.alpha))
        return found

    # --- путь ---
    def begin(self):
        self.path = QPainterPath()

    def move(self, x, y):
        self.path.moveTo(x, y)

    def line(self, x, y):
        self.path.lineTo(x, y) if self.path.elementCount() else self.path.moveTo(x, y)

    def quad(self, a, b, x, y):
        self.path.quadTo(a, b, x, y)

    def curve(self, a, b, c, d, x, y):
        self.path.cubicTo(a, b, c, d, x, y)

    def close(self):
        self.path.closeSubpath()

    def box(self, x, y, w, h, r):
        r = min(r, abs(w) / 2, abs(h) / 2)
        self.path.addRoundedRect(QRectF(x, y, w, h), r, r)

    def arc(self, x, y, r, a, b):
        self.oval(x, y, r, r, 0, a, b)

    def oval(self, x, y, rx, ry, turn, a, b):
        box = QRectF(x - rx, y - ry, 2 * rx, 2 * ry)
        if b - a >= math.tau - .01:
            if turn:
                one = QPainterPath()
                one.addEllipse(QRectF(-rx, -ry, 2 * rx, 2 * ry))
                return self.path.addPath(QTransform().translate(x, y).rotate(math.degrees(turn)).map(one))
            return self.path.addEllipse(box)
        if self.path.elementCount():
            self.path.lineTo(x + rx * math.cos(a), y + ry * math.sin(a))
        else:
            self.path.arcMoveTo(box, -math.degrees(a))
        self.path.arcTo(box, -math.degrees(a), -math.degrees(b - a))

    # --- краска ---
    def fill(self):
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(self.tone(self.paint))
        self.path.setFillRule(Qt.WindingFill)
        self.p.drawPath(self.path)

    def stroke(self):
        self.p.setBrush(Qt.NoBrush)
        self.p.setPen(QPen(self.tone(self.ink), self.wide, Qt.SolidLine, Qt.FlatCap if self.cap == "butt" else Qt.RoundCap, Qt.RoundJoin))
        self.p.drawPath(self.path)

    def clip(self):
        self.p.setClipPath(self.path, Qt.IntersectClip)

    def block(self, x, y, w, h):
        self.p.fillRect(QRectF(x, y, w, h), self.tone(self.paint))

    # --- готовые фигуры ---
    def dot(self, x, y, r, paint):
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(self.tone(paint))
        self.p.drawEllipse(QPointF(x, y), r, r)

    def slab(self, x, y, w, h, r, paint):
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(self.tone(paint))
        r = min(r, abs(w) / 2, abs(h) / 2)
        self.p.drawRoundedRect(QRectF(x, y, w, h), r, r)

    def lines(self, points, wide, ink):
        self.path = QPainterPath(QPointF(*points[0]))
        for one in points[1:]:
            self.path.lineTo(*one)
        self.wide, self.ink, self.cap = wide, ink, "round"
        self.stroke()

    def heart(self, a, b, k, paint):
        self.begin()
        self.move(a, b + k)
        self.curve(a - k * 2, b - k * .4, a - k * .8, b - k * 1.8, a, b - k * .5)
        self.curve(a + k * .8, b - k * 1.8, a + k * 2, b - k * .4, a, b + k)
        self.paint = paint
        self.fill()

    def star(self, a, b, k, paint):
        self.begin()
        for q in range(8):
            d = k * .38 if q % 2 else k
            self.line(a + math.cos(q * .7854) * d, b + math.sin(q * .7854) * d)
        self.close()
        self.paint = paint
        self.fill()

    def word(self, words, x, y, size, paint, align="left", weight=800, family="H"):
        self.p.setFont(face(size, weight, True))
        self.p.setPen(self.tone(paint))
        box = QRectF(x - 60, y - 20, 120, 40) if align == "center" else QRectF(x, y - 20, 120, 40)
        self.p.drawText(box, Qt.AlignCenter if align == "center" else Qt.AlignLeft | Qt.AlignVCenter, words)
