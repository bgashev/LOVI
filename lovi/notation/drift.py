"""Окошки над листом: появляются и уходят мягко, на экране всегда одно.

Открытое окошко сразу настоящее (по нему можно щёлкать), прозрачность снимается на ходу.
Закрытое прячется сразу, а тает его снимок: логике не нужно ждать конца движения."""
from PySide6.QtCore import QEasingCurve, QPoint, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QGraphicsOpacityEffect, QWidget

from ..smart import halt
from ..widgets import animate, reduced_motion

COME, LEAVE, SWAP, AWAY = 230, 170, 110, 10


class Ghost(QWidget):
    """Снимок ушедшего окошка."""

    def __init__(self, item):
        super().__init__(item.parentWidget())
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.shot, self.t = item.grab(), getattr(item, "_seen", 1.0)
        box = item.geometry()
        self.setGeometry(box.adjusted(0, -AWAY, 0, 0))

    def step(self, t):
        self.t = t
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setOpacity(self.t)
        p.drawPixmap(0, AWAY * self.t, self.shot)
        p.end()


def settle(item):
    """Остановить движение: окошко стоит на месте и непрозрачно."""
    halt(getattr(item, "_drift", None))
    item._drift = None
    item._seen = 1.0
    if item.graphicsEffect() is not None:
        item.setGraphicsEffect(None)
    if getattr(item, "_base", None) is not None and item.pos() == item._last:
        item.move(item._base)
    item._base = None


def come(item, delay=0):
    """Окошко уже показано и стоит на месте: проявить его."""
    settle(item)
    if reduced_motion():
        return
    veil = QGraphicsOpacityEffect(item)
    veil.setOpacity(0.0)
    item.setGraphicsEffect(veil)
    item._seen, item._base = 0.0, item.pos()
    item._last = item._base - QPoint(0, AWAY)
    item.move(item._last)

    def step(t):
        if item.graphicsEffect() is not veil:
            return
        item._seen = t
        veil.setOpacity(t)
        if item._base is not None and item.pos() == item._last:
            item._last = item._base - QPoint(0, round(AWAY * (1 - t)))
            item.move(item._last)
        else:                                    # окно растянули: место уже новое
            item._base = None

    def go():
        if item.graphicsEffect() is veil and not item.isHidden():
            item._drift = animate(item, 0.0, 1.0, COME, step, QEasingCurve.OutCubic, lambda: item.graphicsEffect() is veil and settle(item))
    QTimer.singleShot(delay, item, go) if delay else go()


def leave(item, quick=False):
    """Спрятать окошко: растает его снимок."""
    if item.isHidden():
        return
    if reduced_motion() or not item.isVisible():
        settle(item)
        return item.hide()
    halt(getattr(item, "_drift", None))
    seen, at = getattr(item, "_seen", 1.0), item.pos()
    settle(item)
    ghost = Ghost(item)
    ghost.t = seen
    item.hide()
    ghost.move(at - QPoint(0, AWAY))
    ghost.show()
    ghost.raise_()
    animate(ghost, seen, 0.0, SWAP if quick else LEAVE, ghost.step, QEasingCurve.OutQuad, ghost.deleteLater)
