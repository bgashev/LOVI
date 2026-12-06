"""Кнопка настроек в шапке окна."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from .livebutton import LiveButton
from .widgets import T


class GearButton(LiveButton):
    """Настройки: две черты с колечками, под курсором колечки меняются местами."""

    def __init__(self, tip, size=34):
        super().__init__("gear", tip, size)

    def paint_icon(self, p, center):
        path = QPainterPath()
        for y, x, move in ((-4.5, -3.0, 6.0), (4.5, 3.0, -6.0)):
            knob, r = x + move * self.hover, 2.6
            path.moveTo(-8, y)
            path.lineTo(knob - r, y)
            path.moveTo(knob + r, y)
            path.lineTo(8, y)
            path.addEllipse(QPointF(knob, y), r, r)
        p.save()
        p.translate(center)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg"]), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(path)
        p.restore()


class BackButton(LiveButton):
    """Назад: стрелка влево, под курсором чуть уезжает."""

    def __init__(self, tip, size=34):
        super().__init__("back", tip, size)

    def paint_icon(self, p, center):
        p.save()
        p.translate(center.x() - 1.5 * self.hover, center.y())
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["fg"]), 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawLine(QPointF(7, 0), QPointF(-7, 0))
        p.drawLine(QPointF(-1.5, -5.5), QPointF(-7, 0))
        p.drawLine(QPointF(-1.5, 5.5), QPointF(-7, 0))
        p.restore()
