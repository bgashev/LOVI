"""«Орбита»: ожидание, пока разбирается ссылка. Капля со значком площадки и спутники."""
import math

from PySide6.QtCore import QByteArray, QEasingCurve, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QPainterPath, QPen,
                           QRadialGradient)
from PySide6.QtSvg import QSvgRenderer

from .logos import EXTRA, LOGOS
from .sites import face
from .widgets import T

PHRASES = ["Разглядываю ссылку", "Ищу все качества", "Достаю обложку", "Ещё мгновение"]
# радиус орбиты, секунд на круг, спутники (диаметр, угол в градусах)
ORBITS = ((92, 2.2, ((13, 0),)), (130, 3.6, ((9, 0), (6, 180))), (166, 5.4, ((7, 90),)))
SIZE, MARK = 112, 52
LINK = ("M10 14c2 2 4 2 6 0l3-3c3-4-2-9-6-6l-1 1"
        "M14 10c-2-2-4-2-6 0l-3 3c-3 4 2 9 6 6l1-1")  # любой другой сайт
STEP, FADE = 1.9, .35


def ramp(t, start, length):
    return min(max((t - start) / length, 0.0), 1.0)


class Orbit:
    def __init__(self, name):
        data = LOGOS[name][4] if name in LOGOS else EXTRA.get(name)
        self.name = name
        paint = (f'fill="{T["on"]}" d="{data}"' if data else
                 f'fill="none" stroke="{T["on"]}" stroke-width="2.2" '
                 f'stroke-linecap="round" d="{LINK}"')
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path {paint}/></svg>'
        self.mark = QSvgRenderer(QByteArray(svg.encode()))

    @staticmethod
    def area(cx, cy, height):
        """Всё, что движется на экране ожидания."""
        top = int(cy) - 185
        return QRect(int(cx) - 300, top, 600, height - top)

    def paint(self, p, cx, cy, t, near, height, drop):
        """t: секунды с начала ожидания; near: 0..1, насколько капля приехала в центр."""
        centre = QPointF(cx, cy)
        accent = QColor(T["ac"])
        p.save()
        p.setOpacity(near)
        line = QColor(T["fg"])
        line.setAlphaF(.12)
        for radius, period, moons in ORBITS:
            grow = radius * (.6 + .4 * near)
            p.setPen(QPen(line, 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(centre, grow, grow)
            p.setPen(Qt.NoPen)
            for size, start in moons:
                angle = math.radians(start + 360 * t / period)
                spot = QPointF(cx + math.cos(angle) * grow, cy + math.sin(angle) * grow)
                glow = QRadialGradient(spot, size / 2 + 12)
                inner, outer = QColor(accent), QColor(accent)
                inner.setAlphaF(.45)
                outer.setAlphaF(0)
                glow.setColorAt(0, inner)
                glow.setColorAt(1, outer)
                p.setBrush(glow)
                p.drawEllipse(spot, size / 2 + 12, size / 2 + 12)
                p.setBrush(accent)
                p.drawEllipse(spot, size / 2, size / 2)
        p.setOpacity(1)
        beat = (1 - math.cos(t * math.pi * 2 / 1.4)) / 2
        size = (104 + (SIZE - 104) * near) * (1 + .1 * beat)
        p.setPen(Qt.NoPen)
        p.setBrush(accent)
        p.drawPath(drop(cx, cy, size, size, .12 * (1 - near)))

        # значок выскакивает с лёгким поворотом
        shown = ramp(t, .15, .75)
        if shown > 0:
            back = QEasingCurve(QEasingCurve.OutBack)
            back.setOvershoot(2.2)
            k = back.valueForProgress(shown)
            side = MARK * (.2 + .8 * k) * (1 + .1 * beat)
            p.save()
            p.translate(centre)
            p.rotate(-50 * (1 - k))
            p.setOpacity(min(shown * 2.5, 1.0))
            self.mark.render(p, QRectF(-side / 2, -side / 2, side, side))
            p.restore()

        self.text(p, cx, cy + 182, ramp(t, .2, .7), 40, QFont.Black, T["fg"], self.name)
        turn = t % STEP
        index = int(t / STEP)
        alpha = min(ramp(turn, 0, FADE) if index else ramp(t, .2, .7), ramp(STEP - turn, 0, FADE))
        self.text(p, cx, cy + 240, alpha, 14, QFont.Normal, T["mu"], PHRASES[index % len(PHRASES)])
        self.hint(p, cx, height - 62, ramp(t, 1.6, .6))
        p.restore()

    @staticmethod
    def text(p, cx, top, alpha, pixels, weight, color, value):
        font = face(pixels)
        font.setWeight(weight)
        value = QFontMetricsF(font).elidedText(value, Qt.ElideMiddle, 560)
        p.setOpacity(alpha)
        p.setFont(font)
        p.setPen(QColor(color))
        lift = 8 * (1 - alpha) if pixels > 20 else 0
        p.drawText(QRectF(cx - 290, top + lift, 580, pixels * 1.4), Qt.AlignCenter, value)

    @staticmethod
    def hint(p, cx, top, alpha):
        """Клавиша Esc и подпись «отменить»."""
        key, word = face(11), face(12)
        key.setWeight(QFont.Bold)
        word.setWeight(QFont.Normal)
        wide = QFontMetricsF(word).horizontalAdvance("отменить")
        left = cx - (34 + 8 + wide) / 2
        y = top + 8 * (1 - alpha)
        cap = QRectF(left, y, 34, 22)
        edge = QPainterPath()
        edge.addRoundedRect(cap.adjusted(0, 0, 0, 2), 7, 7)
        face_ = QPainterPath()
        face_.addRoundedRect(cap.adjusted(1, 1, -1, -1), 6, 6)
        p.setOpacity(alpha)
        p.fillPath(edge, QColor(T["line"]))
        p.fillPath(face_, QColor(T["bg"]))
        p.setFont(key)
        p.setPen(QColor(T["fg"]))
        p.drawText(cap, Qt.AlignCenter, "Esc")
        p.setFont(word)
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(cap.right() + 8, y, wide + 4, 22), Qt.AlignVCenter | Qt.AlignLeft,
                   "отменить")
