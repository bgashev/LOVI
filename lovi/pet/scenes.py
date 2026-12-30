"""Сценки персонажа с файлами и виджетами: уцепился, силач, новенький, лассо. Без Qt, рисунок в props.py.

Одни и те же для всех, и для своих тоже: рост и ширину героя сцена получает числом, лапы рисует сама.
Настоящие файлы никто не двигает: персонаж поднимает только картинку."""
import math

from .body import clamp, ease

HEAVY = 30 * 2 ** 20            # с какого размера файл уже не поднять
REACH = 130                     # докуда достаёт палка
FAR = 260                       # файл в руке унесли дальше этого: бежать за ним не будем


def seg(t, a, b):
    return clamp((t - a) / (b - a), 0.0, 1.0)


def arc(q, h):
    return -4 * h * q * (1 - q)


def mix(a, b, q):
    return a + (b - a) * q


def bump(t, a, long):
    """Один взмах туда-обратно."""
    q = seg(t, a, a + long)
    return math.sin(q * math.pi) if 0 < q < 1 else 0.0


class Scene:
    def __init__(self, m, target=None):
        self.m, self.target, self.base, self.t = m, target, m.on, 0.0
        self.x, self.y, self.dir, self.st = m.x, m.y, m.dir, "idle"
        self.rot, self.ky, self.sq, self.par, self.ph, self.pace, self.gz = 0.0, 1.0, 1.0, 0.0, 0.0, 6.0, (1.6, 0.0)
        self.words, self.paws, self.done = None, [], set()
        self.arm = min(19.0, m.half) + 5                # докуда вбок достаёт лапа
        m.on = m.goal = m.look = None
        m.vx = m.vy = 0.0

    def once(self, name, at):
        """True один раз, когда дошли до секунды at."""
        if self.t < at or name in self.done:
            return False
        self.done.add(name)
        return True

    def step(self, d):
        self.t += d
        self.ph += d * self.pace
        self.st, self.rot, self.ky, self.sq, self.words, self.paws, self.gz = "idle", 0.0, 1.0, 1.0, None, [], (1.6, 0.0)
        return self.play(d)

    def puff(self, x, y, n=8):
        m = self.m
        for _ in range(n):
            q, v = m.between(0, math.tau), m.between(30, 95)
            m.puffs.append([x, y, math.cos(q) * v, math.sin(q) * v - 18, 0.0, m.between(2, 5)])

    def moved(self, find):
        """Стол поменялся. False, если опоры или цели больше нет на месте."""
        for name in ("target", "base"):
            was = getattr(self, name)
            if was is None:
                continue
            now = find(was)
            if now is None or abs(now.x - was.x) + abs(now.y - was.y) > 2:
                return False
            setattr(self, name, now)
        return True

    def drop(self, vx=0.0, vy=0.0):
        """Отпустил или спугнули: дальше обычное падение, с высоты с парашютом."""
        m = self.m
        m.x, m.y, m.dir, m.scene = clamp(self.x, m.left + 18, m.right - 18), clamp(self.y, m.top + 40, m.floor.y), self.dir, None
        m.throw(vx, vy)
        return True

    def stand(self, to, st="idle", t=.6):
        m = self.m
        m.x, m.y, m.dir, m.on, m.vx, m.vy = clamp(self.x, *to.edge), to.y, self.dir, to, 0.0, 0.0
        m.go(st, t)
        return True

    def points(self):
        """Что должно попасть в кадр."""
        return [(self.x, self.y)]


TIRED = 5.0          # с: дольше на чужом файле не висит


