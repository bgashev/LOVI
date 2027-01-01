"""Уведомление о сообщении: стеклянная карточка в правом нижнем углу."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication, QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square
from .view import avatar


class Toast(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(310, 74)
        self.name = self.line = ""
        self.open = lambda: None
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self.slide = QPropertyAnimation(self, b"pos", self)
        self.slide.setDuration(420)
        self.slide.setEasingCurve(QEasingCurve.OutBack)

    def tell(self, name, line, open):
        self.name, self.line, self.open = name, line, open
        self.setAccessibleName(f"{name}: {line}")
        area = QApplication.primaryScreen().availableGeometry()
        end = QPoint(area.right() - self.width() - 14, area.bottom() - self.height() - 14)
        if not self.isVisible():
            self.slide.setStartValue(end + QPoint(90, 0))
            self.slide.setEndValue(end)
            self.move(end + QPoint(90, 0))
            self.show()
            self.slide.start()
        self.update()
        self.timer.start(5000)

    def mousePressEvent(self, event):
        self.hide()
        if not QRectF(self.width() - 34, 4, 30, 30).contains(event.position()):
            self.open()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["line"]), 1))
        fill = QColor(T["soft"])
        fill.setAlpha(245)
        p.setBrush(fill)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 20, 20)
        avatar(p, QRectF(13, 16, 42, 42), self.name, True, T["soft"])
        text(p, QRectF(66, 18, 208, 19), self.name, 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(66, 38, 226, 18), self.line, 12, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        icon(p, "x", square(self.width() - 19, 19, 12), T["mu"])
