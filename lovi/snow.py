"""Сезонное оформление: зимой в LOVI AI и «Инструментах» идёт снег.

На поле ввода LOVI AI он скапливается сугробом: его можно смахнуть, скатать в снежок и швырнуть.
Три слоя: Snowfall (хлопья, мышь пропускает), Drift (сугроб, ловит мышь только там, где лежит снег)
и Flight (снежок в руке и в полёте поверх всего окна, удары о края)."""
import math
import os
import random
import time
import weakref
from datetime import date

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient, QRegion
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import T, corner, reduced_motion, window_shape

ON = True                       # тумблер «Сезонное оформление» в настройках
# Сезонные оформления включаются и выключаются сами: имя -> (с, по), оба дня включительно, (месяц, день).
# Окно может переходить через Новый год. Новый сезон добавляется строкой здесь.
SEASONS = {"winter": ((12, 1), (2, 15)),
           "garland": ((12, 30), (1, 3))}     # новогодняя гирлянда поверх зимнего оформления
_live = weakref.WeakSet()       # кого разбудить, когда тумблер переключили


def season(name="winter", today=None) -> bool:
    """Идёт ли сейчас сезон. LOVI_SEASON=1 или 0 — проверить оформление в любой день."""
    forced = os.environ.get("LOVI_SEASON")
    if forced in ("0", "1"):
        return forced == "1"
    today = today or date.today()
    day, (start, end) = (today.month, today.day), SEASONS[name]
    return start <= day <= end if start <= end else day >= start or day <= end


def active() -> bool:
    return ON and season() and not reduced_motion()


def switch(on):
    global ON
    ON = bool(on)
    for item in list(_live):
        try:
            item.wake()
        except RuntimeError:
            pass


def leave(window, then) -> bool:
    """Окно сворачивают: если на поле лежит сугроб, он сначала свалится, потом вызовем then().
    False — сваливать нечего, сворачивайте сразу."""
    if getattr(window, "_snow_leaving", False):
        return True
    drifts = [d for d in _live if isinstance(d, Drift) and d.window() is window and d.isVisible()
              and d.shed is None and d.heights]
    if not active() or not drifts:
        return False
    window._snow_leaving = True
    for drift in drifts:
        drift.slide_off()

    def done():
        window._snow_leaving = False
        then()

    QTimer.singleShot(520, window, done)
    return True


def is_minimize(message) -> bool:
    """Windows: это команда «свернуть» (значок на панели задач, меню окна)?"""
    from ctypes import wintypes
    one = wintypes.MSG.from_address(int(message))
    return one.message == 0x0112 and (one.wParam or 0) & 0xFFF0 == 0xF020


def night() -> bool:
    return QColor(T["bg"]).lightness() < 128


def white(alpha=255) -> QColor:
    """Снег: на тёмном белый, на светлом голубоватый, иначе его не видно."""
    return QColor(245, 249, 255, alpha) if night() else QColor(146, 176, 215, alpha)


def clip_window(p, widget):
    """Не рисуем за скруглёнными углами окна."""
    window = widget.window()
    p.setClipPath(window_shape(QRect(-widget.mapTo(window, QPoint(0, 0)), window.size()), corner(window)),
                  Qt.IntersectClip)


# --- хлопья ---------------------------------------------------------------------------------
class Flake:
    __slots__ = ("x", "y", "r", "fall", "phase", "sway", "alpha", "turn", "spin")

    def __init__(self, wide, high, anywhere=False):
        deep = random.random() ** 1.7          # мелких и далёких больше, чем крупных
        self.r = 1.1 + 3.0 * deep
        self.fall = 14 + 34 * deep + random.uniform(-4, 4)
        self.sway = random.uniform(5, 18)
        self.phase = random.uniform(0, 6.28)
        self.alpha = int(90 + 140 * deep)
        self.turn = random.uniform(0, 60)
        self.spin = random.uniform(-30, 30)
        self.x = random.uniform(0, max(1, wide))
        self.y = random.uniform(-8, high) if anywhere else random.uniform(-40, -6)

    def at(self):
        return self.x + math.sin(self.phase) * self.sway, self.y

    def box(self):
        x, y = self.at()
        side = self.r + 2
        return QRect(int(x - side), int(y - side), int(side * 2) + 2, int(side * 2) + 2)


# --- гирлянда -------------------------------------------------------------------------------
BULBS = ("#ff5a63", "#ffc53d", "#46d98a", "#4fb0ff", "#ff80c8", "#a987ff")
WIRE_UP, SAG, SWAG = 17, 4, 96       # провод над нижним краем окна, провис и длина одной дуги
GLOW = 11


