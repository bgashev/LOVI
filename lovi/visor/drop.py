"""«Капля»: окно с лицом в Face ID. Человек придвинулся и кадр стал ниже круга — круг перетекает в
капсулу по форме кадра, а деления кольца плывут по её контуру. Пустых «шапок» не остаётся."""
import math

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QPainterPath

PULL = .26      # насколько (в долях радиуса) скругление подбирается, когда лицо совсем близко


def _clamp(value, low, high):
    return (low + high) / 2 if low > high else min(max(value, low), high)


class Drop:
    def __init__(self, box, where=None, image=None):
        """box: круг на экране; where: (x, y, высота лица) в долях кадра; image: (ширина, высота) кадра."""
        self.centre = box.center()
        side = box.width()
        cx, cy, radius = self.centre.x(), self.centre.y(), side / 2
        self.w, self.h, self.r, self.frame = side, side, radius, None
        if where is None or image is None:
            return
        size = max(where[2], .05)
        high = side / size
        wide = high * image[0] / image[1]
        self.h = min(side, high)
        self.w = min(side + (side - self.h) * .5, wide)
        close = min(max((size - 1.0) / .3, 0.0), 1.0)
        self.r = max(min(self.h / 2, self.w / 2, radius) - close * PULL * radius, min(20.0, self.h / 2))
        left = _clamp(cx - where[0] * wide, cx + self.w / 2 - wide, cx - self.w / 2)
        top = cy - high / 2 if high <= side else _clamp(cy - where[1] * high, cy + radius - high, cy - radius)
        self.frame = QRectF(left, top, wide, high)

    def path(self, grow=0.0):
        shape = QPainterPath()
        w, h = self.w + 2 * grow, self.h + 2 * grow
        shape.addRoundedRect(QRectF(self.centre.x() - w / 2, self.centre.y() - h / 2, w, h), self.r + grow, self.r + grow)
        return shape

    def edge(self, angle, out=0.0):
        """Точка контура и нормаль в ней. angle — как у круга: 0 справа, дальше по часовой; у круга это он и есть."""
        r = min(self.r, self.w / 2, self.h / 2)
        a, b, quarter = self.w / 2 - r, self.h / 2 - r, math.pi / 2 * r
        lengths = (b, quarter, 2 * a, quarter, 2 * b, quarter, 2 * a, quarter, b)
        s = (angle / (2 * math.pi)) % 1.0 * sum(lengths)
        part = 0
        while part < 8 and s > lengths[part]:
            s -= lengths[part]
            part += 1
        if part % 2:        # скругления
            ox, oy, start = ((a, b, 0), (-a, b, .5), (-a, -b, 1.0), (a, -b, 1.5))[part // 2]
            turn = start * math.pi + s / r
            nx, ny = math.cos(turn), math.sin(turn)
            x, y = ox + nx * r, oy + ny * r
        else:               # прямые
            x, y, nx, ny = ((a + r, s, 1, 0), (a - s, b + r, 0, 1), (-a - r, b - s, -1, 0), (-a + s, -b - r, 0, -1), (a + r, -b + s, 1, 0))[part // 2]
        return QPointF(self.centre.x() + x + nx * out, self.centre.y() + y + ny * out), QPointF(nx, ny)
