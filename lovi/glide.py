"""Плавная смена раздела: прежний уезжает и тает, карточки нового въезжают одна за другой.

Оба вида сняты заранее, поэтому в самом движении экран ничего не считает и кадры не теряются.
Порядок: move = Glide.catch(page, area, way) → перестроить страницу → move.go(cards)."""
from PySide6.QtCore import QEasingCurve, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from .smart import halt
from .widgets import T, animate, reduced_motion

LONG, FAR, WAIT = 340, 38, .07           # мс; на сколько точек едет; насколько каждая карточка позже прошлой


def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


class Glide(QWidget):
    @classmethod
    def catch(cls, page, area, way=1, above=()):
        """Снять прежний вид. None, если двигать незачем. above — что остаётся поверх, например сами вкладки."""
        if not page.isVisible() or reduced_motion() or page.window().isMinimized():
            return None
        return cls(page, QRect(area), way, above)

    def __init__(self, page, area, way, above):
        super().__init__(page)
        self.page, self.way, self.above, self.t, self.anim, self.now, self.parts = page, way, above, 0.0, None, None, []
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_OpaquePaintEvent)               # под нами ничего не перерисовывается
        self.setGeometry(area)
        self.was = self.shot()                                  # нажали посреди движения: продолжаем с того, что видно
        old, page.gliding = getattr(page, "gliding", None), self
        if old is not None:
            old.leave()
        self.show()
        self.lift()

    def shot(self):
        window = self.page.window()
        spot = QRect(self.page.mapTo(window, self.geometry().topLeft()), self.size())
        return window.grab(spot)

    def lift(self):
        self.raise_()
        for item in self.above:
            item.raise_()

    def go(self, cards=()):
        """Страница уже новая. cards — прямоугольники карточек в координатах страницы, сверху вниз."""
        self.hide()
        self.now = self.shot()
        here = self.rect()
        self.parts = [q for one in cards if not (q := QRect(one).translated(-self.pos()).intersected(here)).isEmpty()][:12]
        self.show()
        self.lift()
        self.anim = animate(self, 0.0, 1.0, LONG, self.turn, QEasingCurve.Linear, self.over)

    def turn(self, value):
        self.t = value
        self.update()

    def over(self):
        if getattr(self.page, "gliding", None) is self:
            self.page.gliding = None
        self.leave()

    def leave(self):
        halt(self.anim)
        self.hide()
        self.deleteLater()

    def piece(self, p, box, x):
        k = self.now.devicePixelRatio()
        p.drawPixmap(QRectF(box).translated(x, 0), self.now, QRectF(box.x() * k, box.y() * k, box.width() * k, box.height() * k))

    def paintEvent(self, _):
        p = QPainter(self)
        if self.now is None:
            return p.drawPixmap(0, 0, self.was)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), QColor(T["bg"]))
        gone = ease(self.t / .5)
        if gone < 1:
            p.setOpacity((1 - gone) ** 1.5)
            p.drawPixmap(QPointF(-self.way * FAR * .7 * gone, 0), self.was)
        last = max(0, len(self.parts) - 1)
        step = min(WAIT, .35 / last) if last else 0
        rest = QRegion(self.rect())
        for part in self.parts:
            rest -= QRegion(part)
        p.save()
        p.setClipRegion(rest)
        come = ease((self.t - .12) / .7)
        p.setOpacity(come)
        self.piece(p, self.rect(), 0 if self.parts else self.way * FAR * (1 - come))
        p.restore()
        for n, part in enumerate(self.parts):
            come = ease((self.t - .1 - n * step) / (.9 - last * step))
            p.setOpacity(come)
            self.piece(p, part, self.way * FAR * (1 - come))


def stay(page):
    """Окно тянут или меняют тему посреди движения: сразу показать готовое."""
    old = getattr(page, "gliding", None)
    if old is not None:
        old.over()
