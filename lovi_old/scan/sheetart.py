"""Рисунки «Сканера»: лист под лучом, стопка готовых страниц и свои значки."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen

from ..omr import art
from ..widgets import T

SIGNS = {
    "frame": [(7, 3, 7, 17, 21, 17), (3, 7, 17, 7, 17, 21)],
    "curtain": [(12, 3, 12, 21), (4, 6, 8.5, 6), (4, 6, 4, 18, 8.5, 18), (15.5, 6, 20, 6, 20, 18, 15.5, 18), (6.5, 12, 8.5, 12), (15.5, 12, 17.5, 12)],
    "out": [(5.5, 12, 18.5, 12)], "in": [(12, 5.5, 12, 18.5), (5.5, 12, 18.5, 12)],
    "tune": [(4, 8, 12.4, 8), (17.6, 8, 20, 8), ("o", 15, 8, 2.6), (4, 16, 6.4, 16), (11.6, 16, 20, 16), ("o", 9, 16, 2.6)],
    "folder": [(3.5, 18.5, 3.5, 5.5, 9.5, 5.5, 11.5, 8, 20.5, 8, 20.5, 18.5, 3.5, 18.5)],
    "search": [("o", 10.5, 10.5, 6), (15, 15, 20, 20)],
    "star": [(12, 3.5, 14.6, 9, 20.6, 9.8, 16.2, 14, 17.3, 20, 12, 17.1, 6.7, 20, 7.8, 14, 3.4, 9.8, 9.4, 9, 12, 3.5)],
    "spark": [(12, 3, 13.8, 10.2, 21, 12, 13.8, 13.8, 12, 21, 10.2, 13.8, 3, 12, 10.2, 10.2, 12, 3)],
}
art.SIGNS.update({k: v for k, v in SIGNS.items() if k not in art.SIGNS})        # чтобы их знали и общие кнопки
sign = art.sign


def star(p, box, colour, filled):
    """Звезда «по умолчанию»: контур или заливка."""
    if not filled:
        return art.sign(p, "star", box, colour)
    points = SIGNS["star"][0]
    path = QPainterPath()
    for i in range(0, len(points), 2):
        at = QPointF(box.left() + points[i] / 24 * box.width(), box.top() + points[i + 1] / 24 * box.height())
        path.lineTo(at) if i else path.moveTo(at)
    path.closeSubpath()
    p.setPen(QPen(colour, 1.9 * box.width() / 24, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(colour)
    p.drawPath(path)


def page(p, box, t):
    """Лист в видоискателе: луч идёт вниз, и позади него серый снимок становится чистой страницей."""
    p.save()
    p.translate(0, 5 * math.sin(t * 1.3))
    w, h = box.width(), box.height()
    accent, dark = QColor(T["ac"]), QColor(T["bg"]).lightness() < 128
    leaf = box.adjusted(w * .1, h * .06, -w * .1, -h * .06)
    p.setPen(Qt.NoPen)
    for grow, alpha in ((12, 8), (5, 14)):
        p.setBrush(QColor(0, 0, 0, alpha))
        p.drawRoundedRect(leaf.adjusted(-grow, -grow + 6, grow, grow + 6), 18 + grow, 18 + grow)
    phase = t * .30 % 2
    beam = (1 - math.cos(math.pi * phase)) / 2
    down = phase < 1
    y = leaf.top() + leaf.height() * beam
    shape = QPainterPath()
    shape.addRoundedRect(leaf, 18, 18)
    for clean in (False, True):
        p.save()
        p.setClipPath(shape, Qt.IntersectClip)
        p.setClipRect(QRectF(leaf.left(), leaf.top(), leaf.width(), y - leaf.top()) if clean
                      else QRectF(leaf.left(), y, leaf.width(), leaf.bottom() - y), Qt.IntersectClip)
        if clean:
            p.fillRect(leaf, QColor("#FDFCFA"))
        else:                           # снимок: желтоватый, с тенью от руки
            shade = QLinearGradient(leaf.topLeft(), leaf.bottomRight())
            shade.setColorAt(0, QColor("#CFC4AE"))
            shade.setColorAt(.55, QColor("#A89C87"))
            shade.setColorAt(.62, QColor("#7D7364"))
            shade.setColorAt(1, QColor("#6B6255"))
            p.fillRect(leaf, shade)
        contents(p, leaf, accent, 1.0 if clean else .5)
        p.restore()
    p.save()
    p.setClipPath(shape, Qt.IntersectClip)
    tail = leaf.height() * .2 * (-1 if down else 1)
    veil = QLinearGradient(0, y + tail, 0, y)
    soft = QColor(accent)
    soft.setAlpha(0)
    veil.setColorAt(0, soft)
    soft.setAlpha(90 if dark else 70)
    veil.setColorAt(1, soft)
    p.fillRect(QRectF(leaf.left(), min(y, y + tail), leaf.width(), abs(tail)), veil)
    for wide, alpha in ((9, 40), (2.6, 255)):
        soft.setAlpha(alpha)
        p.setPen(QPen(soft, wide))
        p.drawLine(QPointF(leaf.left(), y), QPointF(leaf.right(), y))
    p.restore()
    p.setPen(QPen(accent, 4.4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    points = [box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft()]
    for n in range(4):
        p.drawPath(art.corner(points[n - 1], points[n], points[(n + 1) % 4], w * .17, w * .1))
    p.restore()


def contents(p, leaf, accent, power):
    """Документ: знак, заголовок, строки, картинка и подпись."""
    w, h = leaf.width(), leaf.height()
    at = lambda x, y: QPointF(leaf.left() + x * w, leaf.top() + y * h)
    ink, tone = QColor("#26231F"), QColor(accent)
    ink.setAlphaF(.35 + .5 * power)
    tone.setAlphaF(.45 + .55 * power)
    p.setPen(Qt.NoPen)
    p.setBrush(tone)
    p.drawRoundedRect(QRectF(at(.12, .09), at(.27, .195)), 6, 6)
    line = lambda x0, x1, y, wide, colour: (p.setPen(QPen(colour, wide, Qt.SolidLine, Qt.RoundCap)), p.drawLine(at(x0, y), at(x1, y)))
    line(.36, .80, .115, 5, ink)
    pale = QColor(ink)
    pale.setAlphaF(ink.alphaF() * .55)
    line(.36, .62, .165, 3.4, pale)
    for n, long in enumerate((.86, .82, .86, .58)):
        line(.13, long, .29 + n * .065, 3.4, pale)
    p.setPen(Qt.NoPen)
    room = QRectF(at(.12, .58), at(.52, .83))
    fill = QColor(accent)
    fill.setAlphaF(.10 + .14 * power)
    p.setBrush(fill)
    p.drawRoundedRect(room, 6, 6)
    p.setBrush(tone)
    hill = QPainterPath(QPointF(room.left() + 5, room.bottom() - 6))
    for x, y in ((.36, .42), (.56, .66), (.70, .5), (.94, .9)):
        hill.lineTo(room.left() + x * room.width(), room.top() + y * room.height())
    hill.lineTo(room.right() - 5, room.bottom() - 6)
    p.drawPath(hill)
    p.drawEllipse(QPointF(room.left() + room.width() * .74, room.top() + room.height() * .26), 4, 4)
    pen = QPainterPath(at(.60, .80))
    pen.cubicTo(at(.64, .66), at(.68, .66), at(.67, .77))
    pen.cubicTo(at(.66, .86), at(.74, .66), at(.76, .74))
    pen.cubicTo(at(.77, .80), at(.82, .74), at(.88, .76))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(tone, 2.6, Qt.SolidLine, Qt.RoundCap))
    p.drawPath(pen)


def spring(x):
    """0 → 1 с лёгким перелётом."""
    return 0.0 if x <= 0 else 1 - math.exp(-6.5 * x) * math.cos(9 * x)


def stack(p, middle, high, pictures, t):
    """Готово: листы складываются в стопку, сверху ставится галочка."""
    count = len(pictures)
    for n in range(count - 1, -1, -1):
        picture = pictures[n]
        born = spring((t - .07 * (count - 1 - n)) / .8)
        size = high * (picture.width() / max(1, picture.height()))
        wide, tall = (size, high) if size <= high else (high, high * picture.height() / picture.width())
        p.save()
        p.setOpacity(p.opacity() * min(1.0, max(0.0, t * 5 - .3 * (count - 1 - n))))
        p.translate(middle.x(), middle.y() + (1 - born) * 60)
        p.rotate((-6, 5, -11)[n] * born if count > 1 else 0)
        p.translate(((0, 34, -34)[n]) * born if count > 1 else 0, 0)
        box = QRectF(-wide / 2, -tall / 2, wide, tall)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((14, 7), (7, 12), (2, 22)):
            p.setBrush(QColor(0, 0, 0, alpha))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 6, grow, grow + 6), 7 + grow, 7 + grow)
        shape = QPainterPath()
        shape.addRoundedRect(box, 7, 7)
        p.setClipPath(shape, Qt.IntersectClip)
        p.setRenderHint(p.RenderHint.SmoothPixmapTransform)
        p.drawImage(box, picture)
        p.restore()
    pop = spring((t - .45) / .6)
    if pop <= 0:
        return
    spot = middle + QPointF(high * .36, high * .40)
    ring = min(1.0, max(0.0, (t - .5) / .7))
    if ring < 1:
        glow = QColor(T["ok"])
        glow.setAlphaF(.4 * (1 - ring))
        p.setPen(QPen(glow, 3))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(spot, 26 + 30 * ring, 26 + 30 * ring)
    p.setPen(QPen(QColor(T["bg"]), 5))
    p.setBrush(QColor(T["ok"]))
    p.drawEllipse(spot, 26 * pop, 26 * pop)
    draw = min(1.0, max(0.0, (t - .6) / .3))
    if draw > 0:
        a, b, c = QPointF(-10, 1), QPointF(-3, 8), QPointF(11, -7)
        tick = QPainterPath(spot + a)
        tick.lineTo(spot + a + (b - a) * min(1.0, draw / .4))
        if draw > .4:
            tick.lineTo(spot + b + (c - b) * ((draw - .4) / .6))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor("#FFFFFF"), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(tick)