class Garland:
    """Гирлянда вдоль нижнего края окна. Рисует её Snowfall: это добавка к зиме, а не отдельный слой."""

    def __init__(self):
        self.t, self.fit_for = 0.0, None
        self.wire, self.bulbs = QPainterPath(), []

    def fit(self, wide, high, radius):
        if self.fit_for == (wide, high, radius):
            return
        self.fit_for = wide, high, radius
        start, stop = 10.0, wide - 10.0
        count = max(1, round((stop - start) / SWAG))
        span = (stop - start) / count

        def height(x):
            near = min(x, wide - x)                      # провод повторяет скругления окна
            edge = radius - math.sqrt(max(0.0, radius * radius - (radius - near) ** 2)) if near < radius else 0.0
            return high - edge - WIRE_UP + SAG * math.sin(math.pi * (((x - start) / span) % 1.0))

        self.wire = QPainterPath(QPointF(start, height(start)))
        x = start
        while x < stop:
            x = min(stop, x + 4)
            self.wire.lineTo(x, height(x))
        self.bulbs = [QPointF(x, height(x)) for x in
                      (start + span * (k + at) for k in range(count) for at in (1 / 6, 1 / 2, 5 / 6))]

    def boxes(self) -> QRegion:
        region = QRegion()
        for at in self.bulbs:
            region += QRect(int(at.x()) - GLOW - 1, int(at.y()) + 7 - GLOW - 1, GLOW * 2 + 3, GLOW * 2 + 3)
        return region

    def colour(self, i) -> QColor:
        """Цвета перетекают по кругу: половину времени лампочка держит свой, потом мягко берёт следующий."""
        turn = self.t / 2.2
        k, f = i + int(turn), smooth(turn % 1.0 * 2 - 1)
        a, b = QColor(BULBS[k % len(BULBS)]), QColor(BULBS[(k + 1) % len(BULBS)])
        return QColor(*(round(x + (y - x) * f) for x, y in
                        ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))

    def paint(self, p, share):
        p.save()
        p.setOpacity(share)
        dark = night()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(92, 128, 104) if dark else QColor(72, 112, 88), 1.3, Qt.SolidLine, Qt.RoundCap))
        p.drawPath(self.wire)
        for i, at in enumerate(self.bulbs):
            wave = .5 + .5 * math.sin(self.t * 2.4 - i * .55)          # свет бежит волной
            spark = .5 + .5 * math.sin(self.t * 1.3 + i * 2.1)
            level = .45 + .55 * (.7 * wave + .3 * spark)
            colour = self.colour(i)
            x, y = at.x(), at.y()
            glow = QRadialGradient(QPointF(x, y + 7), GLOW)
            near, far = QColor(colour), QColor(colour)
            near.setAlphaF((.55 if dark else .38) * level)
            far.setAlphaF(0)
            glow.setColorAt(0, near)
            glow.setColorAt(1, far)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, y + 7), GLOW, GLOW)
            body = QPainterPath(QPointF(x, y + 2.5))                  # капелька носиком к проводу
            body.cubicTo(x + 4.6, y + 3.5, x + 4.6, y + 12.5, x, y + 12.5)
            body.cubicTo(x - 4.6, y + 12.5, x - 4.6, y + 3.5, x, y + 2.5)
            p.setBrush(colour.darker(int(150 - 50 * level)).lighter(int(100 + 22 * level)))
            p.drawPath(body)
            p.setBrush(QColor(255, 255, 255, int(70 + 150 * level)))
            p.drawEllipse(QPointF(x - 1.4, y + 6.2), 1.1, 1.6)
            p.setBrush(QColor(96, 108, 104))
            p.drawRoundedRect(QRectF(x - 2.2, y - .6, 4.4, 3.6), 1, 1)
        p.restore()


