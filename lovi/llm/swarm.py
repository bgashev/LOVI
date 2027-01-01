"""«Рой искр»: объект в центре чата. Поведение показывает, что сейчас происходит.

idle — сфера дышит; hear — по поверхности идёт волна (человек печатает или говорит);
think — сфера раскрывается в орбиты (модель грузится или читает вопрос).
gather — пока LOVI AI качается: искры разбросаны и по одной слетаются в сферу.
"""
import math
import random
import time

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QRadialGradient
from PySide6.QtWidgets import QWidget

from .. import pace
from ..accent import shades
from ..widgets import T
from . import shapes

STATES = ("idle", "hear", "think")
SPHERE = 96.0   # радиус сферы в расчётных единицах
REACH = 138.0   # дальше орбиты не уходят
ORBITS = ((1.1, 0.2), (0.35, 1.05), (-0.75, -1.0))  # наклон и разворот


# --- виды роя: человек выбирает, как выглядит сфера ----------------------------------------
def _hash(i, k):
    value = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return value - math.floor(value)


def _rot(x, y, z, yaw, pitch):
    c, s = math.cos(yaw), math.sin(yaw)
    x, z = x * c - z * s, x * s + z * c
    c, s = math.cos(pitch), math.sin(pitch)
    return x, y * c - z * s, y * s + z * c


def _fib(i, n):
    y = 1 - 2 * (i + .5) / n
    r, a = math.sqrt(1 - y * y), i * 2.39996
    return math.cos(a) * r, y, math.sin(a) * r


def _sphere(i, n, t):
    x, y, z = _fib(i, n)
    breath = 1 + math.sin(t * 5 + x * 3 + y * 4) * .06
    return _rot(x * breath, y * breath, z * breath, t, .35)


def _galaxy(i, n, t):
    u = _hash(i, 3) ** .8
    a = u * 4.6 + (i % 3) * 2.094 + (_hash(i, 4) - .5) * .6 * (1 - u * .5) + t * 1.3
    r = .05 + u * 1.32
    return _rot(math.cos(a) * r, (_hash(i, 5) - .5) * .34 * (1 - u), math.sin(a) * r, 0, .95)


def _torus(i, n, t):
    rows = max(8, round(math.sqrt(n / 3)))
    per = math.ceil(n / rows)
    a = (i % per) / per * math.tau + t * .7
    b = i // per / rows * math.tau + t * 1.8
    ring = .9 + .36 * math.cos(b)
    return _rot(math.cos(a) * ring, .36 * math.sin(b), math.sin(a) * ring, 0, .85)


def _wave(i, n, t):
    across = round(math.sqrt(n * 1.7))
    down = math.ceil(n / across)
    x = (i % across) / (across - 1) * 2.5 - 1.25
    z = i // across / (down - 1) * 1.6 - .8
    y = math.sin(x * 3.4 - t * 6) * .2 + math.sin(z * 4 + t * 4) * .13
    return _rot(x, y, z, math.sin(t) * .35, .78)


def _cube(i, n, t):
    side = math.ceil(math.sqrt(math.ceil(n / 6)))
    face, k = i % 6, i // 6
    u, v = (k % side) / (side - 1) * 2 - 1, k // side / (side - 1) * 2 - 1
    w, axis = (1 if face % 2 else -1), face >> 1
    x, y, z = (w, u, v) if axis == 0 else (u, w, v) if axis == 1 else (u, v, w)
    big = .7 * (1 + math.sin(t * 4) * .03)
    return _rot(x * big, y * big, z * big, t * 1.2, .55)


def _stroke(i, n, t):
    t *= 2.8
    a = i / n * 18.8496 + t * .7
    k = (70 + 46 * math.sin(a * 1.67 + t * .4)) / 88
    return (math.cos(a) * k + (_hash(i, 2) - .5) * .07,
            math.sin(a * 1.33) * k * .8 + (_hash(i, 1) - .5) * .07, math.sin(a) * .55)


def _fork(i, n, t):
    t *= 2.8
    ray = i * 48 // n
    a = ray / 48 * math.tau
    k = (44 + _hash(i, 2) * (34 + 46 * abs(math.sin(t * 2.2 + ray * .7)))) / 96
    return math.cos(a) * k, math.sin(a) * k, 0.0


def _gyro(i, n, t):
    t *= 2.8
    o = i % 3
    a, k = _hash(i, 2) * math.tau + t * .5, (106 - o * 18) / 92
    x, y, z = math.cos(a) * k, math.sin(a) * k, 0.0
    c, s = math.cos(o * .9 + t * (.4 + o * .25)), math.sin(o * .9 + t * (.4 + o * .25))
    x, z = x * c + z * s, z * c - x * s
    c, s = math.cos(o * 1.05 + t * .6), math.sin(o * 1.05 + t * .6)
    return x, y * c - z * s, y * s + z * c


