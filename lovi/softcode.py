"""QR для телефона: один и тот же мягкий рисунок везде. Соседние клетки слиты, одиночные — точки, уголки скруглены."""
import math

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen

INK, PAPER = "#161412", "#F6F1EA"             # код всегда тёмный на светлом: так его читает любая камера
QUIET = 2.6                                    # поле вокруг, в клетках


def spring(t):
    """0→1 с лёгким перелётом."""
    t = min(max(t, 0.0), 1.0) - 1
    return 1 + t * t * (2.7 * t + 1.7)


def draw_code(p, matrix, cell, born=1.0):
    """Мягкий QR: соседние точки сливаются в капли, три «глаза» — скруглённые."""
    count = len(matrix)
    eyes = ((0, 0), (count - 7, 0), (0, count - 7))
    ink = QColor(INK)

    def dark(col, row):
        return (0 <= col < count and 0 <= row < count and matrix[row][col]
                and not any(x <= col < x + 7 and y <= row < y + 7 for x, y in eyes))

    shape = QPainterPath()
    shape.setFillRule(Qt.WindingFill)
    thick = cell                                    # соседние слиты без просвета
    gap = (cell - thick) / 2
    middle = (count - 1) / 2

    def grown(col, row):  # точки всплывают волной от середины
        far = math.hypot(col - middle, row - middle) / (middle * 1.42)
        return min(max((born - .12 - far * .5) / .38, 0.0), 1.0)

    if born >= 1:                                   # целые отрезки одной фигурой: края ровные, без бусин на стыках
        for way in (0, 1):
            for line in range(count):
                at = 0
                while at < count:
                    end = at
                    while end < count and dark(*((end, line) if way == 0 else (line, end))):
                        end += 1
                    if end - at > 1 or end > at and way == 0 and not dark(at, line - 1) and not dark(at, line + 1):
                        box = QRectF(at * cell, line * cell, (end - at) * cell, cell) if way == 0 else QRectF(line * cell, at * cell, cell, (end - at) * cell)
                        shape.addRoundedRect(box, cell / 2, cell / 2)
                    at = max(end, at + 1)
    for row in range(count if born < 1 else 0):
        for col in range(count):
            if not dark(col, row):
                continue
            x, y = col * cell + gap, row * cell + gap
            here = grown(col, row)
            if here <= 0:
                continue
            size = thick * spring(here)
            shift = (thick - size) / 2
            shape.addRoundedRect(QRectF(x + shift, y + shift, size, size), size / 2, size / 2)
            if here < 1:
                continue
            if dark(col + 1, row) and grown(col + 1, row) >= 1:  # перемычки к соседям
                shape.addRect(QRectF(x + thick / 2, y, cell, thick))
            if dark(col, row + 1) and grown(col, row + 1) >= 1:
                shape.addRect(QRectF(x, y + thick / 2, thick, cell))
    p.fillPath(shape, ink)
    for n, (col, row) in enumerate(eyes):
        at = QRectF(col * cell, row * cell, 7 * cell, 7 * cell)
        pop = spring((born - n * .1) / .45)
        if pop <= 0:
            continue
        p.save()
        p.translate(at.center())
        p.scale(pop, pop)
        p.translate(-at.center())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, cell))
        p.drawRoundedRect(at.adjusted(cell / 2, cell / 2, -cell / 2, -cell / 2),
                          2.1 * cell, 2.1 * cell)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawRoundedRect(at.adjusted(2 * cell, 2 * cell, -2 * cell, -2 * cell), .95 * cell, .95 * cell)
        p.restore()


def plate(p, box, matrix, radius=None):
    """Светлая плашка и код на ней."""
    radius = box.width() * .075 if radius is None else radius
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(PAPER))
    p.drawRoundedRect(box, radius, radius)
    cell = box.width() / (len(matrix) + 2 * QUIET)
    p.translate(box.left() + QUIET * cell, box.top() + QUIET * cell)
    p.setPen(Qt.NoPen)
    draw_code(p, matrix, cell)
    p.restore()
