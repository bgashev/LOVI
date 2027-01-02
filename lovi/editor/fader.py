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

    def wide(self):
        """В строку — только если слово и значение помещаются рядом с ползунком, а не налезают друг на друга."""
        spare = self.width() - stage.LONG - 14 - (23 if self.mark else 0)
        words = QFontMetricsF(face(12, 500)).horizontalAdvance(self.title) + QFontMetricsF(face(12, 600)).horizontalAdvance("−100%")
        return super().wide() and spare >= words + 14

    def paintEvent(self, _):
        with dark():
            p = QPainter(self)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            lane, wide, left = self.groove(), self.wide(), 0
            top = 16 if wide else 0
            if self.mark:
                if ":" in self.mark:
                    art.sign(p, self.mark, QRectF(0, top + 1, 16, 16), T["mu"], 2)
                else:
                    from ..screenrec.tiles import icon
                    icon(p, self.mark, QPointF(8, top + 9), T["mu"], 16)
                left = 23
            value = self.show_(self.now)
            room = self.width() - (stage.LONG + 14 if wide else 0)
            text(p, QRectF(left, top, room - left, 18), self.title, 12, QColor(T["mu"]), 500, align=panel.LEFT)
            span = QFontMetricsF(face(12, 600)).horizontalAdvance(value) + 2
            text(p, QRectF(room - span, top, span, 18), value, 12, QColor(T["fg"]), 600, align=panel.LEFT)
            x = lane.left() + 22 + (lane.width() - 44) * (self.now - self.low) / max(1, self.high - self.low)
            mid, hot = lane.center().y(), self.underMouse() or self.held
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["line"]))
            p.drawRoundedRect(QRectF(lane.left() + 22, mid - 1, lane.width() - 44, 2), 1, 1)
            p.setBrush(QColor(T["mu"]))
            p.drawRoundedRect(QRectF(lane.left() + 22, mid - 1, max(0.0, x - lane.left() - 22), 2), 1, 1)
            p.setBrush(QColor(T["ac2" if hot else "fg"]))
            p.drawRoundedRect(QRectF(x - 4, mid - 9, 8, 18), 3, 3)
