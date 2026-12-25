"""Четыре стиля одного и того же персонажа: плоский, пластилин, комикс, пиксель."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPicture, QRadialGradient

from . import body
from .ink import Ink

LOOKS = (("flat", "Плоский"), ("clay", "Пластилин"), ("comic", "Комикс"), ("pixel", "Пиксель"))
WIDE, HIGH, FOOT_X, FOOT_Y = 164, 146, 82, 124         # лист, на котором помещается всё, даже парашют
GRAIN = 1.65                                            # одна «точка» пиксельного стиля
RINGS = [(math.cos(q * math.pi / 4), math.sin(q * math.pi / 4)) for q in range(8)]
SMOOTH = QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform
_dots = {}


def tint(r, g, b, a):
    return QColor(r, g, b, round(a * 255))


def outside(cx, cy, rx, ry):
    """Всё, кроме овала: туда ложится тень."""
    path = QPainterPath()
    path.addRect(QRectF(-90, -95, 180, 130))
    path.addEllipse(QPointF(cx, cy), rx, ry)
    path.setFillRule(Qt.OddEvenFill)
    return path


def halftone(cat):
    """Точки в тени, как в печатном комиксе. Рисуем один раз."""
    if cat not in _dots:
        made = QPicture()
        p = QPainter(made)
        p.setPen(Qt.NoPen)
        p.setBrush(tint(255, 255, 255, .14) if cat else tint(50, 10, 60, .24))
        for i in range(18):
            for j in range(16):
                a, b = -30 + i * 3.6, -50 + j * 3.6
                far = math.hypot(a + 6, (b + 27) * .83)
                if 13 < far < 24:
                    r = .5 + (far - 13) * .09
                    p.drawEllipse(QPointF(a + (1.8 if j % 2 else 0), b), r, r)
        p.end()
        _dots[cat] = made
    return _dots[cat]


def shade(look, i):
    """Свет и тень только на уже нарисованном теле: лицо ляжет сверху чистым."""
    cat = i == 1

    def paint(x):
        p = x.p
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        whole = QRectF(-90, -95, 180, 130)
        if look == "clay":
            light = QRadialGradient(QPointF(-1, -20), 31, QPointF(-7, -31), 2)
            for at, c in ((0, tint(255, 255, 255, .34 if cat else .62)), (.34, tint(255, 255, 255, .12 if cat else .16)), (.62, tint(60, 15, 40, 0)),
                          (1, tint(0, 0, 0, .26) if cat else tint(70, 15, 50, .42))):
                light.setColorAt(at, c)
            p.fillRect(whole, light)
            warm = QLinearGradient(0, -10, 0, 2)
            warm.setColorAt(0, tint(255, 190, 160, 0))
            warm.setColorAt(1, tint(255, 190, 160, .3))
            p.fillRect(QRectF(-90, -10, 180, 16), warm)
            p.translate(-7, -31)
            p.rotate(-28.6)
            p.setPen(Qt.NoPen)
            p.setBrush(tint(255, 255, 255, .28 if cat else .6))
            p.drawEllipse(QPointF(0, 0), 5, 2.7)
        else:
            comic = look == "comic"
            p.fillRect(whole, tint(255, 255, 255, .13 if cat else .1))
            p.fillPath(outside(-4, -25, 17 if comic else 16, 21), tint(0, 0, 0, .2) if cat else tint(50, 10, 60, .2 if comic else .3))
            if comic:
                p.setClipPath(outside(-6, -27, 14, 17), Qt.IntersectClip)
                halftone(cat).play(p)
        p.restore()
    return paint


def sheet(k):
    image = QImage(math.ceil(WIDE * k), math.ceil(HIGH * k), QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    return image


def pose(i, o, t, k, look):
    """Персонаж на своём листе в масштабе k."""
    image = sheet(k)
    p = QPainter(image)
    p.setRenderHints(SMOOTH)
    p.scale(k, k)
    p.translate(FOOT_X, FOOT_Y)
    body.pet(Ink(p), i, o, t, shade(look, i))
    p.end()
    return image


def ring(image, far, paint):
    """Тот же силуэт, раздутый на far точек и залитый одним цветом."""
    out = QImage(image.size(), QImage.Format_ARGB32_Premultiplied)
    out.fill(0)
    p = QPainter(out)
    for a, b in RINGS:
        p.drawImage(QPointF(a * far, b * far), image)
    p.setCompositionMode(QPainter.CompositionMode_SourceIn)
    p.fillRect(out.rect(), QColor(paint))
    p.end()
    return out


def grains(image):
    """Крупные точки: край или есть, или нет, полупрозрачное — в шашечку, вокруг тёмный контур."""
    image = image.convertToFormat(QImage.Format_ARGB32)
    w, h = image.width(), image.height()
    d = np.frombuffer(image.bits(), np.uint8).reshape(h, image.bytesPerLine() // 4, 4)[:, :w].copy()
    a = d[..., 3]
    faint = (a > 16) & (a < 119)
    inside = np.zeros_like(faint)
    inside[1:-1, 1:-1] = faint[1:-1, 1:-1] & faint[:-2, 1:-1] & faint[2:, 1:-1] & faint[1:-1, :-2] & faint[1:-1, 2:]
    chess = np.add.outer(np.arange(h), np.arange(w)) % 2 == 1
    on = (a > 118) | inside & chess
    d[..., :3] = np.minimum(255, (d[..., :3].astype(np.uint16) + 8) // 17 * 17).astype(np.uint8)
    d[..., 3] = on * 255
    edge = np.zeros_like(on)
    edge[1:-1, 1:-1] = ~on[1:-1, 1:-1] & (on[:-2, 1:-1] | on[2:, 1:-1] | on[1:-1, :-2] | on[1:-1, 2:])
    d[edge] = (40, 22, 33, 255)
    d = np.ascontiguousarray(d)
    return QImage(d.tobytes(), w, h, w * 4, QImage.Format_ARGB32).copy()


def glow(p, i, o, t):
    """Свечение гриба и фонаря призрака: под обводку не попадает."""
    if o.st == "own2" and i == 5:
        x, y, r, c, a = 0, -24, 46, (150, 255, 210), .5 + .28 * math.sin(t * 2.4)
    elif o.st == "own4" and i == 2:
        x, y, r, c, a = 21 * o.dir, -8, 36, (255, 214, 110), .72
    else:
        return
    light = QRadialGradient(QPointF(x, y), r)
    light.setColorAt(.06, tint(*c, a))
    light.setColorAt(1, tint(*c, 0))
    p.fillRect(QRectF(x - r, y - r, 2 * r, 2 * r), light)


def draw(p, i, o, t, look, k):
    """Нарисовать так, чтобы ноги стояли в (0, 0). k — сколько точек экрана в единице рисунка."""
    p.setRenderHints(SMOOTH)
    glow(p, i, o, t)
    if look == "flat":
        return body.pet(Ink(p), i, o, t, lambda x: None)
    spot = QRectF(-FOOT_X, -FOOT_Y, WIDE, HIGH)
    if look == "pixel":
        was, o.ph = o.ph, math.floor(o.ph * 1.3) / 1.3
        small = grains(pose(i, o, math.floor(t * 12) / 12, 1 / GRAIN, look))
        o.ph = was
        p.setRenderHint(QPainter.SmoothPixmapTransform, False)
        return p.drawImage(QRectF(-FOOT_X, -FOOT_Y, small.width() * GRAIN, small.height() * GRAIN), small)
    k = min(4.0, max(1.0, k))
    image = pose(i, o, t, k, look)
    spot = QRectF(-FOOT_X, -FOOT_Y, image.width() / k, image.height() / k)
    if look == "comic":
        line = ring(image, 1.7 * k, "#1B1420")
        p.drawImage(spot, ring(line, 2 * k, "#FFF9EF"))
        p.drawImage(spot, line)
    p.drawImage(spot, image)
