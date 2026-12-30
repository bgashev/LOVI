"""Из 21 точки руки в действия мыши. Без Qt и без системы: всё проверяется на числах.

Позы: point (указательный), snipe (указательный и большой в сторону), two (два пальца), open (ладонь),
fist (кулак), pinch (большой с указательным), rpinch (большой со средним)."""
import math

import numpy as np

PINCH_ON, PINCH_OFF, NEAR = .30, .45, .55     # расстояние пальцев в долях ладони
HOLD = 1.0                                    # сколько держать ладонь или кулак
LOST = .3                                     # через сколько без руки отпускаем кнопки
NAP = 120.0                                   # без руки столько — засыпаем
FINGERS = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))


def span(a, b):
    return float(np.linalg.norm(a - b))


def bend(a, b, c):
    """Косинус угла между участками a→b и b→c: 1 — палец прямой."""
    u, v = b - a, c - b
    size = float(np.linalg.norm(u) * np.linalg.norm(v))
    return float(u @ v) / size if size else 0.0


def straight(world, finger):
    mcp, pip, tip = finger
    return bend(world[mcp], world[pip], world[tip]) > .55 and span(world[tip], world[0]) > 1.1 * span(world[pip], world[0])


def palm_size(world):
    return max(span(world[0], world[9]), 1e-6)


def pinches(world):
    """(большой—указательный, большой—средний) в долях ладони; 9 — палец поджат в ладонь и щипком не считается."""
    size = palm_size(world)
    out = []
    for tip in (8, 12):
        reach = span(world[tip], world[0]) / size
        out.append(span(world[4], world[tip]) / size if reach > 1.05 else 9.0)
    return out


def pose(world):
    """Поза без щипка: щипок считает Brain, у него память."""
    up = [straight(world, f) for f in FINGERS]
    if all(up):
        return "open"
    if not any(up):                      # большой палец вверх — это уже не кулак
        return "fist" if span(world[4], world[5]) / palm_size(world) < .55 else "other"
    if up == [True, True, False, False]:
        return "two"
    if up[0] and not any(up[1:]):
        size = palm_size(world)
        thumb, index = world[4] - world[2], world[8] - world[5]
        cos = float(thumb @ index) / max(float(np.linalg.norm(thumb) * np.linalg.norm(index)), 1e-9)
        wide = span(world[4], world[5]) / size > .8 and cos < .65
        return "snipe" if wide else "point"
    return "other"


class Euro:
    """Фильтр One Euro: гасит дрожь на медленных движениях и не отстаёт на быстрых."""

    def __init__(self, beta=8.0):
        self.beta, self.value, self.speed = beta, None, 0.0

    def reset(self):
        self.value, self.speed = None, 0.0

    @staticmethod
    def _share(cut, dt):
        return 1 / (1 + 1 / (2 * math.pi * cut * dt))

    def __call__(self, value, dt, cut):
        if self.value is None:
            self.value = value.copy()
            return value
        speed = float(np.linalg.norm(value - self.value)) / dt
        self.speed += self._share(1.0, dt) * (speed - self.speed)
        self.value = self.value + self._share(cut + self.beta * self.speed, dt) * (value - self.value)
        return self.value.copy()


PAD = (.6, .5)      # тачпад: мера движения в долях кадра; рамка на скорость не влияет
HUSH = .8           # сколько неподвижно держать палец у губ
STIR = .014         # сдвинулся сильнее (в долях кадра) — это не «тсс», а возня у лица
DEFAULTS = {"mode": "pad", "smooth": .55, "speed": .45, "freeze": True, "snipe": True, "nap": True, "shush": True,
            "zone": [.29, .42, .71, .82]}


def upright(points, aspect=16 / 9):
    """Кисть смотрит вверх, а не лежит боком или вниз, как на животе или коленях. Если рука направлена
    в камеру, наклона не видно: считаем, что всё в порядке."""
    across, along = points[17] - points[5], points[9] - points[0]
    dx, dy = float(along[0]) * aspect, float(along[1])
    if math.hypot(dx, dy) < .6 * math.hypot(float(across[0]) * aspect, float(across[1])):
        return True
    return dy < 0 and abs(dx) < 2.2 * abs(dy)        # до 65° от вертикали


