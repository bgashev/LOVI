"""Необычные доки: лава, верёвка, аквариум, невесомость и неон. Сцена знает только места значков, мышь и время,
поэтому одинаково живёт и на экране, и в маленьком предпросмотре настроек."""
import math

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient, QTransform

from ..hotkey import art

TAU = math.tau


def clamp(v, low=0.0, high=1.0):
    return low if v < low else high if v > high else v


def mix(a, b, t):
    return a + (b - a) * t


def soft(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def chance(n):
    v = math.sin(n * 127.1 + 11.7) * 43758.5453
    return v - math.floor(v)


def tone(colour, alpha=1.0):
    colour = QColor(colour)
    colour.setAlphaF(clamp(alpha * colour.alphaF()))
    return colour


def shine(colour):
    """Видимая яркость цвета, 0…1."""
    c = QColor(colour)
    line = lambda v: v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4
    return .2126 * line(c.redF()) + .7152 * line(c.greenF()) + .0722 * line(c.blueF())


def ink_on(colour):
    """Каким быть значкам на таком фоне: белыми или почти чёрными, что читается лучше."""
    v = shine(colour)
    return "#FFFFFF" if v < .38 else "#1B1512"


_fits = {}


def fit(pix, points):
    """Картинка значка почти того размера, в каком её нарисуют. Ужимать 192 точки до 40 прямо в кадре нельзя: край рябит."""
    side, want = pix.width(), pix.width()
    while want * .75 >= points and want > 24:
        want = round(want * .75)
    if want == side:
        return pix
    name = pix.cacheKey(), want
    made = _fits.get(name)
    if made is None:
        if len(_fits) > 700:
            _fits.clear()
        made = _fits[name] = pix.scaled(want, want, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return made


MIRROR = ("lava", "space", "horizon", "dots", "string", "arc", "notch")        # сверху экрана эти отражаются, остальные просто висят


def stage(p, name, scene, v, high, edge, thick, top=False):
    """Сцена на своём месте. high — высота окна, edge — отступ от края, thick — высота сцены. Отдаёт места значков в окне."""
    scene.flip = top and name in MIRROR
    v.ground, v.top = edge + thick if top and not scene.flip else high - edge, top
    v.high = high
    if not scene.flip:
        return scene.paint(p, v)
    p.save()
    p.translate(0, high)
    p.scale(1, -1)
    if v.mouse is not None:
        v.mouse = v.mouse[0], high - v.mouse[1]
    places = scene.paint(p, v)
    p.restore()
    return {key: (QPointF(place.x(), high - place.y()), size) for key, (place, size) in places.items()}


class View:
    """Что сцене надо знать о доке в этом кадре. Нижний край сцены — ground, середины значков идут по x."""

    def __init__(self, wide, ground, size, gap):
        self.wide, self.ground, self.size, self.gap = wide, ground, size, gap
        self.high = 0                                                 # высота окна
        self.keys, self.x, self.big, self.near = [], {}, {}, {}      # порядок; середина; размер под мышью; близость мыши 0…1
        self.mouse, self.hot, self.speed = None, 0.0, 0.0            # где мышь, насколько она внутри, как быстро едет
        self.hits, self.t, self.dt = {}, 0.0, .016                   # сколько секунд назад щёлкнули; время; шаг
        self.lava = "#F0703F"
        self.top = False                                             # док сверху: висеть можно прямо на краю экрана
        self.open = set()                                            # что сейчас запущено
        self.pic = lambda key, kind: None                            # картинка значка: False — как есть, "ink" — один знак

    @property
    def left(self):
        return self.x[self.keys[0]] - self.big[self.keys[0]] / 2 if self.keys else self.wide / 2 - self.size

    @property
    def right(self):
        return self.x[self.keys[-1]] + self.big[self.keys[-1]] / 2 if self.keys else self.wide / 2 + self.size

    def since(self, key):
        return self.hits.get(key, 99.0)


class Scene:
    flip = False            # рисуем отражённой: значки при этом не переворачиваем
    tall = 1.6              # высота сцены в размерах значка
    zoom = .35              # насколько растут значки под мышью: доля от настройки
    speed = 1.0

    def __init__(self):
        self.o, self.kept = {}, {}

    def spring(self, key, name, goal, stiff, damp, dt):
        at, v = self.o.get((key, name), (goal, 0.0))
        for _ in range(2):                                           # две половинки шага: пружина не срывается на просевшем кадре
            v += ((goal - at) * stiff - v * damp) * dt / 2
            at += v * dt / 2
        self.o[key, name] = at, v
        return at

    def push(self, key, name, force):
        at, v = self.o.get((key, name), (0.0, 0.0))
        self.o[key, name] = at, v + force

    def fresh(self, v, key, name):
        """Новый щелчок по значку: один раз."""
        since = v.since(key)
        was = self.o.get((key, "seen" + name), 99.0)
        self.o[key, "seen" + name] = since
        return since < was

    def put(self, p, v, key, place, size, turn=0.0, kind=False, colour=None):
        """Значок по середине place. turn в радианах."""
        pix = v.pic(key, kind)
        p.save()
        p.translate(place)
        if turn:
            p.rotate(math.degrees(turn))
        if self.flip:
            p.scale(1, -1)
        box = QRectF(-size / 2, -size / 2, size, size)
        if pix is None:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(255, 255, 255, 40))
            p.drawRoundedRect(box.adjusted(3, 3, -3, -3), size * .25, size * .25)
        else:
            if colour:
                pix = self.dyed(pix, colour)
            pix = fit(pix, size * p.device().devicePixelRatioF())
            p.drawPixmap(box, pix, QRectF(pix.rect()))
        p.restore()

    def dyed(self, pix, colour):
        name = pix.cacheKey(), colour
        if name not in self.kept:
            if len(self.kept) > 160:
                self.kept.clear()
            made = QPixmap(pix)
            q = QPainter(made)
            q.setCompositionMode(QPainter.CompositionMode_SourceIn)
            q.fillRect(made.rect(), QColor(colour))
            q.end()
            self.kept[name] = made
        return self.kept[name]

    def tint(self, v, key, n=0):
        """Цвет значка: свечение, точка."""
        pix = v.pic(key, "real")
        if pix is None:
            return QColor("#FFFFFF")
        name = "tint", pix.cacheKey()
        if name not in self.kept:
            from .faces import hue
            own = hue(pix.toImage())
            self.kept[name] = QColor.fromHslF(own, .82, .62) if own is not None else QColor("#C9C4D4")
        return self.kept[name]

    def blend(self, p, v, key, place, size, share, turn=0.0, colour="#F4F0E9", sign=.84):
        """Знак переходит в настоящий значок: share 0…1."""
        full = p.opacity()
        if share < .99:
            p.setOpacity(full * (1 - share))
            self.put(p, v, key, place, size * sign, turn, "ink", colour)
        if share > .01:
            p.setOpacity(full * share)
            self.put(p, v, key, place, size, turn)
        p.setOpacity(full)

    def middle(self, v):
        """Высота середины значков над землёй, когда всё спокойно."""
        return v.size * .5 + 10

    def paint(self, p, v):
        """Отдаёт {значок: (середина, размер)}."""
        raise NotImplementedError


def shadow(p, x, y, rx, ry, alpha):
    p.setPen(Qt.NoPen)
    p.setBrush(tone("#000000", alpha))
    p.drawEllipse(QPointF(x, y), rx, ry)


def line(p, points, wide, colour):
    path = QPainterPath(points[0])
    for q in points[1:]:
        path.lineTo(q)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), wide, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.drawPath(path)


