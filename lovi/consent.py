"""Спрашиваем, прежде чем качать нейросеть: у человека может быть мобильный интернет."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .toolparts import heading, painter
from .widgets import T, button

WIDE, HIGH = 400, 256


class Consent(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.what, self.size_ = "", 0
        self.yes = self.no = None
        self.go = button("Скачать", "go", lambda: self.answer(True))
        self.later = button("Не сейчас", "soft", lambda: self.answer(False))
        for item in (self.go, self.later):
            item.setParent(self)
            item.setFixedSize(168, 42)
        self.setFocusPolicy(Qt.StrongFocus)
        self.hide()

    def ask(self, what, size, yes, no=None):
        """what — что за нейросеть, size — байты; yes/no — что делать после ответа."""
        self.what, self.size_ = what, size
        self.yes, self.no = yes, no
        self.go.setText(f"Скачать {round(size / 1048576)} МБ")
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        self.setFocus()

    def answer(self, agreed):
        action = self.yes if agreed else self.no
        self.yes = self.no = None
        self.hide()
        if action:
            action()

    def card(self):
        return QRectF((self.width() - WIDE) / 2, (self.height() - HIGH) / 2, WIDE, HIGH)

    def resizeEvent(self, _):
        box = self.card()
        left, top = int(box.left()) + 26, int(box.bottom()) - 68
        self.go.move(left + 180, top)
        self.later.move(left, top)

    def mousePressEvent(self, event):
        event.accept()  # мимо карточки ничего не нажимается

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.answer(False)

    def paintEvent(self, _):
        p = painter(self)
        shade = QColor(T["bg"])
        shade.setAlpha(225)
        p.fillRect(self.rect(), shade)
        box = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 28, 28)
        middle = QPointF(box.center().x(), box.top() + 44)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(middle, 22, 22)
        p.setPen(QPen(QColor(T["on"]), 2.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = middle.x(), middle.y()
        p.drawLine(QPointF(x, y - 9), QPointF(x, y + 8))
        p.drawPolyline([QPointF(x - 7, y + 1), QPointF(x, y + 8), QPointF(x + 7, y + 1)])
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(17))
        p.drawText(QRectF(box.left(), box.top() + 76, WIDE, 28), Qt.AlignCenter,
                   "Нужна нейросеть")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(13, False))
        p.drawText(QRectF(box.left() + 24, box.top() + 108, WIDE - 48, 68),
                   Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                   f"{self.what}. Качается один раз. "
                   "На мобильном интернете это заметный расход трафика.")
