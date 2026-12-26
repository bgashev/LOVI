"""Кольцо «сколько памяти разговора занято»: появляется, когда разговор уже длинный."""
from PySide6.QtCore import QRectF, Qt, QVariantAnimation, QEasingCurve
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton

from ..widgets import T
from . import lens

AMBER = "#F5A524"


class CtxRing(QAbstractButton):
    SHOW = .4   # с какой заполненности кольцо появляется

    def __init__(self, slot):
        super().__init__()
        self.value = 0.0
        self.shown = 0.0
        self.setFixedSize(36, 36)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: slot())
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(320)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.grow)
        self.hide()

    def grow(self, value):
        self.shown = float(value)
        self.update()

    def set(self, ratio):
        ratio = max(0.0, min(1.0, ratio))
        want = ratio >= self.SHOW
        self.value = ratio
        percent = round(ratio * 100)
        self.setToolTip(f"Память разговора занята на {percent}%. "
                        + ("Нажми, чтобы сжать начало." if ratio >= .7 else
                           "Старое сожмётся само, когда место кончится."))
        self.setAccessibleName(self.toolTip())
        if want and not self.isVisible():
            self.show()
        if want != (self.fade.endValue() == 1.0):
            self.fade.stop()
            self.fade.setStartValue(self.shown)
            self.fade.setEndValue(1.0 if want else 0.0)
            self.fade.start()
        self.update()
        if not want and self.shown <= .01:
            self.hide()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(self.shown)
        box = QRectF(self.rect()).adjusted(9, 9, -9, -9)
        if self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(lens.tint("fg", .08))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        track = QColor(T["fg"])
        track.setAlphaF(.14)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(track, 2.4))
        p.drawEllipse(box)
        colour = QColor(AMBER if self.value >= .8 else T["ac"])
        p.setPen(QPen(colour, 2.6, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(box, 90 * 16, -int(self.value * 360 * 16))
        p.end()
