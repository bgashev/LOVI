"""Рисунки Visor: объёмные руки (Fluent Emoji), коралловые значки действий и скелет руки."""
import math
import time

import numpy as np
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap

from ..widgets import T
from . import facemesh

ICONS = Path(__file__).parent / "icons"
# ключ, название, подсказка
OWN = ("own", "plus")        # карточки своих жестов и «добавить»
GESTURES = (("move", "Вести курсор", "указательный палец"), ("click", "Клик", "большой + указательный"),
            ("right", "Правый клик", "«ОК» средним пальцем"), ("drag", "Перетащить", "щипнул и повёл"),
            ("scroll", "Прокрутка", "два пальца вверх-вниз"), ("snipe", "Снайпер", "отведи большой палец"),
            ("wake", "Разбудить", "ладонь на 1 секунду"), ("sleep", "Усыпить", "кулак на 1 секунду"),
            ("shush", "Тсс", "палец к губам: звук"),
            ("zoom", "Масштаб", "два щипка: развести"))
# режим «Пульт»
MEDIA = (("play", "Пауза и пуск", "ладонь на полсекунды"), ("like", "Лайк", "палец вверх"),
         ("dislike", "Дизлайк", "палец вниз"), ("seek", "Перемотка", "взмах вбок: 5 секунд"),
         ("feed", "Следующее", "взмах вверх или вниз"), ("volume", "Громкость", "щипни и крути"),
         ("shush", "Тсс", "палец к губам: звук"), ("sleep", "Усыпить", "кулак на 1 секунду"))
