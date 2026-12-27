"""Номера персонажа: порталы, пушка, фокус, рисунок на стекле, вор курсора, рыбалка и лестница. Без Qt, рисунок в stage.py.

Всё это только картинка: настоящие файлы, виджеты и курсор никто не трогает. Время в секундах, расстояния в единицах рисунка."""
import math

from .body import clamp, ease
from .scenes import Scene, arc, beside, bump, mix, seg

KINDS = ("portal", "cannon", "magic", "paint", "thief", "fish", "ladder")
RUNG = 10.0                     # шаг перекладин лестницы
SKY = .25                       # в верхнюю четверть экрана не забираемся


def back(q):
    """Появиться с лёгким перелётом."""
    if q <= 0:
        return 0.0
    if q >= 1:
        return 1.0
    return 1 + 2.9 * (q - 1) ** 3 + 1.9 * (q - 1) ** 2


def sky(m):
    """Ниже этой высоты держим всё, что долго стоит на месте."""
    return m.top + (m.floor.y - m.top) * SKY


def clear(m, a, b, low, high, but=None):
    """Нет ли виджета в прямоугольнике от a до b по ширине и от high до low по высоте."""
    a, b = min(a, b), max(a, b)
    return not any(w is not but and w.x < b and a < w.x + w.w and w.y < low and high < w.y + w.h for w in m.walls)


def toward(m, need, step, on=None):
    """В какую сторону от героя на опоре есть need места (+1, -1 или None)."""
    on = on or m.on
    a, b = on.edge
    ways = [w for w in (1, -1) if a <= m.x + w * need <= b and clear(m, m.x, m.x + w * need, on.y - 1, on.y - step, on)]
    return m.rnd.choice(ways) if ways else None


class Show(Scene):
    """Общее для номеров: крупнее-мельче, поворот вокруг середины, свои лапы и что попало в кадр."""

    def __init__(self, m, target=None):
        super().__init__(m, target)
        self.x0, self.ground = self.x, self.base.y
        self.shot = None
        self.reset()

    def reset(self):
        self.zoom = self.sx = self.sy = self.alpha = 1.0
        self.turn, self.pivot = 0.0, self.m.tall * .5
        self.sink = 0.0                             # насколько нарисован ниже опоры: сам он при этом стоит на ней
        self.clip = None                            # (a, b): показывать только между этими высотами
        self.hands, self.feet = [], []              # лапы на лестнице, удочке и стекле: (x, y, сторона)
        self.bare, self.nolegs, self.hat, self.pace = (), False, 0.0, 6.0

    def step(self, d):
        self.reset()
        return super().step(d)

    def walk(self, t, a, b, x0, x1):
        q = seg(t, a, b)
        self.x = mix(x0, x1, ease(q))
        if 0 < q < 1:
            self.st, self.pace = "walk", 12.0
            self.dir = 1 if x1 > x0 else -1
            self.gz = (2.0, 0.0)

    def done_at(self, t, end, st="idle"):
        """Номер кончился: встаём на опору, где начинали."""
        return self.stand(self.base, st, .8) if t >= end else False

    def shoulder(self, side):
        """Плечо на экране с учётом роста и поворота."""
        m, k = self.m, self.zoom
        x, y = side * min(15.0, m.half * .72) * k * self.sx, -m.tall * .42 * k * self.sy
        c, n = math.cos(self.turn), math.sin(self.turn)
        up = self.pivot * k
        return self.x + x * c - (y + up) * n, self.y - up + x * n + (y + up) * c

    def span(self, a, b, top, bottom):
        """Два угла кадра: окошко на столе добавит поля само."""
        return [(a + 40, top + self.m.tall + 30), (b - 40, bottom)]


