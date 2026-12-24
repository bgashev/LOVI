"""Шапка окна без рывков: кто появляется, тому соседи уступают место; кто уходит, тот
сначала тает, а соседи смыкаются следом.

Элементы с отступом (gap) стоят в ряд справа налево в порядке добавления. Без отступа —
стоят где стояли и только проявляются."""
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect

from .widgets import reduced_motion

SECONDS = .34     # появиться или уйти
SLIDE = .4        # на какую долю своего места элемент выезжает из-за соседа


def ease(t):
    return 4 * t * t * t if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


class Slot:
    def __init__(self, widget, gap):
        self.widget, self.gap = widget, gap
        self.goal, self.at = 0.0, 0.0     # куда идём и где сейчас, по времени
        self.span, self.y = None, None    # ширина, под которую расступились соседи
        self.spot = None                  # стоит не в ряду, а в своей точке (QPoint)
        self.fade = QGraphicsOpacityEffect(widget)
        self.fade.setEnabled(False)
        widget.setGraphicsEffect(self.fade)


class HeadRow(QObject):
    def __init__(self, window, moved=None):
        super().__init__(window)
        self.window, self.moved = window, moved
        self.slots = {}
        self.anchor, self.edge, self.last = 0, 0.0, 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)

    def add(self, widget, gap=None):
        self.slots[widget] = Slot(widget, gap)

    def wanted(self, widget):
        return self.slots[widget].goal > 0

    def want(self, widget, on):
        slot = self.slots[widget]
        goal = 1.0 if on else 0.0
        if goal != slot.goal:
            slot.goal = goal
            widget.setAttribute(Qt.WA_TransparentForMouseEvents, not on)  # уходящее не нажать
        if not self.window.isVisible() or reduced_motion():  # некому смотреть: сразу на место
            slot.at = goal
        self.show_slot(slot)
        if slot.at != slot.goal and not self.timer.isActive():
            self.last = time.monotonic()
            self.timer.start()
        self.arrange()

    def place(self, anchor):
        """anchor — правый край ряда."""
        self.anchor = anchor
        self.arrange()

    def settle(self):
        """Всё, что ещё в пути, сразу на место."""
        for slot in self.slots.values():
            slot.at = slot.goal
            if slot.span is not None:
                slot.span = float(slot.widget.width())
            self.show_slot(slot)
        self.timer.stop()
        self.arrange()

    def left(self):
        """Левый край того, что сейчас стоит в ряду (вместе с тем, что ещё в пути)."""
        return int(self.edge)

    def show_slot(self, slot):
        alive = slot.at > 0 or slot.goal > 0
        if alive == slot.widget.isHidden():
            slot.widget.setVisible(alive)
        # сначала соседи расступаются, потом проступает сам элемент; уход — наоборот
        shade = max(0.0, (ease(slot.at) - .35) / .65)
        slot.fade.setEnabled(shade < 1.0)  # целиком видимое рисуется как обычно
        slot.fade.setOpacity(shade)

    def arrange(self):
        edge = float(self.anchor)
        for slot in self.slots.values():
            if slot.gap is None:
                continue
            widget, share = slot.widget, ease(slot.at)
            if slot.spot is not None:
                widget.move(slot.spot)
                continue
            if slot.span is None or not slot.at:
                slot.span = float(widget.width())
            if slot.at or slot.goal:
                room = widget.width() + slot.gap
                x = edge - room + (1 - share) * room * SLIDE
                widget.move(round(x), widget.y() if slot.y is None else slot.y)
            edge -= (slot.span + slot.gap) * share
        self.edge = edge
        if self.moved:
            self.moved()

    def tick(self):
        now = time.monotonic()
        step, self.last = min(now - self.last, .05), now
        busy = False
        for slot in self.slots.values():
            if slot.at != slot.goal:
                move = step / SECONDS
                slot.at = (min(slot.goal, slot.at + move) if slot.goal > slot.at
                           else max(slot.goal, slot.at - move))
                self.show_slot(slot)
                busy = busy or slot.at != slot.goal
            if slot.span is not None and slot.at:  # капсула сменила ширину: соседи доезжают
                gap = slot.widget.width() - slot.span
                if abs(gap) > .5:
                    slot.span += gap * min(1.0, step * 16)
                    busy = True
                else:
                    slot.span = float(slot.widget.width())
        self.arrange()
        if not busy:
            self.timer.stop()
