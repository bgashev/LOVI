"""Лица персонажей на выбор: «Объём» (глаза-сферы с веками, нос, рот), «Искры» (светящиеся глаза за тенью-маской) и ещё семь из eyesets.

Обычное лицо рисуют сами kin и body. Здесь два других: им нужно только то, что есть у любого персонажа, — где глаза и
рот и какого цвета кожа под ними. skin() ложится на голову под волосами и шапкой, face() — поверх всего."""
from dataclasses import dataclass

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient

from .ink import colour

KINDS = (("usual", "Обычное лицо"), ("volume", "Объёмное лицо"), ("spark", "Искры в глазах"))
chosen = "usual"                                        # одно на всю программу, как стиль: персонаж на столе один


def use(key):
    global chosen
    chosen = key if key in dict(KINDS) else "usual"


def mix(a, b, share):
    one, two = colour(a), colour(b)
    return QColor(*(round(x + (y - x) * share) for x, y in zip(one.getRgb()[:3], two.getRgb()[:3]))).name()


def tone(words, alpha=1.0):
    found = QColor(colour(words))
    found.setAlphaF(found.alphaF() * max(0.0, min(1.0, alpha)))
    return found


@dataclass
class Eye:
    x: float
    y: float
    side: int               # -1 левый, 1 правый: куда у глаза внешний угол
    a: float                # полуширина
    b: float                # полувысота
    skin: str


@dataclass
class Face:
    eyes: list
    ink: str                # линии лица
    iris: str
    brow: str
    mood: str
    blink: float = 1.0
    dx: float = 0.0         # куда смотрит
    dy: float = 0.0
    mouth: tuple = None     # x, y, половина ширины, ровный ли
    nose: tuple = None
    lid: float = 0.0        # полуприкрытые веки от природы
    clip: QPainterPath = None       # голова: тень и свет не выходят за неё
    hair: bool = False      # на голове что-то лежит: маска темнее


# --- кисти ---
def _pen(p, ink, wide):
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(tone(ink) if isinstance(ink, str) else ink, wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))


def _stroke(p, path, ink, wide):
    _pen(p, ink, wide)
    p.drawPath(path)


def _fill(p, path, paint):
    p.setPen(Qt.NoPen)
    p.setBrush(tone(paint) if isinstance(paint, str) else paint)
    p.drawPath(path)


def _quad(p, a, c, b, wide, ink):
    path = QPainterPath(QPointF(*a))
    path.quadTo(QPointF(*c), QPointF(*b))
    _stroke(p, path, ink, wide)


def _curve(p, a, c, d, b, wide, ink):
    path = QPainterPath(QPointF(*a))
    path.cubicTo(QPointF(*c), QPointF(*d), QPointF(*b))
    _stroke(p, path, ink, wide)


def _lines(p, points, wide, ink):
    path = QPainterPath(QPointF(*points[0]))
    for one in points[1:]:
        path.lineTo(*one)
    _stroke(p, path, ink, wide)


def _oval(p, x, y, a, b, paint):
    p.setPen(Qt.NoPen)
    p.setBrush(tone(paint) if isinstance(paint, str) else paint)
    p.drawEllipse(QPointF(x, y), max(.01, a), max(.01, b))


def _soft(p, x, y, rx, ry, words, alpha):
    """Мягкое пятно: тень, румянец или блик."""
    p.save()
    p.translate(x, y)
    p.scale(rx, ry)
    fade = QRadialGradient(0, 0, 1)
    for at, part in ((0, 1.0), (.55, .6), (1, 0.0)):
        fade.setColorAt(at, tone(words, alpha * part))
    p.fillRect(QRectF(-1, -1, 2, 2), fade)
    p.restore()


def _shut(p, f, x, y, w, side, wide):
    if f.mood == "pain":
        w *= .9
        return _lines(p, ((x + side * w, y - 2.2), (x - side * w * .7, y), (x + side * w, y + 2.2)), wide, f.ink)
    up = f.mood == "happy"
    _quad(p, (x - w, y + (1 if up else -.5)), (x, y + (-2.6 if up else 2.4)), (x + w, y + (1 if up else -.5)), wide, f.ink)


