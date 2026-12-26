"""«Сканер»: пока идёт расшифровка, луч идёт по спектру записи, съеденные столбики
рассыпаются искрами и падают в строки текста, а те проявляются из размытия."""
import random
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from .. import pace
from ..widgets import T
from .swarm import Cloud

BARS = 52
WORDS = [(3, 5, 2, 7, 4, 6), (5, 3, 6, 4, 2), (4, 7, 3, 5, 6, 2), (6, 4, 5)]  # длины «слов» в строках


def ease(x):
    return 1 - (1 - max(0.0, min(1.0, x))) ** 3


class ScanView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        rng = random.Random(11)
        self.amp = [.25 + .75 * rng.random() ** .8 for _ in range(BARS)]
        self.cloud = Cloud(36)
        self.share, self.shown, self.loud = 0.0, 0.0, 0.0
        self.sparks = []
        self.setFixedHeight(168)
        self.clock = QTimer(self)
        pace.steady(self.clock)
        self.clock.timeout.connect(self.tick)

    def set(self, share):
        self.share = max(0.0, min(1.0, share))

    def showEvent(self, event):
        self.clock.start()

    def hideEvent(self, event):
        self.clock.stop()

    def slots(self):
        """Места «слов»: (прямоугольник, порядковый номер)."""
        out, order = [], 0
        left, top = 4.0, 100.0
        for row, line in enumerate(WORDS):
            x = left
            for size in line:
                width = size * 6.5
                out.append((QRectF(x, top + row * 17, width, 7), order))
                order += 1
                x += width + 8
        return out

    def tick(self):
        t = time.monotonic()
        self.shown += (self.share - self.shown) * .08
        self.loud += ((.35 + .65 * abs(__import__("math").sin(t * 3.1))) - self.loud) * .15
        self.cloud.advance("hear")
        wide = self.width() - 8
        beam = 4 + wide * self.shown
        slots = self.slots()
        if self.share < 1 and random.random() < .9:
            index = min(len(slots) - 1, int(self.shown * len(slots)) + random.randint(0, 2))
            target = slots[index][0]
            self.sparks.append([QPointF(beam - random.random() * 6, 40 + random.uniform(-14, 14)),
                                QPointF(target.x() + random.random() * target.width(), target.center().y()),
                                t, random.uniform(.5, .9)])
        self.sparks = [s for s in self.sparks if t - s[2] < s[3]]
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide, now = self.width() - 8, time.monotonic()
        beam = 4 + wide * self.shown
        accent, ink = QColor(T["ac"]), QColor(T["fg"])
        p.setPen(Qt.NoPen)
        step = wide / BARS
        for i, a in enumerate(self.amp):
            x = 4 + i * step
            high = a * (34 + self.loud * 8)
            if x < beam - step * 1.2:       # съедено: след от столбика
                ink.setAlphaF(.10)
                p.setBrush(ink)
                p.drawRoundedRect(QRectF(x, 40 - 2, step * .55, 4), 1.5, 1.5)
            else:
                accent.setAlphaF(.35 + .25 * (x - beam < 40))
                p.setBrush(accent)
                p.drawRoundedRect(QRectF(x, 40 - high / 2, step * .55, high), 1.5, 1.5)
        glow = QLinearGradient(beam - 30, 0, beam, 0)
        c0, c1 = QColor(T["ac"]), QColor(T["ac"])
        c0.setAlphaF(0)
        c1.setAlphaF(.22)
        glow.setColorAt(0, c0)
        glow.setColorAt(1, c1)
        p.setBrush(glow)
        p.drawRect(QRectF(beam - 30, 6, 30, 70))
        p.setBrush(QColor(T["ac"]))
        p.drawRect(QRectF(beam - 1, 6, 2, 70))
        self.cloud.paint(p, QPointF(beam, 2), 10, .5)
        p.setPen(Qt.NoPen)
        for start, end, born, life in self.sparks:  # искры падают на места слов
            s = (now - born) / life
            e = ease(s)
            at = start + (end - start) * e
            accent.setAlphaF(max(0.0, 1 - s * .5))
            p.setBrush(accent)
            p.drawEllipse(QPointF(at.x(), at.y() - 20 * (1 - abs(2 * s - 1))), 2 - s * .8, 2 - s * .8)
        slots = self.slots()
        for rect, order in slots:            # «слова» проявляются по мере продвижения
            f = ease(self.shown * len(slots) - order + 1) if self.share < 1 else 1.0
            if f <= 0:
                continue
            fresh = self.shown * len(slots) - order < 5 and self.share < 1
            tone = QColor(T["ac"]) if fresh else QColor(T["fg"])
            tone.setAlphaF(.18 + .5 * f if not fresh else .6 * f)
            p.setBrush(tone)
            p.drawRoundedRect(rect.adjusted(0, (1 - f) * 2, 0, -(1 - f) * 2), 3, 3)
        p.end()