class Portal(Show):
    """Ныряет в дыру у ног и вываливается из другой вниз головой."""

    @staticmethod
    def find(m):
        high = m.floor.y - 140
        if m.on is not m.floor or high - m.tall < sky(m):
            return None
        for way in m.rnd.sample((1, -1), 2):
            a, b = m.x + way * 70, m.x + way * 230
            if all(m.on.edge[0] + 10 < v < m.on.edge[1] - 10 for v in (a, b)) and clear(m, m.x - 30, b + 40 * way, m.floor.y, high - 30):
                return (way,)
        return None

    def __init__(self, m, way):
        super().__init__(m)
        self.dir = self.way = way
        self.one, self.two, self.high = self.x0 + way * 70, self.x0 + way * 230, self.ground - 140
        self.open = [0.0, 0.0]

    def play(self, d):
        t, way, one, two = self.t, self.way, self.one, self.two
        self.open = [back(seg(t, .2, .7)) * (1 - ease(seg(t, 2.9, 3.4))), back(seg(t, 1.4, 1.9)) * (1 - ease(seg(t, 3.6, 4.1)))]
        near = one - way * 34
        if t < 1.2:
            self.walk(t, .3, 1.1, self.x0, near)
            self.sy = 1 - bump(t, .95, .25) * .2
        elif t < 2.3:
            q = seg(t, 1.2, 2.2)
            self.st, self.x = "air", mix(near, one, ease(seg(q, 0, .7)))
            self.y = self.ground + arc(seg(q, 0, .7), 40)
            self.sink = ease(seg(q, .68, 1)) * (self.m.tall + 20)
            self.turn = way * math.pi * ease(seg(q, .15, .68))
            self.clip = (None, self.ground)
        elif t < 3.3:
            q = seg(t, 2.3, 3.1)
            self.st, self.x, self.turn = "held", two, math.pi
            self.y = mix(self.high, self.ground, q * q)
            self.clip = (self.high, None) if q < 1 else None
        elif t < 4.1:
            hit = bump(t, 3.3, .35)
            self.x, self.turn, self.sy, self.sx = two, math.pi, 1 - hit * .3, 1 + hit * .24
            self.st = "idle"
            if self.once("hit", 3.3):
                self.puff(two, self.ground - 3, 14)
        else:
            q = seg(t, 4.1, 4.65)
            self.x, self.st = two, "air" if q < 1 else "dance"
            self.turn = math.pi + math.pi * ease(q) if q < 1 else 0.0
            self.y = self.ground + arc(q, 34)
            self.words = "Уиии!" if t > 4.7 else None
        return self.done_at(t, 5.8)

    @property
    def stars(self):
        return 3.4 < self.t < 4.2

    def points(self):
        return self.span(min(self.x0, self.two) - 50, max(self.x0, self.two) + 50, self.high - 30, self.ground)


