"""Подпись «Капсула»: версия, а под курсором выезжает «by BGASHEV»."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from . import __version__
from .brand import NAME
from .parts import font
from .widgets import T

HIGH, LEFT, RIGHT = 30, 31, 14
AUTHOR = "by BGASHEV"


class Signature(QAbstractButton):
    def __init__(self, parent):
        super().__init__(parent)
        self.version = f"{NAME} {__version__}"
        self.t = 0.0
        self.anim = QVariantAnimation(self)
        self.anim.setDuration(550)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.setCheckable(True)  # клик (и пробел) оставляет подпись раскрытой
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{self.version} {AUTHOR}")
        self.toggled.connect(lambda _: self._slide())
        self._step(0.0)

    def _widths(self):
        plain = QFontMetricsF(font(13, False)).horizontalAdvance(self.version)
        extra = QFontMetricsF(font(13)).horizontalAdvance(AUTHOR) + 9
        return plain, extra

    def _step(self, value):
        self.t = value
        plain, extra = self._widths()
        self.setFixedSize(round(LEFT + plain + extra * value + RIGHT) + 1, HIGH)
        self.update()

    def _slide(self, hover=None):
        hover = self.underMouse() if hover is None else hover
        goal = 1.0 if hover or self.isChecked() else 0.0
        self.anim.stop()
        self.anim.setStartValue(float(self.t))
        self.anim.setEndValue(goal)
        self.anim.start()

    def enterEvent(self, event):
        self._slide(True)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._slide(False)
        super().leaveEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        pill = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        dot = 4 * (1 + .35 * self.t)
        p.drawEllipse(QPointF(18, HIGH / 2), dot, dot)
        plain, extra = self._widths()
        p.setFont(font(13, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(LEFT, 0, plain + 2, HIGH), Qt.AlignVCenter, self.version)
        if self.t > .01:
            p.setClipRect(QRectF(LEFT + plain, 0, extra * self.t, HIGH))
            p.setOpacity(min(1.0, self.t))
            p.setFont(font(13))
            p.setPen(QColor(T["fg"]))
            p.drawText(QRectF(LEFT + plain + 9, 0, extra, HIGH), Qt.AlignVCenter, AUTHOR)
