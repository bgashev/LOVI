"""Ожидание ответа: вместо пустого «…» видно, что происходит и сколько уже идёт."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter, QRadialGradient
from PySide6.QtWidgets import QWidget

from ..widgets import T

LOADING = "Загружаю модель в память"
NOTES = {LOADING: "первый раз это дольше обычного",
         "Читаю вопрос": "готовлю ответ"}


class Wait(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.stage, self.began = "Думаю", time.monotonic()
        self.setFixedHeight(42)
        self.setMinimumWidth(320)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.update)

    def say(self, stage):
        self.stage = stage or "Думаю"
        self.update()

    def line(self):
        """Вторая строка: пояснение и секунды, когда ждать уже заметно."""
        spent = int(time.monotonic() - self.began)
        note = NOTES.get(self.stage, "")
        if spent < 3:
            return note
        return f"{spent} с · {note}" if note else f"{spent} с"

    def showEvent(self, event):
        self.tick.start(30)
        super().showEvent(event)

    def hideEvent(self, event):
        self.tick.stop()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic() - self.began
        accent, ink = QColor(T["ac"]), QColor(T["fg"])
        center = QPointF(20, 21)
        # искры по трём орбитам вокруг маленькой сферы
        p.setPen(Qt.NoPen)
        for orbit in range(3):
            turn = orbit * math.pi / 3 + t * .5
            for tail in range(9):
                a = t * (3.1 + orbit * .6) + orbit * 2.1 - tail * .17
                x, y = math.cos(a) * 18, math.sin(a) * 7
                dot = QColor(accent)
                dot.setAlphaF(.85 * (1 - tail / 9))
                p.setBrush(dot)
                p.drawEllipse(center + QPointF(x * math.cos(turn) - y * math.sin(turn),
                                               x * math.sin(turn) + y * math.cos(turn)),
                              2.1 - tail * .18, 2.1 - tail * .18)
        r = 7.5 + math.sin(t * 3.2) * .9
        orb = QRadialGradient(center - QPointF(r * .35, r * .4), r * 1.7)
        orb.setColorAt(0, QColor("#ffd9c9"))
        orb.setColorAt(.45, accent)
        orb.setColorAt(1, QColor("#8d2a52"))
        p.setBrush(orb)
        p.drawEllipse(center, r, r)
        # название этапа, по буквам пробегает свет
        font = QFont(self.font())
        font.setPixelSize(14)
        font.setBold(True)
        p.setFont(font)
        wide = max(1.0, QFontMetricsF(font).horizontalAdvance(self.stage))
        at = (t * .75) % 1.8 - .4
        shine = QLinearGradient(52, 0, 52 + wide, 0)
        dim = QColor(ink)
        dim.setAlphaF(.45)
        for stop, color in ((at - .25, dim), (at, ink), (at + .25, dim)):
            shine.setColorAt(min(1.0, max(0.0, stop)), color)
        p.setPen(QColor(ink))
        pen = p.pen()
        pen.setBrush(shine)
        p.setPen(pen)
        line = self.line()
        p.drawText(QRectF(52, 3 if line else 11, self.width() - 52, 20),
                   Qt.AlignLeft | Qt.AlignVCenter, self.stage)
        if line:
            font.setPixelSize(12)
            font.setBold(False)
            p.setFont(font)
            muted = QColor(ink)
            muted.setAlphaF(.55)
            p.setPen(muted)
            p.drawText(QRectF(52, 22, self.width() - 52, 18), Qt.AlignLeft | Qt.AlignVCenter, line)
        p.end()
