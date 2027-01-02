"""Ползунок Cut в строгом стиле. Отдельно от theme: общий ползунок сам тянет кнопки из Cut."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter

from ..hotkey import art, panel
from ..studio import face, text
from ..viewers import stage
from ..widgets import T
from .theme import dark


class Fader(stage.Fader):
    """Ползунок Cut: тонкая линия и узкая ручка, как в цветовой студии."""

    NAME, BOX = 92, 50          # столбец слова и окошко числа: всё в одну строку

    def __init__(self, *args):
        super().__init__(*args)
        self.setFixedHeight(30)

    def wide(self):
        return True

    def named(self):
        words = QFontMetricsF(face(11.5, 500)).horizontalAdvance(self.title) + (21 if self.mark else 0)
        return max(self.NAME, round(words) + 8)

    def groove(self):
        left = self.named()
        return QRectF(left, 2, max(40, self.width() - left - self.BOX - 6), 26)

    def take(self, x):
        lane = self.groove()
        share = (x - lane.left() - 6) / max(1, lane.width() - 12)
        self.setValue(round(self.low + max(0.0, min(1.0, share)) * (self.high - self.low)))

    def paintEvent(self, _):
        with dark():
            p = QPainter(self)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            lane, left = self.groove(), 0
            if self.mark:
                if ":" in self.mark:
                    art.sign(p, self.mark, QRectF(0, 7, 16, 16), T["mu"], 2)
                else:
                    from ..screenrec.tiles import icon
                    icon(p, self.mark, QPointF(8, 15), T["mu"], 16)
                left = 21
            text(p, QRectF(left, 0, lane.left() - left - 4, 30), self.title, 11.5, QColor(T["mu"]), 500, align=panel.LEFT)
            value = QRectF(self.width() - self.BOX, 4, self.BOX, 22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["bg"]))
            p.drawRoundedRect(value, 5, 5)
            text(p, value, self.show_(self.now), 11.5, QColor(T["fg"]), 600)
            x = lane.left() + 6 + (lane.width() - 12) * (self.now - self.low) / max(1, self.high - self.low)
            mid, hot = lane.center().y(), self.underMouse() or self.held
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(QRectF(lane.left() + 6, mid - 1, lane.width() - 12, 2), 1, 1)
            p.setBrush(QColor(T["mu"]))
            p.drawRoundedRect(QRectF(lane.left() + 6, mid - 1, max(0.0, x - lane.left() - 6), 2), 1, 1)
            p.setBrush(QColor(T["ac2" if hot else "fg"]))
            p.drawRoundedRect(QRectF(x - 3, mid - 7, 6, 14), 2, 2)