class Cannon(Show):
    """Заряжает сам себя и шлёпается о стекло монитора."""

    @staticmethod
    def find(m):
        if m.on is not m.floor or m.floor.y - 200 < sky(m) - 20:
            return None
        for way in m.rnd.sample((1, -1), 2):
            if m.on.edge[0] + 60 < m.x + way * 175 < m.on.edge[1] - 60 and clear(m, m.x, m.x + way * 60, m.floor.y, m.floor.y - 60):
                return (way,)
        return None

    def __init__(self, m, way):
        super().__init__(m)
        self.dir = self.way = way
        self.gun = self.x0 + way * 50
        self.hit = self.x0 + way * 175, self.ground - 62
        self.mouth = self.gun + way * 20, self.ground - 38
        self.show = self.cracks = self.flash = self.fuse = 0.0

    def play(self, d):
        t, way = self.t, self.way
        self.show = back(seg(t, .1, .6)) * (1 - ease(seg(t, 4.2, 4.8)))
        self.fuse = seg(t, 1.6, 2.4) if 1.6 < t < 2.4 else 0.0
        self.flash = 1 - seg(t, 2.4, 2.65) if 2.4 <= t < 2.65 else 0.0
        self.cracks = ease(seg(t, 3.15, 3.35)) * (1 - ease(seg(t, 4.9, 5.8)))
        mx, my = self.mouth
        if t < 1.6:
            q = seg(t, .8, 1.5)
            self.x, self.y = mix(self.x0, mx, q), mix(self.ground, my + 16, q) + arc(q, 44)
            self.st = "air" if 0 < q < 1 else "idle"
            self.zoom, self.turn = 1 - .35 * ease(seg(q, .6, 1)), way * .7 * q
        if 1.5 <= t < 2.4:
            self.x, self.y, self.zoom, self.turn = mx, my + 16, .65, way * .7
            self.st = "idle"
            self.words = "Пли!" if t > 2.0 else None
        elif 2.4 <= t < 3.15:
            q = seg(t, 2.4, 3.15)
            if self.once("boom", 2.4):
                self.puff(mx, my, 20)
            self.st = "held"
            self.x = mix(mx, self.hit[0], ease(q))
            self.y = mix(my + 16, self.hit[1], ease(q)) + arc(q, 26)
            self.zoom, self.turn = mix(.65, 2.2, q * q), way * mix(.7, math.tau, ease(q))
        elif 3.15 <= t < 5.6:
            smack, slide = bump(t, 3.15, .45), ease(seg(t, 4.1, 5.5))
            self.x = self.hit[0] + (math.sin(t * 90) * 1.5 if t < 3.4 else 0)
            self.y = mix(self.hit[1], self.ground, slide)
            self.zoom = 2.2 - 1.2 * slide
            self.sx, self.sy = 1.16 + smack * .14 - slide * .16, .9 - smack * .1 + slide * .1
            self.st = "held" if t < 4.1 else "idle"
            self.words = "ШМЯК!" if t < 4.0 else "скри-и-ип…"
        elif t >= 5.6:
            self.x = self.hit[0]
            self.turn = math.sin(t * 34) * .16 * (1 - seg(t, 5.6, 6.2))
            self.walk(t, 6.3, 7.0, self.hit[0], self.x0 + way * 80)
        return self.done_at(t, 7.1)

    def points(self):
        a, b = sorted((self.x0 - self.way * 40, self.hit[0] + self.way * 100))
        return self.span(a, b, self.ground - 215, self.ground)


class Magic(Show):
    """Накрывает файл платком, тот пропадает и находится в шляпе. Нет картинки значка — берёт свой листок."""

    def __init__(self, m, target=None, fact=None):
        super().__init__(m, target)
        self.shot = (fact or {}).get("shot") if target else None
        if self.shot:
            self.spot = target.x + target.w / 2, target.y + target.h
            self.size = target.w, target.h
            self.dir = 1 if self.spot[0] > self.x0 else -1
        else:
            self.dir = toward(m, 64, m.tall, self.base) or (1 if self.x0 < self.base.x + self.base.w / 2 else -1)
            self.target = None
            self.spot = self.x0 + self.dir * 52, self.ground
            self.size = 26.0, 32.0
        self.cloth = None                           # (x, y, доля ширины) платка
        self.gone, self.page, self.off = False, None, 0.0

    def play(self, d):
        t, way, (sx, sy), (w, h) = self.t, self.dir, self.spot, self.size
        hand = self.x0 + way * (self.m.half + 6), self.ground - self.m.tall * .5
        mid = sx, sy - h / 2
        self.cloth, self.page = None, None
        self.gone = 1.9 < t < 5.7
        self.off = ease(seg(t, 3.3, 3.8)) * (1 - ease(seg(t, 5.9, 6.3)))
        self.hat = back(seg(t, .1, .5)) if self.off < .02 else 0.0
        self.gz = (2.0, 1.2 if sy > self.ground - 20 else -1.2)
        if .5 < t < 1.1:
            self.paws = [hand]
            self.cloth = hand[0], hand[1] + 8, .35
        elif 1.1 <= t < 1.7:
            q = seg(t, 1.1, 1.65)
            self.cloth = mix(hand[0], mid[0], q), mix(hand[1], mid[1], q) + arc(q, 40), mix(.4, 1.0, q)
            self.paws = [hand]
        elif 1.7 <= t < 2.7:
            self.cloth = mid[0], mid[1], 1.0
            wave = math.sin(t * 16) * 7
            self.paws = [(self.x0 - self.m.half - 6, hand[1] - 8 + wave), (self.x0 + self.m.half + 6, hand[1] - 8 - wave)]
        elif 2.7 <= t < 3.3:
            q = seg(t, 2.7, 3.3)
            self.cloth = mid[0] + way * 20 * q, mid[1] - 90 * ease(q), 1 - .6 * q
            self.st, self.words = "dance", "Вуаля!"
        elif 3.3 <= t < 6.2:
            self.words = "Где же…" if 4.0 < t < 4.9 else None
            self.paws = [hand]
            if 5.1 <= t < 5.7:
                q = seg(t, 5.1, 5.7)
                self.page = mix(self.x0 + way * (self.m.half + 20), sx, q), mix(self.ground - 20, sy, q) + arc(q, 60), q * math.tau
        elif t >= 6.2:
            self.st = "dance"
            self.words = "Та-дам!"
        return self.done_at(t, 7.4)

    @property
    def held(self):
        """Где сейчас снятая шляпа."""
        return self.x0 + self.dir * (self.m.half + 20), self.ground - self.m.tall * mix(1.0, .22, self.off)

    def points(self):
        a, b = sorted((self.x0, self.spot[0]))
        return self.span(a - 60, b + 60, min(self.spot[1] - self.size[1], self.ground - self.m.tall) - 60, max(self.spot[1], self.ground))