class Contour:
    """Граница капель линиями, а не точками экрана: шагаем по редкой сетке, место перехода считаем дробным.
    Поэтому край ровный на любом экране, а медленная капля плывёт, а не перескакивает с точки на точку."""
    # какие углы клетки внутри → откуда и куда идёт граница; стороны: 0 верх, 1 право, 2 низ, 3 лево
    WAYS = {1: ((3, 0),), 14: ((0, 3),), 2: ((0, 1),), 13: ((1, 0),), 4: ((1, 2),), 11: ((2, 1),), 8: ((2, 3),), 7: ((3, 2),),
            3: ((3, 1),), 12: ((1, 3),), 6: ((0, 2),), 9: ((2, 0),), 5: ((3, 0), (1, 2)), 10: ((0, 1), (2, 3))}

    @classmethod
    def path(cls, field, level, x0, y0, step):
        """Поле высот → QPainterPath. По краям сетки поле должно быть ниже level."""
        h, w = field.shape
        full = field > level
        code = full[:-1, :-1] + 2 * full[:-1, 1:] + 4 * full[1:, 1:] + 8 * full[1:, :-1]
        begin, end = [], []
        for name, ways in cls.WAYS.items():
            rows, columns = np.nonzero(code == name)
            if not len(rows):
                continue
            sides = rows * w + columns, h * w + rows * w + columns + 1, (rows + 1) * w + columns, h * w + rows * w + columns
            for a, b in ways:
                begin.append(sides[a])
                end.append(sides[b])
        out = QPainterPath()
        if not begin:
            return out
        begin, end = np.concatenate(begin), np.concatenate(end)
        flat, down = field.ravel(), begin >= h * w                     # где именно на стороне клетки проходит граница
        at = np.where(down, begin - h * w, begin)
        first, second = flat[at], flat[np.where(down, at + w, at + 1)]
        share = (level - first) / (second - first)
        xs = x0 + step * (at % w + np.where(down, 0, share))
        ys = y0 + step * (at // w + np.where(down, share, 0))
        spot = dict(zip(begin.tolist(), zip(xs.tolist(), ys.tolist())))
        after = dict(zip(begin.tolist(), end.tolist()))
        while after:
            start, now = after.popitem()
            loop = [spot[start]]
            while now != start:
                loop.append(spot[now])
                now = after.pop(now)
            if len(loop) < 3:
                continue
            ax, ay = loop[-1]
            bx, by = loop[0]
            out.moveTo((ax + bx) / 2, (ay + by) / 2)
            for n, (x, y) in enumerate(loop):                          # точки соединяем дугами через середины: ни одного излома
                nx, ny = loop[(n + 1) % len(loop)]
                out.quadTo(x, y, (x + nx) / 2, (y + ny) / 2)
            out.closeSubpath()
        return out


class Lava(Scene):
    """Капли сливаются и тянутся к мыши. Цвет любой, значки сами становятся светлыми или тёмными."""
    tall, zoom, LEVEL = 2.2, .26, .40

    def middle(self, v):
        return v.size * .74 + 8

    def paint(self, p, v):
        s, out = v.size, {}
        if not v.keys:
            return out
        step = clamp(s / 13, 2.0, 5.0)
        x0, wide, high = v.left - s * 1.3, v.right - v.left + 2.6 * s, s * 3.3
        top, y = v.ground - high + s * .3, v.ground - self.middle(v)
        balls = []
        for key in v.keys:
            since, near = v.since(key), v.near[key]
            wave = math.sin(since * 14) * s * .13 * (1 - since / .8) if since < .8 else 0.0
            balls.append((v.x[key], y, max(s * .3, v.big[key] * .50 + near * s * .05 + wave)))
        for a, b in zip(v.keys, v.keys[1:]):                         # между значками перемычки: лужица не рвётся
            gap = v.x[b] - v.x[a]
            for n in range(1, max(2, round(gap / (s * .72)))):
                balls.append((v.x[a] + gap * n / max(2, round(gap / (s * .72))), y + s * .03, s * .43))
        for j in range(3 + len(v.keys)):                             # пузыри поднимаются и тонут
            turn = (v.t * (.07 + chance(j) * .06) + chance(j + 5)) % 1
            balls.append((mix(v.left, v.right, chance(j + 20)) + math.sin(v.t + j) * 8, y - math.sin(turn * math.pi) * s * 1.45, s * (.13 + chance(j + 8) * .13)))
        if v.mouse is not None and v.hot > .05:
            balls.append((v.mouse[0], clamp(v.mouse[1], top + s * .5, y), max(1.0, s * .30 * v.hot)))
        ball = np.float32(balls)
        gx, gy = np.arange(0, wide + step, step, np.float32) + x0, np.arange(0, high + step, step, np.float32) + top
        dx, dy = (gx[None] - ball[:, :1]) ** 2, (gy[None] - ball[:, 1:2]) ** 2
        q = np.clip(1 - (dx[:, None, :] + dy[:, :, None]) / ((ball[:, 2] * 1.75) ** 2)[:, None, None], 0, None)
        field = (q * q * (3 - 2 * q)).sum(0)
        field[[0, -1]] = field[:, [0, -1]] = 0
        body = Contour.path(field, self.LEVEL, x0, top, step)
        base = QColor(v.lava)
        hue, light, grey = max(0.0, base.hslHueF()), base.lightnessF(), base.hslSaturationF() < .08 or not .04 < base.lightnessF() < .96
        up = QColor(base).lighter(104) if grey else QColor.fromHslF((hue + .032) % 1, base.hslSaturationF(), min(.94, light + .06))      # сверху теплее, снизу гуще
        low = QColor.fromHslF((hue - .045) % 1, base.hslSaturationF(), max(.03, light - .07)) if not grey else QColor(base).darker(108) if light > .5 else QColor(base)
        fill = QLinearGradient(0, top + high * .25, 0, v.ground)
        fill.setColorAt(0, up)
        fill.setColorAt(1, low)
        p.fillPath(body, fill)
        rim = QLinearGradient(0, top + high * .25, 0, v.ground)      # тонкий свет по краю: объём виден даже у чёрной
        rim.setColorAt(0, QColor(255, 255, 255, 120))
        rim.setColorAt(1, QColor(255, 255, 255, 34))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(rim, 1.3))
        p.drawPath(body)
        colour = ink_on(v.lava)
        for key in v.keys:
            self.put(p, v, key, QPointF(v.x[key], y), v.big[key] * .74, 0, "ink", colour)
            out[key] = QPointF(v.x[key], y), v.big[key]
        return out


class Rope(Scene):
    """Значки висят на прищепках и качаются."""
    tall, zoom = 2.15, 0.0

    def middle(self, v):
        return v.size * .80

    def paint(self, p, v):
        s, out = v.size, {}
        y, a, b = v.ground - s * 1.62, v.left - s * .62, v.right + s * .62
        sag = lambda x: y + math.sin(clamp((x - a) / (b - a)) * math.pi) * s * .22
        p.setPen(Qt.NoPen)
        for x in (a, b) if v.top else ():
            line(p, [QPointF(x, -4), QPointF(x, y)], 2.6, "#F3E3C8")
            p.setPen(Qt.NoPen)
            p.setBrush(QColor("#C08A5E"))
            p.drawEllipse(QPointF(x, y), 5, 5)
        for x in () if v.top else (a, b):
            shadow(p, x, v.ground - 1, 11, 2.6, .25)
            body = QLinearGradient(x - 4, 0, x + 4, 0)
            body.setColorAt(0, QColor("#A8734C"))
            body.setColorAt(1, QColor("#6F452A"))
            p.setBrush(body)
            p.drawRoundedRect(QRectF(x - 4, y - 12, 8, v.ground - y + 12), 4, 4)
            p.setBrush(QColor("#C08A5E"))
            p.drawEllipse(QPointF(x, y - 12), 6.5, 6.5)
        rope = [QPointF(mix(a, b, i / 36), sag(mix(a, b, i / 36))) for i in range(37)]
        line(p, rope, 4.2, tone("#000000", .22))
        line(p, rope, 2.6, "#F3E3C8")
        for i, key in enumerate(v.keys):
            x, wind = v.x[key], math.sin(v.t * 1.1 + i * .7) * .045
            if self.fresh(v, key, "hit"):
                self.push(key, "a", 5.2 if i % 2 else -5.2)
            if abs(v.speed) > 30:
                self.push(key, "a", clamp(v.speed, -1500, 1500) * v.near[key] * .011 * v.dt)
            turn = clamp(self.spring(key, "a", wind, 46, 1.7, v.dt), -1.1, 1.1)
            p.save()
            p.translate(x, sag(x) - 2)
            p.rotate(math.degrees(turn))
            self.put(p, v, key, QPointF(0, s * .5 + 10), s)
            p.setPen(Qt.NoPen)
            for dx, colour in ((-4.2, "#E2B273"), (.4, "#C98F50")):
                p.setBrush(QColor(colour))
                p.drawRoundedRect(QRectF(dx, -7, 3.8, 22), 1.7, 1.7)
            p.setBrush(QColor("#77736F"))
            p.drawRect(QRectF(-4.2, 2, 8.4, 2))
            p.restore()
            out[key] = QPointF(x - math.sin(turn) * (s * .5 + 10), sag(x) - 2 + math.cos(turn) * (s * .5 + 10)), s
        return out


