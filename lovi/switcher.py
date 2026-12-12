"""Переключатель «LOVI AI / Инструменты» в шапке окна.

На главных страницах — с подписями. Внутри инструмента сворачивается до двух значков,
чтобы не спорить с названием и кнопками инструмента; вышли — подписи возвращаются."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .parts import font
from .widgets import T

AI, TOOLS = 0, 1
NAMES = ("LOVI AI", "Инструменты")
HIGH, PAD = 36, 3
WIDE, ICON = 132, 42   # ширина сегмента с подписью и без


def spark(p, at, size, colour):
    """Четырёхлучевая искра — значок LOVI AI."""
    def star(centre, r):
        path = QPainterPath(centre + QPointF(0, -r))
        for k in range(4):
            a = math.pi / 2 * (k + 1) - math.pi / 2
            end = centre + QPointF(math.cos(a) * r, math.sin(a) * r)
            path.quadTo(centre, end)
        return path
    p.setPen(Qt.NoPen)
    p.setBrush(colour)
    p.drawPath(star(at + QPointF(-1, 1), size))
    p.drawPath(star(at + QPointF(size * .85, -size * .7), size * .45))


def tiles(p, at, size, colour):
    p.setPen(QPen(colour, 1.7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    side = size * .78
    for x in (-side - 1, 1):
        for y in (-side - 1, 1):
            p.drawRoundedRect(QRectF(at.x() + x, at.y() + y, side, side), 2, 2)


class Switcher(QWidget):
    picked = Signal(int)

    def __init__(self, parent):
        super().__init__(parent)
        self.current, self.folded = AI, False
        self.slide, self.fold, self.over = 0.0, 0.0, -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("LOVI AI и инструменты")
        self.moving = self.animation(lambda v: self.put("slide", v))
        self.folding = self.animation(lambda v: self.put("fold", v))
        self.place()

    def animation(self, step):
        a = QVariantAnimation(self)
        a.setDuration(420)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.valueChanged.connect(lambda v: step(float(v)))
        return a

    def put(self, name, value):
        setattr(self, name, value)
        if name == "fold":
            self.place()
        self.update()

    def go(self, animation, start, end):
        animation.stop()
        if not self.isVisible():
            animation.valueChanged.emit(end)
            return
        animation.setStartValue(float(start))
        animation.setEndValue(float(end))
        animation.start()

    def set(self, current, folded):
        if current != self.current:
            self.current = current
            self.go(self.moving, self.slide, current)
        if folded != self.folded:
            self.folded = folded
            self.go(self.folding, self.fold, 1.0 if folded else 0.0)
        for i, name in enumerate(NAMES):
            if folded and i == self.over:
                self.setToolTip(name)

    def segment(self):
        return WIDE + (ICON - WIDE) * self.fold

    def place(self):
        width = round(self.segment() * 2 + PAD * 2)
        self.setFixedSize(width, HIGH)
        if self.parentWidget():
            self.move((self.parentWidget().width() - width) // 2, 8)

    def box(self, i):
        each = self.segment()
        return QRectF(PAD + i * each, PAD, each, HIGH - PAD * 2)

    def index(self, pos):
        return AI if pos.x() < self.width() / 2 else TOOLS

    def mouseMoveEvent(self, event):
        over = self.index(event.position())
        if over != self.over:
            self.over = over
            self.setToolTip(NAMES[over] if self.folded else "")
            self.update()

    def leaveEvent(self, _):
        self.over = -1
        self.update()

    def mousePressEvent(self, event):
        pass   # не тащим окно за переключатель

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.index(event.position()))

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            return self.picked.emit(AI if event.key() == Qt.Key_Left else TOOLS)
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            return self.picked.emit(1 - self.current)
        super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        whole = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["ac"] if self.hasFocus() else T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(whole, whole.height() / 2, whole.height() / 2)
        first, second = self.box(0), self.box(1)
        pill = first.translated((second.x() - first.x()) * self.slide, 0)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
        words = max(0.0, 1.0 - self.fold * 1.8)   # подписи гаснут раньше, чем сойдутся значки
        for i, name in enumerate(NAMES):
            here = self.box(i)
            near = max(0.0, 1.0 - abs(self.slide - i))
            off = QColor(T["fg" if self.over == i else "mu"])
            on = QColor(T["bg"])
            colour = QColor(*(round(a + (b - a) * near) for a, b in
                              zip(off.getRgb()[:3], on.getRgb()[:3])))
            p.setFont(font(12, True))
            wide = p.fontMetrics().horizontalAdvance(name)
            left = here.center().x() - (15 + 7 + wide) / 2 * words - 7.5 * (1 - words)
            at = QPointF(left + 7.5, here.center().y())
            (spark if i == AI else tiles)(p, at, 6.5, colour)
            if words > 0:
                p.setOpacity(words)
                p.setPen(colour)
                p.drawText(QRectF(left + 22, here.y(), wide + 4, here.height()),
                           Qt.AlignLeft | Qt.AlignVCenter, name)
                p.setOpacity(1)
        p.end()
