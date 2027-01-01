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
from PySide6.QtGui import (QColor, QCursor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF,
                           QRadialGradient, QRegion)
from PySide6.QtWidgets import QMenu, QWidget

from . import holidays, pace, snowman
from .widgets import T, corner, reduced_motion, round_menu, window_shape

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
    return ON and season() and not reduced_motion() and not holidays.today()    # праздник вместо снега


def switch(on):
    global ON
    ON = bool(on)
    for item in list(_live):
        try:
            item.wake()
        except RuntimeError:
            pass


def seen(window, dock) -> bool:
    """Поле ввода правда на виду, а не под настройками или другой панелью поверх страницы."""
    if not dock.isVisible():
        return False
    for share in (.25, .5, .75):
        top = window.childAt(dock.mapTo(window, QPoint(round(dock.width() * share), dock.height() // 2)))
        if top is not None and (top is dock or dock.isAncestorOf(top)):
            return True
    return False


def leave(window, then) -> bool:
    """Окно сворачивают: если на поле лежит сугроб, он сначала свалится, потом вызовем then().
    False — сваливать нечего, сворачивайте сразу."""
    if getattr(window, "_snow_leaving", False):
        return True
    drifts = [d for d in _live if isinstance(d, Drift) and d.window() is window and d.isVisible()
              and d.shed is None and d.heights and seen(window, d.dock)]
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


def push_out(rect, radius, x, y, r):
    """Круг (x, y, r) и поле ввода со скруглёнными углами. None — не касаются; иначе (x, y, nx, ny):
    куда вытолкнуть центр и наружная нормаль."""
    radius = min(radius, rect.width() / 2, rect.height() / 2)
    cx = min(max(x, rect.left() + radius), rect.right() - radius)
    cy = min(max(y, rect.top() + radius), rect.bottom() - radius)
    dx, dy = x - cx, y - cy
    far = math.hypot(dx, dy)
    if far >= radius + r - .5:
        return None
    if far < .001:                        # оказался в самой середине: только наверх
        return x, rect.top() - r, 0.0, -1.0
    nx, ny = dx / far, dy / far
    return cx + nx * (radius + r), cy + ny * (radius + r), nx, ny


def clip_window(p, widget):
    """Не рисуем за скруглёнными углами окна."""
    window = widget.window()
    p.setClipPath(window_shape(QRect(-widget.mapTo(window, QPoint(0, 0)), window.size()), corner(window)),
                  Qt.IntersectClip)


def festive() -> str:
    return holidays.today() if ON and not reduced_motion() else ""


class Scenery(QWidget):
    """Праздничная сценка у нижнего края: лежит под всеми виджетами страницы и им не мешает."""

    def __init__(self, parent):
        super().__init__(parent)
        self.show_ = None
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setFocusPolicy(Qt.NoFocus)
        self.lower()

    def paintEvent(self, _):
        if self.show_ is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip_window(p, self)
        self.show_.back(p, self.width(), self.height())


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
UP, GAP = 2, 32                      # цоколь под верхним краем окна и шаг между лампочками
GLOW = 11


class Garland:
    """Лампочки свисают с верхнего края окна, без провода, и мигают через одну. Рисует их Snowfall: это добавка к зиме."""

    def __init__(self):
        self.t, self.fit_for = 0.0, None
        self.bulbs = []

    def fit(self, wide, high, radius):
        if self.fit_for == (wide, high, radius):
            return
        self.fit_for = wide, high, radius
        start, stop = 10.0, wide - 10.0
        count = max(1, round((stop - start) / GAP))
        span = (stop - start) / count

        def foot(x):
            near = min(x, wide - x)                      # ряд повторяет скругления окна
            edge = radius - math.sqrt(max(0.0, radius * radius - (radius - near) ** 2)) if near < radius else 0.0
            return edge + UP

        self.bulbs = [QPointF(x, foot(x)) for x in (start + span * (k + .5) for k in range(count))]

    def boxes(self) -> QRegion:
        region = QRegion()
        for at in self.bulbs:
            region += QRect(int(at.x()) - GLOW - 1, int(at.y()) + 8 - GLOW - 1, GLOW * 2 + 3, GLOW * 2 + 3)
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
        for i, at in enumerate(self.bulbs):
            side = -1 if i % 2 else 1                                 # чётные горят — нечётные дремлют
            level = smooth(.5 + 1.1 * side * math.sin(self.t * 3.0))
            colour = self.colour(i)
            p.save()
            p.translate(at)
            p.scale(1, -1)                                            # рисуем стоячей и переворачиваем
            x, y = 0.0, 0.0
            size = GLOW * (.65 + .35 * level)                         # разгораясь, ореол чуть растёт
            glow = QRadialGradient(QPointF(x, y - 8), size)
            near, far = QColor(colour), QColor(colour)
            near.setAlphaF((.66 if dark else .46) * level)
            far.setAlphaF(0)
            glow.setColorAt(0, near)
            glow.setColorAt(1, far)
            p.setPen(Qt.NoPen)
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, y - 8), size, size)
            body = QPainterPath(QPointF(x, y - 2.5))                  # капелька носиком вниз, в цоколь
            body.cubicTo(x + 4.6, y - 3.5, x + 4.6, y - 12.5, x, y - 12.5)
            body.cubicTo(x - 4.6, y - 12.5, x - 4.6, y - 3.5, x, y - 2.5)
            p.setBrush(colour.darker(int(150 - 50 * level)).lighter(int(100 + 22 * level)))
            p.drawPath(body)
            p.setBrush(QColor(255, 255, 255, int(70 + 150 * level)))
            p.drawEllipse(QPointF(x - 1.4, y - 9.2), 1.1, 1.6)
            p.setBrush(QColor(96, 108, 104))
            p.drawRoundedRect(QRectF(x - 2.2, y - 3, 4.4, 3.6), 1, 1)
            p.restore()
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
        self.holiday, self.scenery, self.player = None, None, None
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.tick)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        _live.add(self)

    def eventFilter(self, _, event):
        if event.type() == QEvent.MouseButtonPress and self.holiday and event.button() == Qt.LeftButton:
            at = event.position()                # нажали по пустому месту страницы
            note = self.holiday.press(at.x(), at.y())
            if note:
                self.sound(note)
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

    def sound(self, note):
        """Клавиша пианино."""
        from .chat.sound import Player, pack
        from .lazynp import np
        moment = np.arange(int(16000 * .9)) / 16000
        tone = np.arcsin(np.sin(2 * np.pi * note * moment)) * np.exp(-moment * 4) * .35
        if self.player is None:
            self.player = Player(self)
        self.player.stop()
        self.player.toggle(note, pack((tone * 32767).astype(np.int16).tobytes(), 16000))

    def celebrate(self, key, gap):
        if self.holiday is None or self.holiday.key != key:
            self.clear()
            self.holiday = holidays.Show(key)
            if self.scenery is None:
                self.scenery = Scenery(self.parentWidget())
            self.scenery.show_ = self.holiday
            self.scenery.show()
        if self.scenery.geometry() != self.parentWidget().rect():
            self.scenery.setGeometry(self.parentWidget().rect())
        at = self.mapFromGlobal(QCursor.pos())
        self.holiday.step(gap, self.width(), self.height(), (at.x(), at.y()))
        self.scenery.update()
        self.update()

    def calm(self):
        if self.holiday:
            self.holiday = None
            self.scenery.show_ = None
            self.scenery.hide()
            self.update()

    def tick(self):
        now = time.monotonic()
        gap, self.last = min(.1, now - self.last), now
        if pace.rest(self.clock):
            return
        covered = self.on is not None and not self.on()
        key = festive()
        if key and not covered:
            if not self.window().isMinimized():
                self.clock.setInterval(80 if self.busy is not None and self.busy() else 40)
                self.celebrate(key, gap)
            return
        self.calm()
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
        if lit != self.lit:                       # гирлянду повесили или сняли: перерисовать верх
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
        if self.holiday:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            clip_window(p, self)
            self.holiday.front(p, self.width(), self.height())
            return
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


