"""Шапка окна: один распорядитель на всех, кто в ней стоит.

Он считает места сразу всем и ведёт всех одним движением с одинаковой долей пути. Из расстановки без наездов
в расстановку без наездов по прямой: пересечься нельзя ни в какой момент. Кто появляется, раздвигает соседей и
проступает; кто уходит, сначала тает, а место смыкается следом. Тесно — плашки по очереди сжимаются до значков.

Элементы с отступом (gap) стоят справа налево в порядке добавления. Без отступа — стоят где стояли и только
проявляются. Своя ширина у элемента — natural (и slim, если он умеет сжиматься)."""
import math
import time

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QGraphicsOpacityEffect

from . import pace
from .widgets import reduced_motion

SECONDS = .34     # появиться или уйти
PACE = 12.0       # как быстро все едут к местам
AIR = 14          # от ряда до переключателя посередине
TOUCH = 6         # ближе в пути не подходим
SPARE = 14        # разворачиваемся обратно, только когда места с запасом: иначе мигали бы на границе


def ease(t):
    return 4 * t * t * t if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


class Slot:
    def __init__(self, widget, gap):
        self.widget, self.gap = widget, gap
        self.goal, self.at = 0.0, 0.0     # видимость: куда идём и где сейчас
        self.y = None
        self.spot = None                  # стоит не в ряду, а в своей точке (QPoint)
        self.slim = False                 # сжат до значка
        self.quiet = False                # уступил место сообщению и сейчас вернётся
        self.x, self.w, self.g = None, 0.0, 0.0       # где стоит, какой ширины, какой отступ справа
        self.tx, self.tw, self.tg = 0.0, 0.0, 0.0     # и куда едет
        self.fade = QGraphicsOpacityEffect(widget)
        self.fade.setEnabled(False)
        widget.setGraphicsEffect(self.fade)

    @property
    def aim(self):
        """Куда на самом деле идёт видимость."""
        return 0.0 if self.quiet else self.goal

    def width(self, slim=False):
        name = "slim" if slim and hasattr(self.widget, "slim") else "natural"
        value = getattr(self.widget, name, None)
        value = value() if callable(value) else value
        return float(self.own if value is None else value)

    own = 0