class Hang(Scene):
    """Человек тащит файл, персонаж бежит следом, прыгает и повисает. Настоящий маятник."""

    def __init__(self, m):
        super().__init__(m)
        self.hx, self.hy = m.drag
        self.v = self.push = self.a = self.w = self.q = 0.0
        self.mode, self.start, self.fast = "run", (m.x, m.y), .4
        self.long = m.tall + 8
        self.swing, self.shakes, self.held = [0, 0], [], 0.0      # куда рука шла по каждой оси; когда дёргали; сколько уже висит
        self.turn = [self.hx, self.hy]

    def shaken(self):
        """Рука меняет направление: туда-обратно — это уже «отстань». Рывок считаем от 26 точек, случайная дрожь не в счёт."""
        for k, at in enumerate((self.hx, self.hy)):
            way = at - self.turn[k]
            if self.swing[k] * way > 0 or not self.swing[k] and abs(way) > 26:
                self.swing[k], self.turn[k] = (1 if way > 0 else -1), at       # идёт в ту же сторону: край отодвигается
            elif self.swing[k] and abs(way) > 26:
                self.swing[k], self.turn[k] = -self.swing[k], at
                self.shakes.append(self.t)
        self.shakes = [t for t in self.shakes if self.t - t < .8]
        return len(self.shakes)

    def moved(self, find):
        if self.base is not None and self.mode == "run":
            self.base = find(self.base)
            return self.base is not None
        return True

    def play(self, d):
        m = self.m
        gone = m.drag is None
        if not gone:
            x, y = m.drag[0], m.drag[1] + 12
            was, speed = self.hx, self.v
            self.hx += (x - self.hx) * min(1, d * 22)
            self.hy += (y - self.hy) * min(1, d * 22)
            self.v = (self.hx - was) / max(d, .001)
            self.push += (clamp((self.v - speed) / max(d, .001), -5200, 5200) - self.push) * .35
        self.gz = (1.2, -2.2)
        if self.mode == "run":
            gap = self.hx - self.x
            self.dir = 1 if gap > 0 else -1
            if gone:
                return self.stand(self.base)
            if abs(gap) > FAR:                          # файл унесли далеко: не гонимся
                return self.stand(self.base)
            a, b = self.base.edge
            if abs(gap) > 150 and a < self.x + self.dir * 6 < b:
                self.st, self.pace = "walk", 24.0
                self.x += self.dir * min(abs(gap), 430 * d)
                self.words = "Стой!"
                return False
            self.mode, self.start = "jump", (self.x, self.y)
            self.fast = .3 + math.hypot(gap, self.y - self.hy - self.long) / 1300
            self.puff(self.x, self.y - 2, 5)
        if self.mode == "jump":
            self.q = min(1.0, self.q + d / self.fast)
            to = min(self.hy + self.long, m.floor.y)
            self.st, self.x = "air", mix(self.start[0], self.hx, self.q)
            self.y = mix(self.start[1], to, ease(self.q)) + arc(self.q, 18)
            if gone:
                return self.drop((self.hx - self.start[0]) * .5, -60)
            if self.q >= 1:
                self.mode, self.a, self.w = "hang", clamp((self.start[0] - self.hx) / 260, -.8, .8), 0.0
            return False
        for _ in range(3):                              # мелкими шагами: резкий рывок не взорвёт счёт
            e = d / 3
            self.w += (-900 / 34 * math.sin(self.a) - self.push / 34 * math.cos(self.a) * .55 - self.w * 1.4) * e
            self.a += self.w * e
        low = min(self.hy, m.floor.y - self.long)
        self.st, self.rot = "held", -self.a
        self.x, self.y = self.hx + math.sin(self.a) * self.long, low + math.cos(self.a) * self.long
        self.dir, self.gz = -1 if self.a > 0 else 1, (0.0, -2.0)
        self.paws = [(self.hx - 10, low + 2), (self.hx + 10, low + 2)]
        self.held += d
        shakes = self.shaken()
        self.words = "Ой-ой!" if shakes else "Уиии!" if abs(self.w) > 5 else "Не отдам!"
        if gone:
            return self.drop(clamp(self.v * .3, -260, 260), 0)
        if abs(self.a) > 1.15 or shakes >= 2 or self.held > TIRED:       # тряхнули туда-обратно, дёрнули резко или лапы устали
            m.miss, m.let = 2.5, True                   # за этот файл больше не цепляется
            return self.drop(clamp(math.cos(self.a) * self.w * 30 + self.v * .25, -600, 600), -190)
        return False

    def points(self):
        return [(self.x, self.y)] if self.mode != "hang" else [(self.x, self.y), (self.hx, self.hy)]


