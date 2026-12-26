"""«Свет края» Drop: тонкая полоска света на краю экрана, которая ведёт файл к точке.

Пока файл тащат, у края горит тонкая линия акцента напротив файла, с мягким свечением.
Чем ближе файл, тем она длиннее и ярче. Когда файл подходит к точке, линия сжимается и
съезжает к ней, а у точки «дышит» кольцо с точкой: сюда бросать. Когда файл влетел,
кольцо расходится и гаснет, а карточка раскрывается кругом из той же точки.

Окно света прозрачно для мыши и перетаскивания: файл бросают в карточку под ним, а свет
только рисует. Окно — узкая полоса вдоль края, на весь этот край."""
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import T

DEPTH = 150   # толщина полосы окна от края внутрь экрана
WAKE = 320    # с какого расстояния до точки файл «пойман» точкой
GRAB = (260, 90)  # линия начинает съезжать к точке и доезжает до неё
RING = 20     # радиус кольца у точки


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def spring(t):
    """Выход с лёгким перелётом."""
    t = clamp(t)
    c1 = 1.9
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def ease(t):
    return 1 - (1 - clamp(t)) ** 3


class Goo(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.NoDropShadowWindowHint | Qt.WindowDoesNotAcceptFocus
                         | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_MacAlwaysShowToolWindow)
        self.live = False
        self.near = self.pull = 0.0
        self.swallowed = 0.0       # когда файл влетел: кольцо расходится, свет гаснет
        self.point = QPoint()      # точка Drop на краю, в координатах экрана
        self.inward = QPointF(-1, 0)
        self.along = 0.0           # где вдоль края сейчас середина линии
        self.span = 1.0            # длина этого края
        self.wide = 1.0            # ширина экрана поперёк края
        self.last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)

    # --- управление из Spot ---
    def start(self, area, point):
        """Началось перетаскивание у точки на краю этого экрана."""
        self.point = QPoint(point)
        x, y = point.x(), point.y()
        sides = {"r": area.right() - x, "l": x - area.left(), "b": area.bottom() - y, "t": y - area.top()}
        side = min(sides, key=sides.get)
        if side in "rl":
            self.inward = QPointF(-1 if side == "r" else 1, 0)
            left = area.right() - DEPTH + 1 if side == "r" else area.left()
            self.setGeometry(QRect(left, area.top(), DEPTH, area.height()))
            self.span, self.wide = area.height(), area.width()
        else:
            self.inward = QPointF(0, -1 if side == "b" else 1)
            top = area.bottom() - DEPTH + 1 if side == "b" else area.top()
            self.setGeometry(QRect(area.left(), top, area.width(), DEPTH))
            self.span, self.wide = area.width(), area.height()
        self.live, self.swallowed = True, 0.0
        self.near = self.pull = 0.0
        self.along = self.coord(QCursor.pos())
        self.last = time.monotonic()
        self.show()
        pace.tune(self.timer).start()

    def swallow(self):
        """Файл влетел в точку: карточка раскрывается из неё."""
        if self.live and not self.swallowed:
            self.swallowed = time.monotonic()

    def retract(self):
        """Отпустили мимо или карточку закрыли: свет гаснет."""
        self.live = False

    # --- геометрия ---
    def vertical(self):
        return self.inward.y() == 0

    def coord(self, point):
        """Положение точки экрана вдоль края, в координатах окна."""
        local = QPointF(point) - QPointF(self.pos())
        return local.y() if self.vertical() else local.x()

    def on_edge(self, along, inset=1.5):
        """Точка окна на самом краю экрана (чуть внутрь), на этой отметке вдоль края."""
        if self.vertical():
            x = self.width() - inset if self.inward.x() < 0 else inset
            return QPointF(x, along)
        y = self.height() - inset if self.inward.y() < 0 else inset
        return QPointF(along, y)

    # --- кадр ---
    def step(self):
        now = time.monotonic()
        dt, self.last = min(.05, now - self.last), now
        smooth = 1 - .0008 ** dt
        cursor = QCursor.pos()
        gap = cursor - self.point
        distance = math.hypot(gap.x(), gap.y())
        if self.live and not self.swallowed:
            goal_near = clamp(1 - distance / (self.wide * .42))
            goal_grab = clamp((GRAB[0] - distance) / (GRAB[0] - GRAB[1]))
        else:
            goal_near = goal_grab = 0.0
        speed = .4 if self.swallowed else 1.0
        self.near += (goal_near - self.near) * smooth * speed
        self.pull += (goal_grab - self.pull) * smooth * speed
        mark, home = self.coord(cursor), self.coord(self.point)
        goal = mark + (home - mark) * ease(self.pull)
        self.along += (goal - self.along) * smooth
        late = self.swallowed and now - self.swallowed > .6
        if (not self.live or late) and self.near < .01 and self.pull < .01:
            self.timer.stop()
            self.hide()
            return
        self.update()

    def paintEvent(self, _):
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        accent = QColor(T["ac"])

        def tint(alpha):
            c = QColor(accent)
            c.setAlphaF(clamp(alpha))
            return c

        near, pull = self.near, self.pull
        if near > .01:
            length = (70 + self.span * .5 * near) * (1 - .55 * pull)
            mid = self.on_edge(self.along, 0)
            deep, long = 60 + 60 * near, length * .5 + 40
            glow = QRadialGradient(QPointF(), deep)   # мягкое свечение у края, вытянутое вдоль
            glow.setColorAt(0, tint(.28 * near))
            glow.setColorAt(1, tint(0))
            p.save()
            p.translate(mid)
            p.scale(1, long / deep) if self.vertical() else p.scale(long / deep, 1)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(), deep, deep)
            p.restore()
            a, b = self.on_edge(self.along - length / 2), self.on_edge(self.along + length / 2)
            line = QLinearGradient(a, b)   # сама линия: гаснет к концам
            line.setColorAt(0, tint(0))
            line.setColorAt(.5, tint(.35 + .65 * near))
            line.setColorAt(1, tint(0))
            p.setPen(QPen(line, 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, b)
        dot = self.on_edge(self.coord(self.point), 30)
        if self.swallowed:   # файл влетел: кольцо расходится и гаснет
            k = ease((now - self.swallowed) / .52)
            if k < 1:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(tint(.6 * (1 - k)), 2))
                radius = RING + 110 * k
                p.drawEllipse(dot, radius, radius)
        elif pull > .01:   # у точки дышит кольцо: сюда бросать
            breath = 1 + .08 * math.sin(now * 4)
            radius = RING * breath * (.6 + .4 * spring(pull))
            p.setOpacity(clamp(pull * 1.4))
            p.setBrush(tint(.12))
            p.setPen(QPen(tint(.85), 1.6))
            p.drawEllipse(dot, radius, radius)
            p.setPen(Qt.NoPen)
            p.setBrush(accent)
            p.drawEllipse(dot, 3.5, 3.5)