# --- Объём ---
def _volume_skin(p, f, small):
    mid = sum(e.x for e in f.eyes) / len(f.eyes)
    y = sum(e.y for e in f.eyes) / len(f.eyes)
    skin = f.eyes[0].skin
    if f.clip is not None:
        _soft(p, mid - 5, y - 8, 12, 11, "#ffffff", .42)
        _soft(p, mid + 9, y + 9, 13, 11, mix(skin, "#7a2a50", .55), .45)
    for e in f.eyes:
        _soft(p, e.x, e.y - .2, e.a * 2.2, e.b * 1.75, mix(e.skin, "#7a2a50", .55), .3)
        _soft(p, e.x + e.side * 2.3, e.y + e.b * 1.75, 3.8, 2.7, "#ff4f6a", .4)
        _soft(p, e.x + e.side * 1.6, e.y + e.b * 1.45, 1.2, .8, "#ffffff", .55)


def _ball(p, f, e, small):
    """Один глаз-сфера с радужкой и настоящим веком."""
    cx, cy, s, rx, ry = e.x, e.y, e.side, e.a * 1.28, e.b * 1.12
    white = QRadialGradient(QPointF(cx, cy), max(rx, ry) * 1.1, QPointF(cx - rx * .3, cy - ry * .2), .2)
    for at, words in ((0, "#ffffff"), (.65, "#f3f0f7"), (1, "#b9aac4")):
        white.setColorAt(at, tone(words))
    _oval(p, cx, cy, rx, ry, white)
    p.save()
    ball = QPainterPath()
    ball.addEllipse(QPointF(cx, cy), rx, ry)
    p.setClipPath(ball, Qt.IntersectClip)
    r = e.a * (.8 if f.mood == "wow" else .98)
    ix, iy = cx + f.dx * .25, cy + .15 + f.dy * .25
    deep = QRadialGradient(QPointF(ix, iy), r * 1.15, QPointF(ix, iy + r * .5), .1)
    for at, words in ((0, mix(f.iris, "#ffffff", .45)), (.55, f.iris), (1, mix(f.iris, "#05020c", .75))):
        deep.setColorAt(at, tone(words))
    _oval(p, ix, iy, r, r, deep)
    _oval(p, ix, iy, r * .48, r * .48, "#0d0712")
    _oval(p, ix - r * .4, iy - r * .42, r * .28, r * .34, "#ffffff")
    _oval(p, ix + r * .42, iy + r * .4, r * .13, r * .13, tone("#ffffff", .82))
    if f.mood == "wow":
        open_ = f.blink * 1.12
    elif f.mood == "sleepy":
        open_ = .4
    else:
        open_ = f.blink * (.72 if f.mood == "angry" else .9 * (1 - f.lid * .5))
    tilt = 2.2 if f.mood == "angry" else 0
    low = cy + ry * .75 - ry * 1.85 * open_
    right, left = (low - tilt * .5, low + tilt) if s > 0 else (low + tilt, low - tilt * .5)

    def shutter():
        path = QPainterPath(QPointF(cx - rx - 2, cy - ry - 3))
        path.lineTo(cx + rx + 2, cy - ry - 3)
        path.lineTo(cx + rx + 2, right)
        path.quadTo(QPointF(cx, low + 1.3), QPointF(cx - rx - 2, left))
        path.closeSubpath()
        return path
    _fill(p, shutter().translated(0, 1), tone("#2a1030", .28))
    cover = QLinearGradient(0, cy - ry, 0, max(low, cy - ry + 1) + 1)
    cover.setColorAt(0, tone(mix(e.skin, "#6a2040", .2)))
    cover.setColorAt(1, tone(mix(e.skin, "#ffffff", .14)))
    _fill(p, shutter(), cover)
    _quad(p, (cx - s * (rx + 2), low + tilt), (cx, low + 1.3), (cx + s * (rx + 2), low - tilt * .5), 1.3 if small else 1.05, f.ink)
    p.restore()
    rim = QPainterPath()
    box = QRectF(cx - rx, cy - ry, rx * 2, ry * 2)
    rim.arcMoveTo(box, -14.3)
    rim.arcTo(box, -14.3, -151.8)                               # нижняя кромка глаза
    _stroke(p, rim, tone(mix(e.skin, "#4a1530", .45), .85), .6 if small else .45)