class Paint(Show):
    """Дышит на экран изнутри и рисует пальцем рожицу."""
    R = 30.0
    LINES = ((2.0, 3.1), (3.2, 3.45), (3.55, 3.8), (3.9, 4.4))          # когда рисует круг, глаза и улыбку

    @staticmethod
    def find(m):
        if m.on.y - m.tall - 50 < sky(m) - 30:
            return None
        way = toward(m, m.half + 68, m.tall)
        return (way,) if way else None

    def __init__(self, m, way):
        super().__init__(m)
        self.dir = way
        self.centre = self.x0 + way * (m.half + 38), self.ground - m.tall * .78
        self.fog = 0.0

    def line(self, n, q):
        """Точка n-й линии рожицы, q от 0 до 1."""
        (cx, cy), r = self.centre, self.R
        if n == 0:
            a = -2.2 + math.tau * q
            return cx + math.cos(a) * r * .66, cy + math.sin(a) * r * .66
        if n in (1, 2):
            a = math.tau * q
            return cx + (-1 if n == 1 else 1) * r * .23 + math.cos(a) * r * .08, cy - r * .18 + math.sin(a) * r * .08
        a = .35 + (math.pi - .7) * q
        return cx + math.cos(a) * r * .38, cy + r * .02 + math.sin(a) * r * .38

    def play(self, d):
        t = self.t
        self.fog = (ease(seg(t, .6, 1.0)) * .55 + ease(seg(t, 1.35, 1.8)) * .45) * (1 - ease(seg(t, 5.8, 6.8)))
        self.gz = (2.2, -.4)
        if t < 2.0:
            puff = bump(t, .55, .5) + bump(t, 1.3, .5)
            self.zoom = 1 + .14 * ease(seg(t, .3, .6))
            self.turn, self.sx = self.dir * puff * .18, 1 + puff * .05
            self.words = "Х-ха-а" if puff > .2 else None
        elif t < 4.5:
            self.zoom = 1.14
            n, (a, b) = next(((n, v) for n, v in enumerate(self.LINES) if t < v[1]), (3, self.LINES[3]))
            tip = self.line(n, seg(t, a, b))
            self.bare = ("r" if self.dir > 0 else "l",)
            self.hands = [(tip[0], tip[1], self.dir)]
        else:
            self.zoom = mix(1.14, 1.0, ease(seg(t, 4.5, 4.9)))
            if 4.9 < t < 6.2:
                self.st = "dance"
        return self.done_at(t, 7.0)

    def points(self):
        a, b = sorted((self.x0 - self.dir * 40, self.centre[0] + self.dir * self.R))
        return self.span(a - 20, b + 20, min(self.centre[1] - self.R, self.ground - self.m.tall * 1.2) - 30, self.ground)


