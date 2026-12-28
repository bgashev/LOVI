"""Сезонное оформление: зимой в LOVI AI и «Инструментах» идёт снег.

На поле ввода LOVI AI он скапливается сугробом: его можно смахнуть, скатать в снежок и швырнуть.
Три слоя: Snowfall (хлопья, мышь пропускает), Drift (сугроб, ловит мышь только там, где лежит снег)
и Flight (снежок в руке и в полёте поверх всего окна, шлепки о края)."""
import math
import os
import random
import time
import weakref
from datetime import date

from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QWidget

from . import pace
from .widgets import T, corner, reduced_motion, window_shape

ON = True                       # тумблер «Сезонные оформления» в настройках
MONTHS = (12, 1, 2)
_live = weakref.WeakSet()       # кого разбудить, когда тумблер переключили


def season() -> bool:
    forced = os.environ.get("LOVI_SEASON")
    return forced == "1" if forced in ("0", "1") else date.today().month in MONTHS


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


class Snowfall(QWidget):
    """Снегопад во весь родительский виджет. on() — идёт ли сейчас, busy() — компьютер занят моделью."""

    def __init__(self, parent, on=None, busy=None, drift=None):
        super().__init__(parent)
        self.on, self.busy, self.drift = on, busy, drift
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.flakes, self.share, self.last = [], 0.0, time.monotonic()
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        _live.add(self)

    def eventFilter(self, _, event):
        if event.type() == QEvent.Resize:
            self.setGeometry(self.parentWidget().rect())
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
        if self.window().isMinimized() or pace.stretching():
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
    """Всё, что летает над окном: снежок в руке, брошенные снежки, крошки и шлепки."""
    GRAVITY = 1500.0
    WORDS = ("ШМЯК!", "ПЛЮХ!", "БДЫЩ!", "ПУФ!", "БАМ!", "ЧПОК!")
    FACES = ("dizzy", "oh", "cross", "wink")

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
        pace.steady(self.clock)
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
            self.clock.start()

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
        """Шлепок о край: комок расплющивается, корчит рожицу, сползает и рассыпается."""
        r = r * 1.35 + 6                    # расплющенный снежок заметно шире летевшего
        lumps = [(0.0, r * .65, r * 1.15)]
        for _ in range(9):
            u = random.uniform(-1.5, 1.5) * r
            size = r * random.uniform(.35, .75) * (1 - abs(u) / (r * 3))
            lumps.append((u, size * random.uniform(.45, 1.0), size))
        rays = [(random.uniform(-2.9, 2.9) * r, random.uniform(.1, .5) * r, random.uniform(1.2, 3.2))
                for _ in range(11)]
        self.splats.append({"wall": wall, "x": x, "y": y, "r": r, "t": 0.0, "lumps": lumps, "rays": rays,
                            "face": random.choice(self.FACES), "word": random.choice(self.WORDS),
                            "tilt": random.uniform(-13, 13), "fell": False})
        push = {"left": (speed * .12, 0), "right": (-speed * .12, 0), "top": (0, speed * .1)}[wall]
        self.crumbs(QPointF(x, y), int(12 + r), 130 + speed * .06, 160, (1.2, min(4.5, max(2.2, r * .18))), push)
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
            bit[3] += self.GRAVITY * .6 * gap
            bit[0] += bit[2] * gap
            bit[1] += bit[3] * gap
            bit[5] += gap
        self.bits = [b for b in self.bits if b[5] < b[6] and b[1] < high + 10]
        for mark in self.splats:
            mark["t"] += gap
            t = mark["t"]
            if mark["wall"] == "top" and t > 1.25:          # повисел на потолке и шлёпнулся вниз
                mark["vy"] = mark.get("vy", 0.0) + self.GRAVITY * .55 * gap
                mark["y"] += mark["vy"] * gap
            elif mark["wall"] != "top" and t > .35:         # медленно сползает по стене, потом быстрее
                mark["y"] += (10 + 60 * (t - .35) ** 2) * gap
            if not mark["fell"] and t > .2 and mark["y"] > high - mark["r"]:
                mark["fell"], mark["t"] = True, max(t, 2.5)
                self.crumbs(QPointF(mark["x"], high - 6), 14, 150, 190, (1.5, 4.0))
        self.splats = [m for m in self.splats if m["t"] < 2.9]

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
            reach = int(mark["r"] * 4 + 90)
            area += QRect(int(mark["x"]) - reach, int(mark["y"]) - reach, reach * 2, reach * 2)
        return area

    def refresh(self):
        now = self.area()
        self.update(now.united(self.was))
        self.was = now

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        clip_window(p, self)
        for mark in self.splats:
            self.draw_splat(p, mark)
        p.setOpacity(1.0)
        for x, y, _, _, size, age, life in self.bits:
            p.setPen(Qt.NoPen)
            p.setBrush(white(int(235 * max(0.0, 1 - (age / life) ** 2))))
            p.drawEllipse(QPointF(x, y), size, size)
        for ball in self.balls:
            draw_ball(p, ball["x"], ball["y"], ball["r"], ball["a"])
        if self.held:
            at, r, angle = self.held
            draw_ball(p, at.x(), at.y(), r, angle)

    def draw_splat(self, p, mark):
        t, r, wall = mark["t"], mark["r"], mark["wall"]
        fade = 1.0 if t < 2.2 else max(0.0, 1 - (t - 2.2) / .7)
        pop = min(1.0, t / .22)
        spring = 1 + math.sin(pop * math.pi) * .35 if pop < 1 else 1 + math.sin(t * 22) * .08 * max(0.0, 1 - t * 1.6)
        grow = (.35 + .65 * pop) * spring
        along = (0, 1) if wall != "top" else (1, 0)
        inward = (1, 0) if wall == "left" else (-1, 0) if wall == "right" else (0, 1)

        def at(u, v):
            return QPointF(mark["x"] + along[0] * u + inward[0] * v,
                           mark["y"] + along[1] * u + inward[1] * v)

        p.save()
        p.setOpacity(fade)
        p.setPen(Qt.NoPen)
        if wall != "top" and t > .4:          # мокрый след за сползающим комком
            top = mark["y"] - min(110.0, (t - .4) * 70)
            trail = QLinearGradient(QPointF(0, top), QPointF(0, mark["y"]))
            trail.setColorAt(0, white(0))
            trail.setColorAt(1, white(90))
            p.setBrush(trail)
            left = mark["x"] if wall == "left" else mark["x"] - r * .7
            p.drawRoundedRect(QRectF(left, top, r * .7, mark["y"] - top), r * .3, r * .3)
        if t < .6:                            # лучи-брызги от удара
            out = min(1.0, t / .18)
            p.setBrush(white(int(230 * max(0.0, 1 - t / .6))))
            for u, v, size in mark["rays"]:
                p.drawEllipse(at(u * (.4 + .9 * out), v + r * out * 1.4), size, size)
        blob = QPainterPath()
        blob.setFillRule(Qt.WindingFill)
        droop = min(1.0, max(0.0, (t - .4) / .8)) if wall == "top" else 0.0
        for u, v, size in mark["lumps"]:
            sag = droop * r * .9 * max(0.0, 1 - abs(u) / (r * 1.5))     # середина провисает каплей
            blob.addEllipse(at(u * grow, v * grow + sag), size * grow, size * grow)
        shade = QRadialGradient(at(0, r * .7), r * 2.4)
        shade.setColorAt(0, QColor(255, 255, 255))
        shade.setColorAt(.6, QColor(232, 239, 251))
        shade.setColorAt(1, QColor(176, 194, 226))
        p.setBrush(shade)
        p.drawPath(blob)
        if t > .12:
            self.draw_face(p, at(0, r * .9 + droop * r * .7), r, mark)
        if t < .95:
            self.draw_word(p, mark, at(0, r * 2.0 + 44), t)
        p.restore()

    def draw_face(self, p, c, r, mark):
        ink = QColor(52, 66, 104)
        eye, gap = max(1.6, r * .16), r * .42
        face = "oh" if mark["wall"] == "top" and mark["t"] > 1.25 else mark["face"]
        pen = QPen(ink, max(1.2, r * .1), Qt.SolidLine, Qt.RoundCap)
        for side in (-1, 1):
            x, y = c.x() + side * gap, c.y() - r * .18
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            if face == "cross":
                for flip in (-1, 1):
                    p.drawLine(QPointF(x - eye, y - eye * flip), QPointF(x + eye, y + eye * flip))
            elif face == "dizzy":
                spiral = QPainterPath(QPointF(x, y))
                for i in range(1, 22):
                    a = i * .7 + mark["t"] * 9 * side
                    far = eye * 1.5 * i / 21
                    spiral.lineTo(x + math.cos(a) * far, y + math.sin(a) * far)
                p.setPen(QPen(ink, 1.1, Qt.SolidLine, Qt.RoundCap))
                p.drawPath(spiral)
            elif face == "wink" and side > 0:
                p.drawLine(QPointF(x - eye, y), QPointF(x + eye, y))
            else:
                p.setPen(Qt.NoPen)
                p.setBrush(ink)
                p.drawEllipse(QPointF(x, y), eye, eye * 1.15)
        mouth = QPointF(c.x(), c.y() + r * .32)
        p.setPen(pen)
        if face == "oh":
            p.setBrush(ink)
            p.drawEllipse(mouth, r * .16, r * .22)
        elif face == "wink":
            p.setBrush(QColor(255, 122, 140))           # язык набок
            p.drawChord(QRectF(mouth.x() - r * .25, mouth.y() - r * .25, r * .5, r * .5), 180 * 16, 180 * 16)
        else:
            wave = QPainterPath(QPointF(mouth.x() - r * .32, mouth.y()))
            for i in range(1, 5):
                wave.lineTo(mouth.x() - r * .32 + r * .16 * i, mouth.y() + (r * .09 if i % 2 else -r * .03))
            p.setBrush(Qt.NoBrush)
            p.drawPath(wave)

    def draw_word(self, p, mark, at, t):
        pop = min(1.0, t / .2)
        size = .3 + .7 * pop + math.sin(pop * math.pi) * .3
        font = QFont(self.font())
        font.setPixelSize(int(15 + mark["r"] * .7))
        font.setWeight(QFont.Black)
        wide = QFontMetricsF(font).horizontalAdvance(mark["word"])
        x = min(max(at.x(), wide * .7), self.width() - wide * .7)
        y = min(max(at.y(), 30), self.height() - 20)
        p.save()
        p.translate(x, y)
        p.rotate(mark["tilt"])
        p.scale(size, size)
        p.setOpacity(1.0 if t < .65 else max(0.0, 1 - (t - .65) / .3))
        letters = QPainterPath()
        letters.addText(QPointF(-wide / 2, font.pixelSize() * .35), font, mark["word"])
        p.strokePath(letters, QPen(QColor(62, 98, 170), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.fillPath(letters, QColor(255, 255, 255))
        p.restore()


# --- сугроб ---------------------------------------------------------------------------------
STEP = 4              # ширина столбика сугроба
DEEP = 16.0           # выше этого не растёт
HEAD = 44             # запас над полем внутри виджета: под сугроб и лежащие снежки
BALL_MIN, BALL_MAX = 5.0, 18.0
THROW = 380.0         # быстрее этого отпустил — бросил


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
        if event.type() in (QEvent.Resize, QEvent.Move, QEvent.Show, QEvent.Hide):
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

    def shape(self, wide):
        """Предел высоты по столбикам: бугры, чуть выше к краям, у самых углов сходит на нет."""
        rnd = random.Random(7)
        knots = [rnd.uniform(.2, 1.0) for _ in range(wide // 58 + 3)]
        limit = []
        for i in range(max(1, wide // STEP)):
            x = i * STEP + STEP / 2
            k, f = int(x // 58), (x % 58) / 58
            f = f * f * (3 - 2 * f)
            bump = knots[k] * (1 - f) + knots[k + 1] * f
            near = math.exp(-((x - 48) / 40) ** 2) + math.exp(-((wide - x - 48) / 40) ** 2)
            end = min(1.0, max(0.0, (min(x, wide - x) - 8) / 30))
            limit.append(DEEP * min(1.0, bump * .8 + near * .5) * end)
        return limit

    def fit(self):
        wide = self.dock.width()
        limit = self.shape(wide)
        if len(limit) == len(self.limit):
            return
        old = self.heights
        self.limit = limit
        if old:
            self.heights = [min(limit[i], old[int(i * len(old) / len(limit))]) for i in range(len(limit))]
        else:
            self.heights = [h * .6 for h in limit]      # не с пустого: сугроб видно сразу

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
        i = min(len(self.heights) - 1, max(0, int(x // STEP)))
        return HEAD + self.base(x) - (self.heights[i] if self.heights else 0.0)

    def depth(self, x):
        i = int(x // STEP)
        return self.heights[i] if 0 <= i < len(self.heights) else 0.0

    def remask(self):
        region = QRegion()
        for i, h in enumerate(self.heights):
            if h > .8:
                x = i * STEP
                base = HEAD + self.base(x + STEP / 2)
                region += QRect(x, int(base - h - 7), STEP, int(h + 11))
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
        mid = int(x // STEP)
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
            for i in range(min(len(self.heights), 200 // STEP)):
                self.heights[i] = min(self.heights[i], 1.0)
        if abs(sum(self.heights) - before) > .5:
            self.changed()

    # --- рисование -------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide = self.width()
        run = []

        def mound():
            if len(run) < 2:
                return
            first, last = run[0][0] - STEP / 2, run[-1][0] + STEP / 2
            path = QPainterPath(QPointF(first, HEAD + self.base(first) + 2))
            previous = QPointF(first, HEAD + self.base(first))
            for x, h in run:
                point = QPointF(x, HEAD + self.base(x) - h)
                middle = QPointF((previous.x() + point.x()) / 2, (previous.y() + point.y()) / 2)
                path.quadTo(previous, middle)
                previous = point
            path.quadTo(previous, QPointF(last, HEAD + self.base(last)))
            x = last
            while x > first:                                   # низ сугроба повторяет край поля
                path.lineTo(x, HEAD + self.base(x) + 2.5 + math.sin(x * .11) * .8)
                x -= STEP
            path.closeSubpath()
            fill = QLinearGradient(0, HEAD - DEEP, 0, HEAD + 6)
            fill.setColorAt(0, QColor(255, 255, 255))
            fill.setColorAt(1, QColor(183, 200, 232) if night() else QColor(208, 222, 245))
            p.setPen(Qt.NoPen if night() else QPen(QColor(155, 182, 220), 1))
            p.setBrush(fill)
            p.drawPath(path)

        for i, h in enumerate(self.heights):
            x = i * STEP + STEP / 2
            if h > .8 and x < wide:
                run.append((x, h))
            else:
                mound()
                run = []
        mound()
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
        mid, fallen = int(x // STEP), 0.0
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
            reach = max(1, int(r * .8 // STEP))
            mid = int(x // STEP)
            for i in range(mid - reach, mid + reach + 1):
                if 0 <= i < len(self.heights) and self.heights[i] > 1.0:
                    take = (self.heights[i] - 1.0) * .85
                    self.heights[i] -= take
                    eaten += take * STEP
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
