"""Уведомление о сообщении: капля падает сверху и растекается в плашку."""
from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtWidgets import QApplication, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square
from .view import avatar

HIGH, WIDEST = 54, 344
NIGHT, PALE, DIM = "#141210", "#F5F1EB", "#B9B1A8"


def span(t, start, end):
    return max(0.0, min(1.0, (t - start) / (end - start)))


def wide_for(name, line):
    longest = max(QFontMetrics(face(13, 800)).horizontalAdvance(name), QFontMetrics(face(12, 500)).horizontalAdvance(line))
    return max(230, min(WIDEST, longest + 118))


def shape(t, center, top, wide):
    """Где капля в миг t: падает точкой, набухает кругом, растекается в плашку."""
    ease = QEasingCurve(QEasingCurve.OutCubic).valueForProgress
    fall = ease(span(t, 0, .32))
    size = 14 + (HIGH - 14) * fall
    spread = QEasingCurve(QEasingCurve.OutBack).valueForProgress(span(t, .44, .96))
    across = size + (wide - size) * spread
    return QRectF(center - across / 2, top - 22 + 22 * fall, across, size)


def paint_drop(p, t, center, top, name, line, wide, over=False):
    pill = shape(t, center, top, wide)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 38))
    p.drawRoundedRect(pill.translated(0, 5), pill.height() / 2, pill.height() / 2)
    p.setBrush(QColor(NIGHT))
    p.drawRoundedRect(pill, pill.height() / 2, pill.height() / 2)
    shown = span(t, .68, 1.0)
    if not shown:
        return
    p.save()
    p.setOpacity(p.opacity() * shown)
    y = pill.y() + (1 - shown) * 5
    avatar(p, QRectF(pill.x() + 8, y + 8, 38, 38), name, True, NIGHT)
    room = pill.width() - 108
    text(p, QRectF(pill.x() + 56, y + 9, room, 18), name, 13, PALE, 800, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
    text(p, QRectF(pill.x() + 56, y + 28, room, 17), line, 12, DIM, 500, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
    act = square(pill.right() - 27, y + HIGH / 2, 36 if over else 34)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["ac"]))
    p.drawEllipse(act)
    icon(p, "reply", square(act.center().x(), act.center().y(), 16), "#FFFFFF", 2.2)
    p.restore()


class Toast(QWidget):
    def __init__(self):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(WIDEST + 32, HIGH + 34)
        self.name = self.line = ""
        self.open = lambda: None
        self.t, self.wide, self.over = 0.0, 260, False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.leave)
        self.flow = QVariantAnimation(self)
        self.flow.setStartValue(0.0)
        self.flow.setEndValue(1.0)
        self.flow.valueChanged.connect(self.step)
        self.flow.finished.connect(self.landed)

    def step(self, value):
        self.t = float(value)
        self.update()

    def landed(self):
        if self.flow.direction() == QVariantAnimation.Backward:
            self.hide()

    def tell(self, name, line, open):
        self.name, self.line, self.open = name, line, open
        self.wide = wide_for(name, line)
        self.setAccessibleName(f"{name}: {line}")
        area = QApplication.primaryScreen().availableGeometry()
        self.move(area.center().x() - self.width() // 2, area.top() + 4)
        leaving = self.flow.direction() == QVariantAnimation.Backward
        if not self.isVisible() or leaving:           # висит — просто меняем слова, не роняя заново
            self.flow.stop()
            self.flow.setDirection(QVariantAnimation.Forward)
            self.flow.setDuration(820)
            self.t = 0.0
            self.show()
            self.flow.start()
        self.update()
        self.timer.start(5000)

    def leave(self):
        self.flow.stop()
        self.flow.setDirection(QVariantAnimation.Backward)
        self.flow.setDuration(420)
        self.flow.start()

    def enterEvent(self, _):                       # пока читают, не убегаем
        self.over = True
        self.timer.stop()
        self.update()

    def leaveEvent(self, _):
        self.over = False
        if self.isVisible():
            self.timer.start(2000)
        self.update()

    def mousePressEvent(self, event):
        if not shape(self.t, self.width() / 2, 12, self.wide).contains(event.position()):
            return
        self.timer.stop()
        self.flow.stop()
        self.hide()
        if event.button() == Qt.LeftButton:       # правая кнопка — просто убрать
            self.open()

    def paintEvent(self, _):
        paint_drop(painter(self), self.t, self.width() / 2, 12, self.name, self.line, self.wide, self.over)
