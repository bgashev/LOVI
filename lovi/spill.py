"""«Перелив»: кнопка «Улов» надувается каплей и перетекает в панель."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen

from .livebutton import LiveButton
from .widgets import T

OPEN_MS, CLOSE_MS = 760, 450


def _part(t, a, b):
    return max(0.0, min(1.0, (t - a) / (b - a)))


def _smooth(t):
    return 4 * t ** 3 if t < .5 else 1 - (2 - 2 * t) ** 3 / 2


def _out(t):
    return 1 - (1 - t) ** 3


def _spring(t):
    k = t - 1
    return 1 + 2.2 * k ** 3 + 1.2 * k ** 2


def _mix(a, b, k):
    return a + (b - a) * k


def paint_list_icon(p, center, cross, ink, hover=0.0, clock=0.0):
    """Три полоски; cross 0..1 складывает их в крестик."""
    p.save()
    p.translate(center)
    p.setPen(QPen(QColor(ink), 1.75, Qt.SolidLine, Qt.RoundCap))
    k, base = _out(cross), p.opacity()
    for index, y in enumerate((-4.2, 0.0, 4.2)):
        y1 = _mix(y, (-5, 0, 5)[index], k)
        y2 = _mix(y, (5, 0, -5)[index], k)
        p.setOpacity(base * (1 - k if index == 1 else 1))
        p.drawLine(QPointF(_mix(-6, -5, k), y1), QPointF(_mix(6, 5, k), y2))
        swell = hover * (1 - k) * max(0.0, math.sin(clock * 4.3 - index * 1.2))
        if swell > .05:  # капля пробегает по полоске
            at = _mix(-6, 6, (clock * 1.1 + index * .33) % 1)
            p.save()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(ink))
            p.drawEllipse(QPointF(at, y), 2.4 * swell, 2.4 * swell)
            p.restore()
    p.restore()


class ListButton(LiveButton):
    def __init__(self, tip, size=34):
        super().__init__("list", tip, size)

    def paint_icon(self, p, center):
        paint_list_icon(p, center, 0.0, T["fg"], self.hover, time.monotonic())


def blob(t, start: QRectF, panel: QRectF, opening) -> tuple:
    """(прямоугольник, скругление) капли на пути от кнопки к панели."""
    m = _smooth(_part(t, 0, .82))
    cx = _mix(start.center().x(), panel.center().x(), m)
    cy = _mix(start.center().y(), panel.center().y(), _out(m))
    wide = _spring(_part(t, .04, .9)) if opening else m
    tall = _spring(_part(t, .14, 1)) if opening else m
    swell = math.sin(math.pi * _part(t, 0, .28)) * 16 if opening else 0.0
    w = _mix(start.width(), panel.width(), wide) + swell
    h = _mix(start.height(), panel.height(), tall) + swell
    radius = _mix(min(w, h) / 2, 30, _part(m, .45, 1))
    radius = max(0.0, min(radius, w / 2, h / 2))
    return QRectF(cx - w / 2, cy - h / 2, w, h), radius


def paint_spill(p: QPainter, t, rect, radius, panel, pieces):
    """pieces: снимки частей панели [(x, y внутри панели, картинка)] сверху вниз."""
    shape = QPainterPath()
    shape.addRoundedRect(rect, radius, radius)
    glow = math.sin(math.pi * _smooth(_part(t, 0, .82)))
    if glow > .02:
        for spread, alpha in ((18, .07), (11, .12), (5, .2)):
            color = QColor(T["ac"])
            color.setAlphaF(alpha * glow)
            p.setPen(QPen(color, spread * 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(shape)
    p.setPen(QPen(QColor(T["line"]), 1))
    p.setBrush(QColor(T["card"]))
    p.drawPath(shape)

    appear = _part(t, .42, 1)
    base = p.opacity()
    p.save()
    p.setClipPath(shape)
    for index, (x, y, pix) in enumerate(pieces):  # части въезжают одна за другой
        k = _out(max(0.0, min(1.0, appear * 2 - min(index, 9) * .1)))
        if k > 0:
            p.setOpacity(base * k)
            p.drawPixmap(QPointF(panel.x() + x - 34 * (1 - k), panel.y() + y), pix)
    p.restore()

    tint = 1 - _part(t, .05, .5)
    if tint > 0:  # сначала капля акцентная, полоски в ней складываются в крестик
        p.setOpacity(base * tint)
        p.fillPath(shape, QColor(T["ac"]))
        paint_list_icon(p, rect.center(), _part(t, 0, .3), T["on"])
        p.setOpacity(base)
