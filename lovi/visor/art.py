"""Рисунки Visor: объёмные руки (Fluent Emoji), коралловые значки действий и скелет руки."""
import math
import time

import numpy as np
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen

from ..widgets import T
from . import facemesh

# ключ, название, подсказка
OWN = ("own", "plus")        # карточки своих жестов и «добавить»
GESTURES = (("move", "Вести курсор", "указательный палец"), ("click", "Клик", "большой + указательный"),
            ("right", "Правый клик", "«ОК» средним пальцем"), ("drag", "Перетащить", "щипнул и повёл"),
            ("scroll", "Прокрутка", "два пальца вверх-вниз"), ("snipe", "Снайпер", "отведи большой палец"),
            ("wake", "Разбудить", "ладонь на 1 секунду"), ("sleep", "Усыпить", "кулак на 1 секунду"),
            ("shush", "Тсс", "палец к губам: звук"),
            ("dictate", "Диктовка", "«позвони»: начать и кончить"),
            ("zoom", "Масштаб", "два щипка: развести"))
# режим «Пульт»
MEDIA = (("play", "Пауза и пуск", "ладонь на полсекунды"), ("like", "Лайк", "палец вверх"),
         ("dislike", "Дизлайк", "палец вниз"), ("seek", "Перемотка", "взмах вбок: 5 секунд"),
         ("feed", "Следующее", "взмах вверх или вниз"), ("volume", "Громкость", "щипни и крути"),
         ("shush", "Тсс", "палец к губам: звук"), ("sleep", "Усыпить", "кулак на 1 секунду"),
         ("dictate", "Диктовка", "«позвони»: начать и кончить"))
BONES = ((0, 1, 2, 3, 4), (0, 5, 6, 7, 8), (9, 10, 11, 12), (13, 14, 15, 16), (0, 17, 18, 19, 20), (5, 9, 13, 17))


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
    elif key == "dictate":                               # микрофон
        path.addRoundedRect(QRectF(-2.8, -7, 5.6, 9), 2.8, 2.8)
        path.moveTo(-5.5, -1)
        path.cubicTo(-5.5, 6, 5.5, 6, 5.5, -1)
        line((0, 4.5), (0, 7.5))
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


# жесты нарисованы скелетом руки, каким его видит камера: 21 точка, рабочие пальцы цветом программы
_W = (110, 188)
_MCP = {"i": (80, 120), "m": (102, 114), "r": (124, 118), "p": (141, 130)}
_UP = {"i": ((75, 91), (70, 63), (66, 36)), "m": ((102, 85), (103, 56), (104, 28)),
       "r": ((129, 90), (133, 64), (138, 38)), "p": ((152, 108), (161, 89), (170, 72))}
_BENT = {"i": ((78, 100), (86, 119), (88, 137)), "m": ((102, 93), (106, 113), (106, 134)),
         "r": ((126, 97), (127, 117), (124, 136)), "p": ((145, 112), (142, 130), (136, 143))}
_THUMB = {"open": ((56, 154), (38, 134), (24, 116)), "wide": ((52, 160), (28, 150), (6, 144)),
          "fold": ((66, 143), (82, 130), (101, 131)), "up": ((70, 141), (62, 112), (58, 84)),
          "index": ((56, 160), (38, 142), (46, 121)), "middle": ((54, 165), (38, 142), (58, 123))}
_PINCH = {"index": ("i", ((66, 97), (50, 103), (46, 121))), "middle": ("m", ((101, 88), (72, 94), (58, 123)))}
# поза: вытянутые пальцы, большой, рабочие пальцы (t — большой)
POSES = {"move": ("i", "fold", "i"), "click": ("", "index", "it"), "right": ("irp", "middle", "mt"),
         "drag": ("mrp", "index", "it"), "scroll": ("im", "fold", "im"), "snipe": ("i", "wide", "it"),
         "wake": ("imrp", "open", "imrpt"), "sleep": ("", "fold", "imrpt"), "like": ("", "up", "t"),
         "dislike": ("", "up", "t"), "play": ("imrp", "open", "imrpt"), "seek": ("imrp", "open", "imrpt"),
         "feed": ("im", "fold", "im"), "volume": ("", "index", "it"), "zoom": ("", "index", "it"),
         "shush": ("i", "fold", "i"), "dictate": ("p", "wide", "pt")}


def bones(key):
    """(пальцы: [(рабочий ли, точки)], точка щипка или None)."""
    up, thumb, live = POSES[key]
    pinched, tips = _PINCH.get(thumb, ("", ()))
    chains = [(f in live, (_W, _MCP[f], *(tips if f == pinched else _UP[f] if f in up else _BENT[f]))) for f in "imrp"]
    chains.append(("t" in live, (_W, (82, 168), *_THUMB[thumb])))
    chains.append((False, tuple(_MCP.values())))
    if key == "dislike":                                         # тот же кулак вверх ногами
        chains = [(on, tuple((x, 224 - y) for x, y in points)) for on, points in chains]
    return chains, tips[-1] if tips else None


