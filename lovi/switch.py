"""«Чат / Инструменты»: маленький переключатель в шапке и мягкий сдвиг между экранами."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T

ITEMS = (("chat", "Чат"), ("tools", "Инструменты"))
WIDTHS = (62, 108)


class Switch(QWidget):
    picked = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.current, self.share = "chat", 0.0
        self.setFixedSize(sum(WIDTHS) + 6, 28)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Чат или инструменты")
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(420)
        self.move_.setEasingCurve(QEasingCurve.OutCubic)
        self.move_.valueChanged.connect(self.step)

    def step(self, value):
        self.share = value
        self.update()

    def select(self, key):
        if key == self.current:
            return
        self.current = key
        target = 1.0 if key == "tools" else 0.0
        self.move_.stop()
        if self.isVisible():
            self.move_.setStartValue(float(self.share))
            self.move_.setEndValue(target)
            self.move_.start()
        else:
            self.step(target)

    def mouseReleaseEvent(self, event):
        self.picked.emit("chat" if event.position().x() < 3 + WIDTHS[0] else "tools")

    def keyPressEvent(self, event):
        key = {Qt.Key_Left: "chat", Qt.Key_Right: "tools"}.get(event.key())
        if not key:
            return super().keyPressEvent(event)
        self.picked.emit(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
        spots = (QRectF(3, 3, WIDTHS[0], 22), QRectF(3 + WIDTHS[0], 3, WIDTHS[1], 22))
        k = self.share
        spot = QRectF(3 + WIDTHS[0] * k, 3, WIDTHS[0] + (WIDTHS[1] - WIDTHS[0]) * k, 22)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(spot, 11, 11)
        p.setFont(font(11))
        for index, ((_, name), box) in enumerate(zip(ITEMS, spots)):
            share = k if index else 1 - k
            p.setPen(QColor(T["bg"] if share > .5 else T["mu"]))
            p.drawText(box, Qt.AlignCenter, name)
        p.end()


class Slide(QWidget):
    """Снимок прошлого экрана уезжает в сторону и тает, открывая новый."""

    def __init__(self, parent, picture, top, way):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.picture, self.way, self.share = picture, way, 0.0
        self.setGeometry(0, top, parent.width(), parent.height() - top)
        self.run = QVariantAnimation(self)
        self.run.setDuration(380)
        self.run.setStartValue(0.0)
        self.run.setEndValue(1.0)
        self.run.setEasingCurve(QEasingCurve.OutCubic)
        self.run.valueChanged.connect(self.step)
        self.run.finished.connect(self.close)
        self.show()
        self.run.start()

    def step(self, value):
        self.share = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setOpacity(max(0.0, 1 - self.share * 1.25))
        p.drawPixmap(QPointF(self.way * 140 * self.share, 0), self.picture)
        p.end()
