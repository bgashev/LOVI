"""Открытие инструмента без рывка.

Нажали: прежний экран замирает снимком, под ним инструмент собирается, рисуется в первый раз и снимается сам. Только потом
начинается движение, и в нём лишь две готовые картинки: считать нечего, терять кадры не на чем. Окно подрастает там же, плавно."""
import time

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPixmap, QRegion
from PySide6.QtWidgets import QWidget

from .smart import halt
from .widgets import T, animate, corner, reduced_motion, window_shape

LONG, GROWS = 400, 480          # мс: обычное открытие и вместе с ростом окна
SLOW = 220                      # мс: собирается дольше — сначала заставка со значком инструмента
ALIVE = ("QWebEngineView", "QVideoWidget", "QOpenGLWidget")     # такое в снимок не попадает: показываем настоящим


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def mix(a, b, t):
    return a + (b - a) * t


class Curtain(QWidget):
    @classmethod
    def over(cls, box):
        """Снять то, что на экране сейчас. None — двигать незачем: окна не видно или человек просил поменьше движения."""
        if reduced_motion() or not box.isVisible() or not box.window().isVisible() or box.window().isMinimized():
            return None
        return cls(box)

    def __init__(self, box):
        super().__init__(box)
        self.box, self.old, self.new, self.page, self.t, self.anim, self.trip = box, box.grab(), None, None, 0.0, None, None
        self.least = None               # (окно, меньше чего ему нельзя): узнаем в конце, чтобы оно не прыгнуло
        self.born = time.monotonic()
        self.setGeometry(box.rect())
        self.show()

    def grow(self, host, goal):
        """Окну нужен другой размер: поедет вместе с движением."""
        self.trip = host, QRect(host.geometry()), QRect(goal)

    def go(self, page, done):
        """Страница собрана и стоит под нами."""
        self.page, self.done = page, done
        self.raise_()
        QTimer.singleShot(0, self, self.begin)

    def begin(self):
        page = self.page
        if page is None or self.anim is not None or self.box is None:
            return
        size = self.trip[2].size() if self.trip else self.box.size()
        page.setGeometry(0, 0, size.width(), size.height())
        if not any(item.inherits(name) for name in ALIVE for item in page.findChildren(QWidget) if item.isVisibleTo(page)):
            self.new = self.portrait(page)                               # первый показ всегда самый дорогой: он случился здесь, пока всё стоит
            page.setUpdatesEnabled(False)
        self.cost = (time.monotonic() - self.born) * 1000
        self.anim = animate(self, 0.0, 1.0, GROWS if self.trip else LONG, self.step, QEasingCurve.Linear, self.finish)

    @staticmethod
    def portrait(page):
        """Снимок на цвете окна: сама страница прозрачная, и обычный снимок подложил бы под неё серое."""
        k = page.devicePixelRatioF()
        pix = QPixmap(round(page.width() * k), round(page.height() * k))
        pix.setDevicePixelRatio(k)
        pix.fill(QColor(T["bg"]))
        page.render(pix, QPoint(), QRegion(), QWidget.DrawChildren | QWidget.IgnoreMask)
        return pix

    def step(self, value):
        self.t = value
        if self.trip:
            host, a, b = self.trip
            k = value * value * (3 - 2 * value)
            host.setGeometry(*(round(mix(x, y, k)) for x, y in zip(a.getRect(), b.getRect())))
        self.update()

    def finish(self):
        """Доехали, или человек уже нажал дальше: всё сразу на свои места."""
        if self.box is None:
            return
        halt(self.anim)
        box, page, trip, self.box = self.box, self.page, self.trip, None
        if box.curtain is self:
            box.curtain = None
        if trip:
            trip[0].setGeometry(trip[2])
        if self.least:
            self.least[0].setMinimumSize(*self.least[1])
        if page is not None:
            page.setUpdatesEnabled(True)
            page.setGeometry(box.rect())
            page.update()
            self.done(getattr(self, "cost", 0))
        self.hide()
        self.deleteLater()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        shape = window_shape(self.rect(), corner(self))
        p.setClipPath(shape)
        leave, come = 1 - ease(self.t / .55), ease((self.t - .12) / .88)
        if self.new is not None or self.page is None or self.anim is None:
            p.fillPath(shape, QColor(T["bg"]))
        self.picture(p, self.old, leave, 0, 1 - .018 * (1 - leave))
        if self.new is not None:
            self.picture(p, self.new, come, 22 * (1 - come), 1)

    def picture(self, p, pix, alpha, down, scale):
        """Снимок по середине: пока окно растёт, края у снимка и у окна разные."""
        if alpha <= .004:
            return
        w, h = pix.width() / pix.devicePixelRatio(), pix.height() / pix.devicePixelRatio()
        p.save()
        p.setOpacity(alpha)
        p.translate(self.width() / 2, down)
        p.scale(scale, scale)
        p.drawPixmap(QPointF(-w / 2, 0), pix, QRectF(pix.rect()))
        p.restore()
