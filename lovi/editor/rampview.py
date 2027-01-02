"""Окно кривой скорости: готовые формы слева, график с точками справа."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen
from PySide6.QtWidgets import QGridLayout, QWidget

from ..toolparts import painter
from . import ramp
from .pick import Dialog, Label
from .theme import T, Flat, dark, radius, strict, text

LINES = ((4.0, "×4"), (2.0, "×2"), (1.0, "×1"), (.5, "×0,5"), (.25, "×0,25"))
NEAR = 12           # px: насколько близко к точке считается «по точке»


def level(speed, box):
    """Высота скорости на графике: ×1 посередине, вдвое быстрее и вдвое медленнее — на равных шагах."""
    from math import log2
    return box.center().y() - log2(speed) / 4 * box.height()


def curve(points, box):
    path = QPainterPath()
    way = ramp.Map(points, 1.0)
    for n in range(81):
        u = n / 80
        spot = QPointF(box.left() + u * box.width(), level(way.speed(u), box))
        path.moveTo(spot) if not n else path.lineTo(spot)
    return path


def long(seconds):
    """«7,4 с» или «4:47»: минуты с минуты."""
    if seconds < 59.95:
        return f"{seconds:.1f} с".replace(".", ",")
    return f"{round(seconds) // 60}:{round(seconds) % 60:02d}"


class Shape(QWidget):
    """Карточка готовой формы: маленький график и слово."""

    def __init__(self, dialog, key, name, points):
        super().__init__()
        self.dialog, self.key, self.name, self.points = dialog, key, name, points
        self.setFixedHeight(62)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(name)

    def mousePressEvent(self, _):
        self.dialog.choose(self.key, self.points)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        on = self.dialog.key == self.key
        p.setPen(QPen(QColor(T["ac" if on else "mu" if self.underMouse() else "line"]), 1))
        p.setBrush(QColor(T["soft" if on or self.underMouse() else "bg"]))
        p.drawRoundedRect(box, radius(8), radius(8))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg" if on else "mu"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(curve(self.points, QRectF(10, 8, self.width() - 20, 30)))
        text(p, QRectF(0, 40, self.width(), 18), self.name, 11.5, T["fg"], 700)


class Graph(QWidget):
    """Кривая: точки тянут мышью, двойной щелчок добавляет, правый убирает."""

    def __init__(self, dialog):
        super().__init__()
        self.dialog, self.held, self.hot = dialog, None, None
        self.setMouseTracking(True)
        self.setMinimumHeight(180)

    def field(self):
        return QRectF(46, 14, self.width() - 60, self.height() - 28)

    def spot(self, point):
        box = self.field()
        return QPointF(box.left() + point[0] * box.width(), level(point[1], box))

    def value(self, at):
        box = self.field()
        u = (at.x() - box.left()) / box.width()
        speed = 2 ** ((box.center().y() - at.y()) / box.height() * 4)
        if abs(speed - 1) < .07:                      # обычный ход ловится сам
            speed = 1.0
        return min(1.0, max(0.0, u)), min(ramp.FASTEST, max(ramp.SLOWEST, speed))

    def hit(self, at):
        found = [(((self.spot(point) - at).manhattanLength()), n) for n, point in enumerate(self.dialog.points)]
        far, n = min(found)
        return n if far <= NEAR * 1.5 else None

    def mousePressEvent(self, event):
        n = self.hit(event.position())
        if event.button() == Qt.RightButton:
            if n is not None and 0 < n < len(self.dialog.points) - 1:
                del self.dialog.points[n]
                self.hot = None
                self.dialog.edited()
            return
        self.held = n

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton and self.hit(event.position()) is None and len(self.dialog.points) < 9:
            u, speed = self.value(event.position())
            self.dialog.points.append([u, speed])
            self.dialog.points.sort()
            self.held = self.dialog.points.index([u, speed])
            self.dialog.edited()

    def mouseMoveEvent(self, event):
        if self.held is not None:
            u, speed = self.value(event.position())
            points, n = self.dialog.points, self.held
            if n == 0 or n == len(points) - 1:
                u = points[n][0]                      # края ходят только вверх и вниз
            else:
                u = min(points[n + 1][0] - .03, max(points[n - 1][0] + .03, u))
            points[n] = [u, speed]
            return self.dialog.edited()
        self.hot = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if self.hot is not None else Qt.ArrowCursor)
        self.update()

    def mouseReleaseEvent(self, _):
        self.held = None

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), radius(10), radius(10))
        box = self.field()
        for speed, name in LINES:
            y = level(speed, box)
            p.setPen(QPen(QColor(T["line"]), 1, Qt.SolidLine if speed == 1 else Qt.DotLine))
            p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            text(p, QRectF(4, y - 9, 34, 18), name, 10.5, T["mu"], 600, align=Qt.AlignRight | Qt.AlignVCenter)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg"]), 2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(curve(self.dialog.points, box))
        for n, point in enumerate(self.dialog.points):
            big = n in (self.hot, self.held)
            p.setPen(QPen(QColor(T["fg"]), 1.8))
            p.setBrush(QColor(T["fg"] if big else T["card"]))
            p.drawEllipse(self.spot(point), 6 if big else 5, 6 if big else 5)
        if self.held is not None:
            u, speed = self.dialog.points[self.held]
            at = self.spot(self.dialog.points[self.held])
            word = f"×{speed:.2f}".replace(".", ",")
            left = min(box.right() - 50, max(box.left(), at.x() - 25))
            text(p, QRectF(left, at.y() - 28 if at.y() > box.top() + 22 else at.y() + 10, 50, 18), word, 11.5, T["fg"], 800)


class Ramp(Dialog):
    TITLE, ICON, SIZE = "Кривая скорости", "cut:ramp", (720, 460)

    def __init__(self, page, ident):
        super().__init__(page)
        self.ident = ident
        clip = page.project.get(ident)
        self.span = page.project.segment(ident)[2]
        self.points = [list(point) for point in clip.ramp["points"]] if clip.ramp else [list(point) for point in ramp.PRESETS[0][2]]
        self.key = next((key for key, _, points in ramp.PRESETS if points == self.points), "")
        with dark():
            cards = QWidget()
            grid = QGridLayout(cards)
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(6)
            self.shapes = [Shape(self, *row) for row in ramp.PRESETS]
            for n, one in enumerate(self.shapes):
                grid.addWidget(one, n // 2, n % 2)
            self.left.addWidget(cards)
            self.left.addStretch()
            self.graph = Graph(self)
            self.right.addWidget(self.graph, 1)
            self.total = Label("", "clock")
            self.right.addWidget(self.total)
            self.right.addWidget(Label("Тяни точки. Двойной щелчок добавит, правый уберёт.", "", True))
            if clip.ramp:
                self.foot.addWidget(Flat("Убрать кривую", "cut:undo", False, self.remove, 32))
            self.foot.addStretch()
            self.foot.addWidget(Flat("Отмена", "x", False, self.leave, 32))
            self.foot.addWidget(Flat("Применить", "cut:ok", True, self.accept, 32))
        self.edited(keep=True)

    def choose(self, key, points):
        self.points = [list(point) for point in points]
        self.edited(keep=True)

    def edited(self, keep=False):
        if not keep:
            self.key = "flat"
        else:
            self.key = next((key for key, _, points in ramp.PRESETS if points == self.points), "flat")
        now = ramp.Map(self.points, self.span).total
        self.total.put(f"Было {long(self.span)} → станет {long(now)}")
        self.graph.update()
        for one in self.shapes:
            one.update()

    def accept(self):
        self.leave()
        self.page.apply_ramp(self.ident, ramp.clean(self.points))

    def remove(self):
        self.leave()
        self.page.clear_ramp(self.ident)


strict(Shape, Graph)
