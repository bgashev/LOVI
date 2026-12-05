"""Карточка «Убрать вокал»: спросить, показать ход, сказать итог."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPen
from PySide6.QtWidgets import QWidget

from ..studio import face
from ..toolparts import painter
from ..widgets import T, button

WIDE = 400


class VocalCard(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.title, self.body, self.share = "", "", None
        self.buttons = []
        self.hide()

    def show_card(self, title, body, actions=(), share=None):
        """actions — [(подпись, что сделать, вид кнопки)]."""
        self.title, self.body, self.share = title, body, share
        for item in self.buttons:
            item.hide()
            item.deleteLater()
        self.buttons = []
        for caption, slot, kind in actions:
            item = button(caption, kind, slot)
            item.setParent(self)
            item.show()
            self.buttons.append(item)
        self.arrange()
        self.show()
        self.raise_()
        self.update()

    def progress(self, share, body):
        self.share, self.body = share, body
        self.update()

    def text_height(self):
        metrics = QFontMetrics(face(12, 500))
        return metrics.boundingRect(0, 0, WIDE - 40, 400, Qt.TextWordWrap, self.body).height()

    def arrange(self):
        high = 56 + self.text_height() + (22 if self.share is not None else 0) + (58 if self.buttons else 16)
        parent = self.parentWidget()
        self.setGeometry(parent.width() - WIDE - 24, 76, WIDE, high)
        x = 20
        for item in self.buttons:
            item.adjustSize()
            item.setGeometry(x, high - 54, item.width(), 38)
            item.setStyleSheet("min-height: 36px; max-height: 36px; border-radius: 18px; padding: 0 16px;")
            item.adjustSize()
            x += item.width() + 8

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["ac"]), 1.5))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 20, 20)
        p.setPen(QColor(T["fg"]))
        p.setFont(face(15, 900, True))
        p.drawText(QRectF(20, 14, WIDE - 40, 28), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(QColor(T["mu"]))
        p.setFont(face(12, 500))
        high = self.text_height()
        p.drawText(QRectF(20, 48, WIDE - 40, high + 4), Qt.TextWordWrap, self.body)
        if self.share is not None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(QRectF(20, 58 + high, WIDE - 40, 8), 4, 4)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(20, 58 + high, max(8, (WIDE - 40) * self.share), 8), 4, 4)
