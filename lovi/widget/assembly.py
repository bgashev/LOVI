"""Пустой экран нового виджета: детали слетаются и складываются то в часы, то в список, то в счётчик."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainterPath, QPen, QRadialGradient

from ..studio import text
from ..widgets import T
from .satellite import tint

HOLD, FLY = 2.4, .75            # сколько стоит один виджет и за сколько перестраивается
# (крупная надпись, высота плитки, пять деталей: x, y, ширина, высота, плотность) в поле шириной 240
FORMS = (("14:28", 170, ((50, 126, 140, 8, 1), (96, 24, 48, 7, .45), (114, 20, 12, 12, 0), (20, 20, 11, 11, .9), (209, 20, 11, 11, .4))),
         ("", 142, ((24, 26, 100, 12, 1), (24, 60, 192, 10, .5), (24, 84, 160, 10, .5), (24, 108, 176, 10, .5), (196, 22, 20, 20, .9))),
         ("72%", 158, ((24, 124, 192, 10, .22), (24, 124, 138, 10, 1), (24, 24, 60, 8, .55), (196, 20, 20, 20, .55), (90, 24, 8, 8, 0))))
# откуда детали прилетают в самый первый раз
FROM = ((-150, 90), (120, -110), (170, 60), (-130, -90), (60, 150))


def back(v):
    """Мягкий перелёт: деталь чуть проскакивает место и садится."""
    v = min(1.0, max(0.0, v)) - 1
    return 1 + v * v * (2.35 * v + 1.35)


def pose(t):
    """Что на плитке в момент t: надпись, её видимость, высота и детали."""
    n, within = divmod(max(0.0, t), HOLD)
    n = int(n)
    label, high, parts = FORMS[n % len(FORMS)]
    k = back(within / FLY)
    if n:
        _, was_high, was = FORMS[(n - 1) % len(FORMS)]
    else:                                       # самое начало: слетаются с разных сторон
        was_high = high
        was = tuple((x + dx, y + dy, w, h, 0) for (x, y, w, h, _), (dx, dy) in zip(parts, FROM))
    mix = lambda a, b: a + (b - a) * k
    return (label, min(1.0, max(0.0, (within - .25) / .4)), mix(was_high, high),
            [tuple(mix(a, b) for a, b in zip(old, new)) for old, new in zip(was, parts)])


def draw(p, box, t, words):
    p.save()
    panel = QPainterPath()
    panel.addRoundedRect(box, 22, 22)
    p.fillPath(panel, QColor(T["card"]))
    for n, (x, y, colour) in enumerate(((.2, .14, tint(words)), (.86, .84, "#D65F9C"))):     # два пятна света тихо плывут
        at = QPointF(box.left() + box.width() * (x + .09 * math.sin(t * .35 + n * 3)), box.top() + box.height() * (y + .08 * math.cos(t * .28 + n)))
        glow = QRadialGradient(at, max(box.width(), box.height()) * .62)
        tone = QColor(colour)
        tone.setAlphaF(.34 if not n else .2)
        glow.setColorAt(0, tone)
        tone.setAlphaF(0)
        glow.setColorAt(1, tone)
        p.fillPath(panel, glow)

    label, shown, high, parts = pose(t)
    scale = max(.6, min(1.25, (box.width() - 60) / 260, (box.height() - 130) / 180))
    ink = QColor(T["fg"])
    p.save()
    p.translate(box.center().x(), box.top() + (box.height() - 66) / 2 + 4 * math.sin(t * 1.4))
    p.scale(scale, scale)
    card = QRectF(-120, -high / 2, 240, high)
    soft = 1.0 if QColor(T["bg"]).lightness() < 128 else .35    # на светлом тень мягче
    for grow, alpha in ((14, 14), (7, 22)):                     # тень под плиткой
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, round(alpha * soft)))
        p.drawRoundedRect(card.adjusted(-grow / 2, grow / 2, grow / 2, grow), 26, 26)
    fill, rim = QColor(ink), QColor(ink)
    fill.setAlphaF(.09)
    rim.setAlphaF(.2)
    p.setBrush(fill)
    p.setPen(QPen(rim, 1.2))
    p.drawRoundedRect(card, 24, 24)
    p.setPen(Qt.NoPen)
    for x, y, w, h, force in parts:
        tone = QColor(ink)
        tone.setAlphaF(min(1.0, max(0.0, force)))
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(card.left() + x, card.top() + y, max(1.0, w), max(1.0, h)), h / 2, h / 2)
    if label:
        p.setOpacity(shown)
        text(p, QRectF(card.left(), card.top() + 46, card.width(), 58), label, 42, T["fg"], 800, True)
    p.restore()

    text(p, QRectF(box.left(), box.bottom() - 66, box.width(), 26), "Здесь появится твой виджет", 17, T["fg"], 800, True)
    text(p, QRectF(box.left() + 12, box.bottom() - 40, box.width() - 24, 20), "Опиши его слева, и он соберётся прямо тут", 13, T["mu"], 500, elide=True)
    p.restore()