class Thief(Show):
    """Утаскивает копию стрелки и удирает. Настоящий курсор остаётся на месте."""

    @staticmethod
    def find(m):
        if m.on is not m.floor or m.mouse is None:
            return None
        x, y = m.mouse
        a, b = m.floor.edge
        if not (a + 20 < x < b - 20 and m.floor.y - 170 < y < m.floor.y - 4 and 50 < abs(x - m.x) < 420):
            return None
        return (x, y) if clear(m, m.x, x, m.floor.y, m.floor.y - m.tall) else None

    def __init__(self, m, x, y):
        super().__init__(m)
        self.real = x, y
        self.way = 1 if x > self.x0 else -1
        self.grab = x - self.way * (m.half + 8)
        a, b = m.floor.edge
        self.lair = a - m.half if self.way > 0 else b + m.half          # туда, откуда пришёл, и за край
        self.lair = clamp(clamp(self.lair, self.grab - 260, self.grab + 260), m.left + 12, m.right - 12)
        self.copy = None                            # (x, y, поворот) украденной стрелки
        self.jump = max(0.0, self.ground - y - m.tall * .6)

    def play(self, d):
        t, way, (rx, ry) = self.t, self.way, self.real
        self.copy = None
        if t < 1.8:
            self.walk(t, .5, 1.8, self.x0, self.grab)
            self.dir, self.gz = way, (2.0, -1.4)
            self.sy = .9 if .5 < t < 1.8 else 1.0
            self.words = "Тсс…" if .6 < t < 1.7 else None
        elif t < 2.7:
            q = seg(t, 1.9, 2.6)
            self.x, self.dir, self.gz = self.grab, way, (2.0, -2.0)
            self.y = self.ground + arc(q, self.jump)
            self.st = "air" if 0 < q < 1 else "idle"
            self.paws = [(mix(self.x, rx, bump(t, 2.0, .6)), mix(self.y - self.m.tall * .6, ry + 8, bump(t, 2.0, .6)))]
            if t > 2.25:
                k = ease(seg(t, 2.25, 2.65))
                self.copy = mix(rx, self.grab, k), mix(ry, self.ground - self.m.tall - 22, k), -.5 * k
        else:
            if t < 4.3:
                self.walk(t, 2.7, 4.1, self.grab, self.lair)
                self.dir = 1 if self.lair > self.grab else -1
            elif t < 5.6:
                self.x = self.lair - (1 if self.lair > self.grab else -1) * ease(seg(t, 4.6, 5.0)) * 30
                self.dir = 1 if self.grab > self.lair else -1
                self.turn = self.dir * .2 * bump(t, 4.6, 1.0)
                self.words = "Моё!" if t > 4.8 else None
            else:
                self.walk(t, 5.6, 6.6, self.lair, self.grab)
                self.dir = 1 if self.grab > self.lair else -1
            wig = math.sin(t * 22) * .35
            self.copy = self.x + math.sin(t * 30) * 2, self.y - self.m.tall - 22, -.3 + wig
            if t > 6.0:                             # отдаёт обратно: копия летит к настоящей и тает
                k = ease(seg(t, 6.0, 6.8))
                self.copy = mix(self.copy[0], rx, k), mix(self.copy[1], ry, k), self.copy[2] * (1 - k)
        return self.done_at(t, 7.0)

    def points(self):
        rx, ry = self.real
        a, b = min(self.lair, rx, self.x0), max(self.lair, rx, self.x0)
        return self.span(a - 50, b + 50, min(ry - 20, self.ground - self.m.tall - self.jump - 50), self.ground)