class Startle(Scene):
    """Появился новый файл: подпрыгнул и уставился."""

    def play(self, d):
        if self.target:
            self.dir = 1 if self.target.x + self.target.w / 2 > self.x else -1
            up = (self.target.y - self.y) / (abs(self.target.y - self.y) + abs(self.target.x - self.x) + 1)
            self.gz = (2.0 * (1 - abs(up)) + .4, 2.2 * up)
        q = seg(self.t, 0, .55)
        if q < 1:
            self.st, self.y = "air", self.base.y + arc(q, 34)
        else:
            self.y = self.base.y
        if self.t < 1.15:
            self.words = "!"
            return False
        self.stand(self.base, t=.05)
        self.m.errand = ["new", self.target, 10]
        self.m.words = ["Тсс…", 1.6]
        return True


class Poke(Scene):
    """Потыкал палкой, запрыгнул и поставил флаг."""

    def __init__(self, m, target, poke=True):
        super().__init__(m, target)
        self.cx, self.home, self.wait = target.x + target.w / 2, m.x, 0.0 if poke else 3.35
        self.dir = 1 if self.cx > m.x else -1
        self.tip, self.flag, self.long = None, 0.0, .3 + math.hypot(self.cx - m.x, target.y - m.y) / 420

    def play(self, d):
        t, to, tall = self.t + self.wait, self.target, self.m.tall
        self.tip = None
        if t < 3.35:
            back = max(bump(t, .75, .7), bump(t, 1.95, .7))
            jab = max(bump(t, .4, .28), bump(t, 1.6, .28))
            a, b = self.base.edge
            self.x = clamp(self.home - self.dir * back * 24, a, b)
            self.y = self.base.y - back * 12
            self.st = "air" if back else "idle"
            hx, hy = self.x + self.dir * self.arm, self.y - tall * held(self.base, to)
            nx, ny = clamp(hx, to.x + 3, to.x + to.w - 3), clamp(hy, to.y + 3, to.y + to.h - 3)
            far = math.hypot(nx - hx, ny - hy) or 1
            own = clamp(far - 9 + jab * 11, 14, REACH + 20)
            self.tip = hx + (nx - hx) / far * own, hy + (ny - hy) / far * own
            self.paws, self.gz = [(hx, hy)], ((nx - hx) / far * 2.2 * self.dir, (ny - hy) / far * 2.2)
            if t > 2.65:
                self.words = "Не кусается"
            return False
        t -= 3.35
        if t < .3:
            self.x, self.y, self.sq, self.gz = self.home, self.base.y, 1 - .3 * ease(t / .3), (1.6, -2.0)
            return False
        q = seg(t, .3, .3 + self.long)
        if q < 1:
            self.st = "air"
            self.x, self.y = mix(self.home, self.cx, q), mix(self.base.y, to.y, q) + arc(q, 46)
            return False
        u = t - .3 - self.long
        self.x, self.y = self.cx, to.y
        if self.once("land", 0):
            self.puff(self.x, self.y, 7)
        self.flag = ease(seg(u, .45, .75)) * (1 - ease(seg(u, 4.6, 4.9)))
        self.st, self.sq = "dance" if 1 < u < 2.4 else "sit", 1 - .25 * math.exp(-u * 6) * math.cos(u * 24)
        return self.stand(to, "sit", 1.2) if u > 5 else False


