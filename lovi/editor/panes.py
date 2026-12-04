"""Перетаскиваемые границы окна: тяни за «пилюлю», двойной щелчок возвращает как было."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSplitter, QSplitterHandle

from ..widgets import T

THICK = 10


class Handle(QSplitterHandle):
    def __init__(self, orientation, splitter):
        super().__init__(orientation, splitter)
        self.hot = False
        self.setToolTip("Потяни, чтобы изменить размер · двойной щелчок: как было")

    def enterEvent(self, _):
        self.hot = True
        self.update()

    def leaveEvent(self, _):
        self.hot = False
        self.update()

    def mouseDoubleClickEvent(self, _):
        self.splitter().reset.emit()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        self.splitter().settled.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if self.hot else "line"]))
        long, thin = (64 if self.hot else 40), 4
        wide, high = (thin, long) if self.orientation() == Qt.Horizontal else (long, thin)
        p.drawRoundedRect(QRectF((self.width() - wide) / 2, (self.height() - high) / 2,
                                 wide, high), 2, 2)


class Panes(QSplitter):
    reset = Signal()
    settled = Signal()

    def __init__(self, orientation):
        super().__init__(orientation)
        self.setHandleWidth(THICK)
        self.setChildrenCollapsible(False)  # область нельзя случайно «схлопнуть» в ноль

    def createHandle(self):
        return Handle(self.orientation(), self)
