"""«Жидкий край» LOVI Drop: стеклянная капля у края экрана, которая тянется к файлу.

Пока файл тащат к точке LOVI Drop, у края выступает капля и чуть дышит. Чем ближе файл,
тем она больше, а потом вытягивает к нему жидкий язык и «хватает» его. Когда файл влетел
в точку, капля набухает и уходит под раскрывшуюся карточку.

Окно капли прозрачно для мыши и перетаскивания: файл бросают в карточку под ней, а сама
капля только рисует. Своих больших кругов на весь экран тут нет: всё держится у края.

Капля стеклянная, как подложки «Линзы»: полупрозрачное тело с оттенком акцента, блик по
диагонали, матовое зерно, светлая кромка и мягкое свечение акцента вокруг."""
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QBrush, QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtWidgets import QWidget

from .llm.lens import dark, frost
from .widgets import T

REACH = 300   # окно капли: столько от точки во все стороны (в пределах экрана)
WAKE = 320    # с какого расстояния до точки капля начинает расти
GRAB = (260, 90)  # язык начинает тянуться и дотягивается до файла


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def spring(t):
    """Выход с лёгким перелётом."""
    t = clamp(t)
    c1 = 1.9
    return 1 + (c1 + 1) * (t - 1) ** 3 + c1 * (t - 1) ** 2