class Strong(Scene):
    """Поднимает файл над головой. Лёгкий подбрасывает, тяжёлый его придавит."""

    def __init__(self, m, target, fact=None):
        super().__init__(m, target)
        fact = fact or {}
        self.size, self.shot = fact.get("size"), fact.get("shot")
        self.folder = self.size == 0
        self.heavy = m.rnd.random() < .5 if self.size is None else self.folder or self.size >= HEAVY
        self.cx, self.dir = target.x + target.w / 2, 1
        self.low = target.y + target.h if self.shot else target.y           # есть вырезка: файл уходит из-под ног
        self.sheet, self.turn, self.drops = (self.cx, target.y + target.h), 0.0, 0.0
        self.room = clamp(self.low - m.tall - target.h - m.top - 16, 0, 80)

    def lift(self, q):
        """Файл от своего места до лап над головой, сам он в это время оказывается внизу."""
        to = self.target
        self.x, self.y = self.cx, mix(to.y, self.low, ease(q))
        self.sheet = self.cx, mix(to.y + to.h, self.low - self.m.tall - 3, ease(q))

    def hold(self):
        half = min(self.target.w / 2 - 3, self.m.half + 1)
        self.paws = [(self.cx - half, self.sheet[1] + 1), (self.cx + half, self.sheet[1] + 1)]

    def play(self, d):
        t, self.turn, self.drops = self.t, 0.0, 0.0
        self.gz = (0.0, -2.4)
        return self.crush(t) if self.heavy else self.toss(t)

    def toss(self, t):
        if t < .35:
            self.lift(0)
            self.gz, self.sq = (.4, 2.2), 1 - .3 * ease(t / .35)
            return False
        up = seg(t, .35, .65) - seg(t, 3.1, 3.4)
        self.lift(up)
        fly = max(((seg(t, a, a + .85), n) for n, a in enumerate((.95, 2.0)) if seg(t, a, a + .85) < 1 and t > a), default=(0, 0))
        if fly[0]:
            self.sheet = self.cx, self.sheet[1] + arc(fly[0], self.room)
            self.turn = fly[0] * math.tau * (1 if fly[1] else -1) if self.room > 30 else 0.0
            self.sq = 1 - .14 * max(0, 1 - fly[0] * 6)
            self.paws = [(self.cx + self.m.half, self.low - self.m.tall - 6 * math.sin(fly[0] * 9))]
        else:
            self.hold()
        if .95 < t < 2.9:
            self.words = "Легче пёрышка"
        return self.stand(self.target, "sit", 1.4) if t > 3.45 else False

    def crush(self, t):
        if t < 2.5:                                     # пыжится: файл едва отрывается
            self.lift(.0)
            tight = seg(t, .5, 2.4)
            self.st, self.pace, self.sq = "push", 3.0, .88 + .03 * math.sin(t * 40)
            self.sheet = self.cx + math.sin(t * 55) * .8 * tight, self.target.y + self.target.h - 7 * tight
            half = self.target.w / 2 - 4
            self.paws = [(self.sheet[0] - half, self.sheet[1] - self.target.h + 2), (self.sheet[0] + half, self.sheet[1] - self.target.h + 2)]
            self.gz, self.drops = (0.0, 2.2), 1.0
            self.words = ("Что там внутри?" if self.folder else "Сейчас…") if t < 1.3 else "Ы-ы-ы-ых!"
            return False
        if t < 3.7:
            q = seg(t, 2.5, 2.95)
            self.lift(q)
            self.sheet = self.sheet[0] + math.sin(t * 60) * 1.4, self.sheet[1]
            self.st, self.sq, self.drops = "push" if t < 3 else "idle", .92 + .04 * math.sin(t * 46), 1.0
            self.turn = math.sin(t * 13) * .07 * q
            self.hold()
            if t > 2.95:
                self.words = "Держу!"
            return False
        fall = ease(seg(t, 3.7, 3.86)) if t < 5.6 else 1 - ease(seg(t, 5.6, 5.95))
        self.x, self.y = self.cx, self.low
        self.sheet = self.cx, mix(self.low - self.m.tall - 3, self.low - 13, fall)
        if t < 5.6:
            self.ky, self.st = mix(1, .4, fall), "squish"
            if self.once("hit", 3.86):
                self.puff(self.x, self.y - 3, 16)
            if fall >= 1:                               # лапы торчат по бокам и машут
                wave = math.sin(t * 9) * 3
                self.paws = [(self.x - self.target.w / 2 - 7, self.y - 8 - wave), (self.x + self.target.w / 2 + 7, self.y - 8 + wave)]
            self.words = None if t < 3.9 else "Хрусь" if t < 4.6 else "Помогите"
            return False
        if t < 5.95:
            self.ky = mix(1, .4, fall)
            self.hold()
            return False
        q = seg(t, 5.95, 6.3)
        self.lift(1 - q)
        if q < 1:
            self.hold()
            return False
        self.st, self.gz = "sit", (math.cos(t * 7) * 2, math.sin(t * 7) * 2)
        if t > 6.8:
            self.words = "Он первый начал"
        return self.stand(self.target, "sit", 1.6) if t > 9.2 else False

    @property
    def stars(self):
        return self.heavy and 6.3 < self.t < 9.0

    def points(self):
        return [(self.x, self.y), (self.cx, self.sheet[1] - self.target.h), (self.cx, self.low), (self.cx, self.target.y - self.room - self.m.tall)]


