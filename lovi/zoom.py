"""Плавное разворачивание и сворачивание окна.

Живое изменение размера прозрачного окна дёргается, поэтому настоящее окно на треть секунды
прячется, а поверх экрана растягивается его снимок и по пути перетекает в снимок нового вида.
"""
from PySide6.QtCore import QEasingCurve, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from .widgets import animate

_leaving = set()     # отыгравшие снимки: удалять их прямо из сигнала собственной анимации нельзя


class Zoom(QWidget):
    def __init__(self, window, done):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.window_, self.done = window, done
        self.over, self.anim = False, None
        self.t = 0.0
        self.new = None
        screen = window.screen().geometry()
        self.begin = self.end = window.geometry()
        self.setGeometry(screen.united(self.begin))
        self.round = (0, 0) if window.isMaximized() else (24, 24)
        self.old = window.grab()

    def start(self):
        window = self.window_
        grow = not window.isMaximized()
        self.round = (24, 0) if grow else (0, 24)
        self.show()
        self.repaint()  # снимок уже на экране: окно можно прятать без мигания
        window.setWindowOpacity(0.0)
        window.showMaximized() if grow else window.showNormal()
        self.wait(10)

    def wait(self, tries):
        """Система меняет размер не мгновенно: ждём, пока окно доедет."""
        def check():
            if self.over:
                return
            if self.window_.geometry() == self.begin and tries:
                return self.wait(tries - 1)
            self.end = QRect(self.window_.geometry())
            self.new = self.window_.grab()
            self.anim = animate(self, 0.0, 1.0, 380, self._step, QEasingCurve.InOutCubic,
                                self.finish)

        QTimer.singleShot(30, self, check)

    def _step(self, value):
        self.t = value
        self.update()

    def frame(self) -> QRectF:
        a, b, t = QRectF(self.begin), QRectF(self.end), self.t
        rect = QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t,
                      a.width() + (b.width() - a.width()) * t,
                      a.height() + (b.height() - a.height()) * t)
        return rect.translated(-self.x(), -self.y())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        rect = self.frame()
        radius = self.round[0] + (self.round[1] - self.round[0]) * self.t
        shape = QPainterPath()
        shape.addRoundedRect(rect, radius, radius)
        p.setClipPath(shape)
        old = QRectF(self.old.rect())
        if self.new is None:
            p.drawPixmap(rect, self.old, old)
            return
        p.drawPixmap(rect, self.new, QRectF(self.new.rect()))
        fade = 1.0 - min(1.0, max(0.0, (self.t - .15) / .6))
        if fade:
            p.setOpacity(fade)
            p.drawPixmap(rect, self.old, old)

    def finish(self):
        if self.over:
            return
        self.over = True
        self.window_.setWindowOpacity(1.0)
        self.window_.update()
        _leaving.add(self)
        QTimer.singleShot(50, self, self.retire)  # даём окну нарисоваться под снимком
        self.done()

    def retire(self):
        self.close()
        self.old = self.new = None
        QTimer.singleShot(0, lambda: _leaving.discard(self))