def _drop(i, n, t):
    t *= 2.8
    x, y, z = _rot(*_fib(i, n), t * .3, .2)
    swell = 1 + .16 * math.sin(x * 3 + t * 2.1) * math.sin(y * 3 + t * 1.7)
    return x * swell, y * swell, z * swell


FORMS = (("sphere", "Рой", _sphere), ("galaxy", "Галактика", _galaxy),
         ("torus", "Бублик", _torus), ("wave", "Волна", _wave), ("cube", "Куб", _cube),
         ("stroke", "Росчерк", _stroke), ("fork", "Камертон", _fork),
         ("gyro", "Гироскоп", _gyro), ("drop", "Капля", _drop))
SHAPES = {key: shape for key, _, shape in FORMS}
SHAPES.update({"file:" + name: shapes.shape(name) for name in shapes.LINES})   # приложенный файл
CHOSEN = "sphere"   # вид из настроек; choose() меняет его для всех роёв сразу
MORPH = .9          # секунд на перетекание из вида в вид


def choose(key):
    global CHOSEN
    CHOSEN = key if key in SHAPES else "sphere"


def turn(x, y, z, ax, ay, az=0.0):
    c, s = math.cos(ay), math.sin(ay)
    x, z = x * c + z * s, z * c - x * s
    c, s = math.cos(ax), math.sin(ax)
    y, z = y * c - z * s, z * c + y * s
    c, s = math.cos(az), math.sin(az)
    return x * c - y * s, x * s + y * c, z


class Cloud:
    """Искры и их движение; рисуется и крупно, и маленьким значком."""

    def __init__(self, count, form=None):
        self.fixed = form     # свой вид (образцы в выборе); None — выбранный человеком
        self.form = self.was = form or CHOSEN
        self.changed = -MORPH
        self.sign = ""       # на время: рой складывается в приложенный файл
        self.seen = 0.0      # когда рой рисовали: спрятанный переход не показывает
        chance = random.Random(7)
        self.sparks = []
        for i in range(count):
            y = 1 - 2 * (i + .5) / count
            r, a = math.sqrt(1 - y * y), i * 2.39996
            self.sparks.append((math.cos(a) * r, y, math.sin(a) * r, i / count,
                                chance.random(), chance.random()))
        self.weight = {"idle": 1.0, "hear": 0.0, "think": 0.0}
        self.spin = 0.0
        self.last = time.monotonic()
        self.gather = None   # None — рой собран; 0…1 — сколько искр уже слетелось (идёт загрузка)
        self.scatter = []   # где искра ждёт загрузки: рассыпаны облаком вокруг будущей сферы
        for _ in range(count):
            a, far = chance.random() * math.tau, .3 + 1.25 * chance.random() ** .6
            self.scatter.append((math.cos(a) * far, math.sin(a) * far * .82, chance.random()))

    def advance(self, state):
        now = time.monotonic()
        passed, self.last = min(.05, now - self.last), now
        for name in STATES:
            goal = 1.0 if name == state else 0.0
            self.weight[name] += (goal - self.weight[name]) * min(1.0, passed * 5)
        w = self.weight
        self.spin += passed * (.45 * w["idle"] + .6 * w["hear"] + 1.5 * w["think"] + .01)

    def base(self, form, n, spark, t, spin):
        """Где искра стоит в спокойном виде, в расчётных единицах."""
        if form == "sphere":
            x0, y0, z0, _u, _r, q = spark
            x, y, z = turn(x0, y0, z0, .35, spin * .7)
            wave = SPHERE * (1 + .03 * math.sin(t * 2 + q * 7))
            return x * wave, y * wave, z * wave
        x, y, z = SHAPES[form](n, len(self.sparks), t * .36)
        return x * SPHERE, y * SPHERE, z * SPHERE

    def spots(self, radius):
        """Где сейчас каждая искра относительно центра: (номер цвета, x, y, близость 0…1)."""
        t, spin, w = time.monotonic(), self.spin, self.weight
        wanted = self.sign or self.fixed or CHOSEN
        if wanted != self.form:
            if t - self.seen > .25:   # вид сменили, пока этот рой не был виден: сразу новый
                self.was = self.form = wanted
                self.changed = -MORPH
            else:
                self.was, self.form, self.changed = self.form, wanted, t
        self.seen = t
        morph = min(1.0, (t - self.changed) / MORPH)
        scale = radius / SPHERE
        calm, think = w["idle"] + w["hear"], w["think"]
        total = (calm + think) or 1.0
        loud = w["hear"] * max(0.0, .35 + .25 * math.sin(t * 7.3) * math.sin(t * 2.1))
        gather, scatter = self.gather, self.scatter
        for n, spark in enumerate(self.sparks):
            _x0, y0, _z0, u, r, q = spark
            x, y, z = self.base(self.form, n, spark, t, spin)
            if morph < 1:   # искры перетекают из прежнего вида, каждая со своей задержкой
                k = min(1.0, max(0.0, morph * 1.5 - r * .5))
                e = k * k * (3 - 2 * k)
                ox, oy, oz = self.base(self.was, n, spark, t, spin)
                x, y, z = ox + (x - ox) * e, oy + (y - oy) * e, oz + (z - oz) * e
            if loud > .001:
                swell = 1 + loud * .3 * math.sin(y0 * 9 - t * 12)
                x, y, z = x * swell, y * swell, z * swell
            if think > .001:
                orbit = int(r * 3) % 3
                a, ring = q * math.tau + spin * (2.2 + orbit * .5), 128 + (u - .5) * 14
                ox, oy, oz = turn(math.cos(a) * ring, 0, math.sin(a) * ring,
                                  ORBITS[orbit][0], spin * .25, ORBITS[orbit][1])
                x = (x * calm + ox * think) / total
                y = (y * calm + oy * think) / total
                z = (z * calm + oz * think) / total
            near = 360 / (360 - z)
            depth = min(1.0, max(0.0, (z + 130) / 260))
            kind, x, y = 0 if r < .5 else 1 if r < .8 else 2, x * near * scale, y * near * scale
            if gather is not None:   # загрузка: искра ждёт своей доли и летит на место
                sx, sy, order = scatter[n]
                sx = (sx + .03 * math.sin(t * .9 + order * 11)) * radius
                sy = (sy + .03 * math.cos(t * .7 + order * 13)) * radius
                k = min(1.0, max(0.0, (gather * 1.12 - order * .92) * 9))
                e = k * k * (3 - 2 * k)
                x, y = sx + (x - sx) * e, sy + (y - sy) * e
                if k <= 0:
                    kind, depth = 3, .2 + .3 * order
            yield kind, x, y, depth

    def paint(self, p, centre, radius, size=1.0, colours=None):
        bins = {}
        for kind, x, y, depth in self.spots(radius):
            bins.setdefault((kind, int(depth * 4.99)), []).append(
                QPointF(centre.x() + x, centre.y() + y))
        colours = colours or spark_colours()
        far = min(1.0, (time.monotonic() - self.changed) / MORPH)     # линии из искр тоньше самого роя
        slim = [.62 if form.startswith("file:") else 1.0 for form in (self.was, self.form)]
        size *= slim[0] + (slim[1] - slim[0]) * far
        for (kind, level), points in sorted(bins.items(), key=lambda item: item[0][1]):
            depth = (level + .5) / 5
            if kind == 3:   # ещё не прилетела: серая и тусклая
                colour = QColor(T["mu"])
                colour.setAlphaF(.16 + .3 * depth)
            else:
                colour = QColor(colours[kind])
                colour.setAlphaF(.25 + .75 * depth)
            p.setPen(QPen(colour, (2 + depth * 3.2) * size, Qt.SolidLine, Qt.RoundCap))
            p.drawPoints(QPolygonF(points))