class Lasso(Scene):
    """Раскрутил верёвку, первый бросок мимо, второй поймал. Повис, раскачался, залез и надел шляпу."""

    def __init__(self, m, target):
        super().__init__(m, target)
        self.home = m.x
        self.dir = 1 if target.x + target.w / 2 > m.x else -1
        side = target.x if self.dir > 0 else target.x + target.w
        self.wall = target.kind == "wall"
        self.hoop = None                                # петля вокруг значка: (середина, высота, полуширина, полувысота)
        if self.wall:
            self.tie = side - self.dir * 5, target.y + 12
        else:                                           # петля охватывает весь значок, верёвка тянется от её переднего края
            wide = target.w / 2 - 1
            self.hoop = target.x + target.w / 2, target.y + target.h * .66, wide, clamp(wide * .24, 4, 9)
            away = -self.dir * .42
            self.tie = self.hoop[0] + away * wide, self.hoop[1] + self.hoop[3] * math.sqrt(1 - away * away)
        self.grip = m.tall + 6
        hand = m.x + self.dir * self.arm, m.y - m.tall * .6
        self.full = clamp(math.hypot(hand[0] - self.tie[0], hand[1] - self.tie[1]), 20, max(24, self.base.y - self.tie[1] - self.grip - 4))
        self.a, self.w, self.long = clamp((m.x - self.tie[0]) / max(60, self.base.y - self.tie[1]), -1.0, 1.0), 0.0, self.full
        self.climb = clamp(self.full / 58, 1.3, 4.6)
        self.ring = self.line = None                    # петля (x, y, a, b, угол, половина) и верёвка из точек
        self.hat = 0.0
        self.top = clamp(target.x + target.w / 2, *target.edge) if not self.wall else side + self.dir * min(34, target.w / 3)

    def spin(self, t, fast):
        a = t * fast
        px, py = self.x + self.dir * self.arm, self.y - self.m.tall * .6
        lx, ly = px + math.cos(a) * 9, self.y - self.m.tall - 26 + math.sin(a) * 2
        self.line = [(px, py), (px + math.cos(a) * 3, (py + ly) / 2), (lx - math.cos(a) * 15, ly)]
        self.ring = lx, ly, 19, 6, math.sin(a) * .18, False
        self.paws, self.gz, self.sq = [(px, py)], (1.2, -2.0), 1 + math.sin(a) * .02

    def play(self, d):
        t, m = self.t, self.m
        self.ring = self.line = None
        self.x, self.y = self.home, self.base.y if self.base else self.y
        px, py = self.x + self.dir * self.arm, self.y - m.tall * .6
        up = self.y - m.tall - 26
        if t < .5:
            self.st, self.gz = "sit", (1.7, -2.2)
        elif t < 1.6:
            self.spin(t, 15)
        elif t < 3.2:                                   # мимо
            f, low, back = seg(t, 1.6, 2.05), seg(t, 2.05, 2.4), seg(t, 2.8, 3.2)
            lx = px + self.dir * (ease(f) * min(80, abs(self.tie[0] - px) * .8) * (1 - back) + 4 * back)
            ly = up - 18 * math.sin(f * math.pi) + low * low * (self.y - 3 - up)
            self.line = [(px, py + 6), ((px + lx) / 2, min(self.y - 2, (py + ly) / 2 + 16)), (lx - self.dir * 14 * (1 - back), ly)]
            self.ring = lx, ly, 17, 3 if low >= 1 else 6, 0, False
            self.paws, self.gz = [(px, py + 6)], (2, 1 if low > .5 else -1.6)
            if low >= 1:
                self.words = "Это разминка"
        elif t < 4.2:
            self.spin(t, 21)
        elif t < 4.6:
            f = seg(t, 4.2, 4.52)
            goal = self.hoop or (*self.tie, 19, 6)
            lx, ly = mix(px, goal[0], ease(f)), mix(up, goal[1], f) + arc(f, 26)
            self.line = [(px, py), ((px + lx) / 2, (py + ly) / 2 + 12 * (1 - f)), (lx, ly) if f < 1 else self.tie]
            self.ring = (lx, ly, mix(19, goal[2] + 7, f), mix(6, goal[3] + 2, f), 0, False) if f < 1 else self.tied()
            self.paws, self.gz = [(px, py)], (2, -2)
        elif t < 5.7:                                   # проверяет, держит ли
            tug = max(0.0, math.sin((t - 4.8) * 8)) if 4.8 < t < 5.6 else 0.0
            self.x -= self.dir * tug * 7
            self.paws = [(px - self.dir * tug * 8, py + tug * 8)]
            self.line = [self.paws[0], ((px + self.tie[0]) / 2, (py + self.tie[1]) / 2 + 14 * (1 - tug)), self.tie]
            self.ring, self.st, self.pace, self.rot, self.gz = self.tied(), "push", 0.0, -self.dir * tug * .16, (1.8, -2)
            if t > 5.1:
                self.words = "Держит"
        else:
            return self.rise(t - 5.7, d)
        return False

    def tied(self):
        if self.hoop:                                   # после броска петля затягивается по значку
            k = 1 - seg(self.t, 4.52, 4.78)
            return self.hoop[0], self.hoop[1], self.hoop[2] + 7 * k, self.hoop[3] + 2 * k, 0, True
        return self.tie[0] + self.dir * 9, self.tie[1], 15, 5, 0, True

    def rise(self, t, d):
        m, (ax, ay) = self.m, self.tie
        full = self.grip
        sx, sy = ax + math.sin(self.a) * (self.long + full), ay + math.cos(self.a) * (self.long + full)
        if t < .35:                                     # оттолкнулся и повис
            q = t / .35
            self.st, self.ring = "air", self.tied()
            self.x, self.y = mix(self.home, sx, ease(q)), mix(self.base.y, sy, ease(q)) + arc(q, 12)
            self.paws = [(self.x - 3, self.y - m.tall - 1), (self.x + 3, self.y - m.tall - 5)]
            self.line = [self.tie, self.paws[0]]
            return False
        t -= .35
        up = seg(t, .7, .7 + self.climb)
        if up < 1:
            self.w += (-900 / max(40, self.long + full) * math.sin(self.a) - self.w * .9) * d
            self.a += self.w * d
            self.long = mix(self.full, 4, up)
            pull = math.sin((t - .7) * 12) if up else 0.0
            self.st, self.rot, self.ky, self.gz = "held", -self.a, 1 + pull * .06, (0.0, -2.2)
            self.x, self.y = ax + math.sin(self.a) * (self.long + full), ay + math.cos(self.a) * (self.long + full)
            hx, hy = ax + math.sin(self.a) * (self.long + 2), ay + math.cos(self.a) * (self.long + 2)
            self.ring, self.line, self.paws = self.tied(), [(ax, ay), (hx + math.sin(self.a) * 7, hy + math.cos(self.a) * 7)], [(hx - 3, hy + 4 - pull * 4), (hx + 3, hy - 3 + pull * 4)]
            self.words = "Только не вниз…" if .2 < up < .5 else "Почти" if up > .62 else None
            return False
        t -= .7 + self.climb
        if t < .42:
            q = t / .42
            if self.once("hop", 0):
                self.start = ax + math.sin(self.a) * (self.long + full), ay + math.cos(self.a) * (self.long + full)
            self.st = "air"
            self.x, self.y = mix(self.start[0], self.top, q), mix(self.start[1], self.target.y, ease(q)) + arc(q, 26)
            return False
        t -= .42
        self.x, self.y = self.top, self.target.y
        if self.once("land", 0):
            self.puff(self.x, self.y, 8)
        self.st = "dance" if .9 < t < 2.4 else "sit"
        self.hat = ease(seg(t, .4, .7)) * (1 - ease(seg(t, 3.6, 3.9)))
        if .9 < t < 2.6:
            self.words = "Иии-ха!"
        return self.stand(self.target, "sit", 1.2) if t > 4 else False

    def points(self):
        return [(self.x, self.y), (self.home, self.base.y), (self.home + self.dir * 100, self.base.y), self.tie, (self.top, self.target.y)]


