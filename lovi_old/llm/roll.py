"""Плавная прокрутка переписки колёсиком: лента доезжает до цели и мягко останавливается.

Обычная прокрутка Qt прыгает ступеньками по щелчку колеса и встаёт как вкопанная. Здесь щелчки
двигают цель, а лента каждый кадр проходит долю оставшегося пути — по времени, а не по кадрам,
поэтому на слабой и быстрой машине ощущается одинаково."""
import math
import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QScrollArea

NOTCH = 110     # пикселей на один щелчок колеса
TAU = .11       # секунды: чем больше, тем длиннее докат


class SmoothScroll(QScrollArea):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.spot = self.target = 0.0
        self.mine = None            # что поставили сами: другое значение — прокрутку перехватили
        self.then = 0.0
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.setInterval(6)   # ~166 шагов в секунду: на экране 144 Гц каждый кадр новый
        self.clock.timeout.connect(self.step)

    def rising(self):
        """Едем вверх: лента не должна в это время сама прыгать к концу."""
        return self.clock.isActive() and self.target < self.spot

    def wheelEvent(self, event):
        bar = self.verticalScrollBar()
        turn = event.angleDelta().y()
        # тачпад присылает пиксели и сам плавен; с Ctrl и без хода крутить нечего
        if not event.pixelDelta().isNull() or not turn or event.modifiers() & Qt.ControlModifier \
                or bar.maximum() <= bar.minimum():
            self.clock.stop()
            return super().wheelEvent(event)
        event.accept()
        move = -turn / 120 * NOTCH
        if not self.clock.isActive() or bar.value() != self.mine:
            self.spot = self.target = float(bar.value())
            self.mine = bar.value()
            self.then = time.perf_counter()
        elif (self.target - self.spot) * move < 0:  # крутанули обратно — старый разгон не тянем
            self.target = self.spot
        self.target = min(max(self.target + move, bar.minimum()), bar.maximum())
        self.clock.start()
        self.step(1 / 120)

    def step(self, passed=None):
        bar = self.verticalScrollBar()
        if bar.value() != self.mine:
            return self.clock.stop()
        now = time.perf_counter()
        passed = min(.05, now - self.then) if passed is None else passed
        self.then = now
        self.target = min(max(self.target, bar.minimum()), bar.maximum())
        self.spot += (self.target - self.spot) * (1 - math.exp(-passed / TAU))
        if abs(self.target - self.spot) < .6:
            self.spot = self.target
            self.clock.stop()
        self.mine = round(self.spot)
        bar.setValue(self.mine)