def draw_pop(p, x, y, r, angle, age):
    """Лишний снежок: зажмурился, надулся, задрожал — и лопнул сердечками и искрами."""
    if age < SWELL:
        k = age / SWELL
        grow = 1 + .3 * k * k
        x += math.sin(age * 55) * 1.8 * k
        draw_ball(p, x, y, r * grow, angle)
        p.save()
        p.translate(x, y)
        big = r * grow
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 128, 168, int(60 + 130 * k)))
        for side in (-1, 1):
            p.drawEllipse(QPointF(side * big * .55, big * .18), big * .2, big * .13)
        p.setPen(QPen(QColor(38, 44, 66), max(1.2, big * .1), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        eye = big * .16
        for side in (-1, 1):                                   # глаза > <
            cx, cy = side * big * .32, -big * .14
            p.drawPolyline(QPolygonF([QPointF(cx + side * eye, cy - eye), QPointF(cx - side * eye * .6, cy),
                                      QPointF(cx + side * eye, cy + eye)]))
        p.drawEllipse(QPointF(0, big * .28), big * .09, big * .1 * (.5 + k))
        p.restore()
        return
    k = (age - SWELL) / (GONE - SWELL)
    out = 1 - (1 - k) ** 3
    fade = max(0.0, 1 - k * k)
    p.save()
    p.setPen(QPen(QColor(150, 190, 255, int(150 * fade)), 2))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(x, y), r * (1 + 2 * out), r * (1 + 2 * out))
    for i in range(9):                                         # комочки в стороны
        a = angle + i * math.tau / 9
        far = r * (.6 + 2.1 * out)
        p.setPen(Qt.NoPen)
        p.setBrush(white(int(245 * fade)))
        p.drawEllipse(QPointF(x + math.cos(a) * far, y + math.sin(a) * far + k * k * 14), r * .26 * (1 - k * .7),
                      r * .26 * (1 - k * .7))
    for i in range(5):                                         # сердечки и искры всплывают вверх
        side = i - 2
        at = QPointF(x + side * (r * .5 + 9 * out), y - r - (26 - abs(side) * 6) * out)
        if i % 2:
            p.setPen(QPen(QColor(255, 197, 61, int(255 * fade)), 1.6, Qt.SolidLine, Qt.RoundCap))
            arm = 2 + 3 * math.sin(math.pi * min(1.0, k))
            p.drawLine(at + QPointF(-arm, 0), at + QPointF(arm, 0))
            p.drawLine(at + QPointF(0, -arm), at + QPointF(0, arm))
        else:
            snowman.heart(p, at, 2.4 + 2.2 * math.sin(math.pi * min(1.0, k)), fade)
    p.restore()


class Flight(QWidget):
    """Всё, что летает над окном: снежок в руке, брошенные снежки, крошки и следы ударов."""
    GRAVITY = 1500.0
    FADE = 1.4          # столько живут ведро, морковка и ветки разбитого снеговика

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
        self.world = None               # сугроб: поле ввода (оно твёрдое) и снеговик
        self.man = None                 # летящий снеговик
        self.debris = []                # отлетевшие детали
        self.carried = None             # что держим в руке помимо снежка: функция рисования
        self.speech = None              # [реплика, сколько висит]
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
        self.man, self.debris, self.carried, self.speech = None, [], None, None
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
        self.held, self.carried = None, None
        self.refresh()

    def carry(self, area, paint):
        """Снеговик или его деталь в руке: area — где рисуем, paint(p) — как."""
        self.carried = area, paint
        self.start()
        self.refresh()

    def solid(self):
        """(прямоугольник, радиус) поля ввода в координатах окна или None."""
        return self.world.solid() if self.world is not None else None

    def say(self, text, man):
        self.speech = [text, 0.0, man]          # кто говорит, над тем и облачко
        self.start()

    def fling(self, man, at, vx, vy, thrown=True):
        speed = math.hypot(vx, vy)
        if speed > 3200:
            vx, vy = vx * 3200 / speed, vy * 3200 / speed
        self.man = {"man": man, "x": at.x(), "y": at.y(), "vx": vx, "vy": vy, "tilt": 0.0, "thrown": thrown}
        self.carried = None
        self.start()

    def throw(self, at, vx, vy, r, angle):
        speed = math.hypot(vx, vy)
        if speed > 4200:
            vx, vy = vx * 4200 / speed, vy * 4200 / speed
        self.balls.append({"x": at.x(), "y": at.y(), "vx": vx, "vy": vy, "r": r, "a": angle, "trail": 0.0})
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
        """Снежок разбивается о край окна, поле или снеговика: облачко, крошки и налипший снег.

        wall — "left"/"right"/"top" или наружная нормаль того, обо что ударился."""
        inward = {"left": (1, 0), "right": (-1, 0), "top": (0, 1)}[wall] if isinstance(wall, str) else wall
        along = (-inward[1], inward[0])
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
        solid = self.solid()
        for ball in list(self.balls):
            parts = max(1, int(math.hypot(ball["vx"], ball["vy"]) * gap / 8) + 1)
            for _ in range(parts):
                if self.fly(ball, gap / parts, wide, high):
                    self.balls.remove(ball)
                    break
        if self.man is not None:
            parts = max(1, int(math.hypot(self.man["vx"], self.man["vy"]) * gap / 8) + 1)
            for _ in range(parts):
                if self.man is None or self.fly_man(gap / parts, wide, high):
                    break
        for bit in self.bits:
            bit[5] += gap
            if bit[5] < 0:
                continue
            bit[3] += self.GRAVITY * .6 * gap
            bit[0] += bit[2] * gap
            bit[1] += bit[3] * gap
            if solid and len(bit) == 7 and push_out(*solid, bit[0], bit[1], 0):
                bit[5] = bit[6]                        # крошки остаются на поле, а не летят сквозь него
        self.bits = [b for b in self.bits if b[5] < b[6] and b[1] < high + 10]
        for mark in self.splats:
            mark["t"] += gap
            for grain in mark["grains"]:
                if mark["t"] > grain[3] and grain[2]:
                    grain[4] += self.GRAVITY * .45 * gap
                    grain[1] += grain[4] * gap
                    if solid and grain[4] > 40 and push_out(*solid, grain[0], grain[1], 0):
                        grain[2] = 0
        self.splats = [m for m in self.splats if m["t"] < 2.0]
        for piece in self.debris:
            piece[2] += self.GRAVITY * .8 * gap
            piece[0] += piece[1] * gap
            piece[3] += piece[2] * gap
            piece[5] += piece[1] * gap * .03
            piece[7] += gap
            hit = push_out(*solid, piece[0], piece[3], 5) if solid else None
            if hit:
                piece[0], piece[3] = hit[0], hit[1]
                piece[1], piece[2] = piece[1] * .6 + hit[2] * 60, -abs(piece[2]) * .35 if hit[3] < 0 else piece[2]
        self.debris = [d for d in self.debris if d[7] < self.FADE and d[3] < high + 40 and -40 < d[0] < wide + 40]
        if self.speech:
            self.speech[1] += gap
            if self.speech[1] > 1.9:
                self.speech = None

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
        # снеговику снежки не страшны: разбиваются об него, а он комментирует
        for centre, big, man in (self.world.man_circles() if self.world is not None else ()):
            dx, dy = x - centre.x(), y - centre.y()
            far = math.hypot(dx, dy)
            if far >= big + r:
                continue
            nx, ny = (dx / far, dy / far) if far > .001 else (0.0, -1.0)
            if -(ball["vx"] * nx + ball["vy"] * ny) > 110:
                self.splat((nx, ny), centre.x() + nx * big, centre.y() + ny * big, r * .8, speed)
                self.world.man_hit(man)
                return True
            ball["x"], ball["y"] = centre.x() + nx * (big + r), centre.y() + ny * (big + r)
            ball["vx"] += nx * 60
        # сверху на лежащий шар: если упал не со всего маху, так и остаётся на нём
        if ball["vy"] > 0 and speed < 900 and self.world is not None and self.world.caught(x, y, r, ball["a"]):
            return True
        # поле ввода: сквозь него снежок не проходит ни с какой стороны
        solid = self.solid()
        hit = push_out(*solid, ball["x"], ball["y"], r) if solid else None
        if hit:
            ball["x"], ball["y"], nx, ny = hit
            closing = ball["vx"] * nx + ball["vy"] * ny
            if -closing > 650:
                self.splat((nx, ny), ball["x"] - nx * r, ball["y"] - ny * r, r, speed)
                if ny < -.7:
                    self.world.dusted(ball["x"], r)
                self.world.near_miss(ball["x"])
                return True
            if ny < -.7 and speed < 900:
                self.world.landed(ball["x"], r, speed, ball["a"])
                return True
            if closing < 0:                                  # мягко задел бок или угол: отскочил
                ball["vx"] = (ball["vx"] - 1.35 * closing * nx) * .8
                ball["vy"] = (ball["vy"] - 1.35 * closing * ny) * .8
        if y - r > high - r * 2 and ball["vy"] > 0:
            self.crumbs(QPointF(x, high - 5), int(10 + r), 130, 170, (1.2, 3.6))
            return True
        return x < -80 or x > wide + 80

    def fly_man(self, gap, wide, high) -> bool:
        """Брошенный снеговик летит целиком: о стену разбивается, на поле встаёт обратно."""
        f = self.man
        man = f["man"]
        was = f["y"]
        f["vy"] += self.GRAVITY * gap
        f["x"] += f["vx"] * gap
        f["y"] += f["vy"] * gap
        f["tilt"] += (max(-.45, min(.45, f["vx"] / 2600)) - f["tilt"]) * min(1.0, gap * 9)
        speed = math.hypot(f["vx"], f["vy"])
        turn_x, turn_y = -math.sin(f["tilt"]), math.cos(f["tilt"])
        for centre, r in zip(man.centres(), man.r):
            cx, cy = f["x"] + turn_x * centre.y(), f["y"] + turn_y * centre.y()
            wall = "left" if cx - r <= 0 and f["vx"] < 0 else "right" if cx + r >= wide and f["vx"] > 0 else \
                   "top" if cy - r <= 0 and f["vy"] < 0 else None
            if not wall:
                continue
            if f["thrown"] and speed > 620:        # разбивается только если прямо швырнули
                self.smash(wall)
                return True
            if wall == "top":
                f["vy"] = abs(f["vy"]) * .3
            else:
                f["vx"] = -f["vx"] * .4
        r = man.r[0]
        solid = self.solid()
        hit = push_out(*solid, f["x"], f["y"] - r * .9, r * .9) if solid else None
        if hit and was <= solid[0].top() + 8:           # снизу и сбоку летит перед полем, садится только сверху
            x, y, nx, ny = hit
            f["x"], f["y"] = x, y + r * .9
            if ny < -.7 and f["vy"] >= 0:
                self.man = None
                self.world.man_landed(man, f["x"], f["vy"], "field")
                return True
            closing = f["vx"] * nx + f["vy"] * ny
            if closing < 0:
                f["vx"], f["vy"] = (f["vx"] - 1.3 * closing * nx) * .7, (f["vy"] - 1.3 * closing * ny) * .7
        if f["y"] >= high - 3 and f["vy"] > 0:             # долетел до низа окна: отпустили — встал, швырнули — вдребезги
            f["y"] = high - 3
            if (f["thrown"] and speed > 1200) or self.world is None:
                self.smash("bottom")
            else:
                self.man = None
                self.world.man_landed(man, f["x"], f["vy"], "bottom")
            return True
        return False

    def smash(self, wall):
        """Снеговик разлетелся: три шара в брызги, детали в стороны."""
        f, self.man = self.man, None
        man, wide, high = f["man"], self.width(), self.height()
        inward = {"left": (1, 0), "right": (-1, 0), "top": (0, 1), "bottom": (0, -1)}[wall]
        speed = max(1200.0, math.hypot(f["vx"], f["vy"]))
        for centre, r in zip(man.centres(), man.r):
            x, y = f["x"], f["y"] + centre.y()
            if wall in ("left", "right"):
                x, y = 0 if wall == "left" else wide, min(max(y, r * 2), high - r * 2)
            else:
                x, y = min(max(x + centre.y() * .3, r), wide - r), 0 if wall == "top" else high
            self.splat(inward, x, y, r, speed)
        for part in man.parts:
            if part["on"] is None and self.world is not None:     # лежала на поле: подпрыгнет и растает там же
                x = part["at"] * self.world.width()
                at = self.world.origin() + QPointF(x, self.world.surface(x) - 6)
                move = random.uniform(-40, 40), random.uniform(-170, -90)
            else:
                at = QPointF(min(max(f["x"], 30), wide - 30), min(max(f["y"] - random.uniform(10, 70), 20), high - 30))
                move = (inward[0] * random.uniform(90, 320) + random.uniform(-90, 90),
                        random.uniform(-420, -120) if wall != "top" else random.uniform(40, 200))
            self.debris.append([at.x(), move[0], move[1], at.y(), part["kind"], random.uniform(0, 6), man.r[2], 0.0])
        if self.world is not None:
            self.world.man_gone(man, smashed=True)

    def tick(self):
        now = time.monotonic()
        gap, self.last = min(.05, now - self.last), now
        if not active():
            return self.clear()
        if self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        self.step(gap)
        self.refresh()
        if not (self.held or self.balls or self.bits or self.splats or self.man or self.debris
                or self.carried or self.speech):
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
        if self.carried:
            area += self.carried[0]
        if self.man:
            tall = int(self.man["man"].height() + 50)
            area += QRect(int(self.man["x"]) - tall, int(self.man["y"]) - tall, tall * 2, tall * 2)
        for piece in self.debris:
            area += QRect(int(piece[0]) - 36, int(piece[3]) - 36, 72, 72)
        head = self.world.man_top(self.speech[2]) if self.speech and self.world is not None else None
        if head is not None:
            area += QRect(int(head.x()) - 110, int(head.y()) - 56, 230, 68)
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
        for x, y, _, _, size, age, life, *_ in self.bits:
            p.setPen(Qt.NoPen)
            p.setBrush(white(int(235 * max(0.0, 1 - (max(0.0, age) / life) ** 2))))
            p.drawEllipse(QPointF(x, y), size, size)
        for ball in self.balls:
            draw_ball(p, ball["x"], ball["y"], ball["r"], ball["a"])
        if self.man:
            flying = self.man["man"]
            snowman.draw(p, flying, QPointF(self.man["x"], self.man["y"]), night(), tilt=self.man["tilt"],
                         crying=time.monotonic() < flying.cry_until, now=time.monotonic())
        for x, _, _, y, kind, angle, head, age in self.debris:
            p.save()
            p.setOpacity(min(1.0, (self.FADE - age) / .5))     # обломки тают и пропадают, на поле не копятся
            p.translate(x, y)
            p.rotate(math.degrees(angle))
            if kind == "bucket":
                snowman.bucket(p, QPointF(0, head * .5), head, 0.0)
            elif kind == "muffs":
                snowman.muffs(p, QPointF(0, 0), head, 0.0)
            elif kind == "carrot":
                snowman.carrot(p, QPointF(-snowman.CARROT / 2, 0), 0.0)
            else:
                snowman.stick(p, QPointF(-snowman.STICK / 2, 0), 0.0)
            p.restore()
        if self.carried:
            p.save()
            self.carried[1](p)
            p.restore()
        head = self.world.man_top(self.speech[2]) if self.speech and self.world is not None else None
        if head is not None:
            text, age = self.speech[:2]
            p.setOpacity(1.0 if age < 1.55 else max(0.0, 1 - (age - 1.55) / .35))
            snowman.bubble(p, head, text, age / .9, self.rect())
            p.setOpacity(1.0)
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
CRUST = .55           # смахнутое и голые места зарастают до этой доли за несколько секунд
HURL = 1300           # снеговика швырнули, а не просто отпустили (точек в секунду)
SIDE = 48             # запас по бокам: снеговик у самого края свешивает руку за поле
RISE = 30             # на столько сугроб поднимается над полем в своей картинке
HEAD = 150            # запас над полем внутри виджета: под сугроб, лежащие снежки и снеговика
BALL_MIN, BALL_MAX = 5.0, 18.0
THROW = 380.0         # быстрее этого отпустил — бросил
TOUCH = 6.0           # снежок ложится на поле, только когда почти касается его, а не издалека
LYING = 3             # отдельно лежащих снежков не больше: лишний, самый старый, мило лопается
SWELL, GONE = .5, 1.15     # сколько он надувается и когда от него ничего не остаётся


def smooth(k) -> float:
    k = min(1.0, max(0.0, k))
    return k * k * (3 - 2 * k)


class Stand(QWidget):
    """Снеговик на нижнем краю окна. Сугроб живёт у поля ввода и так низко не достаёт, поэтому это свой слой
    на странице; всё про самого снеговика по-прежнему решает сугроб (drift)."""

    def __init__(self, drift, parent):
        super().__init__(parent)
        self.drift, self.shape = drift, None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self.setStyleSheet("background: transparent;")
        self.hide()

    def place(self):
        drift = self.drift
        folk = [m for m in drift.folk if m.floor == "bottom"] if drift.isVisible() else []
        if not folk:
            if not (drift.grab_what == "man" and drift.isVisible()):     # в руке: мышь держим, не прячемся
                self.hide()
            else:
                self.update()
            return
        base = QPointF(self.parentWidget().mapTo(self.window(), QPoint(0, 0)))
        feet = [drift.origin() + drift.ground(m) - base for m in folk]
        box = QRect()
        for man, at in zip(folk, feet):
            left, right = man.reach()
            high = man.height() + (man.drop[0] if man.drop else 0)
            box |= QRect(int(at.x() - left - 26), int(at.y() - high - 52), int(left + right + 52), int(high + 58))
        if box != self.geometry():
            self.setGeometry(box)
        # маска по самим снеговикам: кнопки поля вокруг них нажимаются
        region = QRegion()
        for man, at in zip(folk, feet):
            foot = at - QPointF(box.topLeft())
            one = QRegion()
            for centre, r in zip(man.centres(), man.r):
                c = foot + centre
                one += QRegion(QRect(int(c.x() - r - 6), int(c.y() - r - 6), int(r * 2 + 12), int(r * 2 + 12)), QRegion.Ellipse)
            head, r = foot + man.centres()[2], man.r[2]
            one += QRect(int(head.x() - r * 1.6 - 4), int(head.y() - r * 2.4 - 4), int(r * 3.2 + 8), int(r * 3.2))
            for _, part in man.shown(drift.holding(man)):
                if part["kind"] not in snowman.HATS:
                    a = foot + man.anchor(part)
                    long = snowman.CARROT if part["kind"] == "carrot" else snowman.STICK
                    b = a + QPointF(math.cos(part["angle"]), math.sin(part["angle"])) * long
                    one += QRect(int(min(a.x(), b.x()) - 8), int(min(a.y(), b.y()) - 8),
                                 int(abs(a.x() - b.x()) + 16), int(abs(a.y() - b.y()) + 16))
            if man.drop:
                one += one.translated(0, -int(man.drop[0]))
            region += one
            region += QRect(int(foot.x() - man.r[0] - 8), int(foot.y() - 8), int(man.r[0] * 2 + 16), 14)     # тень
        pair = drift.together()
        if pair and pair[0].floor == "bottom":                  # между ними — руки и сердечки
            region += drift.between(pair).translated(drift.origin().toPoint() - base.toPoint() - box.topLeft())
        if region != self.shape:
            self.shape = region
            self.setMask(region)
        if not self.isVisible():
            self.show()
            self.raise_()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        clip_window(p, self)
        shift = self.drift.origin() - QPointF(self.mapTo(self.window(), QPoint(0, 0)))
        p.translate(shift)                      # дальше — в тех же координатах, что и у сугроба
        self.drift.paint_folk(p, "bottom")

    def mousePressEvent(self, event):
        what = self.drift.man_part(event.scenePosition() - self.drift.origin()) if event.button() == Qt.LeftButton else None
        if what is None:
            return event.ignore()
        self.drift.grab_man(what, event.scenePosition())
        event.accept()

    def mouseMoveEvent(self, event):
        if self.drift.grab_what is not None:
            return self.drift.drag_man(event.scenePosition())
        self.setCursor(Qt.OpenHandCursor)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.drift.grab_what is not None:
            self.drift.drop_man(event)

    def contextMenuEvent(self, event):
        what = self.drift.man_part(QPointF(self.mapTo(self.window(), event.pos())) - self.drift.origin())
        if what is None:
            return event.ignore()
        self.drift.man_menu(event.globalPos(), what[0])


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
        self.due, self.flowed = [0.0] * COLS, 0.0     # снег, который ещё не лёг: ложится понемногу, а не скачками
        self.resting = []            # [x, r, угол]: скатанные и положенные на поле
        self.ball = None             # [r, угол, катится ли] пока держим
        self.trail = []              # (время, точка окна) — из них скорость броска
        self.hover = None            # (время, x, y): смахивание быстрым движением
        self.masked = QRegion()
        self.baked, self.baked_for = None, None      # готовая картинка сугроба: кромка под ним моргает 60 раз в секунду
        self.fitted = 0              # под какую ширину посчитаны пределы высоты
        self.shed = None             # снег, свалившийся при сворачивании окна: вернётся, когда развернут
        self.towers = []             # шары друг на друге: {"at": доля ширины, "balls": [[r, угол], ...]}
        self.popping = []            # [x, r, угол, сколько прошло]: лишний снежок лопается
        self.folk = snowman.load()   # снеговики (он и она) стоят, пока их не уберут или не разобьют
        self.away = None             # тот, что в руке или в полёте
        self.owner = None            # чья деталь в руке
        self.grab_what = None        # что тянем кроме снежка: "man" или деталь
        self.grab_off = QPointF()
        self.carry_at = QPointF()
        self.drops = {}              # что сейчас падает на место: ключ -> [высота, скорость]
        self.spoken = None
        self.anim = QTimer(self)
        pace.steady(self.anim)
        self.anim.timeout.connect(self.animate)
        self.stand = Stand(self, page if page is not None else parent)     # снеговик у нижнего края окна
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

    def wide(self):
        """Ширина поля. Сам виджет шире на SIDE с каждой стороны: руки снеговика у края не обрезаются."""
        return self.dock.width()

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
            near = math.exp(-((x - 30) / 44) ** 2) + math.exp(-((wide - x - 30) / 44) ** 2)
            end = smooth((min(x, wide - x) - END * self.radius()) / 16)
            limit.append(DEEP * min(1.0, bump * .8 + near * .5) * end)
        return limit

    def fit(self):
        wide = self.dock.width()
        if wide == self.fitted:
            return
        if self.fitted:                  # лежащие снежки едут вместе с краем поля (снеговик и башня и так в долях)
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
        box = QRect(at.x() - SIDE, at.y() - HEAD, self.dock.width() + 2 * SIDE, HEAD + int(self.radius()) + 4)
        if box != self.geometry():
            self.setGeometry(box)
            self.remask()
        if not self.isVisible():
            self.remask()
            self.show()
        self.stand.place()

    def surface(self, x):
        """y верха снега под x в координатах виджета."""
        if not self.heights:
            return HEAD + self.base(x)
        return HEAD + self.base(x) - self.level(min(COLS - 1, max(0, int(x / self.span()))))

    def depth(self, x):
        i = int(x // self.span())
        return self.level(i) if 0 <= i < len(self.heights) else 0.0

    def strip(self, run, span, bases=(0.0, 0.0)) -> QRect:
        """Кусок маски над соседними столбиками сугроба."""
        # с запасом во все стороны: маска режет и рисование, впритык она давала ступеньки на углах
        x, wide = run[0][0] * span, len(run) * span
        top = int(HEAD + min(bases) - max(h for _, h in run) - 9)
        return QRect(int(x) - 16, top, int(wide) + 34, int(HEAD + max(bases) + 9) - top)

    def remask(self):
        region, span = QRegion(), self.span()
        run = []                       # ровная середина идёт крупными кусками: из сотен полосок маска
        for i in range(len(self.heights)):     # выходила изрезанной, и Qt долго обрезал по ней каждый кадр
            h, x = self.level(i), i * span
            if h <= .35:
                continue
            bases = self.base(x), self.base(x + span)
            flat = max(bases) == 0
            if run and (not flat or i - run[0][0] >= 14 or i != run[-1][0] + 1):
                region += self.strip(run, span)
                run = []
            if flat:
                run.append((i, h))
            else:
                region += self.strip([(i, h)], span, bases)
        if run:
            region += self.strip(run, span)
        for x, r, _ in self.resting:
            y = HEAD + self.base(x) - r
            region += QRegion(QRect(int(x - r - 3), int(y - r - 3), int(r * 2 + 6), int(r * 2 + 8)), QRegion.Ellipse)
        for x, y, r, _ in self.tower_spots():
            region += QRegion(QRect(int(x - r - 3), int(y - r - 3), int(r * 2 + 6), int(r * 2 + 8)), QRegion.Ellipse)
        for x, r, _, age in self.popping:
            reach = int(r * 1.5 + 4 if age < SWELL else r * 3 + 24)
            region += QRect(int(x) - reach, int(HEAD + self.base(x) - r) - reach, reach * 2, reach * 2)
        for man in self.folk:
            if man.floor != "field":
                continue
            ground, high = self.ground(man), man.drop[0] if man.drop else 0
            r, tall = man.r[0], man.height()
            region += QRect(int(ground.x() - r - 34), int(ground.y() - tall - high - 38), int(r * 2 + 68),
                            int(tall + high + 48))
        for man in self.everyone():
            for part in man.parts:
                if part["on"] is None:
                    x = part["at"] * self.wide()
                    up = self.drops.get(id(part), [0])[0]
                    region += QRect(int(x - 22), int(self.surface(x) - 30 - up), 44, int(38 + up))
        pair = self.together()
        if pair and pair[0].floor == "field":
            region += self.between(pair)
        if region.isEmpty():
            region = QRegion(-4, -4, 1, 1)     # пустая маска у Qt значит «без маски»
        if region != self.masked:
            self.masked = region
            self.setMask(region.translated(SIDE, 0))

    def changed(self):
        self.remask()
        self.update()
        self.stand.place()

    # --- твёрдое поле и снеговик ------------------------------------------------------------
    def solid(self):
        if not self.isVisible():
            return None
        at = self.dock.mapTo(self.window(), QPoint(0, 0))
        return QRectF(at.x(), at.y(), self.dock.width(), self.dock.height()), self.radius()

    def everyone(self):
        return self.folk + ([self.away] if self.away is not None else [])

    def ground(self, man):
        """Точка под нижним шаром снеговика в координатах виджета."""
        r = man.r[0]
        left, right = man.reach()
        if man.floor == "bottom":                  # нижний край окна: от края до края, углы окна не задеваем
            window = self.window()
            x = self.origin().x() + man.at * self.wide()
            x = min(max(x, max(left, r) + 14), window.width() - max(right, r) - 14)
            return QPointF(x, window.height() - 3) - self.origin()
        at = self.dock.mapTo(self.parentWidget(), QPoint(0, 0)).x()
        rooms = min(SIDE, at), min(SIDE, self.parentWidget().width() - at - self.wide())    # сколько можно свеситься
        x = min(max(man.at * self.wide(), r + 8, left - rooms[0]), self.wide() - max(r + 8, right - rooms[1]))
        return QPointF(x, HEAD + self.base(x) - 2)

    def together(self):
        """(левый, правый), если двое стоят рядом: тогда они держатся за ручки. Иначе None."""
        if len(self.folk) != 2 or self.folk[0].floor != self.folk[1].floor or any(m.drop for m in self.folk):
            return None
        a, b = sorted(self.folk, key=lambda m: self.ground(m).x())
        return (a, b) if self.ground(b).x() - self.ground(a).x() <= a.r[0] + b.r[0] + 30 else None

    def holding(self, man) -> int:
        """С какой стороны он держит за руку: 1 — справа, -1 — слева, 0 — ни с кем."""
        pair = self.together()
        return 0 if not pair or man not in pair else 1 if man is pair[0] else -1

    def between(self, pair) -> QRegion:
        """Где между ними руки и сердечки."""
        a, b = (self.ground(m) for m in pair)
        top = min(a.y() - pair[0].height(), b.y() - pair[1].height())
        return QRegion(QRect(int(a.x()), int(top - 42), int(b.x() - a.x()), int(max(a.y(), b.y()) - top + 30)))

    def spots(self, tower):
        """[(x, y, r, угол)] шаров одной стопки, снизу вверх."""
        spots, x = [], tower["at"] * self.wide()
        y = HEAD + self.base(x) + 1
        for r, angle in tower["balls"]:
            y -= r
            spots.append((x, y, r, angle))
            y -= r * .72
        return spots

    def tower_spots(self):
        """Шары всех стопок."""
        return [spot for tower in self.towers for spot in self.spots(tower)]

    def man_circles(self):
        if not self.isVisible():
            return []
        return [(self.origin() + self.ground(man) + c, r, man) for man in self.folk for c, r in zip(man.centres(), man.r)]

    def man_top(self, man):
        if man not in self.folk or not self.isVisible():
            return None
        return self.origin() + self.ground(man) - QPointF(0, man.height() + 12)

    def near_miss(self, x):
        """Кто стоит внизу, перед полем: снежок, разбившийся о поле прямо над ним, — тоже «в него»."""
        if not self.isVisible():
            return
        for man in self.folk:
            if man.floor == "bottom" and abs(x - (self.origin() + self.ground(man)).x()) < man.r[0] + 16:
                return self.man_hit(man)

    def man_hit(self, man):
        self.spoken = random.choice([t for t in snowman.PHRASES if t != self.spoken])
        self.flight().say(snowman.HERS.get(self.spoken, self.spoken) if man.girl else self.spoken, man)
        man.wobble = .5
        self.stir()

    def stir(self):
        """Запустить кадры: что-то падает, пружинит, плачет или сыплет сердечками."""
        if not self.anim.isActive():
            self.anim.start(16)

    def build_man(self, tower):
        """Третий шар на месте: снеговик готов (второй — девочка), рядом появляются его вещи."""
        girl = any(not m.girl for m in self.folk)
        man = snowman.Man.build([r for r, _ in tower["balls"]], tower["at"], girl)
        self.towers.remove(tower)
        other = self.folk[0] if self.folk else None
        man.offer(self.wide(), 0 if other is None else 1 if tower["at"] > other.at else -1)     # вещи — не в его сторону
        self.folk.append(man)
        self.stand_him(man, man.at * self.wide(), "field")
        for k, part in enumerate(man.parts):
            self.drops[id(part)] = [46.0 + k * 22, 0.0]
        man.squash = .35
        self.stir()
        self.save()

    def save(self):
        snowman.save(self.everyone())

    def man_landed(self, man, x, speed, floor="field"):
        self.away = None
        self.folk.append(man)
        self.stand_him(man, x - self.origin().x(), floor)
        man.squash = min(.6, .2 + speed / 2400)
        self.save()
        self.stir()
        self.changed()

    def stand_him(self, man, x, floor):
        """Поставить на поле или на нижний край окна; x — от левого края поля. Рядом со вторым — встаёт вплотную."""
        man.floor = floor
        wide = max(1, self.wide())
        if floor == "field":
            r = man.r[0] + 8
            x = min(max(x, r), self.wide() - r)
        man.at = x / wide
        other = next((m for m in self.folk if m is not man and m.floor == floor), None)
        if other is None:
            return
        here, there = self.ground(man).x(), self.ground(other).x()
        ideal = man.r[0] + other.r[0] + 14
        if abs(here - there) >= ideal + 26:
            return
        side = 1 if here >= there else -1
        for side in (side, -side):
            man.at = (there + side * ideal) / wide
            if abs(self.ground(man).x() - there) >= ideal - 2:        # у края не хватило места — встаёт с другой стороны
                break

    def man_gone(self, man, smashed=False):
        if man is self.away:
            self.away = None
        elif man in self.folk:
            self.folk.remove(man)
        for part in man.parts:
            self.drops.pop(id(part), None)
        if smashed:                                  # второй это видел: семь секунд слёз
            for other in self.folk:
                other.cry_until = time.monotonic() + snowman.CRY
            self.stir()
        self.save()
        self.changed()

    def remove_man(self, man):
        """«Убрать» из меню: осыпается в сугроб."""
        if man not in self.folk:
            return
        ground = self.ground(man)
        for c, r in zip(man.centres(), man.r):
            self.flight().crumbs(self.origin() + ground + c, int(r), 90, 90, (1.4, 4.0))
        if man.floor == "field":
            self.add(ground.x(), 8.0, int(man.r[0] // 3) + 3)
        self.man_gone(man)

    def animate(self):
        """60 кадров, пока что-то падает, пружинит или качается; слёзам и сердечкам хватает 25."""
        gap = self.anim.interval() / 1000
        moving, now = False, time.monotonic()
        for key, drop in list(self.drops.items()):
            drop[1] += 1500 * gap
            drop[0] -= drop[1] * gap
            moving = True
            if drop[0] <= 0:
                del self.drops[key]
        for man in self.folk:
            if man.drop:
                man.drop[1] += 1500 * gap
                man.drop[0] -= man.drop[1] * gap
                moving = True
                if man.drop[0] <= 0:
                    man.squash = min(.6, .2 + man.drop[1] / 2400)
                    man.drop = None
            if man.squash or man.wobble:
                moving = True
                man.squash = max(0.0, man.squash - gap * 1.6)
                man.wobble = max(0.0, man.wobble - gap)
        for pop in self.popping:
            if pop[3] < SWELL <= pop[3] + gap:
                self.burst(*pop[:2])
            pop[3] += gap
            moving = True
        self.popping = [pop for pop in self.popping if pop[3] < GONE]
        soft = self.together() is not None or any(now < m.cry_until for m in self.folk)
        crying_over = self.anim.interval() > 16 and not soft
        if moving or crying_over:
            self.changed()
        else:
            self.update()
            self.stand.update()
        if not (moving or soft):
            self.anim.stop()
        else:
            self.anim.setInterval(16 if moving else 40)

    def heal(self, gap) -> bool:
        """Голые места снова затягивает снегом: сугроб лежит по всей длине, а не клочьями."""
        share, grew = min(1.0, gap * .35), False
        first = int(200 / self.span()) if getattr(self.page, "net_down", False) else 0
        for i in range(first, len(self.heights)):
            want = self.limit[i] * CRUST - self.heights[i]
            if want > .3:
                self.heights[i] += want * share
                grew = True
        return grew

    def add(self, x, amount, spread=4):
        mid = int(x // self.span())
        for i in range(mid - spread, mid + spread + 1):
            if 0 <= i < len(self.heights):
                share = 1 - abs(i - mid) / (spread + 1)
                self.due[i] = max(0.0, min(self.limit[i] - self.heights[i], self.due[i] + amount * share))

    def catch(self, sky, x, before, after, size) -> bool:
        """Хлопья из Snowfall: долетел до поля — остаётся в сугробе, а не летит поверх текста."""
        if not self.isVisible() or not self.heights:
            return False
        at = self.mapTo(sky.window(), QPoint(SIDE, 0)) - sky.mapTo(sky.window(), QPoint(0, 0))
        lx = x - at.x()
        if not 4 < lx < self.wide() - 4:
            return False
        top = at.y() + self.surface(lx)
        if before <= top <= after:
            self.add(lx, size * .12, 2)
            return True
        return False

    def flow(self, gap) -> bool:
        """Долить в сугроб часть того, что выпало: плавно, за секунду-полторы."""
        share, moved = min(1.0, gap * 1.8), False
        for i, rest in enumerate(self.due):
            if rest > 0:
                take = rest if rest < .02 else max(.012, rest * share)
                self.heights[i] = min(self.limit[i], self.heights[i] + take)
                self.due[i], moved = max(0.0, rest - take), True
        if moved and getattr(self.page, "net_down", False):       # в левой части кромки надпись «нет сети»
            for i in range(min(len(self.heights), int(200 / self.span()))):
                self.heights[i], self.due[i] = min(self.heights[i], 1.0), 0.0
        return moved

    def tick(self):
        self.place()
        if self.shed is not None:
            return self.settle()
        if not self.isVisible():
            self.clock.setInterval(400)
            if self.ball and not active():
                self.ball = None
            return
        now = time.monotonic()
        gap, self.flowed = min(.1, now - self.flowed), now
        moving = not self.window().isMinimized() and self.flow(gap)
        if not self.window().isMinimized() and self.heal(gap):
            self.remask()
            self.update()
        self.clock.setInterval(33 if moving else 100)
        if moving:
            self.remask()
            self.update()
        for man in self.folk:                       # изредка моргают
            if now > man.blink_at:
                if now > man.blink_at + .14:
                    man.blink_at = now + random.uniform(2.5, 6)
                self.update()
                self.stand.update()
        if not self.anim.isActive() and self.together() is not None:
            self.changed()
            self.stir()
        if now - self.grown < .5 or self.window().isMinimized():
            return
        self.grown = now
        for _ in range(3):
            self.add(random.uniform(8, self.wide() - 8), random.uniform(.4, 1.1), random.randint(3, 7))

    # --- окно свернули ------------------------------------------------------------------
    def slide_off(self):
        """Сугроб срывается с поля и падает: сначала у краёв, потом к середине. Шары и снеговик остаются."""
        flight, origin, wide = self.flight(), self.origin(), self.wide()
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
                                        max(1.8, h * random.uniform(.35, .65)), -delay, random.uniform(.8, 1.1),
                                        "over"])          # эти сыплются за край, поверх поля
            x += 6
        self.shed = {"heights": self.heights, "since": time.monotonic(), "back": None}
        self.heights, self.due, self.ball = [0.0] * COLS, [0.0] * COLS, None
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
            self.shed = None
            self.clock.setInterval(100)
        self.changed()

    # --- рисование -------------------------------------------------------------------
    def outline(self):
        """Куски сугроба: (точки верха, точки низа). Снег лежит по нормали к кромке поля, поэтому на
        скруглениях не свисает наружу, а края сходят в тонкий клин."""
        wide, r, span = self.wide(), self.radius(), self.span()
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
            d = min(x, wide - x)             # от ближнего края: при растягивании комки не переливаются
            h *= 1 + .15 * math.sin(d / 13) + .09 * math.sin(d / 5.3 + 2)
            k = min(1.0, max(0.0, min(x - start, stop - x)) / 14)
            h *= math.sqrt(1 - (1 - k) ** 2)                 # конец круглый, а не клином
            y = self.base(x)
            h *= smooth(((r - y) / r - .3) / .55)            # на крутом боку снег не держится: иначе торчит остриё
            if h > .2:
                cx = r if x < r else wide - r if x > wide - r else x
                nx, ny = (x - cx) / r, (y - r) / r           # наружу от кромки
                sink = min(h * .6, 2.0 + 2.8 * max(0.0, math.sin(d / 17 + .6)) ** 2 + .7 * math.sin(d / 6.5))
                tops.append(QPointF(min(max(x + nx * h, 1.5), wide - 1.5), HEAD + y + ny * h))
                bottoms.append(QPointF(x - nx * sink, HEAD + y - ny * sink))
            elif tops:
                pieces.append((tops, bottoms))
                tops, bottoms = [], []
            x += 2.5
        if tops:
            pieces.append((tops, bottoms))
        return pieces

    def paint_cap(self, p, tops, bottoms):
        """Шапка снега с объёмом: холодный низ двумя слоями и комки. Только заливки многоугольников:
        обрезка по контуру и толстые перья стоили десятки миллисекунд на кадр, и окно тянулось рывками."""
        dark = night()

        def band(share):          # полоса от низа вверх на эту долю толщины
            upper = [low + (top - low) * share for top, low in zip(tops, bottoms)]
            return QPolygonF(bottoms + upper[::-1])

        p.setPen(Qt.NoPen)
        p.setBrush(QColor(249, 251, 255) if dark else QColor(232, 240, 253))
        p.drawPolygon(band(1.0))
        p.setBrush(QColor(128, 156, 214, 60))
        p.drawPolygon(band(.46))
        p.setBrush(QColor(128, 156, 214, 80))
        p.drawPolygon(band(.22))
        for j in range(6, len(tops) - 6, 11):                    # комки: тень и блик между буграми
            top, low = tops[j], bottoms[j]
            thick = math.hypot(top.x() - low.x(), top.y() - low.y())
            inside = self.radius() + 6 < top.x() < self.wide() - self.radius() - 18     # комок не выглядывает за край
            if thick > 6 and inside:
                p.setBrush(QColor(176, 198, 240, 75))
                p.drawEllipse(low + (top - low) * .45, 8.0, thick * .2)
                p.setBrush(QColor(255, 255, 255, 235))
                p.drawEllipse(low + (top - low) * .66 + QPointF(7, 0), 6.0, thick * .18)
        line = QPen(QColor(214, 228, 255, 110) if dark else QColor(155, 182, 220), 1)
        line.setCosmetic(True)
        p.setPen(line)
        p.setBrush(Qt.NoBrush)
        p.drawPolyline(QPolygonF(tops))

    def cap(self) -> QPixmap:
        """Картинка сугроба; заново рисуется, только когда поменялись форма, ширина или тема."""
        ratio = self.devicePixelRatioF()
        want = (self.wide(), self.radius(), night(), ratio,
                tuple(int(min(h, top) * 4) for h, top in zip(self.heights, self.limit)))
        if want != self.baked_for:
            size = self.wide() + 2 * SIDE, RISE + int(self.radius()) + 8
            pix = QPixmap(math.ceil(size[0] * ratio), math.ceil(size[1] * ratio))
            pix.setDevicePixelRatio(ratio)
            pix.fill(Qt.transparent)
            q = QPainter(pix)
            q.setRenderHint(QPainter.Antialiasing)
            q.translate(SIDE, RISE - HEAD)
            for tops, bottoms in self.outline():
                if len(tops) >= 3:
                    self.paint_cap(q, tops, bottoms)
            q.end()
            self.baked, self.baked_for = pix, want
        return self.baked

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.translate(SIDE, 0)
        p.drawPixmap(QPointF(-SIDE, HEAD - RISE), self.cap())
        for x, r, angle in self.resting:
            y = HEAD + self.base(x) - r + 1
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 40))
            p.drawEllipse(QPointF(x, y + r), r * .9, 2.5)
            draw_ball(p, x, y, r, angle)
        for x, y, r, angle in self.tower_spots():
            draw_ball(p, x, y, r, angle)
        for x, r, angle, age in self.popping:
            draw_pop(p, x, HEAD + self.base(x) - r + 1, r, angle, age)
        for man in self.everyone():
            for part in man.parts:
                if part["on"] is None:
                    x = part["at"] * self.wide()
                    snowman.loose(p, part["kind"], x, self.surface(x) - self.drops.get(id(part), [0])[0], man.r[2])
        self.paint_folk(p, "field")

    def paint_folk(self, p, floor):
        """Снеговики на поле или внизу, их сцепленные руки и сердечки; координаты — как у сугроба."""
        now = time.monotonic()
        pair = self.together()
        pair = pair if pair and pair[0].floor == floor else None
        for man in self.folk:
            if man.floor != floor:
                continue
            ground = self.ground(man)
            high = man.drop[0] if man.drop else 0
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 45))
            p.drawEllipse(QPointF(ground.x(), ground.y() + 1), man.r[0] * .95, 3.0)
            crying = now < man.cry_until
            sway = math.sin(man.wobble * 30) * man.wobble * .14 + (math.sin(now * 17) * .018 if crying else 0)
            spring = 1 - math.sin(man.squash * 14) * man.squash * .28
            snowman.draw(p, man, ground - QPointF(0, high), night(), blink=man.blink_at < now < man.blink_at + .14,
                         tilt=sway, squash=spring, hide=0 if pair is None else self.holding(man),
                         crying=crying, now=now)
        if pair is None:
            return
        feet = [self.ground(m) for m in pair]
        snowman.hands(p, list(zip(pair, feet)))
        snowman.hearts(p, (feet[0].x() + feet[1].x()) / 2,
                       min(f.y() - m.height() for m, f in zip(pair, feet)) + 4, now)

    def hideEvent(self, event):
        if self.ball is not None:          # ушли со страницы со снежком в руке
            self.ball, self.trail = None, []
            self.flight().drop()
        if self.grab_what is not None:
            self.put_back()
        if self.away is not None:          # летел, а страницу сменили: снеговик не пропадает
            self.folk.append(self.away)
            self.away = None
            self.flight().man = None
        self.stand.hide()
        super().hideEvent(event)

    # --- мышь -------------------------------------------------------------------------
    def flight(self) -> Flight:
        layer = Flight.of(self.window())
        layer.world = self
        return layer

    def origin(self) -> QPointF:
        """Левый верхний угол сугроба (x = левый край поля) в координатах окна."""
        return QPointF(self.mapTo(self.window(), QPoint(SIDE, 0)))

    def local(self, event) -> QPointF:
        return event.position() - QPointF(SIDE, 0)

    def resting_at(self, point):
        for index, (x, r, _) in enumerate(self.resting):
            if math.hypot(point.x() - x, point.y() - (HEAD + self.base(x) - r)) <= r + 4:
                return index
        return None

    def man_part(self, point):
        """(снеговик, что) под точкой: что — деталь (лежащая или воткнутая) или "man". Мимо всех — None."""
        for man in self.folk:
            for part in man.parts:
                if part["on"] is None:
                    x = part["at"] * self.wide()
                    if abs(point.x() - x) <= 16 and -28 <= point.y() - self.surface(x) <= 6:
                        return man, part
        for man in reversed(self.folk):
            local = point - self.ground(man)
            part = man.part_at(local, self.holding(man))
            if part is not None:
                return man, part
            if man.ball_at(local) is not None:
                return man, "man"
        return None

    def tower_at_point(self, point):
        for tower in self.towers:
            if any(math.hypot(point.x() - x, point.y() - y) <= r + 4 for x, y, r, _ in self.spots(tower)):
                return tower
        return None

    def contextMenuEvent(self, event):
        what = self.man_part(QPointF(event.pos()) - QPointF(SIDE, 0))
        if what is None:
            return event.ignore()
        self.man_menu(event.globalPos(), what[0])

    def man_menu(self, at, man):
        menu = round_menu(QMenu(self))
        menu.addAction("Убрать подружку" if man.girl else "Убрать снеговика", lambda: self.remove_man(man))
        menu.popup(at)

    def mousePressEvent(self, event):
        point = self.local(event)
        if event.button() != Qt.LeftButton:
            return event.ignore()
        what = self.man_part(point)
        if what is not None:
            self.grab_man(what, event.scenePosition())
            return event.accept()
        index = self.resting_at(point)
        tower = self.tower_at_point(point)
        if tower is not None:                        # из стопки берётся только верхний
            x = tower["at"] * self.wide()
            r, angle = tower["balls"].pop()
            if len(tower["balls"]) == 1:
                self.resting.append([x, *tower["balls"][0]])
                self.towers.remove(tower)
            self.ball = [r, angle, False]
        elif index is not None:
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

    # --- снеговик и его детали в руке --------------------------------------------------
    def grab_man(self, found, scene):
        man, what = found
        point = scene - self.origin()
        self.owner = man
        if what == "man":
            self.grab_what, self.away = "man", man
            self.grab_off = self.ground(man) - point
            man.drop = None
            self.folk.remove(man)
        else:
            self.grab_what = what
            self.grab_home = dict(what)
            man.parts.remove(what)
        self.carry_at = scene + (self.grab_off if what == "man" else QPointF())
        self.trail = [(time.monotonic(), scene)]
        self.setCursor(Qt.ClosedHandCursor)
        self.stand.setCursor(Qt.ClosedHandCursor)
        self.drag_man(scene)
        self.changed()

    def keep_out(self, was, goal, r):
        """Ведём круг из was в goal, обтекая поле ввода: внутрь и сквозь него не попасть."""
        solid = self.solid()
        if not solid:
            return goal
        steps = max(1, int(math.hypot(goal.x() - was.x(), goal.y() - was.y()) / max(4.0, r)) + 1)
        x, y = was.x(), was.y()
        dx, dy = (goal.x() - x) / steps, (goal.y() - y) / steps
        for _ in range(steps):                  # равными шагами: упёрся — скользит вдоль, не перепрыгивает
            x, y = x + dx, y + dy
            hit = push_out(*solid, x, y, r)
            if hit:
                x, y = hit[0], hit[1]
        return QPointF(x, y)

    def drag_man(self, scene):
        now = time.monotonic()
        self.trail.append((now, scene))
        self.trail = [s for s in self.trail if now - s[0] < .11]
        window, flight = self.window(), self.flight()
        if self.grab_what == "man":
            man = self.away
            r, tall = man.r[0], man.height()
            goal = scene + self.grab_off
            self.carry_at = QPointF(min(max(goal.x(), r), window.width() - r), min(max(goal.y(), tall), window.height() - 3))
            tilt = max(-.3, min(.3, self.velocity()[0] / 3000))
            at, dark = QPointF(self.carry_at), night()
            area = QRect(int(at.x() - tall), int(at.y() - tall - 30), int(tall * 2), int(tall + 70))
            flight.carry(area, lambda p: snowman.draw(p, man, at, dark, tilt=tilt, now=time.monotonic(),
                                                      crying=time.monotonic() < man.cry_until))
        else:
            part = self.grab_what
            self.carry_at = QPointF(min(max(scene.x(), 5), window.width() - 5), min(max(scene.y(), 5), window.height() - 5))
            at, head = QPointF(self.carry_at), self.owner.r[2]
            area = QRect(int(at.x() - 40), int(at.y() - 40), 80, 80)

            def paint(p):
                if part["kind"] == "bucket":
                    snowman.bucket(p, at + QPointF(0, head * .5), head, 0.0)
                elif part["kind"] == "muffs":
                    snowman.muffs(p, at + QPointF(0, head * .3), head, 0.0)
                elif part["kind"] == "carrot":
                    snowman.carrot(p, at - QPointF(snowman.CARROT / 2, 0), part["angle"] if part["on"] is not None else 0.0)
                else:
                    snowman.stick(p, at - QPointF(snowman.STICK / 2, 0), 0.0)
            flight.carry(area, paint)

    def put_back(self):
        """Ушли со страницы, не отпустив: всё возвращается, как стояло."""
        if self.grab_what == "man":
            self.folk.append(self.away)
            self.away = None
        elif self.grab_what is not None:
            self.owner.parts.append(self.grab_home)
        self.grab_what, self.trail = None, []
        self.flight().drop()

    def drop_man(self, event):
        what, vx, vy = self.grab_what, *self.velocity()
        flight = self.flight()
        self.grab_what, self.trail = None, []
        self.setCursor(Qt.OpenHandCursor)
        self.stand.setCursor(Qt.OpenHandCursor)
        flight.drop()
        at = self.carry_at - self.origin()
        if what == "man":
            man = self.away
            if math.hypot(vx, vy) > HURL:                # швырнули: летит и может разбиться
                flight.fling(man, self.carry_at, vx, vy)
                self.changed()
                return
            solid = self.solid()                         # отпустили ниже верха поля — встаёт на низ окна
            low = solid is not None and self.carry_at.y() > solid[0].top() + 24
            ground = self.window().height() - 3 if low else solid[0].top() if solid else self.carry_at.y()
            if ground - self.carry_at.y() > 40:          # высоко: падает у всех на виду и не разбивается
                flight.fling(man, self.carry_at, vx * .3, max(0.0, vy * .3), thrown=False)
                self.changed()
                return
            self.away = None
            self.folk.append(man)
            self.stand_him(man, at.x(), "bottom" if low else "field")
            above = self.ground(man).y() - at.y()
            if above > 1:
                man.drop = [above, 0.0]
            else:
                man.squash = .2
        else:
            # деталь достаётся тому, на ком отпустили; мимо обоих — ложится на поле у своего
            near = sorted(self.folk, key=lambda m: abs(self.ground(m).x() - at.x()))
            if not any(man.attach(what, at - self.ground(man)) and (man.parts.append(what) or True) for man in near):
                x = min(max(at.x(), 24), self.wide() - 24)
                what.update(on=None, at=x / self.wide(), angle=0.0)
                above = min(self.surface(x) - at.y(), HEAD - 40)      # выше сугроб не рисует: падает отсюда
                if above > 1:
                    self.drops[id(what)] = [above, 0.0]
                self.owner.parts.append(what)
        self.stir()
        self.save()
        self.changed()

    def mouseMoveEvent(self, event):
        if self.grab_what is not None:
            return self.drag_man(event.scenePosition())
        if self.ball is not None:
            self.drag(event.scenePosition())
            return
        point = self.local(event)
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
                self.due[i] = 0.0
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
        snap = self.stack_spot(local, r)
        rolling = snap is None and 6 < x < self.wide() - 6 and -(r + TOUCH) < local.y() - self.surface(x) < 26
        dx = scene.x() - previous.x()
        angle += dx / max(5, r)
        if rolling:
            for man in self.folk:                     # сквозь снеговика не катится
                if man.floor != "field":
                    continue
                edge, mid_x = man.r[0] + r - 2, self.ground(man).x()
                if abs(x - mid_x) < edge:
                    x = mid_x - edge if previous.x() - self.origin().x() < mid_x else mid_x + edge
            eaten = 0.0
            reach = max(1, int(r * .8 // self.span()))
            mid = int(x // self.span())
            for i in range(mid - reach, mid + reach + 1):
                if 0 <= i < len(self.heights) and self.heights[i] > 1.0:
                    take = (self.heights[i] - 1.0) * .85
                    self.heights[i] -= take
                    self.due[i] = 0.0
                    eaten += take * self.span()
            r = min(BALL_MAX, math.sqrt(r * r + eaten * .05 + min(40.0, abs(dx)) * .12))
            at = self.origin() + QPointF(x, HEAD + self.base(x) - r + 1)
            if eaten > 20:
                self.flight().crumbs(at + QPointF(0, r - 3), 1, 40, 45)
        else:
            window, flight = self.window(), self.flight()
            goal = QPointF(min(max(scene.x(), r), window.width() - r), min(max(scene.y(), r), window.height() - r))
            if snap is not None:
                goal = self.origin() + snap                # примагнитился: отпусти, и встанет сверху
            was = flight.held[0] if flight.held else self.origin() + QPointF(x, HEAD + self.base(x) - r)
            at = self.keep_out(was, goal, r)
        self.ball = [r, angle, rolling]
        self.flight().hold(at, r, angle)
        self.changed()

    def stack_target(self, point, r):
        """(куда встанет шар, на что): на лежащий шар (его номер) или на стопку. None — ставить некуда."""
        if len(self.everyone()) >= 2:
            return None                              # их двое, третьего не бывает
        tops = []
        if len(self.everyone()) + len(self.towers) < 2:          # новая стопка: всего их не больше, чем снеговиков
            tops = [(x, HEAD + self.base(x) - br + 1, br, i) for i, (x, br, _) in enumerate(self.resting)]
        tops += [(*self.spots(t)[-1][:3], t) for t in self.towers if len(t["balls"]) < 3]
        found = []
        for x, y, br, on in tops:
            spot = QPointF(x, y - br * .72 - r)
            # магнит только вплотную: почти касается сверху или уже наехал
            if abs(point.x() - x) <= br * .75 and y - br - r - TOUCH <= point.y() <= spot.y() + br * .35:
                found.append((abs(point.x() - x), len(found), spot, on))
        return min(found)[2:] if found else None

    def stack_spot(self, point, r):
        """Куда встанет шар, если отпустить его здесь (на другом шаре), или None."""
        target = self.stack_target(point, r)
        return target[0] if target else None

    def put_on(self, on, r, angle):
        """Поставить шар на другой: собираем стопку, на третьем — снеговик."""
        if isinstance(on, int):
            x, br, ba = self.resting.pop(on)
            on = {"at": x / self.wide(), "balls": [[br, ba]]}
            self.towers.append(on)
        on["balls"].append([r, angle])
        if len(on["balls"]) >= 3:
            self.build_man(on)

    def caught(self, x, y, r, angle) -> bool:
        """Падающий шар (x, y в окне) попал на верхушку другого: остаётся на нём."""
        if r < 7.5 or not self.isVisible():
            return False
        point = QPointF(x, y) - self.origin()
        target = self.stack_target(point, r)
        if target is None:
            return False
        self.put_on(target[1], r, angle)
        self.changed()
        return True

    def velocity(self):
        now = time.monotonic()
        if len(self.trail) < 2 or now - self.trail[-1][0] > .08:
            return 0.0, 0.0
        (t0, a), (t1, b) = self.trail[0], self.trail[-1]
        span = max(.016, t1 - t0)
        return (b.x() - a.x()) / span, (b.y() - a.y()) / span

    def mouseReleaseEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        if self.grab_what is not None:
            return self.drop_man(event)
        if self.ball is None:
            return
        r, angle, rolling = self.ball
        vx, vy = self.velocity()
        self.ball, self.trail = None, []
        self.setCursor(Qt.OpenHandCursor)
        flight = self.flight()
        at = QPointF(flight.held[0]) if flight.held else event.scenePosition()
        fast = math.hypot(vx, vy) > THROW
        local = at - self.origin()
        target = self.stack_target(self.local(event), r)
        if target is not None and r >= 7.5 and math.hypot(vx, vy) < THROW * 1.6:
            flight.drop()
            self.put_on(target[1], r, angle)
        elif r < 7.5 and not (fast and abs(vy) > abs(vx) * .5):      # комочек не успел скататься
            flight.drop()
            self.add(local.x(), 3.0)
        elif fast and not (rolling and vy > -180):                 # просто катал по полю — не бросок
            flight.throw(at, vx * 1.15, vy * 1.15, r, angle)
        elif rolling:
            flight.drop()
            self.rest(local.x(), r, angle)
        else:
            flight.throw(at, vx * .5, vy * .5, r, angle)
        self.changed()

    def dusted(self, x, r):
        """Разбился о поле: снег возвращается в сугроб."""
        self.add(x - self.origin().x(), r * .5, int(r // 2) + 2)
        self.changed()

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
        x = min(max(x, r + 10), self.wide() - r - 10)
        for man in self.folk:                             # на месте снеговика не ложится: рядом
            if man.floor != "field":
                continue
            edge, mid = man.r[0] + r + 2, self.ground(man).x()
            if abs(x - mid) < edge:
                x = mid - edge if (x < mid and mid - edge > r + 10) or mid + edge > self.wide() - r - 10 else mid + edge
        self.resting.append([x, r, angle])
        while len(self.resting) > LYING:        # лишний, самый старый, лопается
            self.popping.append([*self.resting.pop(0), 0.0])
            self.stir()
        self.changed()

    def burst(self, x, r):
        """Миг хлопка: крошки разлетаются, снег возвращается в сугроб."""
        at = self.origin() + QPointF(x, HEAD + self.base(x) - r)
        self.flight().crumbs(at, int(14 + r), 170, 200, (1.2, 3.6))
        self.add(x, r * .5, int(r // 2) + 2)