class Snowfall(QWidget):
    """Снегопад во весь родительский виджет. on() — идёт ли сейчас, busy() — компьютер занят моделью."""

    def __init__(self, parent, on=None, busy=None, drift=None):
        super().__init__(parent)
        self.on, self.busy, self.drift = on, busy, drift
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.flakes, self.share, self.last = [], 0.0, time.monotonic()
        self.garland, self.lit = Garland(), False
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        _live.add(self)

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            was = self.width()
            self.setGeometry(self.parentWidget().rect())
            if was > 0 and was != self.width():
                for flake in self.flakes:
                    flake.x *= self.width() / was
        return False

    def wake(self):
        if self.isVisible():
            self.last = time.monotonic()
            self.clock.start(33)

    def showEvent(self, event):
        self.setGeometry(self.parentWidget().rect())
        self.wake()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def count(self):
        return int(max(26, min(64, self.width() * self.height() / 17000)))

    def clear(self):
        if self.flakes:
            self.flakes, self.share = [], 0.0
            self.update()

    def tick(self):
        now = time.monotonic()
        gap, self.last = min(.1, now - self.last), now
        covered = self.on is not None and not self.on()
        if covered or not active():
            self.clear()
            self.clock.setInterval(400)
            return
        if self.window().isMinimized():
            return
        self.clock.setInterval(66 if self.busy is not None and self.busy() else 33)
        self.step(gap)

    def step(self, gap):
        wide, high = self.width(), self.height()
        if wide < 10 or high < 10:
            return
        dirty = QRegion()
        if not self.flakes:
            self.flakes = [Flake(wide, high, True) for _ in range(self.count())]
        want = self.count()
        if len(self.flakes) < want:
            self.flakes += [Flake(wide, high) for _ in range(want - len(self.flakes))]
        self.share = min(1.0, self.share + gap / .8)
        lit = season("garland")
        if lit != self.lit:                       # гирлянду повесили или сняли: перерисовать низ
            self.lit = lit
            dirty += self.rect()
        if lit:
            self.garland.t += gap
            self.garland.fit(wide, high, corner(self.window()))
            dirty += self.garland.boxes()
        drift = self.drift() if self.drift is not None else None
        for i, flake in enumerate(self.flakes):
            dirty += flake.box()
            before = flake.y
            flake.y += flake.fall * gap
            flake.phase += gap * 1.1
            flake.turn += flake.spin * gap
            x, y = flake.at()
            landed = drift is not None and drift.catch(self, x, before, y, flake.r)
            if landed or y > high + 8 or x < -20 or x > wide + 20:
                self.flakes[i] = flake = Flake(wide, high)
            dirty += flake.box()
        del self.flakes[want:]
        self.update(dirty)

    def paintEvent(self, _):
        if not self.flakes:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip_window(p, self)
        for flake in self.flakes:
            x, y = flake.at()
            colour = white(int(flake.alpha * self.share))
            if flake.r < 3.0:
                p.setPen(Qt.NoPen)
                p.setBrush(colour)
                p.drawEllipse(QPointF(x, y), flake.r * .8, flake.r * .8)
                continue
            p.setPen(QPen(colour, 1.0, Qt.SolidLine, Qt.RoundCap))   # крупные: шестилучевая снежинка
            arm = flake.r + .6
            for k in range(6):
                a = math.radians(flake.turn + k * 60)
                dx, dy = math.cos(a), math.sin(a)
                p.drawLine(QPointF(x, y), QPointF(x + dx * arm, y + dy * arm))
                mid = QPointF(x + dx * arm * .6, y + dy * arm * .6)
                for side in (-.8, .8):
                    p.drawLine(mid, QPointF(mid.x() + math.cos(a + side) * arm * .35,
                                            mid.y() + math.sin(a + side) * arm * .35))
        if self.lit and self.garland.bulbs:
            self.garland.paint(p, self.share)


# --- снежок ---------------------------------------------------------------------------------
def draw_ball(p, x, y, r, angle, alpha=1.0, squash=1.0):
    p.save()
    p.translate(x, y)
    p.scale(1 / max(.6, squash), squash)
    p.setOpacity(alpha)
    body = QRadialGradient(QPointF(-r * .35, -r * .4), r * 1.7)
    if night():
        body.setColorAt(0, QColor(255, 255, 255))
        body.setColorAt(.55, QColor(231, 238, 251))
        body.setColorAt(1, QColor(163, 181, 216))
    else:
        body.setColorAt(0, QColor(255, 255, 255))
        body.setColorAt(.55, QColor(232, 240, 251))
        body.setColorAt(1, QColor(167, 190, 224))
    p.setPen(QPen(QColor(120, 148, 192, 110), 1))
    p.setBrush(body)
    p.drawEllipse(QPointF(0, 0), r, r)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(140, 166, 208, 95))      # комочки крутятся вместе со снежком: видно, что катится
    for k, (far, size) in enumerate(((.62, .13), (.45, .09), (.70, .08), (.25, .11), (.55, .07))):
        a = angle + k * 1.31
        p.drawEllipse(QPointF(math.cos(a) * r * far, math.sin(a) * r * far), r * size, r * size)
    p.restore()


