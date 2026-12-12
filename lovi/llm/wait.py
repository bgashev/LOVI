"""Ожидание ответа: вместо пустого «…» видно, что происходит и сколько уже идёт."""
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QLinearGradient, QPainter
from PySide6.QtWidgets import QWidget

from ..widgets import T
from .swarm import Cloud

LOADING = "Загружаю модель в память"
NOTES = {LOADING: "первый раз это дольше обычного",
         "Читаю вопрос": "готовлю ответ"}


class Wait(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.stage, self.began = "Думаю", time.monotonic()
        self.cloud = Cloud(150)
        self.bare = False
        self.cloud.weight.update(idle=0.0, think=1.0)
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
        ink = QColor(T["fg"])
        self.cloud.advance("think")
        if not self.bare:   # в чате рой стоит сбоку от ответа, второй не нужен
            self.cloud.paint(p, QPointF(22, 21), 13.5, .55)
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