BROW = {"calm": (0, 0), "happy": (-.2, .7), "wow": (-.5, 1.8), "angry": (2, -.3), "sleepy": (-.3, -.3), "shut": (0, -.2), "pain": (-1.3, .4)}


def _volume_face(p, f, small):
    bt, bl = BROW.get(f.mood, BROW["calm"])
    for e in f.eyes:
        cx, cy, s, rx, ry = e.x, e.y, e.side, e.a * 1.28, e.b * 1.12
        by = cy - ry - 1.9 - bl
        _curve(p, (cx - s * rx * .8, by + bt * .9 + .3), (cx - s * rx * .2, by - .7 + bt * .3), (cx + s * rx * .4, by - .9),
               (cx + s * rx, by + .5 - bt * .3), 1.7 if small else 1.5, f.brow)
        if not small:
            _curve(p, (cx - s * rx * .7, by + bt * .9 - .05), (cx - s * rx * .2, by - 1.05 + bt * .3), (cx + s * rx * .3, by - 1.25),
                   (cx + s * rx * .75, by - .1 - bt * .3), .3, tone("#ffffff", .28))
        if f.mood in ("shut", "pain", "happy"):
            _soft(p, cx, cy, rx * 1.15, ry * .8, "#ffffff", .3)
            _shut(p, f, cx, cy, rx, s, 1.6 if small else 1.3)
        else:
            _ball(p, f, e, small)
    skin = f.eyes[0].skin
    if f.nose:
        x, y = f.nose
        _soft(p, x + .4, y + 1.2, 2.6, 1.4, mix(skin, "#5e1f38", .55), .75)
        _oval(p, x, y, 1.45, 1.2, mix(skin, "#e0607a", .2))
        _soft(p, x - .35, y - .4, .95, .8, "#ffffff", .85)
    if f.mouth and f.mood != "shut":
        x, y, w, flat = f.mouth
        ink = mix(f.ink, "#8a2440", .4)
        if f.mood in ("happy", "wow"):
            hole = QPainterPath()
            if f.mood == "wow":
                hole.addEllipse(QPointF(x, y + .4), w * .7, w * .95)
            else:
                hole.moveTo(x - w * 1.3, y - 1)
                hole.quadTo(QPointF(x, y - .1), QPointF(x + w * 1.3, y - 1))
                hole.cubicTo(QPointF(x + w, y + 3.6), QPointF(x - w, y + 3.6), QPointF(x - w * 1.3, y - 1))
            _fill(p, hole, "#4e0f26")
            p.save()
            p.setClipPath(hole, Qt.IntersectClip)
            _oval(p, x, y + 2.5, w * .85, 1.4, "#ff7d8c")
            if f.mood == "happy":
                p.fillRect(QRectF(x - w * 1.3, y - 2, w * 2.6, 1.7), tone("#ffffff"))
            p.restore()
            _stroke(p, hole, ink, .45)
        else:
            c = 1 if f.mood == "angry" else .7 if f.mood == "pain" else -.5
            bend = -.9 if f.mood == "angry" else -.8 if f.mood == "pain" else .5 if flat else 1.7
            _quad(p, (x - w, y + c), (x, y + bend), (x + w, y + c), 1.35 if small else 1.1, ink)
            _soft(p, x, y + 1.6, w * .6, .45, "#ffffff", .35)


# --- Искры ---
def _spark_skin(p, f, small):
    mid = sum(e.x for e in f.eyes) / len(f.eyes)
    y = sum(e.y for e in f.eyes) / len(f.eyes)
    b = max(e.b for e in f.eyes)
    dark = mix(f.eyes[0].skin, "#0b0616", .94 if f.hair else .8)
    k = 1.0 if f.hair else .8
    if f.clip is None:                                         # голову не обвести: мягкая маска вокруг глаз
        half = max(abs(e.x - mid) + e.a * 2.4 for e in f.eyes)
        p.save()
        p.translate(mid, y)
        p.scale(half * 1.12, b * 2.2)
        fade = QRadialGradient(0, 0, 1)
        for at, part in ((0, .95), (.66, .85), (1, 0.0)):       # плотная середина: мягкое пятно выглядело бы грязью
            fade.setColorAt(at, tone(dark, part))
        p.fillRect(QRectF(-1, -1, 2, 2), fade)
        return p.restore()
    band = QLinearGradient(0, y - b * 3.2, 0, y + b * 1.9)
    for at, alpha in ((0, 0), (.32, .6), (.63, .85), (1, 0)):
        band.setColorAt(at, tone(dark, alpha * k))
    p.fillRect(QRectF(-90, y - b * 3.2, 180, b * 5.1), band)