# --- можно ли здесь и сейчас -------------------------------------------------
def lasso_for(m):
    """Что поймать отсюда: выше и чуть в стороне, верёвка не идёт сквозь виджет."""
    found = []
    for to in m.stands():
        if to is m.on or to.w < 30 or to.y < m.top + m.tall + 34:
            continue
        way = 1 if to.x + to.w / 2 > m.x else -1
        side = to.x if way > 0 else to.x + to.w
        far, high = (side - m.x) * way, m.y - to.y
        if not (26 < far < 260 and m.tall + 70 < high < 430):
            continue
        a, b = (m.x, m.y - m.tall), (side - way * 8, to.y + 10)
        clear = lambda q: not any(w is not to and w.x - 16 < mix(a[0], b[0], q) < w.x + w.w + 16 and w.y - 6 < mix(a[1], b[1], q) < w.y + w.h + 40 for w in m.walls)
        if all(clear(n / 12) for n in range(13)):
            found.append(to)
    return m.rnd.choice(found) if found else None


def strong_for(m):
    found = [s for s in m.icons if s.w >= 20 and not m.lofty(s) and s.y - m.tall - s.h > m.top + 6]
    return m.rnd.choice(found) if found else None


def held(base, to):
    """Где рука с палкой: файл внизу — нагибается."""
    return .2 if to.y > base.y + 6 else .38


def beside(m, to):
    """Откуда удобно ткнуть палкой: (опора, x) или None."""
    best = None
    for s in (m.floor, *m.stands()):
        if s is to:
            continue
        a, b = s.edge
        for x in (clamp(to.x - 34, a, b), clamp(to.x + to.w + 34, a, b), clamp(to.x + to.w / 2, a, b)):
            hy = s.y - m.tall * held(s, to)
            dx, dy = x - clamp(x, to.x, to.x + to.w), hy - clamp(hy, to.y, to.y + to.h)
            far = math.hypot(dx, dy)
            inside = to.x - 14 < x < to.x + to.w + 14 and to.y < s.y and s.y - m.tall < to.y + to.h
            if inside or not 14 < far < REACH or any(w is not s and m.hits(w, x, s.y, 16, 3, m.tall) for w in m.walls):
                continue
            if best is None or abs(far - 34) < best[0]:
                best = abs(far - 34), s, x
    return best[1:] if best else None
