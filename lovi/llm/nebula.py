"""«Туманность»: ожидание картинки, видео и звука. Кадров результата ещё нет, поэтому абстракция:
облака света, два рукава искр, которые стекаются в ядро, и звёздная пыль."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen, QPolygonF, QRadialGradient

CLOUDS = (("#7a3b8f", .30, .35, .62, .17), ("#c2416a", .72, .62, .55, .23),
          ("#ff7a4d", .55, .38, .42, .31), ("#3a4a9a", .22, .72, .50, .13))
DUST = ("#fff1dc", "#ffd3a1", "#ff9a72", "#e0709a", "#a98be8")

_chance = random.Random(11)
SPARKS = [(_chance.random(), _chance.random(), _chance.random(), i % 2, _chance.random())
          for i in range(1300)]
STARS = [(_chance.random(), _chance.random(), _chance.random()) for _ in range(46)]


def faded(name, alpha):
    colour = QColor(name)
    colour.setAlphaF(max(0.0, min(1.0, alpha)))
    return colour


def glow(p, centre, radius, name, alpha):
    shade = QRadialGradient(centre, max(1.0, radius))
    shade.setColorAt(0, faded(name, alpha))
    shade.setColorAt(.45, faded(name, alpha * .42))
    shade.setColorAt(1, faded(name, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(shade)
    p.drawEllipse(centre, radius, radius)


def paint(p, rect, share, t, caption=""):
    """share — готовность 0…1, t — секунды. Рисует внутри уже обрезанного прямоугольника."""
    w, h = rect.width(), rect.height()
    centre = rect.center()
    side = min(w, h)
    back = QLinearGradient(rect.topLeft(), rect.bottomRight())
    back.setColorAt(0, QColor("#0d0a16"))
    back.setColorAt(.55, QColor("#191026"))
    back.setColorAt(1, QColor("#0e0b18"))
    p.fillRect(rect, back)
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Plus)
    for name, x, y, size, speed in CLOUDS:  # медленно дрейфующие облака света
        place = QPointF(rect.left() + w * (x + .09 * math.sin(t * speed * 2.2 + x * 9)),
                        rect.top() + h * (y + .11 * math.cos(t * speed * 1.7 + y * 7)))
        glow(p, place, max(w, h) * size * .72, name, .16 + .08 * share)
    # рукава: искры по спирали стекаются в ядро
    stretch = min(2.3, max(1.0, w / h))
    reach = side * .62
    bins = {}
    for r, q, speed, arm, tint in SPARKS:
        life = (r + t * (.035 + .05 * speed) * (1 + share)) % 1
        far = (1 - life) ** 1.25 * reach
        angle = arm * math.pi + life * 7.4 + t * .2 + (q - .5) * (.35 + (1 - life) * 1.5)
        point = QPointF(centre.x() + math.cos(angle) * far * stretch,
                        centre.y() + math.sin(angle) * far * .7)
        level = int(min(.999, math.sin(life * math.pi) * (.35 + .65 * share + .3 * speed)) * 4)
        bins.setdefault((int(tint * 4.999), level, 2 if q > .965 else int(q > .75)), []).append(point)
    for (colour, level, size), points in bins.items():
        p.setPen(QPen(faded(DUST[colour], (.18, .38, .62, .92)[level]), (.8, 1.5, 2.8)[size],
                      Qt.SolidLine, Qt.RoundCap))
        p.drawPoints(QPolygonF(points))
    # звёзды вспыхивают крестиком
    for x, y, phase in STARS:
        flash = max(0.0, math.sin(t * (.6 + phase) + phase * 40)) ** 9
        at = QPointF(rect.left() + x * w, rect.top() + y * h)
        p.setPen(QPen(faded("#fff4e6", .16 + .7 * flash), 1))
        arm = .5 + flash * 3
        p.drawLine(at - QPointF(arm, 0), at + QPointF(arm, 0))
        p.drawLine(at - QPointF(0, arm), at + QPointF(0, arm))
    # ядро: ореол, тонкие кольца и горизонтальный луч, как у объектива
    pulse = 1 + .05 * math.sin(t * 2.3)
    core = side * (.07 + .09 * share) * pulse
    glow(p, centre, core * 4.2, "#ff8a5c", .42)
    glow(p, centre, core * 1.8, "#ffd9ae", .55)
    glow(p, centre, core * .55, "#ffffff", .8)
    flare = QLinearGradient(centre.x() - w * .46, 0, centre.x() + w * .46, 0)
    for stop, alpha in ((0, 0), (.5, .55 + .25 * share), (1, 0)):
        flare.setColorAt(stop, faded("#ffd9b8", alpha))
    p.fillRect(QRectF(centre.x() - w * .46, centre.y() - .7, w * .92, 1.4), flare)
    p.setBrush(Qt.NoBrush)
    for k in range(3):
        ring = (t * .22 + k / 3) % 1
        p.setPen(QPen(faded("#ffcfb0", (1 - ring) * ring * .75), 1))
        p.drawEllipse(centre, side * (.1 + ring * .42) * min(1.35, stretch), side * (.07 + ring * .3))
    p.restore()
    p.setBrush(Qt.NoBrush)  # стеклянная кромка
    p.setPen(QPen(faded("#ffffff", .13), 1))
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), 16, 16)
    if caption:
        font = QFont(p.font())
        font.setPixelSize(12)
        font.setLetterSpacing(QFont.AbsoluteSpacing, .6)
        p.setFont(font)
        p.setPen(faded("#fff4e6", .82))
        p.drawText(rect.adjusted(14, 0, -14, -9), Qt.AlignLeft | Qt.AlignBottom, caption)
        p.drawText(rect.adjusted(14, 0, -14, -9), Qt.AlignRight | Qt.AlignBottom,
                   f"{share * 100:.0f}%")