def _spark_face(p, f, small):
    glow, core = mix(f.iris, "#ffffff", .12), mix(f.iris, "#ffffff", .72)
    for e in f.eyes:
        cx, cy, s, a, b = e.x, e.y, e.side, e.a, e.b
        p.save()
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        _soft(p, cx, cy, a * 2.8, b * 1.7, f.iris, .2 if f.mood == "shut" else .62 * max(.25, f.blink))
        p.restore()
        w = a * 1.45
        if f.mood == "happy":
            _quad(p, (cx - w, cy + 1), (cx, cy - 2.8), (cx + w, cy + 1), 1.8 if small else 1.5, core)
        elif f.mood == "shut":
            _quad(p, (cx - w, cy), (cx, cy + 1.4), (cx + w, cy - .3), 1 if small else .75, tone(glow, .8))
        elif f.mood == "pain":
            v = w * .75
            _lines(p, ((cx + s * v, cy - 2.2), (cx - s * v * .7, cy), (cx + s * v, cy + 2.2)), 1.4, core)
        elif f.mood == "wow":
            _oval(p, cx, cy, a * 1.05, a * 1.15, glow)
            _oval(p, cx, cy, a * .6, a * .68, core)
            _oval(p, cx, cy, a * .22, a * .25, "#ffffff")
        else:
            h = b * (.2 if f.mood == "sleepy" else .52) * max(.12, f.blink) * (1 - f.lid * .5)
            t, angry = a * .4, f.mood == "angry"
            gem = QPainterPath(QPointF(cx - s * w, cy + t * .5))
            gem.quadTo(QPointF(cx - s * w * .2, cy - h * 1.5 + (h * .9 if angry else 0)), QPointF(cx + s * w * 1.1, cy - t - (.8 if angry else 0)))
            gem.quadTo(QPointF(cx + s * w * .3, cy + h * 1.6), QPointF(cx - s * w, cy + t * .5))
            _fill(p, gem, glow)
            p.save()
            p.setClipPath(gem, Qt.IntersectClip)
            _soft(p, cx + f.dx * .5, cy, a * 1.1, h * 1.35, "#ffffff", 1)
            p.restore()
    if f.mouth and f.mood in ("happy", "wow"):
        x, y, w, _ = f.mouth
        ink = mix(f.ink, "#000000", .2)
        if f.mood == "happy":
            _quad(p, (x - w, y - .4), (x, y + 1.6), (x + w, y - .4), 1, ink)
        else:
            _oval(p, x, y, w * .4, w * .55, ink)


LAYERS = {"volume": (_volume_skin, _volume_face), "spark": (_spark_skin, _spark_face)}


def _draw(x, f, layer):
    """x — кисть персонажа (ink.Ink). У вязаного стиля тело и лицо — разные листы: чужой слой не трогаем."""
    if not f.eyes or not getattr(x, "shown", lambda: True)():
        return
    p = x.p
    p.save()
    p.setOpacity(p.opacity() * max(0.0, min(1.0, x.alpha)))
    t = p.worldTransform()
    small = (t.m11() ** 2 + t.m12() ** 2) ** .5 < 2.8           # мелкому — толще линии и без тонкостей
    if layer == 0 and f.clip is not None:
        p.setClipPath(f.clip, Qt.IntersectClip)
    LAYERS[chosen][layer](p, f, small)
    p.restore()


def skin(x, f):
    _draw(x, f, 0)


def face(x, f):
    _draw(x, f, 1)


from . import eyesets                                  # noqa: E402  ещё семь лиц, им нужны кисти выше

KINDS += eyesets.KINDS
LAYERS.update(eyesets.LAYERS)
