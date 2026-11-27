"""Бесшовная рамка: окно без полосы заголовка."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from .widgets import T, window_shape

GRIP, CORNER = 6, 14


class Edge(QWidget):
    """Тонкий контур окна и жидкая полоска загрузки снизу. Клики пропускает."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.value, self.done = None, False

    def set_progress(self, value, done=False):
        if (value, done) != (self.value, self.done):
            self.value, self.done = value, done
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = window_shape(self.rect())
        if self.value is not None:
            p.save()
            p.setClipPath(shape)
            width = self.width() * max(.03, min(1.0, self.value))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok" if self.done else "ac"]))
            p.drawRoundedRect(QRectF(-6, self.height() - 5, width + 6, 10), 5, 5)
            p.restore()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(Qt.NoBrush)
        p.drawPath(window_shape(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)))


class Drop(QAbstractButton):
    def __init__(self, kind, tip, parent):
        super().__init__(parent)
        self.kind, self.grow = kind, 0.0
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        close = self.kind == "close"
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac" if close else "soft"]))
        p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1) if self.hasFocus()
                      else QRectF(self.rect()))
        alpha = max(0.0, min(1.0, self.grow))
        if alpha < .05:
            return
        p.setOpacity(alpha)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on" if close else "fg"]), 2, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        c = QPointF(self.width() / 2, self.height() / 2)
        if self.kind == "min":
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
        elif self.kind == "max":
            p.drawRoundedRect(QRectF(c.x() - 4.5, c.y() - 4.5, 9, 9), 2.5, 2.5)
        else:
            p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
            p.drawLine(c + QPointF(4, -4), c + QPointF(-4, 4))


class Drops(QWidget):
    """Три капли управления окном, вырастают под курсором."""
    WIDTH, HEIGHT = 112, 42

    def __init__(self, parent, minimize, maximize, close):
        super().__init__(parent)
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setAttribute(Qt.WA_Hover)
        self.grow, self.anim = 0.0, None
        self.items = []
        for kind, tip, slot in (("min", "Свернуть", minimize), ("max", "Во весь экран", maximize),
                                ("close", "Закрыть", close)):
            item = Drop(kind, tip, self)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            item.installEventFilter(self)
            self.items.append(item)
        self._step(0.0)

    def _to(self, target):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.grow))
        self.anim.setEndValue(target)
        self.anim.setDuration(320)
        self.anim.setEasingCurve(QEasingCurve.OutBack)
        self.anim.valueChanged.connect(self._step)
        self.anim.start()

    def _step(self, value):
        self.grow = value
        size = max(18, min(31, round(18 + 12 * value)))
        for i, item in enumerate(self.items):
            item.grow = value
            item.setGeometry(self.WIDTH - (3 - i) * size - (2 - i) * 10,
                             round(self.HEIGHT / 2 - size / 2), size, size)
            item.update()

    def enterEvent(self, _):
        self._to(1.0)

    def leaveEvent(self, _):
        self._to(0.0)

    def eventFilter(self, _, event):
        if event.type() == event.Type.FocusIn:
            self._to(1.0)
        elif event.type() == event.Type.FocusOut and not self.underMouse():
            self._to(0.0)
        return False


class Grip(QWidget):
    """Невидимая кромка, за которую меняют размер окна."""

    def __init__(self, parent, edges, cursor):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.LeftButton and handle:
            handle.startSystemResize(self.edges)


def make_grips(parent):
    left, right, top, bottom = Qt.LeftEdge, Qt.RightEdge, Qt.TopEdge, Qt.BottomEdge
    kinds = [(left, Qt.SizeHorCursor), (right, Qt.SizeHorCursor), (top, Qt.SizeVerCursor),
             (bottom, Qt.SizeVerCursor), (left | top, Qt.SizeFDiagCursor),
             (right | bottom, Qt.SizeFDiagCursor), (right | top, Qt.SizeBDiagCursor),
             (left | bottom, Qt.SizeBDiagCursor)]
    return [Grip(parent, edges, cursor) for edges, cursor in kinds]


def place_grips(grips, w, h):
    g, c = GRIP, CORNER
    boxes = [(0, c, g, h - 2 * c), (w - g, c, g, h - 2 * c), (c, 0, w - 2 * c, g),
             (c, h - g, w - 2 * c, g), (0, 0, c, c), (w - c, h - c, c, c),
             (w - c, 0, c, c), (0, h - c, c, c)]
    for grip, box in zip(grips, boxes):
        grip.setGeometry(*box)