class Water(Scene):
    """Аквариум: значки плавают у поверхности, щелчок поднимает волну."""
    tall, zoom = 2.1, .14

    def middle(self, v):
        return v.size * 1.12

    def paint(self, p, v):
        s, t, out = v.size, v.t, {}
        x, wide, high = v.left - s * .5, v.right - v.left + s, s * 2.05
        y = v.ground - high
        glass = QPainterPath()
        glass.addRoundedRect(QRectF(x, y, wide, high), 20, 20)
        splash = [(v.x[k], v.since(k)) for k in v.keys if v.since(k) < 1.7]

        def top(q):
            at = y + high * .21 + math.sin(q * .03 + t * 1.8) * 2.4 + math.sin(q * .055 - t * 2.6) * 1.5
            for px, since in splash:
                far = abs(q - px)
                at += math.sin(far * .09 - since * 13) * 7 * math.exp(-since * 2.4 - far * .012)
            if v.mouse is not None and v.hot > .02:
                far = abs(q - v.mouse[0])
                at -= v.hot * 5 * max(0.0, math.cos(min(1.0, far / 70) * math.pi / 2))
            return at
        p.save()
        p.setClipPath(glass)
        p.fillPath(glass, QColor(255, 255, 255, 26))
        water = QPainterPath(QPointF(x, y + high))
        q = x
        while q <= x + wide + 6:
            water.lineTo(q, top(q))
            q += 4
        water.lineTo(x + wide + 6, y + high)
        fill = QLinearGradient(0, y, 0, y + high)
        fill.setColorAt(0, QColor(95, 208, 240, 190))
        fill.setColorAt(1, QColor(20, 92, 176, 222))
        p.fillPath(water, fill)
        p.save()
        p.setClipPath(water, Qt.IntersectClip)
        for k in range(4):                                           # лучи света сквозь воду
            at = x + wide * (.12 + k * .26) + math.sin(t * .5 + k) * 14
            ray = QPainterPath(QPointF(at, y))
            for dx, dy in ((26, 0), (-18, high), (-60, high)):
                ray.lineTo(at + dx, y + dy)
            p.fillPath(ray, QColor(255, 255, 255, round(12 + 8 * math.sin(t * .8 + k * 2))))
        p.restore()
        sand = QPainterPath(QPointF(x, y + high))
        for k in range(int(wide / 10) + 2):
            sand.lineTo(x + k * 10, y + high - 9 - math.sin((x + k * 10) * .04) * 3)
        sand.lineTo(x + wide + 12, y + high)
        p.fillPath(sand, QColor("#E8CB8E"))
        for k in range(max(3, int(wide / 120))):
            px = x + 26 + k * 120 + chance(k) * 30
            tall = 5 + int(chance(k + 2) * 4)
            line(p, [QPointF(px + math.sin(t * 1.4 + j * .7 + k) * j * 1.1, y + high - 8 - j * s * .12) for j in range(tall)], 4, "#2FA878" if k % 2 else "#46C08A")
        self.fish(p, v, x, wide, y + high * .80)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255, 120))
        for k in range(12):
            rise = (t * (.16 + chance(k) * .16) + chance(k + 9)) % 1
            r = 1.4 + chance(k + 5) * 2.4
            p.drawEllipse(QPointF(x + wide * chance(k + 3) + math.sin(t * 3 + k) * 3, mix(y + high - 10, y + high * .26, rise)), r, r)
        for i, key in enumerate(v.keys):
            since, px = v.since(key), v.x[key]
            sink = math.sin(since * 6) * math.exp(-since * 2.6) * s * .5 if since < 1.4 else 0.0
            place = QPointF(px, top(px) + s * .46 + math.sin(t * 1.5 + i) * 3 + sink)
            self.put(p, v, key, place, v.big[key] * .94, math.sin(t * 1.2 + i * 1.3) * .07)
            out[key] = place, v.big[key] * .94
        p.restore()
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 150), 2))
        p.drawPath(glass)
        line(p, [QPointF(x + 12, y + 20), QPointF(x + 12, y + high * .5)], 3, QColor(255, 255, 255, 110))
        return out

    def fish(self, p, v, x, wide, y):
        t = v.t
        for n, (colour, speed, big, lift) in enumerate((("#FF8A3D", 34, 1.0, 0.0), ("#FFD25E", 23, .72, -.16))):
            trip = wide + 60
            at = (t * speed + n * trip * .8) % (2 * trip)
            back = at > trip
            p.save()
            p.translate(x + wide + 30 - (at - trip) if back else x - 30 + at, y + math.sin(t * 2 + n * 2) * 5 + lift * v.size * 2)
            k = big * clamp(v.size / 52, .5, 1.3)
            p.scale(-k if back else k, k)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(colour))
            p.drawEllipse(QPointF(0, 0), 13, 8)
            wag, tail = math.sin(t * 14 + n) * 3, QPainterPath(QPointF(-10, 0))
            tail.lineTo(-20, -7 + wag)
            tail.lineTo(-20, 7 + wag)
            p.fillPath(tail, QColor(colour))
            p.setBrush(QColor("#FFFFFF"))
            p.drawRect(QRectF(-1, -7.2, 3.4, 14.4))
            p.drawEllipse(QPointF(7, -2), 2.8, 2.8)
            p.setBrush(QColor("#1B1420"))
            p.drawEllipse(QPointF(7.8, -2), 1.5, 1.5)
            p.restore()


