"""Смена темы «Капля»: кнопка и анимация, расходящаяся от удара капли."""
import math
import time

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer, QVariantAnimation
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QWidget

from .depth import IconButton, icon_path
from .widgets import T, animate, window_shape

DURATION, FALL = 1500, .34  # вся анимация, мс; доля на падение капли


def paint_theme_icon(p, center, night, ink, hover, clock):
    """night 0 луна, 1 солнце (его показывает тёмная тема)."""
    p.save()
    p.translate(center)
    p.scale(1 + .12 * hover, 1 + .12 * hover)
    p.setBrush(Qt.NoBrush)
    ink = QColor(ink)
    if night < .999:
        p.save()
        p.setOpacity(p.opacity() * (1 - night))
        p.rotate(math.degrees(night * 2.2 - hover * .38))
        s = (1 - night * .6) * 20 / 24
        p.scale(s, s)
        p.translate(-12, -12)
        p.setPen(QPen(ink, 2.1, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(icon_path("moon"))
        p.restore()
        if hover > .02 and night < .1:  # искры рядом с луной
            p.save()
            p.setOpacity(p.opacity() * min(1.0, hover))
            p.setPen(QPen(ink, 1.1, Qt.SolidLine, Qt.RoundCap))
            for x, y, phase in ((8, -8, 0), (10, 2, 2), (2, -11, 4)):
                r = hover * (1.2 + math.sin(clock * 4.3 + phase))
                p.drawLine(QPointF(x - r, y), QPointF(x + r, y))
                p.drawLine(QPointF(x, y - r), QPointF(x, y + r))
            p.restore()
    if night > .001:
        p.setOpacity(p.opacity() * night)
        p.rotate(math.degrees((1 - night) * -2.2 + hover * clock * 1.1))
        p.setPen(QPen(ink, 1.75, Qt.SolidLine, Qt.RoundCap))
        r = 3.9 * (.4 + .6 * night)
        p.drawEllipse(QPointF(0, 0), r, r)
        for k in range(8):
            a = k * math.pi / 4
            far = 6.2 + (1.9 + hover * 1.2 * (k % 2)) * night
            p.drawLine(QPointF(math.cos(a) * 6.2, math.sin(a) * 6.2),
                       QPointF(math.cos(a) * far, math.sin(a) * far))
    p.restore()


class ThemeButton(IconButton):
    """Луна, которая превращается в солнце и оживает под курсором."""

    def __init__(self, tip, size=34):
        super().__init__("moon", tip, size)
        self.night, self.hover, self.quiet = 0.0, 0.0, False
        self.anim = None
        self.pulse = QTimer(self)
        self.pulse.timeout.connect(self._pulse)

    def set_night(self, night, ms):
        if self.anim:
            self.anim.stop()
        if not ms:
            self.night = float(night)
            self.update()
            return
        self.anim = QVariantAnimation(self)
        self.anim.setStartValue(float(self.night))
        self.anim.setEndValue(float(night))
        self.anim.setDuration(ms)
        self.anim.setEasingCurve(QEasingCurve.InOutCubic)
        self.anim.valueChanged.connect(self._turn)
        self.anim.start()

    def _turn(self, value):
        self.night = value
        self.update()

    def enterEvent(self, event):
        self.pulse.start(16)
        super().enterEvent(event)

    def _pulse(self):
        goal = 1.0 if self.underMouse() else 0.0
        self.hover += (goal - self.hover) * .18
        if not goal and self.hover < .01:
            self.hover = 0.0
            self.pulse.stop()
        self.update()

    def paintEvent(self, _):
        if self.quiet:  # пока идёт смена темы, значок рисует она
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        center = QRectF(self.rect()).center()
        if self.hover > .01:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            r = (self.width() / 2 - 1) * (.6 + .4 * self.hover)
            p.drawEllipse(center, r, r)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawEllipse(QRectF(self.rect()).adjusted(1, 1, -1, -1))
        paint_theme_icon(p, center, self.night, T["fg"], self.hover, time.monotonic())


def _ease(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


def _part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


class ThemeDrop(QWidget):
    """Старая тема снимком лежит сверху; капля пробивает в ней растущий круг.

    Создаётся до перекраски окна, start() вызывается после."""

    def __init__(self, window, button):
        super().__init__(window)
        self.button, self.t, self.anim, self.done = button, 0.0, None, None
        button.quiet = True
        self.old = window.grab()
        self.old_ink, self.from_night = T["fg"], button.night
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(window.rect())

    def start(self, night, done):
        self.to_night, self.done = float(night), done
        self.accent, self.new_ink = QColor(T["ac"]), T["fg"]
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
        self.button.set_night(self.to_night, 0)
        self.button.quiet = False
        self.button.update()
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
        start = QPointF(self.button.geometry().center()) + QPointF(.5, .5)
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

        inside = math.hypot(start.x() - hit.x(), start.y() - hit.y()) < radius
        night = self.from_night + (self.to_night - self.from_night) * _ease(_part(t, 0, .6))
        paint_theme_icon(p, start, night, self.new_ink if inside else self.old_ink,
                         0.0, time.monotonic())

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
