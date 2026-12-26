"""Сетка под виджетом, пока его несут: точки на стыках клеток светлеют вокруг него, а будущее место
мягко переезжает следом. Окно прозрачное для мыши, лежит под виджетами и живёт только во время переноса."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from ..pace import tune
from ..widgets import T, reduced_motion
from . import shelf

REACH = 250.0       # как далеко от виджета видна сетка
LAND = .55          # секунд догорает волна после посадки
PUSH = 5.0          # на сколько точек сетка расступается
FINE = 5            # мелких точек на сторону клетки


def ease(v):
    v = max(0.0, min(1.0, v))
    return v * v * (3 - 2 * v)


def away(box, x, y):
    """Расстояние от точки до виджета; внутри него — ноль."""
    dx = max(box.left() - x, 0.0, x - box.right())
    dy = max(box.top() - y, 0.0, y - box.bottom())
    return math.hypot(dx, dy)


class Field(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnBottomHint | Qt.NoDropShadowWindowHint
                         | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.shown, self.held, self.landed = 0.0, False, 0.0
        self.box = self.slot = self.goal = None        # виджет, место на экране сейчас и куда оно едет
        self.origin, self.grid, self.radius = QPointF(), (1, 1), 28
        self.ink = QColor("#ffffff")                   # светлая на тёмных обоях, тёмная на светлых
        self.last, self.dirty = time.monotonic(), QRectF()
        self.timer = QTimer(self)
        tune(self.timer)
        self.timer.timeout.connect(self.tick)

    # --- что происходит ---
    def follow(self, area, origin, grid, box, goal, radius, ink="#ffffff"):
        """Виджет несут. Всё в координатах стола; goal — куда он встанет, None — места нет."""
        if self.geometry() != area:
            self.setGeometry(area)
            self.slot = None
        shift = QPointF(area.topLeft())
        self.origin, self.grid, self.radius = QPointF(origin) - shift, grid, radius
        self.ink = QColor(ink)
        self.box = QRectF(box).translated(-shift)
        self.goal = QRectF(goal).translated(-shift) if goal is not None else None
        if self.slot is None or self.goal is None or not self.held or reduced_motion():
            self.slot = QRectF(self.goal) if self.goal is not None else None
        fresh = not self.held
        self.held, self.landed = True, 0.0
        if fresh:
            self.last = time.monotonic()
            self.shown = 1.0 if reduced_motion() else self.shown
            self.show()
            self.timer.start()
        self.refresh()
        return fresh

    def land(self):
        """Отпустили: по точкам расходится волна, и сетка гаснет."""
        self.held = False
        if reduced_motion() or not self.isVisible():
            return self.leave()
        self.landed = time.monotonic()
        if self.goal is not None:
            self.box = self.slot = QRectF(self.goal)

    def leave(self):
        self.held, self.shown, self.landed = False, 0.0, 0.0
        self.timer.stop()
        self.hide()

    def tick(self):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        if self.held:
            self.shown = min(1.0, self.shown + passed / .22)
        elif now - self.landed >= LAND:
            return self.leave()
        if self.slot is not None and self.goal is not None and self.slot != self.goal:
            k = 1 - math.exp(-passed * 17)
            gaps = [b - a for a, b in zip(self.slot.getCoords(), self.goal.getCoords())]
            near = max(abs(g) for g in gaps) < .4
            self.slot = QRectF(self.goal) if near else self.slot.adjusted(*(g * k for g in gaps))
        self.refresh()

    def refresh(self):
        """Перерисовываем только окрестность виджета: прежнюю и новую."""
        if self.box is None:
            return
        spot = self.box.united(self.slot) if self.slot is not None else self.box
        spot = spot.adjusted(-REACH - 40, -REACH - 40, REACH + 40, REACH + 40)
        self.update(spot.united(self.dirty).toAlignedRect())
        self.dirty = spot

    # --- вид ---
    def dots(self):
        """Точки рядом: (x, y, сила 0…1, касается ли будущего места, узел ли это)."""
        if self.box is None:
            return
        gone = (time.monotonic() - self.landed) / LAND if self.landed else 0.0
        centre, step = self.box.center(), shelf.CELL
        reach = REACH * (.35 + .65 * ease(self.shown))
        near = self.box.adjusted(-reach, -reach, reach, reach)
        first = [max(0, math.floor((a - o) / step)) for a, o in ((near.left(), self.origin.x()), (near.top(), self.origin.y()))]
        last = [min(n, math.ceil((a - o) / step) + 1) for a, o, n in
                ((near.right(), self.origin.x(), self.grid[0]), (near.bottom(), self.origin.y(), self.grid[1]))]
        edge = self.goal.adjusted(-shelf.GAP, -shelf.GAP, shelf.GAP, shelf.GAP) if self.goal is not None else None
        for i in range(first[0] * FINE, last[0] * FINE + 1):
            knot = i % FINE == 0
            for j in range(first[1] * FINE, last[1] * FINE + 1, 1 if knot else FINE):       # между узлами точки идут только по линиям
                main = knot and j % FINE == 0
                x, y = self.origin.x() + i * step / FINE - shelf.GAP / 2, self.origin.y() + j * step / FINE - shelf.GAP / 2
                if not main and self.slot is not None and self.slot.contains(x, y):
                    continue                          # внутри будущего места чисто
                far = away(self.box, x, y)
                power = ease(1 - far / reach) * ease(self.shown)
                if self.landed:                       # волна: точка вспыхивает, когда круг доходит до неё
                    ring = math.exp(-((far - gone * REACH * 1.15) / 46) ** 2)
                    power = max(power * (1 - ease(gone * 1.5)), ring * (1 - gone) * ease(1 - far / (REACH * 1.2)))
                if power <= .01:
                    continue
                dx, dy = x - centre.x(), y - centre.y()
                long = math.hypot(dx, dy) or 1.0
                push = 0.0 if self.landed else PUSH * power * ease(far / 60)
                yield x + dx / long * push, y + dy / long * push, power, main and edge is not None and edge.contains(x, y), main

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setCompositionMode(QPainter.CompositionMode_Source)
        p.fillRect(event.rect(), Qt.transparent)
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        light = ease(self.shown)
        if self.landed:
            light *= 1 - ease((time.monotonic() - self.landed) / (LAND * .6))
        accent = QColor(T["ac"])
        ink = self.ink
        if self.slot is not None and light > .01:
            path = QPainterPath()
            path.addRoundedRect(self.slot.adjusted(.75, .75, -.75, -.75), self.radius, self.radius)
            fill, line = QColor(ink), QColor(ink)
            fill.setAlphaF((.13 if ink.lightness() > 128 else .06) * light)
            line.setAlphaF((.85 if ink.lightness() > 128 else .5) * light)
            p.fillPath(path, fill)
            p.setPen(QPen(line, 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)
        p.setPen(Qt.NoPen)
        for x, y, power, touch, main in self.dots():
            size = 1.6 + 1.3 * power + (.8 if touch else 0) if main else 1.0
            tone = QColor(accent if touch else ink)
            tone.setAlphaF(min(1.0, (.95 if touch else .85 if main else .42) * power))
            p.setBrush(tone)
            p.drawEllipse(QPointF(x, y), size, size)
        p.end()