class Flight(QWidget):
    """Всё, что летает над окном: снежок в руке, брошенные снежки, крошки и следы ударов."""
    GRAVITY = 1500.0

    @classmethod
    def of(cls, window):
        layer = getattr(window, "_snow_flight", None)
        if layer is None:
            layer = window._snow_flight = cls(window)
        return layer

    def __init__(self, window):
        super().__init__(window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.held, self.balls, self.bits, self.splats = None, [], [], []
        self.last = time.monotonic()
        self.was = QRegion()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        _live.add(self)
        self.hide()

    def wake(self):
        if not active():
            self.clear()

    def clear(self):
        self.held, self.balls, self.bits, self.splats = None, [], [], []
        self.clock.stop()
        self.hide()

    def start(self):
        if self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        if not self.isVisible():
            self.show()
        self.raise_()
        if not self.clock.isActive():
            self.last = time.monotonic()
            pace.tune(self.clock).start()     # брошенный снег: 60 кадров в секунду, на быстром мониторе 120

    def hold(self, at, r, angle):
        self.held = [QPointF(at), r, angle]
        self.start()
        self.refresh()

    def drop(self):
        self.held = None
        self.refresh()

    def throw(self, at, vx, vy, r, angle, floor=None, land=None):
        """floor(x) — высота сугроба под x в координатах окна (или None), land(x, r, скорость) — приземлился."""
        speed = math.hypot(vx, vy)
        if speed > 4200:
            vx, vy = vx * 4200 / speed, vy * 4200 / speed
        self.balls.append({"x": at.x(), "y": at.y(), "vx": vx, "vy": vy, "r": r, "a": angle,
                           "floor": floor, "land": land, "trail": 0.0})
        self.held = None
        self.start()

    def crumbs(self, at, count, spread=90.0, up=60.0, size=(1.0, 2.6), push=(0.0, 0.0)):
        for _ in range(count):
            if len(self.bits) > 160:
                break
            self.bits.append([at.x() + random.uniform(-4, 4), at.y() + random.uniform(-3, 3),
                              push[0] + random.uniform(-spread, spread), push[1] - random.uniform(0, up),
                              random.uniform(*size), 0.0, random.uniform(.45, 1.0)])
        self.start()

    def splat(self, wall, x, y, r, speed):
        """Снежок разбивается о край: облачко, крошки в стороны и налипший снег, который осыпается."""
        inward = {"left": (1, 0), "right": (-1, 0), "top": (0, 1)}[wall]
        along = (1, 0) if wall == "top" else (0, 1)
        grains = []                          # [x, y, радиус, когда оторвётся, скорость падения]
        for _ in range(int(18 + r * 2)):
            u = random.gauss(0, r * .75)
            thick = r * .7 * max(0.0, 1 - (u / (r * 2.2)) ** 2)
            v = random.uniform(0, thick)
            size = random.uniform(1.4, max(2.0, r * .3)) * max(.45, 1 - abs(u) / (r * 2.6))
            grains.append([x + along[0] * u + inward[0] * v, y + along[1] * u + inward[1] * v, size,
                           random.uniform(.15, 1.1), 0.0])
        self.splats.append({"x": x, "y": y, "r": r, "t": 0.0, "grains": grains})
        push = speed * .12
        self.crumbs(QPointF(x, y), int(12 + r), 130 + speed * .06, 160, (1.2, min(4.5, max(2.2, r * .26))),
                    (inward[0] * push, inward[1] * push))
        del self.splats[:-4]

    def step(self, gap):
        wide, high = self.width(), self.height()
        for ball in list(self.balls):
            parts = max(1, int(math.hypot(ball["vx"], ball["vy"]) * gap / 8) + 1)
            for _ in range(parts):
                if self.fly(ball, gap / parts, wide, high):
                    self.balls.remove(ball)
                    break
        for bit in self.bits:
            bit[5] += gap
            if bit[5] < 0:
                continue
            bit[3] += self.GRAVITY * .6 * gap
            bit[0] += bit[2] * gap
            bit[1] += bit[3] * gap
        self.bits = [b for b in self.bits if b[5] < b[6] and b[1] < high + 10]
        for mark in self.splats:
            mark["t"] += gap
            for grain in mark["grains"]:
                if mark["t"] > grain[3]:
                    grain[4] += self.GRAVITY * .45 * gap
                    grain[1] += grain[4] * gap
        self.splats = [m for m in self.splats if m["t"] < 2.0]

    def fly(self, ball, gap, wide, high) -> bool:
        ball["vy"] += self.GRAVITY * gap
        ball["x"] += ball["vx"] * gap
        ball["y"] += ball["vy"] * gap
        ball["a"] += ball["vx"] * gap / max(6, ball["r"])
        x, y, r = ball["x"], ball["y"], ball["r"]
        speed = math.hypot(ball["vx"], ball["vy"])
        ball["trail"] += speed * gap
        if ball["trail"] > 90:
            ball["trail"] = 0.0
            self.crumbs(QPointF(x, y), 1, 25, 10)
        wall = "left" if x - r <= 0 and ball["vx"] < 0 else \
               "right" if x + r >= wide and ball["vx"] > 0 else \
               "top" if y - r <= 0 and ball["vy"] < 0 else None
        if wall:
            hit_x = 0 if wall == "left" else wide if wall == "right" else min(max(x, r), wide - r)
            hit_y = 0 if wall == "top" else min(max(y, r * 2), high - r * 2)
            if speed < 320:                                  # еле долетел: мягко осыпался
                self.crumbs(QPointF(hit_x, hit_y), 10, 70, 30, (1.2, 3.0))
            else:
                self.splat(wall, hit_x, hit_y, r, speed)
            return True
        floor = ball["floor"](x) if ball["floor"] else None
        if floor is not None and ball["vy"] > 0 and floor - 2 <= y + r <= floor + 16:
            ball["land"](x, r, speed, ball["a"])
            return True
        if y - r > high - r * 2 and ball["vy"] > 0:
            self.crumbs(QPointF(x, high - 5), int(10 + r), 130, 170, (1.2, 3.6))
            return True
        return x < -80 or x > wide + 80

    def tick(self):
        now = time.monotonic()
        gap, self.last = min(.05, now - self.last), now
        if not active():
            return self.clear()
        if self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        self.step(gap)
        self.refresh()
        if not (self.held or self.balls or self.bits or self.splats):
            self.clock.stop()
            self.hide()

    def area(self) -> QRegion:
        area = QRegion()
        if self.held:
            at, r, _ = self.held
            area += QRect(int(at.x() - r - 4), int(at.y() - r - 4), int(r * 2 + 8), int(r * 2 + 8))
        for ball in self.balls:
            r = ball["r"] + 4
            area += QRect(int(ball["x"] - r), int(ball["y"] - r), int(r * 2), int(r * 2))
        for x, y, _, _, size, *_ in self.bits:
            area += QRect(int(x - size - 1), int(y - size - 1), int(size * 2 + 3), int(size * 2 + 3))
        for mark in self.splats:
            reach = int(mark["r"] * 4 + 12)
            xs = [g[0] for g in mark["grains"]] + [mark["x"] - reach, mark["x"] + reach]
            ys = [g[1] for g in mark["grains"]] + [mark["y"] - reach, mark["y"] + reach]
            area += QRect(int(min(xs)) - 8, int(min(ys)) - 8, int(max(xs) - min(xs)) + 16, int(max(ys) - min(ys)) + 16)
        return area

    def refresh(self):
        now = self.area()
        self.update(now.united(self.was))
        self.was = now

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip_window(p, self)
        for mark in self.splats:
            self.draw_splat(p, mark)
        p.setOpacity(1.0)
        for x, y, _, _, size, age, life in self.bits:
            p.setPen(Qt.NoPen)
            p.setBrush(white(int(235 * max(0.0, 1 - (max(0.0, age) / life) ** 2))))
            p.drawEllipse(QPointF(x, y), size, size)
        for ball in self.balls:
            draw_ball(p, ball["x"], ball["y"], ball["r"], ball["a"])
        if self.held:
            at, r, angle = self.held
            draw_ball(p, at.x(), at.y(), r, angle)

    def draw_splat(self, p, mark):
        t, r = mark["t"], mark["r"]
        p.setPen(Qt.NoPen)
        if t < .3:                            # снежная пыль в точке удара
            centre = QPointF(mark["x"], mark["y"])
            far = r * (1.2 + t * 5)
            puff = QRadialGradient(centre, far)
            puff.setColorAt(0, white(int(150 * (1 - t / .3))))
            puff.setColorAt(1, white(0))
            p.setBrush(puff)
            p.drawEllipse(centre, far, far)
        for x, y, size, release, _ in mark["grains"]:
            left = 1 - max(0.0, t - release - .25) / .5
            if left > 0:
                p.setBrush(white(int(240 * min(1.0, left))))
                p.drawEllipse(QPointF(x, y), size, size)


# --- сугроб ---------------------------------------------------------------------------------
COLS = 220            # столбиков в сугробе при любой ширине поля: растянули окно, а рисунок тот же
DEEP = 15.0           # выше этого не растёт
END = .3              # доля радиуса угла: дальше по скруглению снег не спускается
HEAD = 44             # запас над полем внутри виджета: под сугроб и лежащие снежки
BALL_MIN, BALL_MAX = 5.0, 18.0
THROW = 380.0         # быстрее этого отпустил — бросил


def smooth(k) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


class Drift(QWidget):
    """Сугроб на верхней кромке поля ввода. dock — само поле (с radius), page — страница чата."""

    def __init__(self, parent, dock, page=None):
        super().__init__(parent)
        self.dock, self.page = dock, page
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")
        self.heights, self.limit = [], []
        self.resting = []            # [x, r, угол]: скатанные и положенные на поле
        self.ball = None             # [r, угол, катится ли] пока держим
        self.trail = []              # (время, точка окна) — из них скорость броска
        self.hover = None            # (время, x, y): смахивание быстрым движением
        self.masked = QRegion()
        self.fitted = 0              # под какую ширину посчитаны пределы высоты
        self.shed = None             # снег, свалившийся при сворачивании окна: вернётся, когда развернут
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.tick)
        self.grown = time.monotonic()
        dock.installEventFilter(self)
        if dock.parentWidget() is not None:
            dock.parentWidget().installEventFilter(self)
        _live.add(self)
        self.hide()
        self.clock.start(100)

    # --- место и форма ----------------------------------------------------------------
    def eventFilter(self, _, event):
        if event.type() in (QEvent.Resize, QEvent.Move):
            self.place()                 # в том же кадре, что и поле: иначе снег догоняет его рывками
        elif event.type() in (QEvent.Show, QEvent.Hide):
            QTimer.singleShot(0, self, self.place)
        return False

    def wake(self):
        self.tick()

    def radius(self):
        return float(getattr(self.dock, "radius", 24))

    def base(self, x):
        """Насколько край поля под x ниже его верха: углы скруглены."""
        wide, r = self.dock.width(), self.radius()
        dx = r - x if x < r else x - (wide - r) if x > wide - r else 0.0
        return r - math.sqrt(max(0.0, r * r - min(r, dx) ** 2))

    def span(self):
        """Ширина столбика."""
        return self.dock.width() / COLS

    def shape(self, wide):
        """Предел высоты по столбикам: пологие бугры, чуть выше к краям, к углам плавно сходит на нет."""
        rnd = random.Random(7)
        knots = [rnd.uniform(.45, 1.0) for _ in range(11)]
        limit = []
        for i in range(COLS):
            x = (i + .5) * wide / COLS
            u = (i + .5) / COLS * 9
            k, f = int(u), u % 1
            f = f * f * (3 - 2 * f)
            bump = knots[k] * (1 - f) + knots[k + 1] * f
            near = math.exp(-((x - 48) / 40) ** 2) + math.exp(-((wide - x - 48) / 40) ** 2)
            end = smooth((min(x, wide - x) - END * self.radius()) / 40)
            limit.append(DEEP * min(1.0, bump * .8 + near * .5) * end)
        return limit

    def fit(self):
        wide = self.dock.width()
        if wide == self.fitted:
            return
        if self.fitted:                  # лежащие снежки едут вместе с краем поля
            for ball in self.resting:
                ball[0] *= wide / self.fitted
        self.fitted, self.limit = wide, self.shape(wide)
        if not self.heights:
            self.heights = [h * .6 for h in self.limit]      # не с пустого: сугроб видно сразу

    def level(self, i):
        return min(self.heights[i], self.limit[i])

    def place(self):
        parent = self.parentWidget()
        if not active() or not self.dock.isVisibleTo(parent) or self.dock.width() < 120:
            if self.isVisible():
                self.hide()
            return
        self.fit()
        at = self.dock.mapTo(parent, QPoint(0, 0))
        box = QRect(at.x(), at.y() - HEAD, self.dock.width(), HEAD + int(self.radius()) + 4)
        if box != self.geometry():
            self.setGeometry(box)
            self.remask()
        if not self.isVisible():
            self.remask()
            self.show()

    def surface(self, x):
        """y верха снега под x в координатах виджета."""
        if not self.heights:
            return HEAD + self.base(x)
        return HEAD + self.base(x) - self.level(min(COLS - 1, max(0, int(x / self.span()))))

    def depth(self, x):
        i = int(x // self.span())
        return self.level(i) if 0 <= i < len(self.heights) else 0.0

    def remask(self):
        region, span = QRegion(), self.span()
        for i in range(len(self.heights)):
            h = self.level(i)
            if h > .35:
                x = i * span
                bases = self.base(x), self.base(x + span)
                # с запасом во все стороны: маска режет и рисование, впритык она давала ступеньки на углах
                top, bottom = int(HEAD + min(bases) - h - 9), int(HEAD + max(bases) + 9)
                region += QRect(int(x) - 8, top, int(span) + 18, bottom - top)
        for x, r, _ in self.resting:
            y = HEAD + self.base(x) - r
            region += QRegion(QRect(int(x - r - 3), int(y - r - 3), int(r * 2 + 6), int(r * 2 + 8)), QRegion.Ellipse)
        if region.isEmpty():
            region = QRegion(-4, -4, 1, 1)     # пустая маска у Qt значит «без маски»
        if region != self.masked:
            self.masked = region
            self.setMask(region)

    def changed(self):
        self.remask()
        self.update()

    # --- рост ----------------------------------------------------------------------------
    def add(self, x, amount, spread=4):
        mid = int(x // self.span())
        for i in range(mid - spread, mid + spread + 1):
            if 0 <= i < len(self.heights):
                share = 1 - abs(i - mid) / (spread + 1)
                self.heights[i] = min(self.limit[i], self.heights[i] + amount * share)

    def catch(self, sky, x, before, after, size) -> bool:
        """Хлопья из Snowfall: долетел до поля — остаётся в сугробе, а не летит поверх текста."""
        if not self.isVisible() or not self.heights:
            return False
        at = self.mapTo(sky.window(), QPoint(0, 0)) - sky.mapTo(sky.window(), QPoint(0, 0))
        lx = x - at.x()
        if not 4 < lx < self.width() - 4:
            return False
        top = at.y() + self.surface(lx)
        if before <= top <= after:
            self.add(lx, size * .12, 2)
            return True
        return False

    def tick(self):
        self.place()
        if self.shed is not None:
            return self.settle()
        if not self.isVisible():
            self.clock.setInterval(400)
            if self.ball and not active():
                self.ball = None
            return
        self.clock.setInterval(100)
        now = time.monotonic()
        if now - self.grown < .5 or self.window().isMinimized():
            return
        self.grown = now
        before = sum(self.heights)
        for _ in range(3):
            self.add(random.uniform(8, self.width() - 8), random.uniform(.4, 1.1), random.randint(3, 7))
        if getattr(self.page, "net_down", False):       # в левой части кромки надпись «нет сети»
            for i in range(min(len(self.heights), int(200 / self.span()))):
                self.heights[i] = min(self.heights[i], 1.0)
        if abs(sum(self.heights) - before) > .5:
            self.changed()

    # --- окно свернули ------------------------------------------------------------------
    def slide_off(self):
        """Сугроб и лежащие снежки срываются с поля и падают: сначала у краёв, потом к середине."""
        flight, origin, wide = self.flight(), self.origin(), self.width()
        span = self.span()
        x = END * self.radius() + 4
        while x < wide - END * self.radius() - 4:
            h = self.level(min(COLS - 1, int(x / span)))
            if h > 1:
                side = (x - wide / 2) / (wide / 2)               # -1 у левого края, 1 у правого
                delay = (1 - abs(side)) * .16 + random.uniform(0, .05)
                top = origin.y() + HEAD + self.base(x) - h * .5
                for _ in range(2):
                    flight.bits.append([origin.x() + x + random.uniform(-4, 4), top + random.uniform(-2, 2),
                                        side * 90 + random.uniform(-20, 20), random.uniform(40, 140),
                                        max(1.8, h * random.uniform(.35, .65)), -delay, random.uniform(.8, 1.1)])
            x += 6
        for bx, r, angle in self.resting:
            flight.throw(origin + QPointF(bx, HEAD + self.base(bx) - r), (bx - wide / 2) * .8, -60, r, angle)
        self.shed = {"heights": self.heights, "resting": self.resting, "since": time.monotonic(), "back": None}
        self.heights, self.resting, self.ball = [0.0] * COLS, [], None
        flight.start()
        self.changed()
        self.clock.setInterval(100)

    def settle(self):
        """После разворачивания окна снег за секунду ложится обратно."""
        shed, now = self.shed, time.monotonic()
        if self.window().isMinimized() or now - shed["since"] < 1.0:
            return
        if shed["back"] is None:
            shed["back"] = now
            self.clock.setInterval(16)
        share = smooth((now - shed["back"]) / 1.1)
        self.heights = [h * share for h in shed["heights"]]
        if share >= 1:
            self.resting, self.shed = shed["resting"] + self.resting, None
            self.clock.setInterval(100)
        self.changed()

    # --- рисование -------------------------------------------------------------------
    def outline(self):
        """Куски сугроба: (точки верха, точки низа). Снег лежит по нормали к кромке поля, поэтому на
        скруглениях не свисает наружу, а края сходят в тонкий клин."""
        wide, r, span = self.width(), self.radius(), self.span()
        if not self.heights:
            return []
        heights = [min(h, top) for h, top in zip(self.heights, self.limit)]
        last = len(heights) - 1
        for _ in range(4):                  # следы мыши и мелкие наросты приглаживаем только на картинке
            heights = [(heights[max(0, i - 1)] + 2 * h + heights[min(last, i + 1)]) / 4 for i, h in enumerate(heights)]
        start, stop = END * r, wide - END * r
        pieces, tops, bottoms = [], [], []
        x = start
        while x <= stop:
            at = min(last, max(0.0, x / span - .5))
            i = int(at)
            h = heights[i] + (heights[min(last, i + 1)] - heights[i]) * (at - i)
            h *= smooth(min(x - start, stop - x) / 10)
            if h > .2:
                y = self.base(x)
                cx = r if x < r else wide - r if x > wide - r else x
                nx, ny = (x - cx) / r, (y - r) / r           # наружу от кромки
                sink = min(1.5, h * .6)                      # чуть утоплен в поле, чтобы не было щели
                tops.append(QPointF(x + nx * h, HEAD + y + ny * h))
                bottoms.append(QPointF(x - nx * sink, HEAD + y - ny * sink))
            elif tops:
                pieces.append((tops, bottoms))
                tops, bottoms = [], []
            x += 1.5
        if tops:
            pieces.append((tops, bottoms))
        return pieces

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        fill = QLinearGradient(0, HEAD - DEEP, 0, HEAD + 6)
        fill.setColorAt(0, QColor(255, 255, 255))
        fill.setColorAt(1, QColor(183, 200, 232) if night() else QColor(208, 222, 245))
        p.setPen(Qt.NoPen if night() else QPen(QColor(155, 182, 220), 1))
        p.setBrush(fill)
        for tops, bottoms in self.outline():
            if len(tops) < 3:
                continue
            path = QPainterPath(tops[0])
            for point in tops[1:] + bottoms[::-1]:
                path.lineTo(point)
            path.closeSubpath()
            p.drawPath(path)
        for x, r, angle in self.resting:
            y = HEAD + self.base(x) - r + 1
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawEllipse(QPointF(x, y + r), r * .9, 2.5)
            draw_ball(p, x, y, r, angle)

    def hideEvent(self, event):
        if self.ball is not None:          # ушли со страницы со снежком в руке
            self.ball, self.trail = None, []
            self.flight().drop()
        super().hideEvent(event)

    # --- мышь -------------------------------------------------------------------------
    def flight(self) -> Flight:
        return Flight.of(self.window())

    def origin(self) -> QPointF:
        return QPointF(self.mapTo(self.window(), QPoint(0, 0)))

    def resting_at(self, point):
        for index, (x, r, _) in enumerate(self.resting):
            if math.hypot(point.x() - x, point.y() - (HEAD + self.base(x) - r)) <= r + 4:
                return index
        return None

    def mousePressEvent(self, event):
        point = event.position()
        if event.button() != Qt.LeftButton:
            return event.ignore()
        index = self.resting_at(point)
        if index is not None:
            x, r, angle = self.resting.pop(index)
            self.ball = [r, angle, False]
        elif self.depth(point.x()) > .8:
            self.ball = [BALL_MIN, random.uniform(0, 6), True]
        else:
            return event.ignore()
        self.trail = [(time.monotonic(), event.scenePosition())]
        self.setCursor(Qt.ClosedHandCursor)
        self.drag(event.scenePosition())
        self.changed()
        event.accept()

    def mouseMoveEvent(self, event):
        if self.ball is not None:
            self.drag(event.scenePosition())
            return
        point = event.position()
        self.setCursor(Qt.OpenHandCursor)
        now = time.monotonic()
        was, self.hover = self.hover, (now, point.x(), point.y())
        if was and now - was[0] < .12:
            speed = math.hypot(point.x() - was[1], point.y() - was[2]) / max(.008, now - was[0])
            if speed > 260:
                self.brush(point.x(), point.x() - was[1])

    def leaveEvent(self, _):
        self.hover = None

    def brush(self, x, dx):
        """Смахнули: снег осыпается вниз и в сторону движения."""
        mid, fallen = int(x // self.span()), 0.0
        for i in range(mid - 4, mid + 5):
            if 0 <= i < len(self.heights) and self.heights[i] > .3:
                take = self.heights[i] * .75
                self.heights[i] -= take
                fallen += take
        if fallen > 1:
            at = self.origin() + QPointF(x, self.surface(x))
            self.flight().crumbs(at, int(min(12, 3 + fallen / 4)), 60, 70, (1.0, 2.8),
                                 (max(-260.0, min(260.0, dx * 9)), 0.0))
            self.changed()

    def drag(self, scene):
        now = time.monotonic()
        previous = self.trail[-1][1] if self.trail else scene
        self.trail.append((now, scene))
        self.trail = [s for s in self.trail if now - s[0] < .11]
        local = scene - self.origin()
        r, angle, rolling = self.ball
        x = local.x()
        near = 6 < x < self.width() - 6 and -46 < local.y() - self.surface(x) < 26
        rolling = near
        dx = scene.x() - previous.x()
        angle += dx / max(5, r)
        if rolling:
            eaten = 0.0
            reach = max(1, int(r * .8 // self.span()))
            mid = int(x // self.span())
            for i in range(mid - reach, mid + reach + 1):
                if 0 <= i < len(self.heights) and self.heights[i] > 1.0:
                    take = (self.heights[i] - 1.0) * .85
                    self.heights[i] -= take
                    eaten += take * self.span()
            r = min(BALL_MAX, math.sqrt(r * r + eaten * .05 + min(40.0, abs(dx)) * .12))
            at = self.origin() + QPointF(x, HEAD + self.base(x) - r + 1)
            if eaten > 20:
                self.flight().crumbs(at + QPointF(0, r - 3), 1, 40, 45)
        else:
            window = self.window()
            at = QPointF(min(max(scene.x(), r), window.width() - r), min(max(scene.y(), r), window.height() - r))
        self.ball = [r, angle, rolling]
        self.flight().hold(at, r, angle)
        self.changed()

    def velocity(self):
        now = time.monotonic()
        if len(self.trail) < 2 or now - self.trail[-1][0] > .08:
            return 0.0, 0.0
        (t0, a), (t1, b) = self.trail[0], self.trail[-1]
        span = max(.016, t1 - t0)
        return (b.x() - a.x()) / span, (b.y() - a.y()) / span

    def mouseReleaseEvent(self, event):
        if self.ball is None or event.button() != Qt.LeftButton:
            return
        r, angle, rolling = self.ball
        vx, vy = self.velocity()
        self.ball, self.trail = None, []
        self.setCursor(Qt.OpenHandCursor)
        flight = self.flight()
        at = QPointF(flight.held[0]) if flight.held else event.scenePosition()
        fast = math.hypot(vx, vy) > THROW
        local = at - self.origin()
        if r < 7.5 and not (fast and abs(vy) > abs(vx) * .5):      # комочек не успел скататься
            flight.drop()
            self.add(local.x(), 3.0)
        elif fast and not (rolling and vy > -180):                 # просто катал по полю — не бросок
            flight.throw(at, vx * 1.15, vy * 1.15, r, angle, self.floor, self.landed)
        elif rolling:
            flight.drop()
            self.rest(local.x(), r, angle)
        else:
            flight.throw(at, vx * .5, vy * .5, r, angle, self.floor, self.landed)
        self.changed()

    def floor(self, x):
        """Где у брошенного снежка «пол» над полем ввода (координаты окна)."""
        if not self.isVisible():
            return None
        origin = self.origin()
        local = x - origin.x()
        return origin.y() + self.surface(local) if 8 < local < self.width() - 8 else None

    def landed(self, x, r, speed, angle):
        local = x - self.origin().x()
        if speed > 900:            # со всего маху — разлетелся и вернулся в сугроб
            self.flight().crumbs(self.origin() + QPointF(local, self.surface(local)), int(12 + r), 190, 220,
                                 (1.2, 3.8))
            self.add(local, r * .6, int(r // 2) + 2)
        else:
            self.rest(local, r, angle)
        self.changed()

    def rest(self, x, r, angle):
        x = min(max(x, r + 10), self.width() - r - 10)
        self.resting.append([x, r, angle])
        while len(self.resting) > 3:            # старый тает обратно в сугроб
            old_x, old_r, _ = self.resting.pop(0)
            self.add(old_x, old_r * .5, 4)
        self.changed()
