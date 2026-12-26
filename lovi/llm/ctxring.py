"""Кольцо «сколько памяти разговора занято»: появляется, когда разговор уже длинный."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from .. import pace
from ..widgets import T, reduced_motion
from . import lens

AMBER = "#F5A524"


class CtxRing(QAbstractButton):
    SHOW = .4   # с какой заполненности кольцо появляется

    def __init__(self, slot):
        super().__init__()
        self.value = 0.0
        self.shown = 0.0
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: slot())
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(320)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.grow)
        self.arc = 0.0              # что нарисовано: догоняет value
        self.work, self.power, self.pop, self.stamp = False, 0.0, 0.0, 0.0
        self.beat = QTimer(self)
        self.beat.setTimerType(Qt.PreciseTimer)
        pace.tune(self.beat)
        self.beat.timeout.connect(self.step)
        self.hide()

    def grow(self, value):
        self.shown = float(value)
        self.update()

    def press(self, on):
        """Разговор сжимается: точки втягиваются внутрь кольца. Закончили — дуга съезжает к новому значению."""
        if on == self.work:
            return
        self.work = on
        self.pop = 0.0 if on else 1.0
        if on and not self.isVisible():
            self.show()
        self.fade.stop()
        self.shown = 1.0
        self.wake()

    def wake(self):
        if reduced_motion():
            self.arc, self.power, self.pop = self.value, float(self.work), 0.0
            return self.update()
        if not self.beat.isActive():
            self.stamp = time.monotonic()
            self.beat.start()

    def step(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        self.arc += (self.value - self.arc) * (1 - math.exp(-passed * 3.4))
        self.power += (float(self.work) - self.power) * (1 - math.exp(-passed * 8))
        self.pop = max(0.0, self.pop - passed / .9)
        self.update()
        if not self.work and not self.pop and self.power < .01 and abs(self.arc - self.value) < .004:
            self.arc, self.power = self.value, 0.0
            self.beat.stop()
            self.set(self.value)            # место вернулось: теперь кольцо может и уйти

    def set(self, ratio):
        ratio = max(0.0, min(1.0, ratio))
        want = ratio >= self.SHOW or self.work or self.beat.isActive() and self.shown > 0
        if abs(ratio - self.value) > .001:
            self.value = ratio
            if self.isVisible():
                self.wake()
            else:
                self.arc = ratio
        percent = round(ratio * 100)
        self.setToolTip("Сжимаю начало разговора" if self.work else f"Память разговора занята на {percent}%. "
                        + ("Нажми, чтобы сжать начало." if ratio >= .7 else
                           "Старое сожмётся само, когда место кончится."))
        self.setAccessibleName(self.toolTip())
        if want and not self.isVisible():
            self.show()
        if want != (self.fade.endValue() == 1.0):
            self.fade.stop()
            self.fade.setStartValue(self.shown)
            self.fade.setEndValue(1.0 if want else 0.0)
            self.fade.start()
        self.update()
        if not want and self.shown <= .01:
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.shown)
        box = QRectF(self.rect()).adjusted(9, 9, -9, -9)
        if self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(lens.tint("fg", .08))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        track = QColor(T["fg"])
        track.setAlphaF(.14)
        t, power, middle = time.monotonic(), self.power, QPointF(box.center())
        tight = power * (1.1 + .9 * math.sin(t * 5))               # кольцо дышит: сжимается и отпускает
        box = box.adjusted(tight, tight, -tight, -tight)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(track, 2.4))
        p.drawEllipse(box)
        colour = QColor(AMBER if self.value >= .8 else T["ac"])
        p.setPen(QPen(colour, 2.6, Qt.SolidLine, Qt.RoundCap))
        spin = t * 150 % 360 * power
        p.drawArc(box, round((90 - spin) * 16), -int(self.arc * 360 * 16))
        p.setPen(Qt.NoPen)
        if power > .02:                                            # точки летят внутрь и собираются в одну
            for n in range(6):
                q = (t * .9 + n / 6) % 1
                a, r = n * 2.4 + t * 1.2 + q * 1.6, 15.5 * (1 - q) ** 1.5
                colour.setAlphaF(power * math.sin(q * math.pi) * .9)
                p.setBrush(colour)
                p.drawEllipse(middle + QPointF(math.cos(a) * r, math.sin(a) * r), 1.5 - .5 * q, 1.5 - .5 * q)
            colour.setAlphaF(power)
            p.setBrush(colour)
            core = 2.1 + .6 * math.sin(t * 5)
            p.drawEllipse(middle, core, core)
        if self.pop > 0:                                           # готово: круг расходится, внутри галочка
            colour.setAlphaF(.55 * self.pop)
            p.setPen(QPen(colour, 1.6))
            p.setBrush(Qt.NoBrush)
            far = 9 + 8 * (1 - self.pop)
            p.drawEllipse(middle, far, far)
            colour.setAlphaF(min(1.0, self.pop * 2.5))
            p.setPen(QPen(colour, 1.9, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([middle + QPointF(-3.6, .3), middle + QPointF(-1, 2.8), middle + QPointF(3.8, -2.8)])
        p.end()
