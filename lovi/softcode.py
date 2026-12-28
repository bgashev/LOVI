"""QR для телефона: один и тот же мягкий рисунок везде. Соседние клетки слиты, одиночные — точки, уголки скруглены."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import T, reduced_motion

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
            for way, (next_col, next_row) in enumerate(((col + 1, row), (col, row + 1))):   # перемычки растут вместе с соседями, а не щёлкают
                if not dark(next_col, next_row):
                    continue
                join = min(here, grown(next_col, next_row)) * 2 - 1
                if join > 0:
                    thin = thick * join * join * (3 - 2 * join)
                    shape.addRect(QRectF(x + thick / 2, y + (thick - thin) / 2, cell, thin) if way == 0
                                  else QRectF(x + (thick - thin) / 2, y + thick / 2, thin, cell))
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


def waiting(p, box, t, radius=None):
    """Код ещё готовится: три «глаза» уже на месте, а между ними из точек расходятся волны цвета программы."""
    radius = box.width() * .075 if radius is None else radius
    count = 25
    cell = box.width() / (count + 2 * QUIET)
    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(PAPER))
    p.drawRoundedRect(box, radius, radius)
    p.translate(box.left() + QUIET * cell, box.top() + QUIET * cell)
    ink, accent, middle = QColor(INK), QColor(T["ac"]), (count - 1) / 2
    eyes = ((0, 0), (count - 7, 0), (0, count - 7))
    for row in range(count):
        for col in range(count):
            if any(x - 1 <= col < x + 8 and y - 1 <= row < y + 8 for x, y in eyes):
                continue
            far = math.hypot(col - middle, row - middle)
            wave = max(0.0, math.sin(far * .55 - t * 4.2 + ((col * 7 + row * 13) % 5) * .22)) ** 3
            colour = QColor(*(round(a + (b - a) * wave) for a, b in ((ink.red(), accent.red()), (ink.green(), accent.green()), (ink.blue(), accent.blue()))))
            colour.setAlphaF(.10 + .85 * wave)
            p.setBrush(colour)
            r = cell * (.16 + .32 * wave)
            p.drawEllipse(QPointF((col + .5) * cell, (row + .5) * cell), r, r)
    for n, (col, row) in enumerate(eyes):
        at = QRectF(col * cell, row * cell, 7 * cell, 7 * cell)
        beat = .5 + .5 * math.sin(t * 3 - n * 1.3)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(ink, cell))
        p.drawRoundedRect(at.adjusted(cell / 2, cell / 2, -cell / 2, -cell / 2), 2.1 * cell, 2.1 * cell)
        p.setPen(Qt.NoPen)
        p.setBrush(accent if beat > .8 else ink)
        grow = .25 * cell * beat
        p.drawRoundedRect(at.adjusted(2 * cell + .25 * cell - grow, 2 * cell + .25 * cell - grow,
                                      -2 * cell - .25 * cell + grow, -2 * cell - .25 * cell + grow), .95 * cell, .95 * cell)
    p.restore()


class CodeBox(QWidget):
    """Плашка с QR. Пока кода нет (matrix = None), играет ожидание; пришёл — точки всплывают волной."""
    BORN = 1.1     # секунд на появление
    MELT = .3      # за столько тают волны ожидания

    def __init__(self, side):
        super().__init__()
        self._matrix, self.since = None, 0.0
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.update)
        pace.tune(self.clock)                     # по частоте экрана, а не 30 раз в секунду
        self.setFixedSize(side, side)

    @property
    def matrix(self):
        return self._matrix

    @matrix.setter
    def matrix(self, value):
        if value == self._matrix:
            return
        self._matrix, self.since = value, time.monotonic()
        if self.isVisible():
            self.wake()
        self.update()

    def wake(self):
        pace.tune(self.clock)
        self.clock.start()

    def showEvent(self, _):
        self.wake()

    def hideEvent(self, _):
        self.clock.stop()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box, now = QRectF(self.rect()), time.monotonic()
        still = reduced_motion()
        if self._matrix is None:
            if still:
                self.clock.stop()
            waiting(p, box, 0.0 if still else now, 16)
        else:
            born = 1.0 if still else (now - self.since) / self.BORN
            if born >= 1:
                self.clock.stop()
                plate(p, box, self._matrix, 16)
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(PAPER))
                p.drawRoundedRect(box, 16, 16)
                melt = (now - self.since) / self.MELT
                if melt < 1:                                    # ожидание не обрывается, а тает под новым кодом
                    p.setOpacity(1 - melt * melt * (3 - 2 * melt))
                    waiting(p, box, now, 16)
                    p.setOpacity(1.0)
                p.setPen(Qt.NoPen)
                cell = box.width() / (len(self._matrix) + 2 * QUIET)
                p.translate(QUIET * cell, QUIET * cell)
                draw_code(p, self._matrix, cell, max(born, .001))
        p.end()