class Fish(Show):
    """Где угодно раскатывает лужицу и вытаскивает носок, сапог и свою шляпу."""
    CATCH = (2.6, 4.6, 6.6)

    @staticmethod
    def find(m):
        if m.on.y - m.tall - 60 < sky(m) - 30:
            return None
        way = toward(m, m.half + 78, m.tall)                # в эту сторону лужица
        return (way,) if way else None

    def __init__(self, m, way):
        super().__init__(m)
        self.dir = way
        self.pond = self.x0 + way * (m.half + 52)
        a, b = self.base.edge
        side = self.x0 - way * (m.half + 30)
        self.drop_a = side if a <= side <= b else self.pond + way * 34
        self.drop_b = clamp(self.x0 - way * (m.half + 62), a, b)
        self.grow = 0.0
        self.tip = self.hook = None
        self.items = []                             # (что, x, y, поворот, прозрачность)

    @property
    def tug(self):
        return any(c - .5 < self.t < c for c in self.CATCH)

    def play(self, d):
        t, way, tall = self.t, self.dir, self.m.tall
        self.grow = back(seg(t, .2, .7)) * (1 - ease(seg(t, 8.6, 9.1)))
        hand = self.x0 + way * (self.m.half + 6), self.ground - tall * .46
        water = self.pond, self.ground - 1
        self.tip = self.hook = None
        self.items = []
        self.gz = (2.0, 1.0)
        if .8 < t < 8.4:
            self.tip = hand[0] + way * 24, hand[1] - 26
            self.hands, self.bare = [(hand[0], hand[1], way)], ("r" if way > 0 else "l",)
            hang = self.tip[0], self.tip[1] + 14
            last = max((c for c in (.8, *self.CATCH) if c + (.5 if c > .8 else 0) <= t), default=.8)
            down = ease(seg(t, last + (.5 if last > .8 else .2), last + (1.0 if last > .8 else .7)))
            up = max((bump(t, c, .7) for c in self.CATCH), default=0.0)
            self.hook = mix(hang[0], water[0], down), mix(hang[1], water[1] + (math.sin(t * 40) * 2 if self.tug else 0), down) - up * 20
            if self.tug:
                self.x += math.sin(t * 46)
                self.turn = -way * .1
        for n, (c, what, at) in enumerate(zip(self.CATCH, ("sock", "boot", "hat"), (self.drop_a, self.drop_b, self.x0))):
            if t < c:
                continue
            if self.once(what, c):
                self.puff(water[0], water[1] - 2, 10)
            q = seg(t, c, c + .8)
            high = self.ground - (tall if what == "hat" else 4)
            x, y = mix(water[0], at, q), mix(water[1], high, q) + arc(q, 56)
            if what == "hat" and q >= 1:
                continue
            self.items.append((what, x, y, q * math.tau, 1 - ease(seg(t, 8.6, 9.1))))
        if 7.4 <= t:
            self.hat = 1.0 if t < 9.2 else 1 - seg(t, 9.2, 9.6)
            self.st = "dance" if t < 9.0 else "idle"
        for c, said in zip(self.CATCH, ("Фу, носок", "Сапог?!", "О, моя шляпа!")):
            if c + .1 < t < c + 1.1:
                self.words = said
        return self.done_at(t, 9.7)

    def points(self):
        a = min(self.pond, self.drop_a, self.drop_b, self.x0)
        b = max(self.pond, self.drop_a, self.drop_b, self.x0)
        return self.span(a - 40, b + 40, self.ground - self.m.tall - 70, self.ground)


