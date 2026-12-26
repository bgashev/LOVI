"""Прокрутка с весом для всей программы: крутишь — список набирает ход, отпустил — докатывается и мягко встаёт.

Coast ведёт любое число к цели пружиной без колебаний. hold() вешает его на обычный список или страницу Qt: это
делает сканер подсказок (tips.py), когда мышь впервые над ними побывала. Свои рисованные списки зовут Coast сами."""
import math
import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtWidgets import QAbstractItemView, QAbstractScrollArea, QPlainTextEdit

from .widgets import reduced_motion

STIFF = 9.5                   # чем меньше, тем длиннее докат
QUICK, MOST = .11, 2.6        # щелчки чаще этого (с) набирают ход; во сколько раз самое большее


class Coast(QObject):
    """read() — где сейчас, write(v) — поставить, room() — (от, до)."""

    def __init__(self, parent, read, write, room):
        super().__init__(parent)
        self.read, self.write, self.room = read, write, room
        self.spot = self.target = self.pace = self.ticked = self.then = 0.0
        self.rush, self.mine = 1.0, None
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(6)
        self.clock.timeout.connect(self.step)

    def wheel(self, event, notch=96, turn=None):
        """True — событие взяли себе. Тачпад плавен сам: ставим ровно за пальцем. На краю отдаём дальше."""
        turn = event.angleDelta().y() if turn is None else turn
        low, high = self.room()
        if not turn or high <= low or event.modifiers() & Qt.ControlModifier:
            return False
        if not self.clock.isActive() and (self.read() <= low + .5 if turn > 0 else self.read() >= high - .5):
            return False
        exact = event.pixelDelta().y() if not event.pixelDelta().isNull() else 0
        if exact or reduced_motion():
            self.clock.stop()
            self.write(min(high, max(low, self.read() - (exact or turn / 120 * notch))))
        else:
            now = time.perf_counter()
            self.rush = min(MOST, self.rush + .22) if now - self.ticked < QUICK else 1.0
            self.ticked = now
            self.push(-turn / 120 * notch * self.rush)
        event.accept()
        return True

    def push(self, way):
        value = self.read()
        if not self.clock.isActive() or self.mine is None or abs(value - self.mine) > .01:   # двигали мимо нас: начинаем с того, что видно
            self.spot = self.target = float(value)
            self.mine, self.pace, self.then = value, 0.0, time.perf_counter()
        if (self.target - self.spot) * way < 0:         # крутанули обратно: старый ход не тянем
            self.target, self.pace, self.rush = self.spot, self.pace * .25, 1.0
        low, high = self.room()
        self.target = min(max(self.target + way, low), high)
        self.clock.start()

    def step(self, passed=None):
        if abs(self.read() - self.mine) > .01:
            return self.clock.stop()
        now = time.perf_counter()
        passed = min(.05, now - self.then) if passed is None else passed
        self.then = now
        low, high = self.room()
        self.target = min(max(self.target, low), max(low, high))
        off, fall = self.spot - self.target, math.exp(-STIFF * passed)
        lean = (self.pace + STIFF * off) * passed
        self.pace = (self.pace - STIFF * lean) * fall
        self.spot = self.target + (off + lean) * fall
        if abs(self.spot - self.target) < .5 and abs(self.pace) < 14:
            self.spot, self.pace = self.target, 0.0
            self.clock.stop()
        self.write(self.spot)
        self.mine = self.read()


def for_bar(parent, bar):
    return Coast(parent, bar.value, lambda v: bar.setValue(round(v)), lambda: (bar.minimum(), bar.maximum()))


class Hold(QObject):
    """Колесо над обычным списком Qt."""

    def __init__(self, area):
        super().__init__(area)
        self.area = area
        self.down, self.side = for_bar(self, area.verticalScrollBar()), for_bar(self, area.horizontalScrollBar())
        area.viewport().installEventFilter(self)

    def eventFilter(self, _, event):
        if event.type() != QEvent.Wheel or not self.area.isEnabled():
            return False
        tall = self.area.verticalScrollBar()
        if tall.maximum() > tall.minimum():
            return self.down.wheel(event, max(84, min(150, self.area.viewport().height() * .14)))
        return self.side.wheel(event, 96) if self.area.horizontalScrollBarPolicy() != Qt.ScrollBarAlwaysOff else False


def hold(area):
    """Повесить вес на список, если колесо у него обычное. Второй раз ничего не делает."""
    if getattr(area, "coast_", None) is not None:
        return
    area.coast_ = False
    if isinstance(area, QPlainTextEdit) or any("wheelEvent" in k.__dict__ for k in type(area).__mro__ if k.__module__.startswith("lovi")):
        return                                  # своё колесо или прокрутка целыми строками
    if isinstance(area, QAbstractItemView):
        area.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
    area.coast_ = Hold(area)


def under(widget):
    """Все списки под мышью, от внутреннего к внешнему."""
    while widget is not None:
        parent = widget.parentWidget()
        if isinstance(parent, QAbstractScrollArea) and parent.viewport() is widget:
            hold(parent)
        widget = parent
