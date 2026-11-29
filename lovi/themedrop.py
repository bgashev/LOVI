"""Смена темы «Капля»: капля срывается с переключателя и расходится новой темой."""
import math

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .widgets import T, animate, window_shape

DURATION, FALL = 1500, .34  # вся анимация, мс; доля на падение капли


def _ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


def _part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


class ThemeDrop(QWidget):
    """Старая тема снимком лежит сверху; капля пробивает в ней растущий круг.

    Создаётся до перекраски окна, start() вызывается после."""

    def __init__(self, window, origin):
        super().__init__(window)
        self.origin, self.t, self.anim, self.done = origin, 0.0, None, None
        self.old = window.grab()
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(window.rect())

    def start(self, done):
        self.done = done
        self.accent = QColor(T["ac"])
        self.show()
        self.raise_()
        self.anim = animate(self, 0.0, 1.0, DURATION, self._step, QEasingCurve.Linear, self.finish)

    def finish(self):
        if self.done is None:
            return
        done, self.done = self.done, None
        if self.anim:
            try:
                self.anim.stop()
            except RuntimeError:
                pass
        self.hide()
        self.deleteLater()
        done()

    def _step(self, value):
        self.t = value
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        frame = window_shape(self.rect())
        p.setClipPath(frame)
        w, h, t = self.width(), self.height(), self.t
        start = self.origin
        hit = QPointF(w / 2, h * .34)
        full = math.hypot(w, h)
        k = _part(t, FALL, 1)
        radius = full * _ease(k) if t >= FALL else 0.0

        old = QPainterPath(frame)
        if radius:
            hole = QPainterPath()
            hole.addEllipse(hit, radius, radius)
            old = frame.subtracted(hole)
        p.save()
        p.setClipPath(old)
        p.drawPixmap(0, 0, self.old)
        p.restore()

        if t < FALL:
            self._falling(p, t / FALL, start, hit)
        else:
            self._waves(p, k, hit, full)

    def _falling(self, p, k, start, hit):
        eased = 1 - (1 - k) ** 3
        x = start.x() + (hit.x() - start.x()) * eased
        y = start.y() + (hit.y() - start.y()) * k * k
        # хвост смотрит назад по траектории
        vx = 3 * (1 - k) ** 2 * (hit.x() - start.x())
        vy = 2 * k * (hit.y() - start.y())
        r = 8 + 14 * k
        tip = r * (1.2 + 1.3 * k * k)
        shape = QPainterPath(QPointF(0, -tip))
        shape.cubicTo(r * .5, -r, r, -r * .5, r, 0)
        shape.arcTo(QRectF(-r, -r, 2 * r, 2 * r), 0, -180)
        shape.cubicTo(-r, -r * .5, -r * .5, -r, 0, -tip)
        p.save()
        p.translate(x, y)
        p.rotate(math.degrees(math.atan2(vy, vx)) - 90)
        p.fillPath(shape, self.accent)
        p.restore()

    def _waves(self, p, k, hit, full):
        for index, delay in enumerate((0, .09, .18)):
            q = _part(k, delay, delay + .75)
            if 0 < q < 1:
                color = QColor(self.accent)
                color.setAlphaF((1 - q) * (1 - index * .25))
                p.setPen(QPen(color, 14 * (1 - q) + 1))
                p.setBrush(Qt.NoBrush)
                r = full * _ease(max(0.0, k - delay))
                p.drawEllipse(hit, r, r)
        q = _part(k, 0, .45)
        if q >= 1:
            return
        p.setPen(Qt.NoPen)
        p.setBrush(self.accent)
        for n in range(14):  # брызги
            angle = math.pi + n / 13 * math.pi
            far = 190 * (1 - (1 - q) ** 3) * (.6 + (n % 3) * .28)
            size = (7 - n % 4) * (1 - q)
            p.drawEllipse(hit + QPointF(math.cos(angle) * far,
                                        math.sin(angle) * far + 150 * q * q), size, size)