def bridge(c1, r1, c2, r2, spread=.5, handle=2.4):
    """Перемычка-«метабол» между двумя кругами: так капли сливаются и тянутся, как жидкость.
    None — круги далеко друг от друга или один внутри другого."""
    d = math.hypot(c2.x() - c1.x(), c2.y() - c1.y())
    if r1 <= 0 or r2 <= 0 or d > r1 + 2.5 * r2 or d <= abs(r1 - r2):
        return None
    if d < r1 + r2:
        u1 = math.acos(clamp((r1 * r1 + d * d - r2 * r2) / (2 * r1 * d), -1, 1))
        u2 = math.acos(clamp((r2 * r2 + d * d - r1 * r1) / (2 * r2 * d), -1, 1))
    else:
        u1 = u2 = 0.0
    angle = math.atan2(c2.y() - c1.y(), c2.x() - c1.x())
    widest = math.acos(clamp((r1 - r2) / d, -1, 1))
    a1 = angle + u1 + (widest - u1) * spread
    a2 = angle - u1 - (widest - u1) * spread
    a3 = angle + math.pi - u2 - (math.pi - u2 - widest) * spread
    a4 = angle - math.pi + u2 + (math.pi - u2 - widest) * spread

    def at(centre, a, r):
        return QPointF(centre.x() + r * math.cos(a), centre.y() + r * math.sin(a))

    p1, p2, p3, p4 = at(c1, a1, r1), at(c1, a2, r1), at(c2, a3, r2), at(c2, a4, r2)
    total = r1 + r2
    gap = math.hypot(p3.x() - p1.x(), p3.y() - p1.y())
    k = min(spread * handle, gap / total) * min(1.0, d * 2 / total)
    h1, h2 = at(p1, a1 - math.pi / 2, r1 * k), at(p2, a2 + math.pi / 2, r1 * k)
    h3, h4 = at(p3, a3 + math.pi / 2, r2 * k), at(p4, a4 - math.pi / 2, r2 * k)
    path = QPainterPath(p1)
    path.cubicTo(h1, h3, p3)
    path.lineTo(p4)
    path.cubicTo(h4, h2, p2)
    path.closeSubpath()
    return path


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
        self.main = self.reach = self.tip_r = 0.0
        self.swallowed = 0.0       # когда файл влетел: капля набухает и уходит под карточку
        self.point = QPoint()      # точка LOVI Drop на краю, в координатах экрана
        self.inward = QPointF(-1, 0)
        self.tip = QPointF()
        self.last = time.monotonic()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.step)

    # --- управление из Spot ---
    def start(self, area, point):
        """Началось перетаскивание у точки на краю этого экрана."""
        self.point = QPoint(point)
        middle = QPointF(area.center()) - QPointF(point)
        length = math.hypot(middle.x(), middle.y()) or 1.0
        self.inward = QPointF(middle.x() / length, middle.y() / length)
        self.setGeometry(QRect(point.x() - REACH, point.y() - REACH, 2 * REACH, 2 * REACH) & area)
        self.live, self.swallowed = True, 0.0
        self.main = self.reach = self.tip_r = 0.0
        self.tip = QPointF()
        self.last = time.monotonic()
        self.show()
        self.timer.start(16)

    def swallow(self):
        """Файл влетел в точку: карточка раскрывается из капли."""
        if self.live and not self.swallowed:
            self.swallowed = time.monotonic()

    def retract(self):
        """Отпустили мимо или карточку закрыли: капля втягивается в край."""
        self.live = False

    # --- кадр ---
    def local(self, point):
        return QPointF(point) - QPointF(self.pos())

    def step(self):
        now = time.monotonic()
        dt, self.last = min(.05, now - self.last), now
        smooth = 1 - .0008 ** dt
        cursor = QCursor.pos()
        gap = cursor - self.point
        distance = math.hypot(gap.x(), gap.y())
        near = clamp(1 - distance / WAKE)
        if self.swallowed:
            age = now - self.swallowed
            goal_main = 120.0 if age < .5 else 0.0    # набухла, потом ушла под карточку
            goal_reach = 0.0
        elif self.live:
            goal_main = 26 + 44 * near ** 1.3 + 3 * math.sin(now * 3)
            goal_reach = clamp((GRAB[0] - distance) / (GRAB[0] - GRAB[1]))
        else:
            goal_main = goal_reach = 0.0
        self.main += (goal_main - self.main) * smooth * (.55 if self.swallowed else 1)
        self.reach += (goal_reach - self.reach) * smooth * .8
        centre = self.local(self.point)
        towards = self.local(cursor) - centre
        length = math.hypot(towards.x(), towards.y()) or 1.0
        span = min(length, REACH - 34)
        if self.reach > .9 and length < REACH - 30:
            goal_tip = self.local(cursor)
        else:
            goal_tip = centre + towards / length * span * self.reach * .9
        self.tip = goal_tip if self.tip.isNull() else self.tip + (goal_tip - self.tip) * .35
        self.tip_r += ((10 + 12 * self.reach) * min(1.0, self.reach * 2) - self.tip_r) * .3
        if not self.live and self.main < .6 and self.reach < .02:
            self.timer.stop()
            self.hide()
            return
        self.update()

    def shape(self, now):
        """Капля у края, две капельки по пути и кончик у файла, слитые перемычками."""
        centre = self.local(self.point) - self.inward * 8   # центр чуть за краем экрана
        circles = [(centre, self.main)]
        if self.reach > .02:
            line = self.tip - centre
            wobble = QPointF(-line.y(), line.x())
            size = math.hypot(line.x(), line.y()) or 1.0
            wobble = wobble / size
            for share, part in ((.38, .5), (.7, .33)):
                bend = wobble * math.sin(now * 6 + share * 9) * 2.5 * self.reach
                radius = max(self.main * part, 9) * min(1.0, self.reach * 1.6)
                circles.append((centre + line * share + bend, radius))
            circles.append((self.tip, self.tip_r))
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        for point, radius in circles:
            if radius > .5:
                blob = QPainterPath()
                blob.addEllipse(point, radius, radius)
                path = path.united(blob)
        for (c1, r1), (c2, r2) in zip(circles, circles[1:]):
            link = bridge(c1, r1, c2, r2)
            if link is not None:
                path = path.united(link)
        return path, centre

    def paintEvent(self, _):
        if self.main < .6 and self.reach < .02:
            return
        now = time.monotonic()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        path, centre = self.shape(now)
        self.paint_glass(p, path, centre)
        if self.main > 24 and not self.swallowed:   # стрелка «сюда» внутри капли
            mid = centre + self.inward * (self.main * .5 + 4) + QPointF(0, 2 * math.sin(now * 5))
            p.setPen(QPen(QColor(T["on"]), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setOpacity(clamp((self.main - 24) / 10))
            for a, b in (((0, -8), (0, 7)), ((-6, 1), (0, 7)), ((6, 1), (0, 7))):
                p.drawLine(mid + QPointF(*a), mid + QPointF(*b))

    def paint_glass(self, p, path, centre):
        night, accent = dark(), QColor(T["ac"])
        box = path.boundingRect()

        def tint(alpha, colour=accent):
            c = QColor(colour)
            c.setAlphaF(alpha)
            return c

        p.setBrush(Qt.NoBrush)
        for width, alpha in ((22, .06), (12, .1), (5, .16)):   # свечение акцента вокруг
            p.setPen(QPen(tint(alpha), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawPath(path.translated(0, 3))   # тень, чтобы стекло не висело в воздухе
        body = QLinearGradient(box.topLeft(), box.bottomRight())   # тело: акцент сквозь стекло
        body.setColorAt(0, tint(.5, accent.lighter(125)))
        body.setColorAt(1, tint(.78))
        p.setBrush(body)
        p.drawPath(path)
        glow = QRadialGradient(centre + self.inward * self.main * .25, max(30.0, self.main * 1.2))
        glow.setColorAt(0, tint(.45, accent.lighter(140)))   # свет изнутри у края
        glow.setColorAt(1, tint(0))
        p.setBrush(glow)
        p.drawPath(path)
        shine = QLinearGradient(box.topLeft(), QPointF(box.left() + box.width() * .6,
                                                       box.top() + box.height() * .9))
        shine.setColorAt(0, QColor(255, 255, 255, 60 if night else 110))   # блик по диагонали
        shine.setColorAt(.45, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawPath(path)
        p.setBrush(QBrush(frost(night)))   # матовое зерно
        p.drawPath(path)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 90 if night else 190), 1.2))   # светлая кромка
        p.drawPath(path)
        if self.main > 20:   # маленький блик сверху капли, как на выпуклом стекле
            mid = centre + self.inward * self.main * .5 + QPointF(0, -self.main * .5)
            spot = QRectF(mid.x() - self.main * .25, mid.y() - self.main * .1, self.main * .5, self.main * .2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 55 if night else 90))
            p.drawEllipse(spot)