class Space(Scene):
    """Невесомость: значки дрейфуют над планетой и тянутся к мыши."""
    tall, zoom = 2.2, .22

    def __init__(self):
        super().__init__()
        self.globe = None

    def middle(self, v):
        return v.size * 1.2

    def planet(self, wide, high):
        """Край планеты со свечением: рисуем один раз."""
        if self.globe is None or self.globe[0] != (wide, high):
            made = QPixmap(max(1, wide), max(1, high))
            made.fill(Qt.transparent)
            q = QPainter(made)
            q.setRenderHint(QPainter.Antialiasing)
            r = wide * .86
            rim = high * .52                                         # верх планеты
            cy = rim + r
            air = QRadialGradient(QPointF(wide / 2, cy), r + rim)
            edge = r / (r + rim)
            for at, colour in ((0, "#FF5B4BD8"), (edge * .97, "#FF6A55E4"), (edge * .999, "#FF9F84FF"), (edge * 1.002, "#96C3AEFF"), (edge + (1 - edge) * .4, "#30B79BFF"), (1, "#00B79BFF")):
                air.setColorAt(clamp(at), QColor(colour))
            q.fillRect(made.rect(), air)
            q.setCompositionMode(QPainter.CompositionMode_DestinationIn)       # к бокам планета тает
            fade = QLinearGradient(0, 0, wide, 0)
            for at, alpha in ((0, 0), (.16, 255), (.84, 255), (1, 0)):
                fade.setColorAt(at, QColor(0, 0, 0, alpha))
            q.fillRect(made.rect(), fade)
            q.end()
            self.globe = (wide, high), made
        return self.globe[1]

    def paint(self, p, v):
        s, t, out = v.size, v.t, {}
        a, b = v.left - s * 1.5, v.right + s * 1.5
        wide, high = round((b - a) / 8) * 8, round(s * 1.05)
        p.drawPixmap(QPointF((a + b - wide) / 2, v.ground - high), self.planet(wide, high))
        p.setPen(Qt.NoPen)
        for k in range(26):
            p.setBrush(QColor(255, 255, 255, round(255 * (.30 + .55 * abs(math.sin(t * 1.3 + k))))))
            p.drawEllipse(QPointF(mix(a, b, chance(k)), v.ground - s * .8 - s * 1.7 * chance(k + 40)), .9 + chance(k + 3) * .6, .9 + chance(k + 3) * .6)
        u = t * .35
        p.save()
        p.translate((a + b) / 2 + math.cos(u) * (b - a) * .46, v.ground - s * 2.0 + math.sin(u * 2) * s * .14)
        p.rotate(math.degrees(math.sin(u) * .4))
        k = clamp(s / 52, .5, 1.3)
        p.scale(k, k)
        for box, r, colour in ((QRectF(-9, -7, 18, 14), 4, "#E9EDF5"), (QRectF(-32, -5, 19, 10), 2, "#5D8BFF"), (QRectF(13, -5, 19, 10), 2, "#5D8BFF")):
            p.setBrush(QColor(colour))
            p.drawRoundedRect(box, r, r)
        line(p, [QPointF(0, -7), QPointF(0, -15)], 1.6, "#E9EDF5")
        p.restore()
        for i, key in enumerate(v.keys):
            x, near, since = v.x[key], v.near[key], v.since(key)
            pull = (v.mouse[0] - x) * near * .16 if v.mouse is not None else 0.0
            at = self.spring(key, "x", math.sin(t * .7 + i * 2.1) * min(7.0, v.gap * .6) + pull, 30, 5, v.dt)
            up = self.spring(key, "y", s * 1.2 + math.sin(t * .9 + i * 1.7) * s * .15 + near * 6 + (s * .9 if since < .3 else 0), 30, 4.4, v.dt)
            turn = math.sin(t * .5 + i * 1.9) * .18 * (1 - near) + (soft(since / 1.5) * TAU if since < 1.5 else 0)
            shadow(p, x + at, v.ground - s * .20, s * .28, 3, .22 * clamp(1.6 - up / s * .5))
            place = QPointF(x + at, v.ground - up)
            self.put(p, v, key, place, v.big[key], turn)
            out[key] = place, v.big[key]
        return out