def _draw(p, key, spot, unit, t):
    chains, touch = bones(key)
    for active in (False, True):
        colour = QColor(T["ac" if active else "mu"])
        colour.setAlphaF(1.0 if active else .75)
        mine = [points for on, points in chains if on == active]
        p.setPen(QPen(colour, max(1.4, 6 * unit), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for points in mine:
            p.drawPolyline([spot(q) for q in points])
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        for point in {q for points in mine for q in points}:
            p.drawEllipse(spot(point), 6.5 * unit, 6.5 * unit)
    if touch is None:
        return
    wave = .45 if t is None else (t % 1.2) / 1.2                 # кольцо расходится в точке касания
    ring = QColor(T["ac"])
    ring.setAlphaF(1.0 if t is None else 1 - wave)
    p.setPen(QPen(ring, max(1.2, 5 * unit)))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(spot(touch), (9 + 18 * wave) * unit, (9 + 18 * wave) * unit)


def figure(p, key, size, t=None):
    """Рисунок жеста: (0, 0) — середина низа квадрата со стороной size."""
    unit = size / 180
    every = [q for _, points in bones(key)[0] for q in points]
    middle = (min(x for x, _ in every) + max(x for x, _ in every)) / 2
    low = max(y for _, y in every)
    if key == "zoom":                                            # две руки: вторая зеркально
        small = unit * .66
        for side in (-1, 1):
            _draw(p, key, lambda q: QPointF(side * (size * .25 - (q[0] - middle) * small),
                                            (q[1] - low) * small - size * .34), small, t)
        return
    if key == "shush":                                           # лицо и палец у губ
        at = lambda x, y: QPointF((x - 100) * unit, (y - 206) * unit)
        face = QColor(T["mu"])
        face.setAlphaF(.75)
        p.setPen(QPen(face, max(1.4, 6 * unit), Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(at(100, 88), 66 * unit, 66 * unit)
        p.drawLine(at(82, 112), at(118, 112))
        p.setPen(Qt.NoPen)
        p.setBrush(face)
        for x in (77, 123):
            p.drawEllipse(at(x, 70), 8 * unit, 8 * unit)
        _draw(p, key, lambda q: at(60 + q[0] * .6, 80 + q[1] * .6), unit * .75, t)
        return
    _draw(p, key, lambda q: QPointF((q[0] - middle) * unit, (q[1] - low) * unit - size * .05), unit, t)


def hand(p, key, box, t=None, with_badge=True):
    """Рука жеста в квадрате box; t — время для движения."""
    dx, dy, scale, turn = pose_of(key, t) if t is not None else (0, 0, 1, 0)
    size = box.width()
    p.save()
    p.translate(box.center().x() + dx * size, box.bottom() + dy * size)
    p.rotate(turn)
    p.scale(scale, scale)
    figure(p, key, size, t)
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


# сборка сетки: точки слетаются из пыли, потом соединяются, по контурам пробегает вспышка
ASSEMBLED = 2.6     # с этой секунды всё на месте
_EDGE = np.array(facemesh.EDGES)
_RND = np.random.RandomState(7).rand(468, 3)            # задержка, угол и дальность каждой точки
_LATE = 1.5 + (np.arange(len(_EDGE)) % 97) / 140        # когда начинает тянуться каждое ребро
_LOOPS = tuple(tuple(map(int, loop.split())) for loop in (
    "33 7 163 144 145 153 154 155 133 173 157 158 159 160 161 246 33",
    "263 249 390 373 374 380 381 382 362 398 384 385 386 387 388 466 263",
    "61 146 91 181 84 17 314 405 321 375 291 409 270 269 267 0 37 39 40 185 61",
    "10 338 297 332 284 251 389 356 454 323 361 288 397 365 379 378 400 377 152 148 176 149 150 136 172 58 132 93 "
    "234 127 162 21 54 103 67 109 10"))


# дрожь сети в долях кадра: расхождение меньше этого считаем шумом
NOISE = .0025


def steady(shown, fresh, dt):
    """Сетка идёт к свежим точкам. Голова стоит — очень плавно, чтобы сетка не подёргивалась;
    поехала — тем быстрее, чем дальше ушла, чтобы не отставать от лица."""
    def follow(gap, calm):
        away = np.linalg.norm(gap, axis=-1, keepdims=True)
        return gap * (1 - np.exp(-dt * (calm + 2000 * np.maximum(away - NOISE, 0))))

    centre, goal = shown.mean(0), fresh.mean(0)
    shape = shown - centre          # сдвиг головы и мимика сглаживаются порознь
    return centre + follow(goal - centre, 2.5) + shape + follow(fresh - goal - shape, 3.0)


def face_mesh(p, points, place, alpha=1.0, age=None):
    """Сетка лица поверх кадра: тонкие треугольники и точки, в тех же цветах, что и скелет руки.
    age — секунды с появления лица: сетка собирается у него на глазах. None — сразу готовая."""
    spots = np.array([place(float(x), float(y)) for x, y in points])
    size = max(math.hypot(*(spots[454] - spots[234])), 1.0)     # ширина лица
    grow = min(max(size / 300, .6), 1.6)
    building = age is not None and age < ASSEMBLED
    arrived = np.ones(len(spots))
    if building:
        arrived = 1 - (1 - np.clip((age - _RND[:, 0] * .7) / 1.1, 0, 1)) ** 3
        angle = _RND[:, 1] * math.tau + (1 - arrived) * 2.5
        away = (1 - arrived) * size * (.6 + .6 * _RND[:, 2])
        spots = spots + np.stack([np.cos(angle), np.sin(angle)], 1) * away[:, None]
    at = [QPointF(float(x), float(y)) for x, y in spots]

    def pen(color, opacity, width):
        color = QColor(color)
        color.setAlpha(int(255 * min(max(opacity, 0.0), 1.0)))
        p.setPen(QPen(color, width * grow, Qt.SolidLine, Qt.RoundCap))

    p.save()
    p.setOpacity(alpha)
    drawn = np.clip((age - _LATE) / .4, 0, 1) if building else np.ones(len(_EDGE))
    pen(T["ac"], .38, 1.0)
    whole = [at[i] for pair in _EDGE[drawn >= 1] for i in pair]
    if whole:
        p.drawLines(whole)
    growing = []
    for (a, b), u in zip(_EDGE, drawn):
        if 0 < u < 1:
            growing += [at[a], at[a] + (at[b] - at[a]) * float(u)]
    if growing:
        pen(T["ac"], .8, 1.0)
        p.drawLines(growing)
    flying = arrived < 1
    if flying.any():
        pen(T["ac"], .8, 2.6)
        p.drawPoints([at[i] for i in np.flatnonzero(flying)])
    pen("#ffffff", .67, 2.3)
    landed = [at[i] for i in np.flatnonzero(~flying)]
    if landed:
        p.drawPoints(landed)
    if age is not None and age >= ASSEMBLED:         # изредка мерцают отдельные точки, совсем чуть крупнее
        spark = np.flatnonzero(np.sin(age * 3.3 + _RND[:, 0] * 90) > .985)
        if len(spark):
            pen("#ffffff", .95, 3.0)
            p.drawPoints([at[i] for i in spark])
    flash = max(0.0, 1 - abs(age - 2.35) / .25) if age is not None else 0.0
    if flash:
        pen("#ffffff", flash, 1.8)
        p.drawLines([at[i] for loop in _LOOPS for pair in zip(loop, loop[1:]) for i in pair])
    p.restore()


# что держат и чьим рисунком
HOLDS = {"wake": "wake", "tosleep": "sleep", "shush": "shush", "dictate": "dictate", "like": "like", "dislike": "dislike", "play": "play"}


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
    # тот же вид, что у готовых жестов: рабочие пальцы цветом программы, остальные серые
    chains, touches = [], []
    for hand_ in range(hands):
        raw = np.array(points, np.float64).reshape(-1, 2)[hand_ * 21:hand_ * 21 + 21] * (16, 9)
        on, touch = working(raw)
        chains += [(live, [at[hand_ * 21 + i] for i in chain]) for live, chain in zip(on, BONES)]
        touches += [at[hand_ * 21 + i] for i in touch]
    p.save()
    for active in (False, True):
        colour = QColor(T["ac" if active else "mu"])
        colour.setAlphaF(1.0 if active else .75)
        mine = [spots_ for live, spots_ in chains if live == active]
        p.setPen(QPen(colour, 2.9 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        for spots_ in mine:
            p.drawPolyline(spots_)
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        for spot in (q for spots_ in mine for q in spots_):
            p.drawEllipse(spot, 3.1 * k, 3.1 * k)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(T["ac"]), 2.4 * k))
    for spot in touches:
        p.drawEllipse(spot, 7.5 * k, 7.5 * k)
    p.restore()


def working(hand_points):
    """По 21 точке: какие из цепочек BONES цветные (разогнутые и сомкнутые пальцы) и где пальцы касаются большого."""
    far = lambda a, b: float(np.linalg.norm(hand_points[a] - hand_points[b]))
    palm = max(far(9, 0), 1e-6)
    on = [far(4, 17) > 1.1 * far(3, 17), *(far(tip, 0) > 1.15 * far(tip - 2, 0) for tip in (8, 12, 16, 20)), False]
    touch = [tip for tip in (8, 12, 16, 20) if far(4, tip) < .3 * palm and far(tip, 0) > 1.1 * palm]
    for tip in touch:
        on[0] = on[tip // 4 - 1] = True
    return on, touch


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
