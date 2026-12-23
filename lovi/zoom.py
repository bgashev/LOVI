"""Плавное разворачивание и сворачивание окна.

Живое изменение размера прозрачного окна дёргается, поэтому настоящее окно на треть секунды
прячется, а поверх экрана растягивается его снимок и по пути перетекает в снимок нового вида.
Мелькать нечему, пока соблюдается порядок: снимок уже на экране — прячем окно; окно уже на
экране — растворяем снимок. «На экране» — значит система собрала кадр, а не просто мы нарисовали.
"""
import sys

from PySide6.QtCore import QEasingCurve, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from .widgets import animate

def shown():
    """Дождаться, пока Windows выведет нарисованное: два кадра. На других системах хватает своего ожидания."""
    if sys.platform == "win32":
        try:
            import ctypes
            for _ in range(2):
                ctypes.windll.dwmapi.DwmFlush()
        except (OSError, AttributeError):
            pass


def own_motion(window):
    """Отключить системную анимацию разворота: она играла бы поверх нашей."""
    if sys.platform == "win32":
        try:
            import ctypes
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(int(window.winId())), 3, ctypes.byref(on), ctypes.sizeof(on))
        except (OSError, AttributeError):
            pass


_leaving = set()     # отыгравшие снимки: удалять их прямо из сигнала собственной анимации нельзя


class Zoom(QWidget):
    def __init__(self, window, done):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint
                         | Qt.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.window_, self.done = window, done
        self.over, self.anim, self.fade = False, None, 1.0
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
        own_motion(window)
        self.show()
        self.repaint()
        QTimer.singleShot(16, self, lambda: self.swap(grow))

    def swap(self, grow):
        if self.over:
            return
        window = self.window_
        shown()                          # снимок уже на экране: окно можно прятать без мигания
        halo = getattr(window, "halo", None)
        if halo is not None:
            halo.hide()                  # тень вернётся вместе с окном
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
            QTimer.singleShot(16, self, fly)      # окну ещё один круг событий: разложить содержимое

        def fly():
            if self.over:
                return
            self.end = QRect(self.window_.geometry())
            if hasattr(self.window_, "settle"):
                self.window_.settle()             # всё, что ехало, уже на местах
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
        if self.fade < 1.0:                       # прощание: ровно то же, что под нами, только тает
            p.setOpacity(max(self.fade, 0.0))
            if self.new is not None:
                p.setClipPath(self.shape(self.frame(), self.round[1]))
                p.drawPixmap(self.frame(), self.new, QRectF(self.new.rect()))
            return
        rect = self.frame()
        radius = self.round[0] + (self.round[1] - self.round[0]) * self.t
        p.setClipPath(self.shape(rect, radius))
        fade = 1.0 - min(1.0, max(0.0, (self.t - .12) / .43))
        if self.new is not None and fade < 1.0:   # обе картинки рисуем, только пока они сменяются
            p.drawPixmap(rect, self.new, QRectF(self.new.rect()))
        if fade or self.new is None:
            p.setOpacity(fade if self.new is not None else 1.0)
            p.drawPixmap(rect, self.old, QRectF(self.old.rect()))

    @staticmethod
    def shape(rect, radius):
        path = QPainterPath()
        path.addRoundedRect(rect, radius, radius)
        return path

    def finish(self):
        if self.over:
            return
        self.over = True
        self.window_.setWindowOpacity(1.0)
        self.window_.repaint()
        _leaving.add(self)
        QTimer.singleShot(32, self, self.melt)    # окно нарисовалось под снимком — снимок тает
        self.done()

    def melt(self):
        shown()
        animate(self, 1.0, 0.0, 140, self.melted, QEasingCurve.InOutQuad, self.retire)

    def melted(self, value):
        self.fade = value
        self.update()

    def retire(self):
        self.close()
        self.old = self.new = None
        QTimer.singleShot(0, lambda: _leaving.discard(self))