class Neon(Scene):
    """Вывеска ночного бара: чужие значки становятся трубками, одна всё время барахлит."""
    tall, zoom = 1.62, .12
    TUBES = ("#5DB2FF", "#3FF0C0", "#FF6FA8", "#FFC24D", "#B48CFF", "#FF7A5C", "#8FE36A")

    def __init__(self):
        super().__init__()
        self.lamps = {}

    def lamp(self, pix, n, real):
        """(свечение, трубка) для одного знака."""
        name = pix.cacheKey(), n % len(self.TUBES)
        if name not in self.lamps:
            from .faces import hue
            if len(self.lamps) > 90:
                self.lamps.clear()
            own = hue(real.toImage()) if real is not None else None
            colour = QColor.fromHslF(own, 1.0, .68) if own is not None else QColor(self.TUBES[n % len(self.TUBES)])
            image = pix.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
            side = image.width()
            seen = np.frombuffer(image.constBits(), np.uint8).reshape(side, image.bytesPerLine() // 4, 4)[:, :side, 3].astype(np.float32) / 255
            tube = seen
            if (seen > .5).mean() > .26:                             # сплошной знак: трубка идёт по его краю
                wide = np.pad(seen, 5)
                near = [wide[5 + dy:5 + dy + side, 5 + dx:5 + dx + side] for dy, dx in ((0, 5), (0, -5), (5, 0), (-5, 0), (3, 3), (3, -3), (-3, 3), (-3, -3))]
                tube = np.clip(np.maximum.reduce(near) - np.minimum.reduce(near), 0, 1)

            def sheet(mask, c):
                body = np.empty((side, side, 4), np.uint8)
                for m, part in enumerate((c.blueF(), c.greenF(), c.redF(), 1.0)):
                    body[..., m] = np.clip(mask * part, 0, 1) * 255
                return QImage(body.tobytes(), side, side, side * 4, QImage.Format_ARGB32_Premultiplied)
            halo = QPixmap(side * 2, side * 2)
            halo.fill(Qt.transparent)
            q = QPainter(halo)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            q.drawImage(QRectF(side / 2, side / 2, side, side), sheet(tube, colour))
            q.end()
            glow = halo.scaled(30, 30, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            near = halo.scaled(96, 96, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            core = QPixmap(side * 2, side * 2)
            core.fill(Qt.transparent)
            q = QPainter(core)
            place = QRectF(side / 2, side / 2, side, side)
            for one, share in ((glow, 1), (glow, 1), (glow, .8), (near, 1)):
                q.setOpacity(share)
                q.drawPixmap(QRectF(core.rect()), one, QRectF(one.rect()))
            q.setOpacity(1)
            q.drawImage(place, sheet(tube, QColor.fromRgbF(*(mix(c, 1, .55) for c in (colour.redF(), colour.greenF(), colour.blueF())))))
            q.end()
            self.lamps[name] = core
        return self.lamps[name]

    def middle(self, v):
        return v.size * .5 + 16

    def paint(self, p, v):
        s, t, out = v.size, v.t, {}
        high = s + 32
        box = QRectF(v.left - 24, v.ground - high, v.right - v.left + 48, high)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(18, 13, 26, 236))
        p.drawRoundedRect(box, 22, 22)
        frame = box.adjusted(7, 7, -7, -7)
        hum = .92 + .08 * math.sin(t * 2.3)
        p.setBrush(Qt.NoBrush)
        for wide, share in ((17, .05), (12, .08), (8, .15), (4.6, .55)):
            p.setPen(QPen(tone("#FF4F9A", share * hum), wide))
            p.drawRoundedRect(frame, 15, 15)
        p.setPen(QPen(tone("#FFE3EF", hum), 1.7))
        p.drawRoundedRect(frame, 15, 15)
        for i, key in enumerate(v.keys):
            since, near = v.since(key), v.near[key]
            bad = i == min(4, len(v.keys) - 1) and len(v.keys) > 2 and math.sin(t * 31) * math.sin(t * 7.3) > .35
            on = (1.0 if math.sin(since * 60) > 0 else .15) if since < .7 else .22 if bad else .88 + near * .12
            place, size = QPointF(v.x[key], v.ground - self.middle(v) - near * 3), v.big[key] * .74
            pix = v.pic(key, "ink")
            if pix is None:
                self.put(p, v, key, place, size)
            else:
                lamp = self.lamp(pix, i, v.pic(key, False))
                p.setOpacity(p.opacity() * on)
                lamp = fit(lamp, 2 * size * p.device().devicePixelRatioF())
                p.drawPixmap(QRectF(place.x() - size, place.y() - size, 2 * size, 2 * size), lamp, QRectF(lamp.rect()))
                p.setOpacity(p.opacity() / on)
            out[key] = place, v.big[key]
        return out


PAPER = "#F4F0E9"


def leap(since, high, long=.5):
    return math.sin(since / long * math.pi) * high if since < long else 0.0


class Horizon(Scene):
    """Тонкая черта, из-за которой программа восходит, как солнце."""
    tall, zoom = 1.5, 0.0

    def middle(self, v):
        return v.size * .6 + 16

    def paint(self, p, v):
        s, out = v.size, {}
        y, a, b = v.ground - 14, v.left - s * .8, v.right + s * .8
        for key in v.keys:
            x, since = v.x[key], v.since(key)
            u = self.spring(key, "u", min(1.25, v.near[key] ** 1.7 * 1.15 + (.5 if since < .35 else 0)), 150, 15, v.dt)
            up = y + s * .24 - u * s * .86
            p.save()
            p.setClipRect(QRectF(x - s * 1.3, 0, s * 2.6, y))
            if u > .02:
                c = self.tint(v, key)
                glow = QRadialGradient(QPointF(x, y), s * 1.3)
                glow.setColorAt(0, tone(c, .6 * clamp(u)))
                glow.setColorAt(1, tone(c, 0))
                p.fillRect(QRectF(x - s * 1.3, y - s * 1.3, s * 2.6, s * 1.3), glow)
            p.setOpacity(p.opacity() * (.6 + .4 * clamp(u * 1.5)))
            self.put(p, v, key, QPointF(x, up), s)
            p.restore()
            out[key] = QPointF(x, min(up, y - s * .3)), s
        fill = QLinearGradient(a, 0, b, 0)
        for at, alpha in ((0, 0), (.12, 225), (.88, 225), (1, 0)):
            fill.setColorAt(at, QColor(255, 255, 255, alpha))
        p.fillRect(QRectF(a, y, b - a, 1.8), fill)
        return out


class Dots(Scene):
    """Точки. Подведи мышь, и точка вырастает в программу."""
    tall, zoom = 1.35, 0.0

    def middle(self, v):
        return v.size * .56 + 12

    def paint(self, p, v):
        s, out, dot = v.size, {}, 9.0
        n, y = len(v.keys), v.ground - 12
        open_ = soft(self.spring("*", "open", v.hot, 60, 15, v.dt))
        for i, key in enumerate(v.keys):
            u = clamp(self.spring(key, "u", soft(v.near[key] ** 1.5 * 1.3) if v.near[key] > .1 else 0.0, 190, 20, v.dt), 0, 1.1)
            size, rest = mix(dot, s * 1.1, u), v.wide / 2 + (v.left + v.right - v.wide) / 2 + (i - (n - 1) / 2) * 26
            place = QPointF(mix(rest, v.x[key], open_), y - size / 2 - leap(v.since(key), s * .3))
            if u < .25:
                p.setPen(Qt.NoPen)
                p.setBrush(tone("#000000", .16))
                p.drawEllipse(place + QPointF(0, 1), size / 2 + 1, size / 2 + 1)
                p.setBrush(tone(PAPER, 1.0 if key in v.open else .62))
                p.drawEllipse(place, size / 2, size / 2)
            else:
                p.setPen(Qt.NoPen)
                share = clamp((u - .25) * 2.4)
                p.setBrush(tone(self.tint(v, key), 1 - share))
                p.drawEllipse(place, size / 2, size / 2)
                p.setOpacity(p.opacity() * share)
                self.put(p, v, key, place, size)
                p.setOpacity(p.opacity() / max(.01, share))
            out[key] = place, size
        return out


class Lens(Scene):
    """Одноцветные знаки и стеклянная линза: под ней значок настоящий и крупнее."""
    tall, zoom = 1.6, 0.0

    def middle(self, v):
        return v.size * .74 + 4

    def paint(self, p, v):
        s, out = v.size, {}
        y, radius = v.ground - self.middle(v), s * .74
        if not v.keys:
            return out
        inside = v.mouse is not None and v.hot > .2
        there = clamp(self.spring("*", "there", 1.0 if inside else 0.0, 170, 24, v.dt))        # мыши нет — нет и линзы
        goal = clamp(v.mouse[0], v.x[v.keys[0]], v.x[v.keys[-1]]) if inside else self.o.get(("*", "x"), (v.wide / 2, 0))[0]
        if inside and there < .06:
            self.o["*", "x"] = goal, 0.0                             # появляется прямо под рукой, а не едет издалека
        at = self.spring("*", "x", goal, 120, 17, v.dt)
        best = min(v.keys, key=lambda k: abs(v.x[k] - at))
        stretch = clamp(abs(self.o["*", "x"][1]) / 2600, 0, .30)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(21, 20, 22, 168))
        p.drawRoundedRect(QRectF(v.left - 14, y - s * .56, v.right - v.left + 28, s * 1.12), s * .56, s * .56)
        for key in v.keys:
            self.put(p, v, key, QPointF(v.x[key], y), s * .60, 0, "ink", "#C9C5CC")
            out[key] = QPointF(v.x[key], y), s
        if there < .02:
            return out
        p.save()
        p.translate(at, y)
        p.scale((1 + stretch) * there, (1 - stretch * .7) * there)
        p.setOpacity(min(1.0, there * 1.6))
        p.setPen(Qt.NoPen)
        for grow in range(9, 0, -2):
            p.setBrush(QColor(0, 0, 0, 13))
            p.drawEllipse(QPointF(0, 4), radius + grow, radius + grow)
        round_ = QPainterPath()
        round_.addEllipse(QPointF(0, 0), radius, radius)
        p.fillPath(round_, QColor("#2A262E"))
        p.setClipPath(round_, Qt.IntersectClip)
        near = clamp(1.25 - abs(v.x[best] - at) / radius)
        p.fillPath(round_, tone(self.tint(v, best), .55 * near))
        for key in v.keys:
            far = (v.x[key] - at) * 1.25
            if abs(far) < radius * 2:
                self.put(p, v, key, QPointF(far, 0), s * (.98 + leap(v.since(key), .16)))
        for middle, deep, top in ((QPointF(-radius * .3, -radius * .62), radius * .9, 84), (QPointF(0, 0), radius, 0)):
            light = QRadialGradient(middle, deep)
            if top:
                light.setColorAt(0, QColor(255, 255, 255, top))
                light.setColorAt(1, QColor(255, 255, 255, 0))
            else:
                light.setColorAt(.84, QColor(255, 255, 255, 0))
                light.setColorAt(1, QColor(255, 255, 255, 120))
            p.fillPath(round_, light)
        p.restore()
        return out


class String(Scene):
    """Натянутая струна: заденешь, и по ней бежит волна. Знаки стоят на ней и качаются вместе."""
    tall, zoom, N = 1.5, 0.0, 72

    def __init__(self):
        super().__init__()
        self.y, self.v = np.zeros(self.N), np.zeros(self.N)

    def middle(self, v):
        return v.size * .5 + 26

    def paint(self, p, v):
        s, out, n = v.size, {}, self.N
        x0, x1, y = v.left - s * .9, v.right + s * .9, v.ground - 14
        xs = np.linspace(x0, x1, n)
        push = lambda x, force: self.v.__iadd__(np.exp(-((xs - x) / 26) ** 2) * force)
        if v.mouse is not None and v.hot > .05:
            push(v.mouse[0], v.hot * clamp(v.speed, -900, 900) * .05 * v.dt * 60)
        for key in v.keys:
            if self.fresh(v, key, "hit"):
                push(v.x[key], 520)
        for _ in range(4):
            dt = v.dt / 4
            pull = np.zeros(n)
            pull[1:-1] = (self.y[:-2] + self.y[2:] - 2 * self.y[1:-1]) * 5200
            self.v += (pull - self.y * 30 - self.v * 1.9) * dt
            self.v[[0, -1]] = 0
            self.y = np.clip(self.y + self.v * dt, -20, 20)
        rope = [QPointF(float(a), y + float(b)) for a, b in zip(xs, self.y)]
        line(p, rope, 3.4, QColor(0, 0, 0, 46))
        line(p, rope, 1.8, PAPER)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(PAPER))
        for x in (x0, x1):
            p.drawEllipse(QPointF(x, y), 3.2, 3.2)
        at = lambda x: float(np.interp(x, xs, self.y))
        for key in v.keys:
            x, near = v.x[key], v.near[key] ** 1.6
            size, turn = s * (.62 + near * .42), (at(x + 12) - at(x - 12)) * .03
            place = QPointF(x, y + at(x) - size / 2 - 8 - near * 3)
            self.blend(p, v, key, place, size, clamp(near * 1.9), turn, PAPER, .9)
            out[key] = place, max(size, s * .7)
        return out