BONES = ((0, 1, 2, 3, 4), (0, 5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (0, 17, 18, 19, 20), (5, 9, 13, 17))
_cache = {}


def hand_pixmap(key):
    if key not in _cache:
        _cache[key] = QPixmap(str(ICONS / f"{key}.png"))
    return _cache[key]


def pose_of(key, t):
    """Как двигается рука на карточке: сдвиг (в долях значка), масштаб, поворот."""
    wave = math.sin(t * math.tau / 1.6)
    if key == "move":
        return .07 * wave, 0, 1, 0
    if key in ("click", "right"):
        phase = (t % 1.2) / 1.2
        return 0, 0, 1 - .16 * max(0, 1 - abs(phase - .4) * 5), 0
    if key == "drag":
        return .09 * wave, 0, .92, 0
    if key == "scroll":
        return 0, -.09 * abs(wave), 1, 0
    if key == "snipe":
        return .03 * wave, .02 * math.cos(t * 5), 1, 0
    if key == "wake":
        return 0, 0, 1, 9 * wave
    if key == "shush":
        return 0, .025 * wave, 1, 0
    if key == "zoom":
        return 0, 0, .92 + .1 * wave, 0
    if key == "seek":
        return .09 * wave, 0, .95, 0
    if key == "feed":
        return 0, .09 * wave, .95, 0
    if key == "volume":
        return 0, 0, 1, 14 * wave
    if key in ("like", "dislike", "play"):
        return 0, 0, 1 + .04 * wave, 0
    return 0, 0, 1 - .1 * abs(wave), 0


def badge(p, key, box):
    """Коралловый кружок с действием мыши."""
    p.setPen(QPen(QColor(T["card"]), max(1.5, box.width() * .11)))
    p.setBrush(QColor(T["ac"]))
    p.drawEllipse(box)
    k = box.width() / 24
    p.save()
    p.translate(box.center())
    p.scale(k, k)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T["on"]), 2.0, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    path = QPainterPath()

    def line(*pts):
        path.moveTo(*pts[0])
        for point in pts[1:]:
            path.lineTo(*point)

    if key == "move":
        line((-4, -6), (-4, 5), (-1, 2), (2, 7), (4, 6), (1.5, 1), (5.5, 1), (-4, -6))
    elif key in ("click", "right"):
        path.addRoundedRect(QRectF(-4.5, -6.5, 9, 13), 4.5, 4.5)
        line((0, -6.5), (0, -1))
        line((-4.5, -1), (4.5, -1))
        side = QPainterPath()
        x = -4.5 if key == "click" else 0
        side.addRect(QRectF(x, -6.5, 4.5, 5.5))
        p.fillPath(side.intersected(path), QColor(T["on"]))
    elif key == "drag":
        line((-7, 0), (7, 0))
        line((0, -7), (0, 7))
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            tip = (7 * dx, 7 * dy)
            line((tip[0] - 2.5 * dx - 2.5 * dy, tip[1] - 2.5 * dy - 2.5 * dx), tip,
                 (tip[0] - 2.5 * dx + 2.5 * dy, tip[1] - 2.5 * dy + 2.5 * dx))
    elif key == "scroll":
        line((0, -7), (0, 7))
        line((-3, -4), (0, -7), (3, -4))
        line((-3, 4), (0, 7), (3, 4))
    elif key == "snipe":
        path.addEllipse(QPointF(0, 0), 5, 5)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            line((4 * dx, 4 * dy), (7.5 * dx, 7.5 * dy))
    elif key == "shush":
        line((-6, -2.5), (-3, -2.5), (1, -6), (1, 6), (-3, 2.5), (-6, 2.5), (-6, -2.5))
        line((3.5, -2.5), (7.5, 2.5))
        line((7.5, -2.5), (3.5, 2.5))
    elif key == "zoom":
        path.addEllipse(QPointF(-1, -1), 5, 5)
        line((2.5, 2.5), (7, 7))
        line((-3.5, -1), (1.5, -1))
        line((-1, -3.5), (-1, 1.5))
    elif key == "seek":
        line((-7, -5), (-1, 0), (-7, 5), (-7, -5))
        line((1, -5), (7, 0), (1, 5), (1, -5))
    elif key == "feed":
        line((-4, -2), (0, -7), (4, -2))
        line((-4, 2), (0, 7), (4, 2))
    elif key == "volume":
        line((-6, -2.5), (-3, -2.5), (1, -6), (1, 6), (-3, 2.5), (-6, 2.5), (-6, -2.5))
        path.arcMoveTo(QRectF(-4, -5, 10, 10), 45)
        path.arcTo(QRectF(-4, -5, 10, 10), 45, -90)
    elif key == "play":
        line((-3.5, -5.5), (5.5, 0), (-3.5, 5.5), (-3.5, -5.5))
    elif key == "like":
        path.moveTo(-6, -1)
        path.cubicTo(-6, -6, 0, -6, 0, -2)
        path.cubicTo(0, -6, 6, -6, 6, -1)
        path.cubicTo(6, 2, 2, 5, 0, 6.5)
        path.cubicTo(-2, 5, -6, 2, -6, -1)
    elif key == "dislike":
        line((-5, -5), (5, 5))
        line((5, -5), (-5, 5))
    elif key == "wake":
        path.arcMoveTo(QRectF(-6, -5.5, 12, 12), 125)
        path.arcTo(QRectF(-6, -5.5, 12, 12), 125, 290)
        line((0, -7), (0, -1))
    else:
        path.moveTo(2, -6.5)
        path.cubicTo(-9, -5, -7, 8, 2, 6.5)
        path.cubicTo(5, 6, 6, 4, 6.5, 2.5)
        path.cubicTo(-1, 4, -3, -3, 2, -6.5)
    p.drawPath(path)
    p.restore()


# правый клик рисуется скелетом: эмодзи «большой + средний» не бывает, а щепоть сбоку никто не понимал
_W = (110, 188)
PINCH_IDLE = ((_W, (80, 120), (75, 91), (70, 63), (66, 36)), (_W, (124, 118), (129, 90), (133, 64), (138, 38)),
              (_W, (141, 130), (152, 108), (161, 89), (170, 72)), ((80, 120), (102, 114), (124, 118), (141, 130)))
PINCH_LIVE = ((_W, (102, 114), (101, 88), (72, 94), (58, 123)), (_W, (82, 168), (54, 165), (38, 142), (58, 123)))