class HeadRow(QObject):
    def __init__(self, window, moved=None):
        super().__init__(window)
        self.window, self.moved = window, moved
        self.slots = {}
        self.anchor, self.edge, self.last = 0, 0.0, 0.0
        self.only = None                 # поверх окна экран, которому нужны лишь эти
        self.centre = None               # переключатель посередине
        self.left_side = lambda: 0       # докуда занято слева
        self.squeeze = []                # кто и в каком порядке сжимается
        self.cx = self.cw = None
        self.tcx = self.tcw = 0.0
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)
        pace.tune(self.timer)
        self.timer.timeout.connect(self.tick)

    def add(self, widget, gap=None):
        slot = Slot(widget, gap)
        slot.own = widget.width()
        self.slots[widget] = slot

    def middle(self, widget, left_side):
        self.centre, self.left_side = widget, left_side

    def wanted(self, widget):
        return self.slots[widget].goal > 0

    def want(self, widget, on):
        slot = self.slots[widget]
        goal = 1.0 if on else 0.0
        if goal != slot.goal:
            slot.goal = goal
            widget.setAttribute(Qt.WA_TransparentForMouseEvents, not on)  # уходящее не нажать
        self.arrange()

    def place(self, anchor):
        """anchor — правый край ряда. Окно потянули за край: все едут вместе с ним, а не догоняют."""
        shift, self.anchor = anchor - self.anchor, anchor
        for slot in self.slots.values():
            if slot.x is not None:
                slot.x += shift
        if self.cx is not None:
            self.cx += shift / 2
        self.arrange()

    def settle(self):
        """Всё, что ещё в пути, сразу на место."""
        for slot in self.slots.values():
            slot.at = slot.aim
        self.solve()
        self.snap()
        self.timer.stop()
        self.apply()

    def left(self):
        """Левый край того, что сейчас стоит в ряду (вместе с тем, что ещё в пути)."""
        return int(self.edge)

    # --- расчёт ---------------------------------------------------------------------
    def row(self):
        return [slot for slot in self.slots.values() if slot.gap is not None]

    def here(self, slot):
        """Нужно ли элементу место. Тающему место оставляем, пока он виден."""
        if slot.spot is not None or self.only is not None and slot.widget not in self.only:
            return False
        return slot.aim > 0 or slot.at > .45

    def needs(self):
        return sum(slot.width(slot.slim) + slot.gap for slot in self.row() if self.here(slot))

    def solve(self):
        """Кому где стоять и кому сжаться."""
        row, centre = self.row(), self.centre
        shown = centre is not None and not centre.isHidden() and self.only is None
        wide, small = (centre.width_when(centre.folded), centre.width_when(True)) if shown else (0.0, 0.0)
        left = float(self.left_side()) if centre is not None else 0.0
        middle = self.window.width() / 2
        was = {slot.widget: slot.slim for slot in row}
        for slot in row:
            slot.slim = slot.quiet = False

        def spare(width):
            """Сколько места между рядом и переключателем такой ширины, когда он стоит по центру."""
            return self.anchor - self.needs() - (middle + width / 2 + AIR if width else left + AIR)

        # сначала сворачивается переключатель, потом плашки по одной
        extra = SPARE if self.centre_slim else 0
        self.centre_slim = bool(shown and spare(wide) < extra)
        now = small if self.centre_slim else wide
        for widget in self.squeeze:
            slot = self.slots.get(widget)
            if slot is None or not self.here(slot):
                continue
            if spare(now) >= (SPARE if was.get(widget) else 0):
                break
            slot.slim = True
        if getattr(centre, "speaking", False):   # сообщению тесно и так: пара плашек молчит, пока оно на экране
            for widget in self.squeeze:
                if self.anchor - self.needs() - AIR - now - (left + 8) >= 0:
                    break
                if widget in self.slots:
                    self.slots[widget].quiet = True
            if self.centre_slim:
                now = max(small, min(wide, self.anchor - self.needs() - AIR - left - 8))   # словам всё, что осталось
        if spare(now) < 0:                       # совсем тесно: уходящие не доигрывают, место нужно живым
            for slot in row:
                if slot.aim == 0:
                    slot.at = 0.0
        edge = float(self.anchor)
        for slot in row:
            slot.tw, slot.tg = (slot.width(slot.slim), float(slot.gap)) if self.here(slot) else (0.0, 0.0)
            edge = slot.tx = edge - slot.tg - slot.tw
        if shown:
            self.tcw = now
            self.tcx = max(min(middle - now / 2, edge - AIR - now), left + 8 if left else 0.0)

    centre_slim = False

    def guard(self):
        """Кадр пути не должен быть теснее конца пути: переключатель уступает сразу, а если и так тесно — все на места."""
        row = [slot for slot in self.row() if slot.spot is None and slot.x is not None and slot.w > 1]
        if self.only is not None or not row:
            return
        edge = min(slot.x for slot in row)
        left = float(self.left_side()) if self.centre is not None else 0.0
        if self.centre is None or self.centre.isHidden() or self.cx is None:
            if edge < left:
                self.snap()
            return
        low, small = left + 8 if left else 0.0, self.centre.width_when(True)
        self.cw = max(small, min(self.cw, edge - TOUCH - low))
        if edge - TOUCH - self.cw < low - .5:
            return self.snap()
        self.cx = min(max(self.cx, low), edge - TOUCH - self.cw)

    def snap(self):
        for slot in self.slots.values():
            slot.x, slot.w, slot.g = slot.tx, slot.tw, slot.tg
        self.cx, self.cw = self.tcx, self.tcw

    def far(self):
        """Кому-то ещё ехать?"""
        if any(slot.at != slot.aim or abs(slot.x - slot.tx) + abs(slot.w - slot.tw) > .3 for slot in self.row()):
            return True
        if any(slot.at != slot.aim for slot in self.slots.values()):
            return True
        return self.centre is not None and not self.centre.isHidden() and abs(self.cx - self.tcx) + abs(self.cw - self.tcw) > .3

    held = False   # окно раскладывается: посчитаем один раз в конце, а не на каждый повод

    def hold(self):
        self.held = True

    def release(self):
        self.held = False
        self.arrange()

    def arrange(self):
        """Что-то изменилось: пересчитать места и поехать."""
        if self.held:
            return
        self.solve()
        edge = float(self.anchor)
        for slot in self.row():              # новичок начинает щёлкой между соседями
            if slot.x is None:
                slot.x, slot.w, slot.g = edge, 0.0, 0.0
            edge = slot.x
        if self.cx is None or self.centre is not None and self.centre.isHidden():
            self.cx, self.cw = self.tcx, self.tcw
        if not self.window.isVisible() or reduced_motion():      # некому смотреть: сразу на место
            for slot in self.slots.values():
                slot.at = slot.aim
            self.solve()
            self.snap()
        elif self.far() and not self.timer.isActive():
            self.last = time.monotonic()
            self.timer.start()
        self.guard()
        self.apply()

    def tick(self):
        now = time.monotonic()
        step, self.last = min(now - self.last, .05), now
        turn = False
        for slot in self.slots.values():
            if slot.at != slot.aim:
                move, before = step / SECONDS, slot.at
                slot.at = min(slot.aim, slot.at + move) if slot.aim > slot.at else max(slot.aim, slot.at - move)
                turn = turn or before > .45 >= slot.at
        if turn:                             # растаял: пора смыкаться
            self.solve()
        k = 1 - math.exp(-step * PACE)       # одна доля пути на всех
        for slot in self.row():
            slot.x += (slot.tx - slot.x) * k
            slot.w += (slot.tw - slot.w) * k
            slot.g += (slot.tg - slot.g) * k
        if self.cx is not None:
            self.cx += (self.tcx - self.cx) * k
            self.cw += (self.tcw - self.cw) * k
        if not self.far():
            self.snap()
            self.timer.stop()
        self.guard()
        self.apply()

    # --- на экран ---------------------------------------------------------------------
    def apply(self):
        edge = float(self.anchor)
        for slot in self.slots.values():
            widget = slot.widget
            if slot.gap is not None and slot.spot is None:
                edge = min(edge, slot.x)
                wide = max(1, round(slot.x + slot.w) - round(slot.x))
                if widget.width() != wide:
                    widget.setFixedWidth(wide)
                widget.move(round(slot.x), widget.y() if slot.y is None else slot.y)
            elif slot.spot is not None:
                if widget.width() != round(slot.width()):
                    widget.setFixedWidth(round(slot.width()))
                widget.move(slot.spot)
            self.show_slot(slot)
        self.edge = edge
        if self.centre is not None and self.cx is not None and not self.centre.isHidden():
            self.centre.lay(self.cx, self.cw)
        if self.moved:
            self.moved()

    def show_slot(self, slot):
        cover = self.only is not None and slot.gap is not None and slot.widget not in self.only
        room = 1.0
        if slot.gap is not None and slot.spot is None and slot.tw > 1:     # пока щёлка узкая, показывать нечего
            room = max(0.0, min(1.0, (slot.w / slot.tw - .55) / .4))
        shade = max(0.0, (ease(slot.at) - .3) / .7) * room * (0.0 if cover else 1.0)
        alive = (slot.at > 0 or slot.aim > 0) and not (cover and slot.w < 2)
        if alive == slot.widget.isHidden():
            slot.widget.setVisible(alive)
        slot.fade.setEnabled(shade < 1.0)  # целиком видимое рисуется как обычно
        slot.fade.setOpacity(shade)