class Light(Scene):
    """Подложки нет: мышь светит, значки отбрасывают тень."""
    tall, zoom = 1.45, 0.0

    def middle(self, v):
        return v.size * .5 + 16

    def glow(self, p, v, mx, my):
        """Свет гаснет сам, не доходя до краёв окна: иначе видно ровный прямоугольный срез."""
        s, k = v.size, 4                                              # вчетверо мельче: свет мягкий, разницы не видно
        wide, high = math.ceil(v.wide / k), math.ceil((v.high or v.ground + s) / k)
        spot = QImage(wide, high, QImage.Format_ARGB32_Premultiplied)
        spot.fill(Qt.transparent)
        q = QPainter(spot)
        q.scale(1 / k, 1 / k)
        light = QRadialGradient(QPointF(mx, my), s * 3.2)
        for at, alpha in ((0, 92), (.35, 40), (.65, 13), (1, 0)):
            light.setColorAt(at, QColor(255, 236, 205, round(alpha * v.hot)))
        q.fillRect(QRectF(0, 0, wide * k, high * k), light)
        q.resetTransform()
        q.setCompositionMode(QPainter.CompositionMode_DestinationIn)
        near, far = (s * .5 / k, s * 1.5 / k)                          # у края экрана гасим чуть-чуть, в воздухе длинно
        top, low = (near, far) if v.top else (far, near)
        for size, first, last, across in ((wide, s * 1.6 / k, s * 1.6 / k, True), (high, top, low, False)):
            fade = QLinearGradient(0, 0, size if across else 0, 0 if across else size)
            a, b = min(.49, first / size), min(.49, last / size)
            for at, alpha in ((0, 0), (a * .5, 70), (a, 255), (1 - b, 255), (1 - b * .5, 70), (1, 0)):
                fade.setColorAt(at, QColor(0, 0, 0, alpha))
            q.fillRect(spot.rect(), fade)
        q.end()
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.drawImage(QRectF(0, 0, wide * k, high * k), spot)
        p.restore()

    def paint(self, p, v):
        s, out = v.size, {}
        y = v.ground - self.middle(v)
        mx, my = v.mouse if v.mouse is not None else (v.wide / 2, y - s * 2)
        my = min(my, y - s * 1.1)
        if v.hot > .01:
            self.glow(p, v, mx, my)
        p.setPen(Qt.NoPen)
        for key in v.keys:
            dx, dy = clamp((v.x[key] - mx) / s, -3, 3) * 7 * v.hot, clamp((y - my) / s, .4, 3) * 5
            for k in range(5, 0, -1):
                p.setBrush(QColor(11, 8, 16, 20))
                p.drawRoundedRect(QRectF(v.x[key] - s / 2 + dx * k / 3 - k, y - s / 2 + dy * k / 3 - k * .5, s + 2 * k, s + k), s * .28 + k, s * .28 + k)
        for key in v.keys:
            near = v.near[key]
            place = QPointF(v.x[key], y - near * 3 - leap(v.since(key), s * .26))
            box = QRectF(place.x() - s / 2, place.y() - s / 2, s, s)
            p.setPen(QPen(QColor(255, 255, 255, round(255 * (.10 + near * .5))), 1))
            p.setBrush(QColor(*(round(mix(a, b, near)) for a, b in ((52, 250), (47, 246), (60, 238)))))
            p.drawRoundedRect(box.adjusted(.5, .5, -.5, -.5), s * .28, s * .28)
            self.blend(p, v, key, place, s * .74, clamp(near * 2 - .5), 0, "#D5D0DA", .84)
            out[key] = place, s
        return out


class Fold(Scene):
    """Полоска бумаги гармошкой: под мышью раскрывается, а значок становится цветным."""
    tall, zoom = 1.5, 0.0

    def middle(self, v):
        return v.size * .64 + 6

    def paint(self, p, v):
        s, out = v.size, {}
        y, high = v.ground - 6, s * 1.24
        parts, middle = [], (v.left + v.right) / 2
        for key in v.keys:
            u = clamp(self.spring(key, "u", v.near[key] ** 1.5 + (.4 if v.since(key) < .3 else 0), 130, 16, v.dt), 0, 1.15)
            parts.append((mix(s * .66, s * 1.32, u), u))
        whole = sum(w for w, _ in parts)
        x = middle - whole / 2
        if v.mouse is not None and v.hot > .02 and v.keys:            # раскрытое место остаётся под мышью
            share = clamp((v.mouse[0] - v.left) / max(1.0, v.right - v.left))
            x = mix(x, v.left + share * (v.right - v.left - whole), v.hot)
        shadow(p, x + whole / 2, y + 2, whole * .5, 3.5, .26)
        for i, (key, (wide, u)) in enumerate(zip(v.keys, parts)):
            deep = mix(high * .13, 0, clamp(u))
            a, b = (deep, 0) if i % 2 else (0, deep)
            top = y - high - u * 6
            leaf = QPainterPath(QPointF(x, top + a))
            for q in (QPointF(x + wide, top + b), QPointF(x + wide, y + b * .55 - deep * .5), QPointF(x, y + a * .55 - deep * .5)):
                leaf.lineTo(q)
            leaf.closeSubpath()
            lit = mix(.80 if i % 2 else .94, 1, clamp(u))
            p.fillPath(leaf, QColor(round(250 * lit), round(245 * lit), round(236 * lit)))
            p.save()
            full = wide / (s * 1.32)
            p.setTransform(QTransform(full, (b - a) / (s * 1.32) * .8, 0, 1, x + wide / 2, (top + y) / 2 + (a + b) * .3), True)
            self.blend(p, v, key, QPointF(0, 0), s * .80, clamp(u * 1.6 - .25), 0, "#4B433B", .78)
            p.restore()
            out[key] = QPointF(x + wide / 2, (top + y) / 2), wide
            x += wide
        return out