class Brain:
    """Состояния: спит, работает. update() получает руку и отдаёт список действий."""

    def __init__(self, settings=None, screen=(0, 0, 1920, 1080)):
        self.settings = {**DEFAULTS, **(settings or {})}
        self.screen = screen
        self.euro = Euro()
        self.awake = False
        self.hush = False          # калибровка: руку видим, мышь не трогаем
        self.reset()

    def reset(self):
        self.held = False           # левая кнопка зажата щипком
        self.right = False          # правый щипок уже отработал
        self.pinch_frames = [0, 0]
        self.still = None           # точка руки в миг щипка: до сдвига курсор стоит
        self.last = None            # прошлая точка руки для режима «тачпад»
        self.base = None            # начало прокрутки или снайпера
        self.pose, self.state = "none", "sleep"
        self.since = 0.0            # с какого мига держится ладонь или кулак
        self.progress = 0.0         # 0..1 кольцо удержания
        self.seen = 0.0
        self.wait_open = False      # после кулака ладонь должна сначала убраться
        self.shushed = False        # «тсс» уже сработал, ждём, пока палец уйдёт от губ
        self.quiet_at = None        # где был кончик пальца, когда начали считать «тсс»
        self.euro.reset()

    def let_go(self):
        """Ничего не должно остаться зажатым."""
        out = [("up", "left")] if self.held else []
        self.held, self.still, self.last, self.base = False, None, None, None
        return out

    def sleep(self):
        out = self.let_go()
        self.awake, self.state, self.since, self.progress = False, "sleep", 0.0, 0.0
        return out

    def _hold(self, now, long=HOLD):
        if not self.since:
            self.since = now
        self.progress = min((now - self.since) / long, 1.0)
        return self.progress >= 1.0

    def update(self, hand, now, dt, cursor=(0, 0), lips=False, face=False, aspect=16 / 9):
        """hand — (points 21×2 в долях кадра, world 21×3) или None. cursor — где мышь сейчас.
        lips — указательный лежит поперёк губ, face — рука у самого лица (и то и то видно вместе с лицом)."""
        dt = min(max(dt, 1 / 120), .1)
        if hand is None:
            self.pose, self.pinch_frames = "none", [0, 0]
            self.since, self.progress = 0.0, 0.0
            out = []
            if now - self.seen > LOST:
                out = self.let_go()
                self.euro.reset()
                self.right = False
            if self.awake and self.settings["nap"] and now - self.seen > NAP:
                out += self.sleep()
            self.state = "lost" if self.awake else "sleep"
            return out
        points, world = hand
        self.seen = now
        if self.hush:
            return self.let_go()
        shape = pose(world)
        near = pinches(world)
        # случайные движения: рука у лица, лежит боком или вниз — это не команда
        if not (lips and self.awake) and (face or not self.held and not upright(points, aspect)):
            self.since, self.progress, self.pinch_frames = 0.0, 0.0, [0, 0]
            self.last, self.base, self.right = None, None, False
            self.pose = "none"
            self.state = "sleep" if not self.awake else "face" if face else "rest"
            if self.held and near[0] > PINCH_OFF:          # тащил и разжал уже у лица: отпускаем
                self.held, self.still = False, None
                return [("up", "left")]
            return []
        if not self.awake:
            self.pose = shape
            if shape == "open":
                self.state = "wake"
                if self._hold(now):
                    self.awake, self.state, self.since, self.progress = True, "move", 0.0, 0.0
                    self.wait_open = True
            else:
                self.state, self.since, self.progress = "sleep", 0.0, 0.0
            return []

        out = []
        if lips and self.settings["shush"] and not self.held and not self.right:
            tip = points[8].astype(np.float64)
            if self.state != "shush" or self.quiet_at is None or span(tip, self.quiet_at) > STIR:
                self.since, self.quiet_at = 0.0, tip
            self.pose, self.state, self.pinch_frames = "shush", "shush", [0, 0]
            self.last, self.base = None, None
            if self._hold(now, HUSH) and not self.shushed:
                self.shushed = True
                out.append(("mute",))
            return out
        if self.state == "shush":
            self.since, self.state = 0.0, "move"
        self.shushed = False
        # щипки: двумя кадрами подряд, отпускание с запасом
        first = 0 if near[0] <= near[1] else 1
        for i in (0, 1):
            self.pinch_frames[i] = self.pinch_frames[i] + 1 if near[i] < PINCH_ON and i == first else 0
        anchor = self.euro(points[5].astype(np.float64), dt, 6.0 - 5.3 * self.settings["smooth"])

        if self.held:
            if near[0] > PINCH_OFF:
                self.held, self.still = False, None
                out.append(("up", "left"))
        elif self.pinch_frames[0] >= 2 and not self.right:
            self.held, self.still, self.base = True, anchor, None
            out.append(("down", "left"))
        if self.right:
            if near[1] > PINCH_OFF:
                self.right = False
        elif self.pinch_frames[1] >= 2 and not self.held:
            self.right = True
            out.append(("click", "right"))

        if self.held:
            shape = "pinch"
        elif self.right:
            shape = "rpinch"
        self.pose = shape

        if shape == "fist":
            self.last, self.base = None, None
            self.state = "tosleep"
            if self._hold(now):
                out += self.sleep()
            return out
        self.since, self.progress = 0.0, 0.0
        if shape != "open":
            self.wait_open = False

        if shape == "two":
            out += self._scroll(anchor, now, dt)
            self.state = "scroll"
        elif shape in ("point", "snipe", "pinch") or shape == "other" and straight(world, FINGERS[0]):
            slow = shape == "snipe" and self.settings["snipe"]
            frozen = self.settings["freeze"] and (
                self.held and self.still is not None and span(anchor, self.still) < .03
                or not self.held and near[0] < NEAR)
            if self.held and self.still is not None and span(anchor, self.still) >= .03:
                self.still = None
                self.last = anchor          # начинаем тащить без скачка
            if frozen:
                self.last = anchor
            else:
                out += self._move(anchor, cursor, slow)
            self.state = ("drag" if self.still is None else "click") if self.held else "snipe" if slow else "move"
        else:
            self.last, self.base = None, None
            self.state = "right" if shape == "rpinch" else "rest"
        return out

    def _scroll(self, anchor, now, dt):
        self.last = None
        if self.base is None or self.base[0] != "scroll":
            self.base = ("scroll", anchor, now)
        if now - self.base[2] < .18:          # пока пальцы встают, начало ещё не выбрано
            self.base = ("scroll", anchor, self.base[2])
            return []
        d = anchor - self.base[1]
        amounts = []
        for value in (d[0], d[1]):
            extra = max(abs(float(value)) - .025, 0)
            amounts.append(math.copysign(extra * (1800 + 9000 * extra), float(value)) * dt)
        x, y = amounts
        if abs(x) > abs(y):
            return [("scroll", x, 0.0)] if x else []
        return [("scroll", 0.0, -y)] if y else []      # рука вверх — страница вверх

    def _move(self, anchor, cursor, slow):
        left, top, width, height = self.screen
        x0, y0, x1, y1 = self.settings["zone"]
        zw, zh = max(x1 - x0, .05), max(y1 - y0, .05)
        speed = self.settings["speed"]
        if self.settings["mode"] == "point":
            gain = .85 + .5 * speed
            x = left + width * (.5 + (float(anchor[0]) - (x0 + x1) / 2) / zw * gain)
            y = top + height * (.5 + (float(anchor[1]) - (y0 + y1) / 2) / zh * gain)
            if slow:
                if self.base is None or self.base[0] != "snipe":
                    self.base = ("snipe", np.array((x, y)), np.array(cursor, np.float64))
                x, y = self.base[2] + (np.array((x, y)) - self.base[1]) * .25
            else:
                self.base = None
            return [("to", float(min(max(x, left), left + width - 1)), float(min(max(y, top), top + height - 1)))]
        self.base = None
        if self.last is None:
            self.last = anchor
            return []
        d = anchor - self.last
        self.last = anchor
        dx, dy = float(d[0]) / PAD[0], float(d[1]) / PAD[1]
        fast = math.hypot(dx, dy) / .02
        gain = (.6 + 1.4 * speed) * min(.55 + .45 * fast, 2.0)     # быстрый взмах летит дальше
        if slow:
            gain *= .25
        dx, dy = dx * width * gain, dy * height * gain
        return [("by", dx, dy)] if dx or dy else []
