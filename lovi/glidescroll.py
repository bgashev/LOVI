"""Прокрутка с весом: колесо разгоняет страницу, а отпустил — она докатывается и мягко встаёт.

Страница привязана к цели пружиной без колебаний: скорость не меняется рывком ни в начале, ни в конце. Крутишь быстро —
щелчки набирают ход и уносят дальше, крутишь по одному — страница идёт ровно на свой шаг."""
import math
import time

from PySide6.QtCore import QEasingCurve, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from .llm.roll import SmoothScroll
from .widgets import animate, reduced_motion

STIFF = 9.5                   # чем меньше, тем длиннее докат
QUICK, MOST = .11, 2.6        # щелчки чаще этого (с) набирают ход; во сколько раз самое большее


class Veil(QWidget):
    """Снимок того, что было на экране: тает, пока под ним подъезжает новое место."""

    def __init__(self, area):
        self.shot, self.t = area.grab(), 1.0
        super().__init__(area)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(area.rect())
        self.show()
        self.raise_()

    def melt(self):
        animate(self, 1.0, 0.0, 240, self.step, QEasingCurve.OutQuad, self.deleteLater)

    def step(self, t):
        self.t = t
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(self.t)
        p.drawPixmap(0, 0, self.shot)
        p.end()


class GlideScroll(SmoothScroll):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.pace, self.rush, self.ticked, self.touched = 0.0, 1.0, 0.0, 0.0

    def wheelEvent(self, event):
        self.touched = now = time.perf_counter()
        bar, turn = self.verticalScrollBar(), event.angleDelta().y()
        if reduced_motion() or not event.pixelDelta().isNull() or not turn or event.modifiers() & Qt.ControlModifier or bar.maximum() <= bar.minimum():
            self.clock.stop()
            return super(SmoothScroll, self).wheelEvent(event)
        event.accept()
        self.rush = min(MOST, self.rush + .22) if now - self.ticked < QUICK else 1.0
        self.ticked = now
        self.push(-turn / 120 * max(84, min(150, self.viewport().height() * .14)) * self.rush)

    def push(self, way):
        self.take()
        if (self.target - self.spot) * way < 0:               # крутанули обратно: старый ход не тянем
            self.target, self.pace, self.rush = self.spot, self.pace * .25, 1.0
        self.go(self.target + way)

    def take(self):
        """Если страницу двигали мимо нас (ползунком, клавишами), начинаем с того места, где она стоит."""
        value = self.verticalScrollBar().value()
        if not self.clock.isActive() or value != self.mine:
            self.spot = self.target = float(value)
            self.mine, self.pace, self.then = value, 0.0, time.perf_counter()

    def go(self, goal):
        """Плавно приехать к этому месту."""
        self.take()
        bar = self.verticalScrollBar()
        self.target = float(min(max(goal, bar.minimum()), bar.maximum()))
        if reduced_motion():
            return bar.setValue(round(self.target))
        if abs(self.target - self.spot) > .5:
            self.clock.start()

    def leap(self, goal):
        """Далёкое место: не пролетать все страницы (каждая рисуется), а растворить нынешний вид и доехать последний экран."""
        self.take()
        bar, high = self.verticalScrollBar(), self.viewport().height()
        goal = min(max(goal, bar.minimum()), bar.maximum())
        way = goal - self.spot
        if abs(way) <= 1.8 * high or reduced_motion() or not self.isVisible():
            return self.go(goal)
        veil = Veil(self.viewport())
        near = goal - math.copysign(.45 * high, way)
        bar.setValue(round(near))
        self.take()
        self.pace = 0.0
        self.go(goal)
        veil.melt()

    def busy(self):
        return self.clock.isActive()

    def mine_now(self):
        """Человек сам листает: подвозить страницу за музыкой пока не надо."""
        return time.perf_counter() - self.touched < 3.5 or self.verticalScrollBar().isSliderDown()

    def step(self, passed=None):
        bar = self.verticalScrollBar()
        if bar.value() != self.mine:
            return self.clock.stop()
        now = time.perf_counter()
        passed = min(.05, now - self.then) if passed is None else passed
        self.then = now
        self.target = min(max(self.target, bar.minimum()), bar.maximum())
        off, fall = self.spot - self.target, math.exp(-STIFF * passed)
        lean = (self.pace + STIFF * off) * passed
        self.pace = (self.pace - STIFF * lean) * fall
        self.spot = self.target + (off + lean) * fall
        if abs(self.spot - self.target) < .5 and abs(self.pace) < 14:
            self.spot, self.pace = self.target, 0.0
            self.clock.stop()
        self.mine = round(self.spot)
        bar.setValue(self.mine)