def pinch_hand(p, size, t=None):
    """Рука правого клика: (0, 0) — середина низа квадрата со стороной size."""
    unit = size / 180
    spot = lambda q: QPointF((q[0] - 104) * unit, (q[1] - 203) * unit)
    live = QColor(T["ac"])
    for chains, colour, alpha in ((PINCH_IDLE, QColor(T["mu"]), .75), (PINCH_LIVE, live, 1.0)):
        colour.setAlphaF(alpha)
        p.setPen(QPen(colour, max(1.4, 6 * unit), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for chain in chains:
            p.drawPolyline([spot(q) for q in chain])
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        for point in {q for chain in chains for q in chain}:
            p.drawEllipse(spot(point), 6.5 * unit, 6.5 * unit)
    wave = .45 if t is None else (t % 1.2) / 1.2             # кольцо расходится в точке касания
    ring = QColor(T["ac"])
    ring.setAlphaF(1.0 if t is None else 1 - wave)
    p.setPen(QPen(ring, max(1.2, 5 * unit)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(spot((58, 123)), (9 + 18 * wave) * unit, (9 + 18 * wave) * unit)


def hand(p, key, box, t=None, with_badge=True):
    """Рука жеста в квадрате box; t — время для движения."""
    picture = hand_pixmap(key)
    dx, dy, scale, turn = pose_of(key, t) if t is not None else (0, 0, 1, 0)
    size = box.width()
    p.save()
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.translate(box.center().x() + dx * size, box.bottom() + dy * size)
    p.rotate(turn)
    p.scale(scale, scale)
    if key == "right":
        pinch_hand(p, size, t)
    else:
        p.drawPixmap(QRectF(-size / 2, -size, size, size), picture, QRectF(picture.rect()))
    p.restore()
    if with_badge:
        side = max(16, size * .42)
        badge(p, key, QRectF(box.right() - side * .72, box.bottom() - side * .72, side, side))


def skeleton(p, points, place, scale=1.0, alpha=1.0):
    """21 точка поверх кадра; place(x, y) переводит доли кадра в точки окна."""
    spots = [QPointF(*place(float(x), float(y))) for x, y in points]
    p.save()
    p.setOpacity(alpha)
    glow = QColor("#ffffff")
    glow.setAlpha(36)
    for width, colour in ((11 * scale, glow), (1.8 * scale, QColor(T["ac"]))):
        p.setPen(QPen(colour, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for chain in BONES:
            for a, b in zip(chain, chain[1:]):
                p.drawLine(spots[a], spots[b])
    p.setPen(QPen(QColor(T["ac"]), 1.6 * scale))
    for i, spot in enumerate(spots):
        tip = i in (4, 8, 12, 16, 20)
        p.setBrush(QColor(T["ac"] if tip else "#ffffff"))
        p.drawEllipse(spot, (4.2 if tip else 3.0) * scale, (4.2 if tip else 3.0) * scale)
    p.restore()


def face_mesh(p, points, place, alpha=1.0):
    """Сетка лица поверх кадра: тонкие треугольники и точки, в тех же цветах, что и скелет руки."""
    spots = [QPointF(*place(float(x), float(y))) for x, y in points]
    size = max(math.hypot(spots[454].x() - spots[234].x(), spots[454].y() - spots[234].y()), 1.0)     # ширина лица
    grow = min(max(size / 300, .6), 1.6)
    p.save()
    p.setOpacity(alpha)
    line = QColor(T["ac"])
    line.setAlpha(96)
    p.setPen(QPen(line, grow, Qt.SolidLine, Qt.RoundCap))
    p.drawLines([spots[i] for pair in facemesh.EDGES for i in pair])
    dot = QColor("#ffffff")
    dot.setAlpha(170)
    p.setPen(QPen(dot, 2.3 * grow, Qt.SolidLine, Qt.RoundCap))
    p.drawPoints(spots)
    p.restore()


# что держат и чьим рисунком
HOLDS = {"wake": "wake", "tosleep": "sleep", "shush": "shush", "like": "like", "dislike": "dislike", "play": "play"}


class Gauge:
    """Заполнение кольца по часам, а не по кадрам камеры: идёт ровно на частоте экрана,
    а если жест пропал, плавно откатывается."""

    def __init__(self):
        self.value, self.state = 0.0, ""
        self.since, self.long, self.ticked = 0.0, 1.0, 0.0

    def feed(self, shot):
        state = shot.get("state", "") if shot else ""
        if state in HOLDS and shot.get("since"):
            self.state, self.since, self.long = state, shot["since"], shot.get("long") or 1.0
            return
        if state not in HOLDS and self.value > .85:
            self.value = 0.0            # додержали: кольцо уходит сразу, дальше вспышка жеста
        self.since = 0.0

    def step(self, now=None):
        now = time.monotonic() if now is None else now
        dt, self.ticked = min(max(now - self.ticked, 0.0), .05), now
        if self.since:
            goal = min(max((now - self.since) / self.long, 0.0), 1.0)
            self.value = goal if goal >= self.value else self.value + (goal - self.value) * (1 - math.exp(-dt * 12))
        else:
            self.value *= math.exp(-dt * 7)
            if self.value < .012:
                self.value = 0.0
        return self.value


def ring(p, centre, radius, share, width=4.0, track="#40ffffff"):
    """Кольцо удержания."""
    box = QRectF(centre.x() - radius, centre.y() - radius, radius * 2, radius * 2)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(track), width))
    p.drawEllipse(box)
    if share > 0:
        p.setPen(QPen(QColor(T["ac"]), width, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(box, 90 * 16, -int(360 * 16 * min(share, 1)))


# --- голова: «глазки» в лёгкой объёмной сетке ----------------------------------------------------
def _around(u, v):
    """Точки поверхности шара: u — угол вокруг оси, v — высота от -1 (верх) до 1 (низ)."""
    wide = np.sqrt(np.maximum(0, 1 - v * v))
    return np.stack([np.sin(u) * wide, v + u * 0, np.cos(u) * wide], -1)


_RINGS = [_around(np.linspace(0, 2 * np.pi, 33), np.full(33, v)) for v in (-.87, -.6, -.3, 0, .3, .6, .87)]
_MERIDIANS = [_around(np.full(25, a), np.sin(np.linspace(-np.pi / 2, np.pi / 2, 25))) for a in (np.arange(8) + .5) / 8 * 2 * np.pi]


def _turned(points, yaw, pitch):
    x, y, z = points[..., 0], points[..., 1], points[..., 2]
    x, z = x * np.cos(yaw) + z * np.sin(yaw), -x * np.sin(yaw) + z * np.cos(yaw)
    y, z = y * np.cos(pitch) - z * np.sin(pitch), y * np.sin(pitch) + z * np.cos(pitch)
    return np.stack([x, y, z], -1)


def both(one):
    """84 числа: точки обеих рук своего жеста, расставленные так, как их показывали."""
    first = np.array(one["dots"], np.float64).reshape(21, 2)
    second = np.array(one["other"]["dots"], np.float64).reshape(21, 2)
    return [*first.reshape(-1), *second.reshape(-1)]


def dots(p, box, points):
    """Свой жест точками: 42 числа на руку (x, y в долях кадра), вписываются в прямоугольник box."""
    spots = np.array(points, np.float64).reshape(-1, 2) * (16, 9)      # доли кадра → пропорции камеры
    low, high = spots.min(0), spots.max(0)
    wide, high_ = np.maximum(high - low, 1e-6)
    scale = min(box.width() / float(wide), box.height() / float(high_)) * .9
    spots = (spots - (low + high) / 2) * scale
    at = [box.center() + QPointF(float(x), float(y)) for x, y in spots]
    hands = len(at) // 21
    k = min(box.width(), box.height()) / 88 * (.8 if hands > 1 else 1.0)
    p.save()
    colour = QColor(T["mu"])
    colour.setAlphaF(.55)
    p.setPen(QPen(colour, 2.2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    for hand_ in range(hands):
        for chain in BONES:
            for one, two in zip(chain, chain[1:]):
                p.drawLine(at[hand_ * 21 + one], at[hand_ * 21 + two])
    p.setPen(Qt.NoPen)
    for i, spot in enumerate(at):
        tip = i % 21 in (4, 8, 12, 16, 20)
        p.setBrush(QColor(T["ac"] if tip else T["fg"]))
        size = (3.6 if tip else 2.4) * k
        p.drawEllipse(spot, size, size)
    p.restore()


def head(p, box, yaw, pitch, roll, now, mood="", alpha=1.0):
    """Голова в квадрате box: сетка крутится вместе с тобой, глаза и рот лежат на ней.
    mood: "" — спокойно, "wow" — увидел чужого, "sad" — тебя нет."""
    # углы головы в радианах, чуть усиленные: на маленьком лице точные почти не видны
    yaw, pitch = max(-.85, min(.85, yaw * 1.3)), max(-.6, min(.6, pitch * 1.5))
    pitch = -pitch - .2     # у шара плюс — это вверх; и он чуть сверху: кольца идут дугами, объём виден даже прямо
    r = box.height() * .48
    cx, cy = box.center().x(), box.center().y()
    p.save()
    p.translate(cx, cy)
    p.rotate(math.degrees(max(-.6, min(.6, roll))))         # наклон к плечу
    p.translate(-cx, -cy)
    # сетка: ближние линии светлее, дальние почти пропадают, поэтому виден объём
    near, far, edge = [], [], []
    for line in _RINGS + _MERIDIANS:
        q = _turned(line, yaw, pitch)
        spots = [QPointF(cx + x * r, cy + y * r) for x, y in q[:, :2]]
        depth = (q[1:, 2] + q[:-1, 2]) / 2
        for i, z in enumerate(depth):
            (near if z > .55 else edge if z > 0 else far).extend((spots[i], spots[i + 1]))
    for lines, share in ((far, .05), (edge, .15), (near, .32)):
        colour = QColor("#F6F4F1")
        colour.setAlphaF(share * alpha)
        p.setPen(QPen(colour, max(r / 70, .8), Qt.SolidLine, Qt.RoundCap))
        if lines:
            p.drawLines(lines)

    def at(u, v, up=1.05):
        x, y, z = _turned(_around(np.array(u * 1.05), np.array(v)), yaw, pitch) * up
        return QPointF(cx + x * r, cy + y * r)

    beat = now % 3.6
    open_ = 1.0 if beat < 3.45 else max(.1, abs(beat - 3.525) / .075)      # моргает сам
    ink = QColor("#F6F4F1")
    ink.setAlphaF(alpha)
    for side in (-1, 1):
        squeeze = max(.3, np.cos(side * .36 * 1.05 + yaw))
        wide, high = r * .15 * squeeze, r * (.26 if mood == "wow" else .21) * open_
        spot = at(side * .36, -.14)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        round_ = min(wide, high)
        p.drawRoundedRect(QRectF(spot.x() - wide, spot.y() - high, wide * 2, high * 2), round_, round_)
        if open_ > .3:
            pupil = QColor("#000000")
            pupil.setAlphaF(alpha)
            p.setBrush(pupil)
            p.drawEllipse(spot + QPointF(np.sin(yaw) * wide * .45, -np.sin(pitch + .2) * high * .4), wide * .5, wide * .55)
    p.setPen(QPen(ink, max(r * .07, 1.6), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.NoBrush)
    if mood == "wow":
        p.drawEllipse(at(0, .45), r * .08 * max(.35, np.cos(yaw)), r * .09)
    else:
        bend = -.09 if mood == "sad" else .09
        mouth = QPainterPath()
        for i in range(13):
            k = i / 6 - 1
            spot = at(k * .3, .44 + bend * (1 - k * k) - bend / 2)
            mouth.moveTo(spot) if not i else mouth.lineTo(spot)
        p.drawPath(mouth)
    p.restore()
