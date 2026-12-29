"""Рукодельные стили персонажей: вязаный, бумага и карандаш. Живут рывками, как кукольный мультфильм: рисуем поворот
двенадцать раз в секунду и держим, поэтому персонаж на столе почти ничего не стоит компьютеру."""
import functools
import math
import random

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QPainter, QPainterPath, QPainterPathStroker, QPen

from . import body, faces
from .ink import Ink

STITCH = 2.7, 2.35          # петля в единицах рисунка: ширина и высота


def full(p, path):
    path.setFillRule(Qt.WindingFill)
    p.drawPath(path)


class Craft(Ink):
    """Кисть, у которой каждая фигура идёт через paint_: свой стиль меняет только её. part: body, face или всё разом."""

    def __init__(self, painter, part=""):
        super().__init__(painter)
        self.part, self.past = part, False

    def passed(self, _):
        self.past = True

    def shown(self):
        return not self.part or self.past == (self.part == "face")

    def fill(self):
        if self.shown():
            self.shape(self.path, self.tone(self.paint))

    def stroke(self):
        if not self.shown():
            return
        if self.wide > 4.5:                                     # толстая линия — это лапа или хвост: такая же деталь
            pen = QPainterPathStroker()
            pen.setWidth(self.wide)
            pen.setCapStyle(Qt.FlatCap if self.cap == "butt" else Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            return self.shape(pen.createStroke(self.path).simplified(), self.tone(self.ink))
        self.thread(self.path, self.tone(self.ink), self.wide)

    def block(self, x, y, w, h):
        if self.shown():
            super().block(x, y, w, h)

    def dot(self, x, y, r, paint):
        path = QPainterPath()
        path.addEllipse(QPointF(x, y), r, r)
        if self.shown():
            self.shape(path, self.tone(paint))

    def slab(self, x, y, w, h, r, paint):
        path = QPainterPath()
        r = min(r, abs(w) / 2, abs(h) / 2)
        path.addRoundedRect(QRectF(x, y, w, h), r, r)
        if self.shown():
            self.shape(path, self.tone(paint))

    def word(self, *a, **b):
        if self.shown():
            super().word(*a, **b)

    # --- что меняет стиль ---
    def shape(self, path, tone):
        self.p.setPen(Qt.NoPen)
        self.p.setBrush(tone)
        full(self.p, path)

    def thread(self, path, tone, wide):
        self.p.setBrush(Qt.NoBrush)
        self.p.setPen(QPen(tone, wide, Qt.SolidLine, Qt.FlatCap if self.cap == "butt" else Qt.RoundCap, Qt.RoundJoin))
        self.p.drawPath(path)


def page(i, o, t, k, craft):
    """Персонаж этой кистью на своём листе."""
    from .looks import FOOT_X, FOOT_Y, HIGH, SMOOTH, WIDE
    image = QImage(math.ceil(WIDE * k), math.ceil(HIGH * k), QImage.Format_ARGB32_Premultiplied)
    image.fill(0)
    p = QPainter(image)
    p.setRenderHints(SMOOTH)
    p.scale(k, k)
    p.translate(FOOT_X, FOOT_Y)
    made = craft(p)
    body.pet(made, i, o, t, made.passed)
    p.end()
    return image


def pixels(image):
    return np.frombuffer(image.constBits(), np.uint8).reshape(image.height(), image.bytesPerLine() // 4, 4)[:, :image.width()]


def picture(data):
    data = np.ascontiguousarray(data)
    return QImage(data.tobytes(), data.shape[1], data.shape[0], data.shape[1] * 4, QImage.Format_ARGB32_Premultiplied).copy()


# --- вязаный ---
@functools.lru_cache(maxsize=16)
def loop(w, h):
    """Одна петля чулочной вязки: два лепестка «галочкой», 0…1."""
    q = 6
    yy, xx = (np.mgrid[0:h * q, 0:w * q] + .5) / q
    yy, xx, out = yy / h, xx / w, np.zeros((h * q, w * q), np.float32)
    for side in (-1, 1):
        for drop in (-1, 0, 1):
            x, y = (xx - .5 - side * .245) * 1.0, (yy - .5 - drop) * .85
            turn = side * .5
            u, v = x * math.cos(turn) + y * math.sin(turn), -x * math.sin(turn) + y * math.cos(turn)
            out = np.maximum(out, np.clip(1 - (u / .235) ** 2 - (v / .60) ** 2, 0, 1) ** .5)
    return out.reshape(h, q, w, q).mean((1, 3))


def knit(i, o, t, k):
    """Цвет каждой петли берём с маленького рисунка: одна точка — одна петля. Глаза и рот пришиты сверху."""
    from .looks import HIGH, WIDE
    w, h = max(3, round(STITCH[0] * k)), max(3, round(STITCH[1] * k))
    cols, rows = math.ceil(WIDE / STITCH[0]), math.ceil(HIGH / STITCH[1])
    mini = page(i, o, t, 1.0, lambda p: Craft(p, "body")).scaled(cols, rows, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    small = pixels(mini).astype(np.float32)      # mini держим: pixels смотрит прямо в память картинки, без копии программа падала
    alpha = small[..., 3:4]
    on, tone = alpha[..., 0], np.where(alpha > 0, small[..., :3] * 255 / np.maximum(alpha, 1), 0)
    faint, whole = (on > 12) & (on <= 112), on > 112             # край петли или есть, или нет; а прозрачный целиком — прозрачный
    inside = np.zeros_like(faint)
    inside[1:-1, 1:-1] = faint[1:-1, 1:-1] & faint[:-2, 1:-1] & faint[2:, 1:-1] & faint[1:-1, :-2] & faint[1:-1, 2:]
    on = np.where(whole, 1.0, np.where(inside, on / 255, 0.0)).astype(np.float32)
    tile = np.tile(loop(w, h), (rows, cols))[..., None]
    wool, mask = tone.repeat(h, 0).repeat(w, 1), on.repeat(h, 0).repeat(w, 1)
    out = np.zeros((rows * h, cols * w, 4), np.uint8)
    lit = np.clip(wool * (.46 + .62 * tile) + 13 * tile, 0, 255)
    out[..., :3] = lit * mask[..., None]
    out[..., 3] = mask * 255
    image = picture(out)
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    eyes = page(i, o, t, max(1.0, k), lambda p: Craft(p, "face"))
    spot, soft = QRectF(image.rect()), QImage(eyes.size(), QImage.Format_ARGB32_Premultiplied)
    soft.fill(0)                                                # тень от пуговиц на шерсти
    q = QPainter(soft)
    q.drawImage(0, 0, eyes)
    q.setCompositionMode(QPainter.CompositionMode_SourceIn)
    q.fillRect(soft.rect(), QColor(25, 12, 20, 80))
    q.end()
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    p.drawImage(spot.translated(.5 * k, .9 * k), soft)
    p.setCompositionMode(QPainter.CompositionMode_SourceOver)
    p.drawImage(spot, eyes)
    p.end()
    return image


# --- бумага ---
class Sheets(Craft):
    """Каждая деталь — свой лист: снизу мягкая тень, по верхнему краю свет."""

    def shape(self, path, tone):
        p, box = self.p, path.boundingRect()
        leaf = tone.alphaF() > .9 and max(box.width(), box.height()) > 8.6 and min(box.width(), box.height()) > 3
        if leaf:
            p.setBrush(Qt.NoBrush)
            for far, dark in ((2.6, 16), (1.6, 26), (.8, 36)):
                p.save()
                p.translate(far * .35, far * .8)
                p.setPen(QPen(QColor(40, 22, 30, dark), far, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                p.drawPath(path)
                p.restore()
        p.setPen(Qt.NoPen)
        p.setBrush(tone)
        full(p, path)
        if leaf:
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            p.setBrush(Qt.NoBrush)
            p.translate(.25, .5)
            p.setPen(QPen(QColor(255, 255, 255, 135 if tone.lightnessF() > .3 else 60), .9))
            p.drawPath(path)
            p.restore()


@functools.lru_cache(maxsize=4)
def grain(kind):
    """Плитка волокон бумаги или зерна карандаша: прозрачные светлые и тёмные крапинки."""
    r = np.random.default_rng(7)
    n = r.normal(size=(192, 192)).astype(np.float32)
    n = (n + np.roll(n, 1, 0) + np.roll(n, 1, 1) + np.roll(n, (1, 1), (0, 1))) / 2
    if kind == "pencil":
        a = np.clip(n * 60 - 6, 0, 150)
        return picture(np.repeat(a[..., None], 4, 2).astype(np.uint8))              # белые проплешины
    a = np.clip(np.abs(n) * 15, 0, 60)
    return picture(np.dstack([np.where(n > 0, a, 0)] * 3 + [a]).astype(np.uint8))


def textured(image, kind):
    p = QPainter(image)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    p.fillRect(image.rect(), QBrush(grain(kind)))
    p.end()
    return image


def paper(i, o, t, k):
    return textured(page(i, o, t, max(1.0, k), Sheets), "paper")


# --- карандаш ---
class Pencil(Craft):
    """Штриховка внутри и двойной дрожащий контур. seed меняется, и рисунок чуть «дышит»."""
    seed = 0

    def shake(self, path, n, far):
        """Та же линия дрогнувшей рукой."""
        out, dice = QPainterPath(path), random.Random(self.seed * 97 + n * 13 + path.elementCount())
        for m in range(out.elementCount()):
            one = out.elementAt(m)
            out.setElementPositionAt(m, one.x + dice.uniform(-far, far), one.y + dice.uniform(-far, far))
        return out

    def shape(self, path, tone):
        p, box = self.p, path.boundingRect()
        p.setPen(Qt.NoPen)
        if box.width() < 3.2 and box.height() < 3.2:
            p.setBrush(tone)
            return full(p, path)
        deep = tone.lightnessF() < .25
        keep = .9 if deep else .56
        pale = QColor(*(round(v * keep + 252 * (1 - keep)) for v in (tone.red(), tone.green(), tone.blue())), tone.alpha())
        p.setBrush(pale)
        full(p, path)
        if not deep and tone.lightnessF() < .97:
            hatch, dice, x, high = QPainterPath(), random.Random(self.seed * 31 + round(box.width() * 10)), box.left() - box.height(), box.height()
            while x < box.right() + 2:
                slip = dice.random() * 1.1
                hatch.moveTo(x + slip, box.bottom() + 1)
                hatch.lineTo(x + high * .9 + slip + dice.random() * 1.4, box.top() - 1)
                x += 1.6
            p.save()
            p.setClipPath(path, Qt.IntersectClip)
            lead = QColor(tone).darker(130)
            lead.setAlphaF(tone.alphaF() * .72)
            p.setPen(QPen(lead, .7, Qt.SolidLine, Qt.RoundCap))
            p.setBrush(Qt.NoBrush)
            p.drawPath(hatch)
            p.restore()
        p.setBrush(Qt.NoBrush)
        for n, (wide, strong) in enumerate(((.95, .95), (.55, .55))):
            p.setPen(QPen(QColor(58, 48, 56, round(255 * strong * tone.alphaF())), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(self.shake(path, n, .28 + .22 * n))

    def thread(self, path, tone, wide):
        super().thread(self.shake(path, 1, .16), tone, wide * .85)


def pencil(i, o, t, k):
    from .looks import ring
    Pencil.seed = int(t * 6) % 4
    image = textured(page(i, o, t, max(1.0, k), Pencil), "pencil")
    out = ring(image, 1.4 * k, "#FDFBF6")                       # вырезан из альбома: белая кромка видна и на тёмных обоях
    p = QPainter(out)
    p.drawImage(0, 0, image)
    p.end()
    return out


STYLES = {"knit": knit, "paper": paper, "pencil": pencil}
BEAT = 12                   # столько раз в секунду меняется поза
_held = {}


def still(look, i, o, t, k):
    """Готовый лист: новый раз в 1/BEAT секунды или когда сменилось занятие."""
    k = round(min(4.0, max(1.0, k)) * 8) / 8
    key = look, faces.chosen, i, k, o.st, o.dir
    beat = math.floor(t * BEAT)
    found = _held.get(key)
    if found is None or found[0] != beat or body.HEROES[i] is not found[2]:
        if len(_held) > 60:
            _held.clear()
        found = _held[key] = beat, STYLES[look](i, o, t, k), body.HEROES[i]
    return found[1]
