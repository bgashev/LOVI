"""Основа «живых» кнопок: плавное наведение и значок, который движется под курсором."""
from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from .depth import IconButton
from .widgets import T


class LiveButton(IconButton):
    def __init__(self, name, tip, size=34):
        super().__init__(name, tip, size)
        self.hover, self.quiet = 0.0, False
        self.pulse = QTimer(self)
        self.pulse.timeout.connect(self._pulse)

    def enterEvent(self, event):
        self.pulse.start(16)
        QWidget.enterEvent(self, event)

    def hideEvent(self, event):
        self.pulse.stop()
        self.hover = 0.0
        QWidget.hideEvent(self, event)

    def _pulse(self):
        goal = 1.0 if self.underMouse() else 0.0
        self.hover += (goal - self.hover) * .18
        if not goal and self.hover < .01:
            self.hover = 0.0
            self.pulse.stop()
        self.update()

    def paintEvent(self, _):
        if self.quiet:  # значок сейчас рисует чья-то анимация
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QRectF(self.rect()).center()
        if self.hover > .01:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            r = (self.width() / 2 - 1) * (.6 + .4 * self.hover)
            p.drawEllipse(center, r, r)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        self.paint_icon(p, center)