TINT = ""  # цвет оформления активной персоны; пусто — цвета LOVI


def spark_colours():
    if TINT:
        base = QColor(TINT)
        return base, base.darker(160), base.lighter(135)
    main, soft, deep = shades()
    light = "#ff8c5a" if main == "#ff5c39" else soft
    return QColor(T["ac"]), QColor(deep), QColor(light)


def accent():
    """Главный цвет: у персоны со своим оформлением — он, иначе фирменный."""
    return QColor(TINT) if TINT else QColor(T["ac"])


def paint_halo(p, centre, radius):
    halo = QRadialGradient(centre, radius)
    near, far = accent(), accent()
    near.setAlphaF(.2)
    far.setAlphaF(0)
    halo.setColorAt(0, near)
    halo.setColorAt(1, far)
    p.setPen(Qt.NoPen)
    p.setBrush(halo)
    p.drawEllipse(centre, radius, radius)


class Swarm(QWidget):
    """Рой на пустом экране. mood() подсказывает, что сейчас происходит."""

    def __init__(self, mood=None, zoom=1.0):
        super().__init__()
        self.zoom = zoom
        self.ghost = False
        self.mood = mood or (lambda: "idle")
        self.sign = lambda: ""      # во что сложиться сейчас
        self.setFixedSize(round(240 * zoom), round(210 * zoom))
        self.cloud = Cloud(600)
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.step)

    def showEvent(self, _):
        self.cloud.last = time.monotonic()
        self.clock.start()

    def hideEvent(self, _):
        self.clock.stop()

    def step(self):
        if pace.rest(self.clock):     # программа не на переднем плане: сфера замирает
            return
        self.cloud.sign = self.sign()
        self.cloud.advance(self.mood())
        if not pace.stretching():   # окно тянут: оно и так рисуется целиком на каждый размер
            self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.zoom, self.zoom)
        centre = QPointF(120, 105)
        radius = 72.0
        if self.ghost:  # рой ещё летит с экрана входа
            return p.end()
        gather = self.cloud.gather
        if gather is not None:   # пока рой собирается, свечение разгорается вместе с ним
            p.setOpacity(.2 + .8 * gather)
        paint_halo(p, centre, 104.0)
        p.setOpacity(1)
        self.cloud.paint(p, centre, radius)
        p.end()
