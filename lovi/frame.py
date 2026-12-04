"""Бесшовная рамка: окно без полосы заголовка."""
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt, QVariantAnimation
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
    SIZE = 18  # размер капли постоянный, под курсором проявляется только значок

    def __init__(self, kind, tip, parent):
        super().__init__(parent)
        self.kind, self.grow = kind, 0.0
        self.size_ = self.SIZE
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)  # кнопки окна не перехватывают фокус

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        close = self.kind == "close"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac" if close else "soft"]))
        c = QPointF(self.width() / 2, self.height() / 2)
        p.drawEllipse(c, self.size_ / 2, self.size_ / 2)
        alpha = max(0.0, min(1.0, self.grow))
        if alpha < .05:
            return
        p.setOpacity(alpha)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["on" if close else "fg"]), 2, Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.translate(c)
        p.scale(self.size_ / self.SIZE * .8, self.size_ / self.SIZE * .8)
        p.translate(-c)
        if self.kind == "min":
            p.drawLine(c + QPointF(-5, 0), c + QPointF(5, 0))
        elif self.kind == "max":
            p.drawRoundedRect(QRectF(c.x() - 4.5, c.y() - 4.5, 9, 9), 2.5, 2.5)
        else:
            p.drawLine(c + QPointF(-4, -4), c + QPointF(4, 4))
            p.drawLine(c + QPointF(4, -4), c + QPointF(-4, 4))


class Drops(QWidget):
    """Три капли управления окном: под курсором проявляются значки."""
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
            i, step = len(self.items), Drop.SIZE + 10
            # область нажатия чуть шире самой капли
            item.setGeometry(self.WIDTH - (3 - i) * step + 5, 0, step, self.HEIGHT)
            self.items.append(item)

    def big(self, on):
        """В больших инструментах капли крупнее, а область нажатия 44 пикселя."""
        step, size, width = (44, 24, 140) if on else (Drop.SIZE + 10, Drop.SIZE, self.WIDTH)
        self.setFixedSize(width, 44 if on else self.HEIGHT)
        for i, item in enumerate(self.items):
            item.size_ = size
            item.setGeometry(width - (3 - i) * step + (0 if on else 5), 0, step, self.height())
            item.update()

    def _to(self, target):
        if self.anim:
            self.anim.stop()
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.grow))
        self.anim.setEndValue(target)
        self.anim.setDuration(180)
        self.anim.setEasingCurve(QEasingCurve.OutCubic)
        self.anim.valueChanged.connect(self._step)
        self.anim.start()

    def _step(self, value):
        self.grow = value
        for item in self.items:
            item.grow = value
            item.update()

    def enterEvent(self, _):
        self._to(1.0)

    def leaveEvent(self, _):
        self._to(0.0)


class Grip(QWidget):
    """Невидимая кромка, за которую меняют размер окна."""

    def __init__(self, parent, edges, cursor):
        super().__init__(parent)
        self.edges = edges
        self.setCursor(cursor)
        self.held = None  # (мышь, окно) в начале ручного изменения размера

    def mousePressEvent(self, event):
        handle = self.window().windowHandle()
        if event.button() == Qt.LeftButton and handle:
            if not handle.startSystemResize(self.edges):  # macOS так не умеет: тянем сами
                self.held = (event.globalPosition().toPoint(), self.window().geometry())

    def mouseMoveEvent(self, event):
        if not self.held:
            return
        start, box = self.held
        moved = event.globalPosition().toPoint() - start
        self.window().setGeometry(resized(box, moved.x(), moved.y(), self.edges,
                                          self.window().minimumSize()))

    def mouseReleaseEvent(self, _):
        self.held = None


def resized(box, dx, dy, edges, smallest):
    """Новые границы окна, если тянуть за указанные кромки; не меньше наименьшего размера."""
    result = QRect(box)
    if edges & Qt.LeftEdge:
        result.setLeft(min(box.left() + dx, box.right() - smallest.width() + 1))
    if edges & Qt.RightEdge:
        result.setRight(max(box.right() + dx, box.left() + smallest.width() - 1))
    if edges & Qt.TopEdge:
        result.setTop(min(box.top() + dy, box.bottom() - smallest.height() + 1))
    if edges & Qt.BottomEdge:
        result.setBottom(max(box.bottom() + dy, box.top() + smallest.height() - 1))
    return result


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
