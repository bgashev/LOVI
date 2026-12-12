"""Кнопка настроек в шапке окна."""
from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton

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


SPOT = (22, 62, 36, 36)   # одно место «←» на всех страницах программы


class HomeBack(BackButton):
    """Общая «←»: круг на подложке, всегда в одной точке и одного размера,
    где бы страница ни пыталась её поставить."""

    def __init__(self, tip="Назад · Esc"):
        super().__init__(tip, SPOT[2])
        self.setFixedSize(SPOT[2], SPOT[3])
        super().setGeometry(*SPOT)

    def setGeometry(self, *_):
        super().setGeometry(*SPOT)

    def move(self, *_):
        super().setGeometry(*SPOT)

    def setFixedSize(self, *_):
        super().setFixedSize(SPOT[2], SPOT[3])

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawEllipse(self.rect())
        p.end()
        super().paintEvent(event)


class NoNav(QPushButton):
    """Бывшая кнопка «Разделы»: по разделам ходят переключатель и «←». Места не занимает,
    но остаётся точкой у правого края, от которой страницы отсчитывают свои кнопки."""

    def setVisible(self, _):
        super().setVisible(False)

    def adjustSize(self):
        pass

    def setGeometry(self, x, y, w, h):
        super().setGeometry(x + w, y, 0, 0)