class Ladder(Show):
    """Ставит лестницу, залезает на виджет или значок, сидит там и слезает обратно."""

    @staticmethod
    def find(m):
        if m.on is not m.floor:
            return None
        found = []
        for to in (*m.walls, *m.icons):
            high = m.floor.y - to.y
            if to.w < 30 or m.lofty(to) or not m.tall + 16 < high < 300 or to.y - m.tall < sky(m) - 30:
                continue
            for way in (1, -1):
                edge = to.x + 10 if way > 0 else to.x + to.w - 10
                foot = edge - way * max(22.0, high * .34)
                if m.floor.edge[0] < foot < m.floor.edge[1] and abs(foot - m.x) < 420 and clear(m, m.x, foot, m.floor.y, m.floor.y - m.tall, to):
                    found.append((to, way, foot, edge))
        return m.rnd.choice(found) if found else None

    def __init__(self, m, to, way, foot, edge):
        super().__init__(m, to)
        self.way, self.foot, self.top = way, (foot, self.ground), (edge, to.y)
        self.long = math.hypot(edge - foot, self.ground - to.y)
        room = min(m.half + 2, to.w / 3)
        self.seat = clamp(to.x + to.w / 2, to.x + room, to.x + to.w - room), to.y
        self.wide = m.half + 4                          # полуширина лестницы: лапы берутся снаружи головы
        self.ladder = None                              # (низ, верх, видимая доля, насколько выступает выше)
        self.walkt = clamp(abs(foot - self.x0) / 110, .6, 2.6)
        self.climbt = clamp(self.long / 60, 1.4, 4.0)

    def on(self, lad, far, side=0.0, wide=None):
        """Точка на лестнице: far от низа вдоль неё, side — рельс (-1, 0, 1)."""
        (bx, by), (tx, ty) = lad
        size = math.hypot(tx - bx, ty - by) or 1
        ux, uy, w = (tx - bx) / size, (ty - by) / size, self.wide if wide is None else wide
        return bx + ux * far - uy * w * side, by + uy * far + ux * w * side

    def carried(self):
        high = self.ground - self.m.tall - 8
        return (self.x - self.wide - 16, high), (self.x + self.wide + 16, high - 8)

    def hold(self, lad, grips, more=0.0):
        self.hands = [(*p, side) for p, side in zip(grips, (-1, 1))]
        self.bare = ("l", "r")
        self.ladder = (*lad, 1.0, more)

    def over(self, lad):
        """Хват, когда лестница над головой."""
        (bx, by), (tx, ty) = lad
        return [(self.x + s * (self.wide + 2), by + (ty - by) * clamp((self.x + s * (self.wide + 2) - bx) / ((tx - bx) or 1), 0, 1)) for s in (-1, 1)]

    def lean(self, lad):
        """Хват у прислонённой."""
        return [self.on(lad, self.m.tall * .7, -1), self.on(lad, self.m.tall * .9, 1)]

    def climb(self, q):
        """Кисти и стопы стоят на перекладинах и переставляются по очереди."""
        lad = (self.foot, self.top)
        far = clamp(q, 0, 1) * self.long
        up = far + 10 * seg(q, 0, .1)
        self.x, self.y = self.on(lad, min(up, self.long))
        self.pivot, self.turn = 0.0, math.atan2(self.top[0] - self.foot[0], self.foot[1] - self.top[1]) * .9
        self.st, self.nolegs, self.bare = "idle", True, ("l", "r")

        def stand(first, shift):
            k = (far + shift) / (RUNG * 2)
            n = math.floor(k)
            move = ease(clamp((k - n - .6) / .4, 0, 1))
            return (n + move) * RUNG * 2 - shift + first, math.sin(move * math.pi)

        top = self.long + self.extra - 3
        reach = 6 + RUNG * round(self.m.tall * .95 / RUNG)
        self.hands, self.feet = [], []
        for side in (-1, 1):
            d, air = stand(reach, 0 if side < 0 else RUNG)
            self.hands.append((*self.on(lad, min(d, top), side, self.wide + air * 3), side))
            d, air = stand(6, RUNG if side < 0 else 0)
            self.feet.append((*self.on(lad, max(2, d), side, self.wide * .45 + air * 3), side))
        self.ladder = (*lad, 1.0, self.extra)

    @property
    def extra(self):
        """Насколько лестница торчит выше опоры: есть за что держаться наверху."""
        return min(self.m.tall * .9, self.long)

    def play(self, d):
        t, way = self.t, self.way
        lad = (self.foot, self.top)
        side = self.x0 + way * (self.wide + self.m.half + 4)
        upright = (side, self.ground), (side, self.ground - self.m.tall * 1.7)
        self.ladder = None
        self.dir = way
        a = .8
        b = a + self.walkt
        c = b + .6
        e = c + self.climbt
        f, g = e + .45, e + 2.45
        h = g + .4
        i = h + self.climbt
        j = i + .7
        if t < a:
            grow = back(seg(t, .15, .7))
            if grow > 0:
                self.ladder = (*upright, max(.05, grow), 0.0)
                self.paws = [(side - way * self.wide, self.ground - self.m.tall * .55)]
            self.gz, self.words = (2.0, -1.0), "Лестница!" if t > .25 else None
        elif t < b:
            self.walk(t, a + .25, b, self.x0, self.foot[0])
            self.dir = 1 if self.foot[0] > self.x0 else -1
            q = ease(seg(t, a, a + .3))
            now = self.carried()
            blend = tuple((mix(u[0], v[0], q), mix(u[1], v[1], q)) for u, v in zip(upright, now))
            self.hold(blend, self.over(now))
        elif t < c:
            self.x, self.dir = self.foot[0], way
            q = back(seg(t, b, b + .5))
            now = self.carried()
            blend = tuple((mix(u[0], v[0], q), mix(u[1], v[1], q)) for u, v in zip(now, lad))
            k = ease(seg(t, b, b + .5))
            self.hold(blend, [(mix(u[0], v[0], k), mix(u[1], v[1], k)) for u, v in zip(self.over(now), self.lean(lad))], self.extra * k)
            self.gz = (1.6, -1.6)
            if self.once("set", b + .45):
                self.puff(self.foot[0], self.ground - 2, 6)
        elif t < e:
            self.climb(seg(t, c, e))
            self.gz = (.6, -2.2)
        elif t < f:
            q = seg(t, e, f)
            self.ladder = (*lad, 1.0, self.extra)
            self.x, self.y = mix(self.top[0], self.seat[0], q), mix(self.top[1], self.seat[1], q) + arc(q, 26)
            self.st = "air"
        elif t < g:
            self.ladder = (*lad, 1.0, self.extra)
            self.x, self.y = self.seat
            self.st = "sit"
            self.gz = (math.sin((t - f) * 2.6) * 2.4, .4)
            self.words = "Красота тут" if f + .3 < t < g - .2 else None
        elif t < h:
            q = seg(t, g, h)
            self.ladder = (*lad, 1.0, self.extra)
            self.x, self.y = mix(self.seat[0], self.top[0], q), mix(self.seat[1], self.top[1], q) + arc(q, 22)
            self.st = "air"
        elif t < i:
            self.climb(1 - seg(t, h, i))
            self.gz = (.6, 2.2)
        else:
            self.x = self.foot[0]
            q = seg(t, i, j)
            now = (self.foot, (self.foot[0], self.ground - self.m.tall * 1.7))
            k = ease(seg(t, i, i + .25))
            blend = tuple((mix(u[0], v[0], k), mix(u[1], v[1], k)) for u, v in zip(lad, now))
            size = 1 - ease(seg(t, i + .3, j))
            if size > .02:
                self.ladder = (*blend, size, self.extra * (1 - k))
                self.paws = [(self.foot[0] + way * 4, self.ground - self.m.tall * .5)]
            self.st = "dance" if q >= 1 else "idle"
        return self.done_at(t, j + .5)

    def done_at(self, t, end, st="idle"):
        if t < end:
            return False
        self.x = self.foot[0]
        return self.stand(self.base, st, .8)

    def points(self):
        a = min(self.x0, self.foot[0], self.seat[0])
        b = max(self.x0, self.foot[0], self.seat[0])
        return self.span(a - 90, b + 90, min(self.top[1] - self.extra, self.seat[1] - self.m.tall) - 40, self.ground)


MADE = {"portal": Portal, "cannon": Cannon, "paint": Paint, "thief": Thief, "fish": Fish, "ladder": Ladder}


def magic_target(m):
    """Значок, рядом с которым есть где встать фокуснику."""
    found = [s for s in m.icons if s.w >= 20 and not m.lofty(s) and beside(m, s)]
    return m.rnd.choice(found) if found else None


def start(m, kind):
    """Начать номер, если для него есть место. magic с настоящим значком начинает mind: туда ещё надо дойти."""
    if kind == "magic":
        if m.on.y - m.tall - 60 < sky(m) - 30 or not toward(m, 64, m.tall):
            return False
        m.scene = Magic(m)
        return True
    made = MADE[kind]
    args = made.find(m)
    if args is None:
        return False
    m.scene = made(m, *args)
    return True
