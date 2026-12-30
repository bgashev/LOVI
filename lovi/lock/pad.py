"""Клавиши PIN-кода: точки сверху, цифры кружками. Набирать можно мышью и с клавиатуры."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .. import pace, voiceparts
from ..studio import face as letters
from ..toolparts import painter
from ..widgets import T, reduced_motion
from . import core

KEY, GAP_X, GAP_Y = 56, 20, 10
DOTS = 40                                   # высота строки точек
WIDE, HIGH = 3 * KEY + 2 * GAP_X, DOTS + 8 + 4 * KEY + 3 * GAP_Y
ERASE, ENTER = "erase", "enter"


def mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in
                    ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


class PinPad(QWidget):
    done = Signal(str)
    typed = Signal()
    takes_keys = True               # перехватчик набора из LOVI AI эти клавиши не трогает

    def __init__(self, length=0, parent=None):
        """length — сколько цифр ждать (тогда вводится сам), 0 — любой от 4 до 8, с галочкой."""
        super().__init__(parent)
        self.length, self.pin = length, ""
        self.locked = False
        self.tone = ""                      # "", "bad" или "ok": цвет точек после проверки
        self.born = {}                      # когда появилась точка
        self.heat = {}                      # клавиша: насколько нагрета мышью
        self.pressed = {}                   # клавиша: когда нажата
        self.hover = None
        self.shaken = 0.0
        self.setFixedSize(WIDE, HIGH)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName("PIN-код")
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self._tick)

    def keys(self):
        """[(клавиша, рамка)]"""
        names = ["1", "2", "3", "4", "5", "6", "7", "8", "9", None if self.length else ENTER, "0", ERASE]
        return [(name, QRectF((i % 3) * (KEY + GAP_X), DOTS + 8 + (i // 3) * (KEY + GAP_Y), KEY, KEY))
                for i, name in enumerate(names) if name is not None]

    def clear(self):
        self.pin, self.tone, self.born = "", "", {}
        self.update()

    def lock(self, on):
        self.locked = on
        if on:
            self.clear()
        self.update()

    def refuse(self):
        """Не подошло: точки краснеют и мотают головой, потом пустеют."""
        self.tone, self.shaken = "bad", time.monotonic()
        self._run()
        QTimer.singleShot(420, self, lambda: self.tone == "bad" and self.clear())

    def accept(self):
        self.tone = "ok"
        self.update()

    def press(self, name):
        if self.locked or self.tone:
            return
        self.pressed[name] = time.monotonic()
        self._run()
        if name == ERASE:
            self.pin = self.pin[:-1]
        elif name == ENTER:
            if core.good(self.pin):
                self.done.emit(self.pin)
        elif len(self.pin) < (self.length or core.LONGEST):
            self.pin += name
            self.born[len(self.pin) - 1] = time.monotonic()
            if self.length and len(self.pin) == self.length:
                QTimer.singleShot(90, self, self._full)      # последняя точка успевает появиться
        self.typed.emit()
        self.update()

    def _full(self):
        if self.length and len(self.pin) == self.length and not self.tone:
            self.done.emit(self.pin)

    # --- ввод ---
    def keyPressEvent(self, event):
        key, text = event.key(), event.text()
        if text and text in "0123456789":
            self.press(text)
        elif key == Qt.Key_Backspace:
            self.press(ERASE)
        elif key in (Qt.Key_Return, Qt.Key_Enter) and not self.length:
            self.press(ENTER)
        else:
            event.ignore()

    def mouseMoveEvent(self, event):
        now = next((name for name, box in self.keys() if box.contains(event.position())), None)
        if now != self.hover:
            self.hover = now
            self.setCursor(Qt.PointingHandCursor if now and not self.locked else Qt.ArrowCursor)
            self._run()

    def leaveEvent(self, _):
        self.hover = None
        self._run()

    def mousePressEvent(self, event):
        self.setFocus()
        for name, box in self.keys():
            if box.contains(event.position()):
                self.press(name)
        event.accept()

    mouseDoubleClickEvent = mousePressEvent

    # --- ход и рисунок ---
    def _run(self):
        if not self.clock.isActive():
            self.clock.start()
        self.update()

    def _tick(self):
        now, moving = time.monotonic(), False
        for name, _box in self.keys():
            want = 1.0 if name == self.hover and not self.locked else 0.0
            have = self.heat.get(name, 0.0)
            have += (want - have) * .28
            self.heat[name] = want if abs(want - have) < .02 else have
            moving |= self.heat[name] != want
        moving |= any(now - at < .3 for at in (*self.pressed.values(), *self.born.values(), self.shaken))
        if not moving:
            self.clock.stop()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        now, calm = time.monotonic(), reduced_motion()
        count = self.length or max(core.SHORTEST, len(self.pin))
        step = 22 if count <= 6 else 19
        left = self.width() / 2 - step * (count - 1) / 2
        shake = 0.0
        if now - self.shaken < .4 and not calm:
            shake = math.sin((now - self.shaken) * 38) * 9 * (1 - (now - self.shaken) / .4)
        ink = QColor(T[{"bad": "bad", "ok": "ok"}.get(self.tone, "ac")])
        for i in range(count):
            spot = QPointF(left + i * step + shake, DOTS / 2)
            if i < len(self.pin) or self.tone == "ok":
                k = min((now - self.born.get(i, 0)) / .18, 1.0)
                grow = 1.0 if calm else 1 + .45 * math.sin(math.pi * k) * (1 - k) - (1 - k) * .5
                p.setPen(Qt.NoPen)
                p.setBrush(ink)
                p.drawEllipse(spot, 6.5 * grow, 6.5 * grow)
            else:
                p.setPen(QPen(mix(T["line"], T["mu"], .55), 1.8))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(spot, 5.5, 5.5)
        p.setOpacity(.38 if self.locked else 1.0)
        for name, box in self.keys():
            warm = self.heat.get(name, 0.0)
            push = max(0.0, 1 - (now - self.pressed.get(name, 0)) / .18)
            r = KEY / 2 * (1 - .07 * push)
            digit = name not in (ERASE, ENTER)
            if digit or warm > .01:
                fill = mix(voiceparts.cool().name(), T["fg"], .07 * warm + .08 * push)
                fill.setAlphaF(1.0 if digit else warm)
                p.setPen(Qt.NoPen)
                p.setBrush(fill)
                p.drawEllipse(box.center(), r, r)
            if digit:
                p.setFont(letters(21, 700, True))
                p.setPen(QColor(T["fg"]))
                p.drawText(box, Qt.AlignCenter, name)
            elif name == ERASE:
                self._erase(p, box.center(), QColor(T["fg" if self.pin else "mu"]))
            else:
                ready = core.good(self.pin)
                p.setPen(QPen(QColor(T["ac" if ready else "mu"]), 2.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                c = box.center()
                p.drawPolyline([c + QPointF(-9, 0), c + QPointF(-3, 7), c + QPointF(10, -7)])

    @staticmethod
    def _erase(p, c, ink):
        path = QPainterPath(c + QPointF(-12, 0))
        for x, y in ((-5, -8), (10, -8), (10, 8), (-5, 8)):
            path.lineTo(c + QPointF(x, y))
        path.closeSubpath()
        p.setPen(QPen(ink, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.drawLine(c + QPointF(-1, -3.5), c + QPointF(6, 3.5))
        p.drawLine(c + QPointF(6, -3.5), c + QPointF(-1, 3.5))
