"""«Кивок»: короткое движение значка, когда курсор заходит на кнопку."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QPushButton

from .widgets import T

MS = 450


class Nod:
    """Время кивка от 0 до 1; в покое 0."""

    def __init__(self, widget):
        self.widget, self.t = widget, 0.0
        self.anim = QVariantAnimation(widget)
        self.anim.setStartValue(0.0)
        self.anim.setEndValue(1.0)
        self.anim.setDuration(MS)
        self.anim.setEasingCurve(QEasingCurve.InOutSine)
        self.anim.valueChanged.connect(self._step)

    def start(self):
        if self.anim.state() != QVariantAnimation.Running:  # дрожание курсора не сбивает кивок
            self.anim.start()

    def _step(self, value):
        self.t = value if value < 1 else 0.0
        self.widget.update()

    def lift(self, height=4):
        return -height * math.sin(math.pi * self.t)

    def swing(self):
        """Наклон в градусах: влево, чуть вправо и на место."""
        marks = ((0, 0), (.35, -12), (.7, 6), (1, 0))
        for (a, x), (b, y) in zip(marks, marks[1:]):
            if self.t <= b:
                return x + (y - x) * (self.t - a) / (b - a)
        return 0.0


class ArrowButton(QPushButton):
    """Круглая кнопка со стрелкой в поле ссылки."""

    def __init__(self, slot):
        super().__init__()
        self.setObjectName("arrow")
        self.setCursor(Qt.PointingHandCursor)
        self.setAutoDefault(False)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(46, 46)
        self.nod = Nod(self)
        self.clicked.connect(lambda _=False: slot())

    def enterEvent(self, event):
        self.nod.start()
        super().enterEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2" if self.underMouse() else "ac"]))
        p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["fg"]), 1.5))
            p.drawEllipse(rect.adjusted(1, 1, -1, -1))
        p.translate(rect.center() + QPointF(0, self.nod.lift()))
        arrow = QPainterPath(QPointF(0, 7))
        arrow.lineTo(0, -7)
        arrow.moveTo(-6, -1)
        arrow.lineTo(0, -7)
        arrow.lineTo(6, -1)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on"]), 2.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(arrow)