class Arc(Scene):
    """Большая дуга, как шкала: поворачивается за мышью."""
    tall, zoom = 1.9, 0.0

    def middle(self, v):
        return v.size * 1.3

    def paint(self, p, v):
        s, out, n = v.size, {}, len(v.keys)
        long = max(s * 3, v.right - v.left)
        middle, radius = (v.left + v.right) / 2, long * 1.55 + s * 2
        cy = v.ground - s * .82 + radius
        step = (s + v.gap) / radius
        goal = -clamp((v.mouse[0] - middle) / long * 2, -1, 1) * step * .55 if v.mouse is not None and v.hot > .2 else 0.0
        turn = self.spring("*", "a", goal, 42, 10, v.dt)
        edge = (n + 1.6) / 2 * step
        fill = QLinearGradient(middle - math.sin(edge) * radius, 0, middle + math.sin(edge) * radius, 0)
        for at, alpha in ((0, 0), (.25, 190), (.5, 225), (.75, 190), (1, 0)):
            fill.setColorAt(at, QColor(255, 255, 255, alpha))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(fill, 1.8))
        p.drawArc(QRectF(middle - radius, cy - radius, 2 * radius, 2 * radius), round((90 - math.degrees(edge)) * 16), round(math.degrees(edge) * 32))
        spot = lambda q, r: QPointF(middle + math.sin(q) * r, cy - math.cos(q) * r)
        for k in range(-6 * n, 6 * n + 1):
            q = turn + k * step / 6
            fade = 1 - abs(q) / edge
            if fade > 0:
                p.setPen(QPen(QColor(255, 255, 255, round(190 * min(1, fade * 1.6))), 1.3, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(spot(q, radius - 6), spot(q, radius - (15 if k % 6 == 0 else 11)))
        for i, key in enumerate(v.keys):
            q = turn + (i - (n - 1) / 2) * step
            size = s * (.88 + v.near[key] * .24)
            place = spot(q, radius + size / 2 + 8 + leap(v.since(key), s * .3))
            self.put(p, v, key, place, size, q)
            out[key] = place, size
        return out


class Focus(Scene):
    """Видоискатель: четыре уголка обнимают весь ряд, а под мышью съезжаются на одном значке."""
    tall, zoom = 1.55, 0.0

    def middle(self, v):
        return v.size * .5 + 20

    def paint(self, p, v):
        s, out = v.size, {}
        if not v.keys:
            return out
        y = v.ground - self.middle(v)
        inside = v.mouse is not None and v.hot > .2
        best = min(v.keys, key=lambda k: abs(v.x[k] - v.mouse[0])) if inside else None
        squeeze = max((math.sin(v.since(k) / .3 * math.pi) for k in v.keys if v.since(k) < .3), default=0.0)
        left = v.x[best] - s * .62 if best else v.left - s * .34
        right = v.x[best] + s * .62 if best else v.right + s * .34
        tall = s * (.62 if best else .72) - squeeze * s * .12
        a = self.spring("*", "a", left + squeeze * s * .12, 190, 21, v.dt)
        b = self.spring("*", "b", right - squeeze * s * .12, 190, 21, v.dt)
        h = self.spring("*", "h", tall, 190, 21, v.dt)
        if ("*", "born") not in self.o:                                 # первый кадр: уголки сразу на месте
            self.o["*", "born"] = 1
            self.o["*", "a"], self.o["*", "b"], self.o["*", "h"] = (left, 0.0), (right, 0.0), (tall, 0.0)
            a, b, h = left, right, tall
        for key in v.keys:
            u = clamp(self.spring(key, "u", 1.0 if key == best else 0.0, 200, 22, v.dt))
            place = QPointF(v.x[key], y - leap(v.since(key), s * .18))
            size = s * (.64 + u * .2)
            shade = p.opacity()
            p.setOpacity(shade * .45 * (1 - u))
            self.put(p, v, key, place + QPointF(0, 1.6), size * .9, 0, "ink", "#000000")
            p.setOpacity(shade)
            self.blend(p, v, key, place, size, u, 0, PAPER, .9)
            out[key] = place, s * .9
        arm = min(s * .24, (b - a) / 3)
        for colour, wide, dy in ((QColor(0, 0, 0, 80), 4.2, 1.2), (QColor(PAPER), 2.2, 0.0)):
            for x, sx in ((a, 1), (b, -1)):
                for edge, sy in ((y - h, 1), (y + h, -1)):
                    line(p, [QPointF(x, edge + sy * arm + dy), QPointF(x, edge + dy), QPointF(x + sx * arm, edge + dy)], wide, colour)
        return out


def under(v):
    """Значок под мышью: ближайший по горизонтали, пока мышь в доке."""
    if v.mouse is None or v.hot <= .2 or not v.keys:
        return None
    return min(v.keys, key=lambda k: abs(v.x[k] - v.mouse[0]))


class Capsule(Scene):
    """Капсула: пока не нужна, это маленькая чёрная пилюля с точками. Подведи мышь, и она раскрывается в значки."""
    tall, zoom = 1.6, 0.0

    def middle(self, v):
        return v.size * .6 + 8

    def paint(self, p, v):
        s, out, n = v.size, {}, len(v.keys)
        if not n:
            return out
        y, best = v.ground - self.middle(v), under(v)
        raw = self.spring("*", "open", 1.0 if v.hot > .2 else 0.0, 170, 19, v.dt)      # с лёгким перелётом
        open_ = soft(raw)
        middle = v.wide / 2 + (v.left + v.right - v.wide) / 2
        wide = mix(n * 14 + 26, v.right - v.left + s * .42, raw)
        high = mix(s * .56, s * 1.2, open_)
        pill = QRectF(middle - wide / 2, y - high / 2, wide, high)
        p.setPen(Qt.NoPen)
        p.setBrush(tone("#000000", .22))
        p.drawRoundedRect(pill.adjusted(-1, 1, 1, 4), high / 2 + 1, high / 2 + 1)
        p.setPen(QPen(tone("#FFFFFF", .13), 1))
        p.setBrush(QColor("#0A0909"))
        p.drawRoundedRect(pill, high / 2, high / 2)
        for i, key in enumerate(v.keys):
            u = clamp(self.spring(key, "u", 1.0 if key == best else 0.0, 220, 22, v.dt), 0, 1.15)
            place = QPointF(mix(middle + (i - (n - 1) / 2) * 14, v.x[key], open_), y - u * s * .06 * open_ - leap(v.since(key), s * .22))
            size = s * .78 * (1 + u * .16)
            share = clamp((open_ - .25) * 1.6)
            if share < 1:
                p.setPen(Qt.NoPen)
                p.setBrush(tone(self.tint(v, key), 1 - share))
                p.drawEllipse(place, 3.2 + share * 5, 3.2 + share * 5)
            if share > 0:
                full = p.opacity()
                p.setOpacity(full * share)
                self.put(p, v, key, place, size * (.55 + .45 * share))
                p.setOpacity(full)
                if key in v.open:
                    p.setPen(Qt.NoPen)
                    p.setBrush(tone(PAPER, share * .85))
                    p.drawEllipse(QPointF(v.x[key], y + high / 2 - 4), 1.8, 1.8)
            out[key] = place, max(size * open_, 12.0)
        return out


class Slider(Scene):
    """Бегунок: тихие знаки на тёмном стекле, а цветная плашка переезжает за мышью."""
    tall, zoom = 1.6, 0.0

    def middle(self, v):
        return v.size * .62 + 10

    def paint(self, p, v):
        s, out = v.size, {}
        if not v.keys:
            return out
        y, best = v.ground - self.middle(v), under(v)
        if best:
            self.o["*", "last"] = best
        last = self.o.get(("*", "last"))
        if last not in v.x:
            last = v.keys[0]
        bar = QRectF(v.left - s * .2, y - s * .66, v.right - v.left + s * .4, s * 1.32)
        p.setPen(Qt.NoPen)
        p.setBrush(tone("#000000", .18))
        p.drawRoundedRect(bar.adjusted(-1, 2, 1, 5), s * .46, s * .46)
        p.setPen(QPen(tone("#FFFFFF", .14), 1))
        p.setBrush(tone("#1C1917", .82))
        p.drawRoundedRect(bar, s * .46, s * .46)
        at = self.spring("*", "at", v.x[last], 210, 22, v.dt)
        stretch = min(s * .5, abs(v.x[last] - at) * .35)                  # в пути плашка чуть тянется
        ink = self.tint(v, last)
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        side = s * 1.06
        p.drawRoundedRect(QRectF(at - (side + stretch) / 2, y - side / 2, side + stretch, side), s * .34, s * .34)
        for key in v.keys:
            lit = clamp(1 - abs(at - v.x[key]) / (s * .8))
            size = s * (.62 + lit * .08)
            place = QPointF(v.x[key], y - leap(v.since(key), s * .2))
            full = p.opacity()
            p.setOpacity(full * mix(.58, 1.0, lit))
            self.put(p, v, key, place, size, 0, "ink", "#FFFFFF" if lit > .4 else PAPER)
            p.setOpacity(full)
            if key in v.open:
                p.setPen(Qt.NoPen)
                p.setBrush(tone(PAPER, .75))
                p.drawEllipse(QPointF(v.x[key], bar.bottom() - 4.5), 1.8, 1.8)
            out[key] = place, s * .9
        return out


class Outline(Scene):
    """Контур: тонкие круги. Под мышью обводка дорисовывается и круг заливается цветом значка."""
    tall, zoom = 1.6, 0.0

    def middle(self, v):
        return v.size * .6 + 12

    def paint(self, p, v):
        s, out, best = v.size, {}, under(v)
        y = v.ground - self.middle(v)
        for key in v.keys:
            u = clamp(self.spring(key, "u", 1.0 if key == best else 0.0, 120, 19, v.dt))
            r, ink = s * .56, self.tint(v, key)
            place = QPointF(v.x[key], y - leap(v.since(key), s * .24))
            p.setPen(Qt.NoPen)
            p.setBrush(tone("#14110F", .5))
            p.drawEllipse(place, r, r)
            fill = soft((u - .35) / .65)
            if fill > 0:
                p.setBrush(tone(ink, fill))
                p.drawEllipse(place, r * mix(.6, .84, fill), r * mix(.6, .84, fill))
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(tone("#FFFFFF", .3), 1.3))
            p.drawEllipse(place, r, r)
            if u > .01:
                p.setPen(QPen(ink, 2.4, Qt.SolidLine, Qt.RoundCap))
                p.drawArc(QRectF(place.x() - r, place.y() - r, r * 2, r * 2), 90 * 16, int(-360 * 16 * soft(min(1.0, u * 1.25))))
            self.put(p, v, key, place, s * mix(.6, .54, u), 0, "ink", "#FFFFFF")
            if key in v.open:
                p.setPen(Qt.NoPen)
                p.setBrush(tone(PAPER, .8))
                p.drawEllipse(QPointF(v.x[key], y + r + 6), 2, 2)
            out[key] = place, r * 2
        return out


class Notch(Scene):
    """Вырез: чёрная полка растёт прямо из края экрана и поднимается за мышью."""
    tall, zoom = 1.6, 0.0

    def middle(self, v):
        return v.size * .5 + 8

    def paint(self, p, v):
        s, out, best = v.size, {}, under(v)
        if not v.keys:
            return out
        near = [clamp(self.spring(k, "u", v.near[k] ** 1.5 if v.hot > .05 else 0.0, 170, 22, v.dt)) for k in v.keys]
        floor = v.high or v.ground                                   # низ полки это сам край экрана
        top = v.ground - s * (.92 + max(near) * .55)
        a, b = v.left - s * .25, v.right + s * .25
        r = min(s * .36, (floor - top) / 2)
        shape = QPainterPath(QPointF(a - r, floor))
        shape.quadTo(QPointF(a, floor), QPointF(a, floor - r))       # вогнутый угол: полка вытекает из края
        shape.lineTo(a, top + r)
        shape.quadTo(QPointF(a, top), QPointF(a + r, top))
        shape.lineTo(b - r, top)
        shape.quadTo(QPointF(b, top), QPointF(b, top + r))
        shape.lineTo(b, floor - r)
        shape.quadTo(QPointF(b, floor), QPointF(b + r, floor))
        shape.closeSubpath()
        p.fillPath(shape, QColor("#000000"))
        for key, u in zip(v.keys, near):
            place = QPointF(v.x[key], v.ground - s * (.46 + u * .34) - leap(v.since(key), s * .22))
            colour = self.tint(v, key) if key == best else QColor("#FFFFFF")
            self.put(p, v, key, place, s * (.6 + u * .14), 0, "ink", colour.name())
            if key in v.open:
                p.setPen(Qt.NoPen)
                p.setBrush(tone(PAPER, .75))
                p.drawEllipse(QPointF(v.x[key], v.ground - 3), 1.8, 1.8)
            out[key] = place, s * .9
        return out


class Sharp(Scene):
    """Резкость: всё слегка не в фокусе, резким становится только то, на что смотришь."""
    tall, zoom = 1.5, 0.0

    def middle(self, v):
        return v.size * .6 + 12

    def soft_copy(self, pix):
        """Размытая и почти серая копия значка с полями под размытие: делаем один раз."""
        name = "blur", pix.cacheKey()
        if name not in self.kept:
            if len(self.kept) > 160:
                self.kept.clear()
            side = 96
            canvas = QImage(side, side, QImage.Format_ARGB32_Premultiplied)
            canvas.fill(Qt.transparent)
            q = QPainter(canvas)
            q.setRenderHint(QPainter.SmoothPixmapTransform)
            q.drawPixmap(QRectF(side / 6, side / 6, side * 2 / 3, side * 2 / 3), pix, QRectF(pix.rect()))
            q.end()
            data = np.frombuffer(canvas.constBits(), np.uint8).reshape(side, side, 4).astype(np.float32)
            grey = data[..., :3] @ np.array((.07, .72, .21), np.float32)                     # порядок байтов: B, G, R
            data[..., :3] = data[..., :3] * .2 + grey[..., None] * .8
            for _ in range(3):
                for axis in (0, 1):
                    data = sum(np.roll(data, k, axis) for k in range(-4, 5)) / 9
            made = np.ascontiguousarray(data.clip(0, 255).astype(np.uint8))
            image = QImage(made.data, side, side, side * 4, QImage.Format_ARGB32_Premultiplied).copy()
            self.kept[name] = QPixmap.fromImage(image)
        return self.kept[name]

    def paint(self, p, v):
        s, out = v.size, {}
        y = v.ground - self.middle(v)
        for key in v.keys:
            u = clamp(self.spring(key, "u", v.near[key] ** 2 if v.hot > .05 else 0.0, 170, 24, v.dt))
            place = QPointF(v.x[key], y - leap(v.since(key), s * .22))
            size = s * (.78 + u * .3)
            pix, full = v.pic(key, False), p.opacity()
            if pix is not None and u < .99:
                blurred = self.soft_copy(pix)
                p.setOpacity(full * (1 - u) * .7)
                p.drawPixmap(QRectF(place.x() - size * .75, place.y() - size * .75, size * 1.5, size * 1.5),
                             blurred, QRectF(blurred.rect()))
            p.setOpacity(full * (u if pix is not None else 1.0))
            self.put(p, v, key, place, size)
            p.setOpacity(full)
            if key in v.open:
                p.setPen(Qt.NoPen)
                p.setBrush(tone(PAPER, .8))
                p.drawEllipse(QPointF(v.x[key], v.ground - 6), 2, 2)
            out[key] = place, size
        return out


class Negative(Scene):
    """Негатив: белые знаки на тёмной полосе и кружок, который переворачивает цвета под собой."""
    tall, zoom = 1.55, 0.0
    DARK, LIGHT = "#161413", "#F4F0E9"

    def middle(self, v):
        return v.size * .6 + 10

    def paint(self, p, v):
        s, out = v.size, {}
        if not v.keys:
            return out
        y = v.ground - self.middle(v)
        bar = QRectF(v.left - s * .22, y - s * .6, v.right - v.left + s * .44, s * 1.2)
        p.setPen(QPen(tone("#FFFFFF", .12), 1))
        p.setBrush(QColor(self.DARK))
        p.drawRoundedRect(bar, s * .6, s * .6)
        inside = v.mouse is not None and v.hot > .2
        there = clamp(self.spring("*", "there", 1.0 if inside else 0.0, 170, 24, v.dt))
        goal = clamp(v.mouse[0], v.x[v.keys[0]], v.x[v.keys[-1]]) if inside else self.o.get(("*", "x"), (v.wide / 2, 0))[0]
        if inside and there < .06:
            self.o["*", "x"] = goal, 0.0                             # кружок появляется прямо под рукой
        at = self.spring("*", "x", goal, 190, 24, v.dt)
        places = {k: QPointF(v.x[k], y - leap(v.since(k), s * .2)) for k in v.keys}

        def signs(colour):
            for key, place in places.items():
                self.put(p, v, key, place, s * .6, 0, "ink", colour)
                if key in v.open:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(colour))
                    p.drawEllipse(QPointF(v.x[key], bar.bottom() - 5), 1.8, 1.8)

        signs(self.LIGHT)
        if there > .02:
            circle = QPainterPath()
            circle.addEllipse(QPointF(at, y), s * .56 * there, s * .56 * there)
            p.save()
            p.fillPath(circle, QColor(self.LIGHT))
            p.setClipPath(circle, Qt.IntersectClip)
            signs(self.DARK)
            p.restore()
        for key, place in places.items():
            out[key] = place, s * .9
        return out


SCENES = {"notch": Notch, "sharp": Sharp, "negative": Negative, "capsule": Capsule, "slider": Slider, "outline": Outline, "focus": Focus, "lava": Lava, "rope": Rope, "water": Water, "space": Space, "neon": Neon,
          "horizon": Horizon, "dots": Dots, "lens": Lens, "string": String, "light": Light, "fold": Fold, "arc": Arc}
QUIET = ("capsule", "slider", "outline", "horizon", "dots", "lens", "string", "light", "fold", "arc", "focus",
         "notch", "sharp", "negative")          # минималистичные


def block(key):
    """Живые блоки дока одним знаком: для лавы и неона."""
    return {"@media": "music", "@down": "down", "@clock": "clock", "@bin": "bin"}[key]


def block_ink(key, side=192):
    made = QPixmap(side, side)
    made.fill(Qt.transparent)
    p = QPainter(made)
    p.setRenderHints(QPainter.Antialiasing)
    art.sign(p, block(key), QRectF(side * .12, side * .12, side * .76, side * .76), "#FFFFFF", 2)
    p.end()
    return made
