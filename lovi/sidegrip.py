"""Ручка между списком и рабочей областью: тянешь вбок, список шире или уже. Двойной щелчок — как было."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from .widgets import T, animate


class SideGrip(QWidget):
    moved = Signal(int)              # новая ширина списка
    settled = Signal(int)            # отпустили: пора запомнить
    WIDE = 14

    def __init__(self, parent, usual, limits):
        """limits() → (уже нельзя, шире нельзя)."""
        super().__init__(parent)
        self.usual, self.limits, self.value = usual, limits, usual
        self.start, self.t = None, 0.0
        self.setCursor(Qt.SplitHCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Ширина списка")
        self.setToolTip("Потяни, чтобы изменить ширину. Двойной щелчок вернёт обычную")

    def fit(self, value):
        low, high = self.limits()
        return max(low, min(max(low, high), round(value)))

    def take(self, value):
        value = self.fit(value)
        if value != self.value:
            self.value = value
            self.moved.emit(value)

    def glow(self, to):
        animate(self, self.t, to, 160, self.step, QEasingCurve.OutCubic)

    def step(self, value):
        self.t = value
        self.update()

    def enterEvent(self, _):
        self.glow(1.0)

    def leaveEvent(self, _):
        if self.start is None:
            self.glow(0.0)

    def focusInEvent(self, event):
        if event.reason() in (Qt.TabFocusReason, Qt.BacktabFocusReason):
            self.glow(1.0)

    def focusOutEvent(self, _):
        self.glow(0.0)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.start = event.globalPosition().x(), self.value

    def mouseMoveEvent(self, event):
        if self.start is not None:
            self.take(self.start[1] + event.globalPosition().x() - self.start[0])

    def mouseReleaseEvent(self, _):
        if self.start is not None:
            self.start = None
            self.settled.emit(self.value)
            if not self.underMouse():
                self.glow(0.0)

    def mouseDoubleClickEvent(self, _):
        self.take(self.usual)
        self.settled.emit(self.value)

    def keyPressEvent(self, event):
        move = {Qt.Key_Left: -12, Qt.Key_Right: 12}.get(event.key())
        if move is None:
            return super().keyPressEvent(event)
        self.take(self.value + move)
        self.settled.emit(self.value)

    def paintEvent(self, _):
        if self.t < .01:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        held = self.start is not None
        colour = QColor(T["ac"] if held else T["mu"])
        colour.setAlphaF((1.0 if held else .6) * self.t)
        high = 30 + 14 * self.t
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(self.width() / 2 - 2, (self.height() - high) / 2, 4, high), 2, 2)
