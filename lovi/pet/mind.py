"""Поведение персонажа: где он, на чём стоит, что делает и куда прыгнет. Без Qt, поэтому легко проверить.

Мир измеряется в единицах рисунка (рост около 45). Опоры: пол, значки стола (проходимы снизу) и виджеты (стены с боков)."""
import math
import random

from . import body, scenes, shows
from .body import clamp, ease

G = 1500
SPEED = {"lazy": (52, .6), "usual": (92, 1.0), "quick": (165, 1.7)}
HIGH_DROP = 170                 # с такой высоты уже нужен парашют
SOFT = 92                       # скорость под куполом
STROLL = {"lazy": .3, "usual": .5, "quick": .6}        # как часто после занятия на месте идёт размяться
SKY = .25                       # верхняя доля экрана, куда сам не лезет: там его теряют из виду
NEAR, REACH_UP = 240, 420       # за файлом в руке бежит только отсюда (вбок и вверх): дальше не замечает
AWAY = ("squish", "poof", "pop", "held")


class Stand:
    """Опора: значок, виджет или пол."""

    def __init__(self, kind, x, y, w, h, name="", key=None):
        self.kind, self.x, self.y, self.w, self.h, self.name, self.key = kind, x, y, w, h, name, key

    @property
    def edge(self):
        room = 24 if self.kind == "floor" else min(9, self.w / 3)
        return self.x + room, self.x + self.w - room


class Mind:
    """Свой мир у каждого экрана: left…right по ширине, floor — где кончается стол."""

    def __init__(self, hero=0, mood="usual", rnd=None):
        self.hero, self.mood, self.rnd = hero, mood, rnd or random.Random()
        self.left, self.right, self.top = 0.0, 1000.0, 0.0
        self.floor = Stand("floor", 0, 600, 1000, 50)
        self.icons, self.walls = [], []
        self.x, self.y, self.vx, self.vy = 500.0, 600.0, 0.0, 0.0
        self.on, self.st, self.t, self.dir = self.floor, "idle", .4, 1
        self.ph, self.sq, self.sv, self.blink = 0.0, 1.0, 0.0, 2.0
        self.goal, self.look, self.wall, self.tx = None, None, None, 0.0
        self.flip, self.spin, self.fly, self.dur, self.par, self.open, self.may = 0.0, 0, 0.0, 1.0, 0.0, False, False
        self.mouse, self.rush, self.puffs, self.rested = None, 0.0, [], False
        self.age = 0.0                          # сколько уже занят этим делом
        self.belly, self.slip, self.rise = False, 0.0, False    # собрался ехать на пузе; насколько уже лёг; встаёт
        # сценки: что играет, куда идёт ради неё, рост и полуширина героя, где человек тащит файл
        self.scene, self.errand, self.words, self.tall, self.half = None, None, None, 42.0, 17.0
        self.let = False                 # стряхнули: этот файл ему не отдадут, пока его не отпустят
        self.drag, self.miss, self.fun, self.ask, self.facts = None, 0.0, 25.0, None, {}
        self.deck, self.mouse = [], None                # какие номера ещё не показывал в этом круге

    # --- мир ---
    def world(self, left, top, right, floor, icons, walls):
        """Стол поменялся: виджет передвинули, папку убрали."""
        self.left, self.top, self.right = left, top, right
        self.floor = Stand("floor", left, floor, right - left, 50)
        self.icons, self.walls = icons, walls
        if self.scene is not None and not self.scene.moved(self.same):
            self.scene.drop()
        if self.on is not None:
            was = self.on
            self.on = self.floor if was.kind == "floor" else next((s for s in (*icons, *walls) if s.key == was.key), None)
            if self.on is not None and was.kind != "floor":
                self.x += self.on.x - was.x             # опору тащат: едем на ней
            if self.on is None and self.st not in AWAY:
                self.fall()
        if self.wall is not None:
            self.wall = next((s for s in walls if s.key == self.wall.key), None)
        if isinstance(self.look, Stand):
            self.look = next((s for s in (*icons, *walls) if s.key == self.look.key), None)

    def same(self, was):
        """Та же опора после перемен на столе."""
        return self.floor if was.kind == "floor" else next((s for s in self.stands() if s.key == was.key), None)

    def lofty(self, s):
        """Опора у самого верха экрана: на неё не прыгаем и не садимся."""
        return s.kind != "floor" and s.y < self.top + (self.floor.y - self.top) * SKY

    def stands(self):
        """Куда можно встать. Высокие виджеты остаются преградой, но залезть на них нельзя."""
        return [s for s in (*self.icons, *self.walls) if not self.lofty(s)]

    def close(self, x, y):
        """Файл в руке рядом: за дальним через весь экран не несёмся."""
        return abs(x - self.x) <= NEAR and self.y - y <= REACH_UP

    def under(self):
        """Ближайшая опора под ногами."""
        return min((s.y for s in self.stands() if s.y > self.y + 2 and s.x - 4 < self.x < s.x + s.w + 4), default=self.floor.y)

    def hits(self, wall, x, y, room=14, low=12, tall=30):
        return wall.x - room < x < wall.x + wall.w + room and wall.y + low < y and y - tall < wall.y + wall.h

    def between(self, a, b):
        return self.rnd.uniform(a, b) if b > a else (a + b) / 2

    def go(self, st, t):
        self.st, self.t, self.age = st, t, 0.0

    def fall(self):
        self.on, self.vx, self.vy, self.may = None, 0.0, 0.0, False
        self.go("air", 9)

    # --- прыжок ---
    def plan(self, to, tx):
        """Дуга с запасом над обеими точками; None, если далеко или на пути стена."""
        peak = min(self.y, to.y) - self.between(34, 60)
        if self.y - peak > 380 or abs(tx - self.x) > 430 or peak < self.top + 34:
            return None
        vy = -math.sqrt(2 * G * (self.y - peak))
        time = -vy / G + math.sqrt(2 * (to.y - peak) / G)
        vx, t = (tx - self.x) / time, .04
        while t < time - .03:
            x, y = self.x + vx * t, self.y + vy * t + G * t * t / 2
            if any((w is not to or y > w.y + 6) and self.hits(w, x, y, 15, 3, 34) for w in self.walls):
                return None
            t += .03
        return vx, vy, to, tx

    def leap(self, plan):
        self.goal, self.look = plan, None
        self.dir = 1 if plan[0] > 0 else -1 if plan[0] < 0 else self.dir
        self.go("crouch", .2)

    def take_off(self):
        vx, vy, to, tx = self.plan(self.goal[2], self.goal[3]) or self.goal
        self.vx, self.vy, self.sv, self.fly = vx, vy, 5.0, 0.0
        self.may = to.y - self.y > HIGH_DROP            # сам решил спрыгнуть с высоты
        self.dur = -vy / G + math.sqrt(2 * max(1.0, to.y - (self.y - vy * vy / 2 / G)) / G)
        self.spin = (2 if self.dur > .85 and self.rnd.random() < .4 else 1) if self.dur > .5 and self.rnd.random() < .42 else 0
        self.on = None
        self.go("air", 9)

    # --- что делать дальше ---
    def think(self):
        quick, r, here = SPEED[self.mood][1], self.rnd.random(), self.on
        if self.lofty(here):                            # опору унесли наверх вместе с ним: спуститься
            self.fall()
            self.may = True
            return
        others = [s for s in self.stands() if s is not here]
        if self.errand and self.run() or self.fun <= 0 and self.errand is None and self.rnd.random() < .4 and self.trick():
            return
        rested, self.rested, self.belly = self.rested, False, False
        if rested and self.rnd.random() < STROLL[self.mood] and (self.down() or self.stroll()):
            return
        if r < (.18 if here is self.floor else .34):    # на полу больше гуляет, чем скачет
            options = [*others, self.floor] if here is not self.floor else others
            self.rnd.shuffle(options)
            for to in options:
                a, b = to.edge
                found = self.plan(to, clamp(self.x + self.between(-200, 200), a, b) if to is self.floor else self.between(a, b))
                if found:
                    return self.leap(found)
        if r < .66 and self.stroll():
            return
        self.rested = True                              # дальше занятия на месте: после них потянет пройтись
        if r < .76 and others:
            self.look = self.rnd.choice(others)
            self.dir = 1 if self.look.x + self.look.w / 2 > self.x else -1
            return self.go("sit", self.between(1.2, 2.6) / quick)
        if r < .91:
            n, data = self.rnd.randrange(5), body.HEROES[self.hero].data or {}
            return self.go(f"own{n}", data["acts"][n]["loop"] if data.get("story") else self.between(3, 4.4))
        if r < .935:
            return self.go("dance", self.between(2.5, 4))
        if r < .96 or self.mood == "quick":
            return self.go("ball", self.between(3, 5))
        self.go("sleep", self.between(4, 8) if self.mood == "usual" else self.between(8, 16))

    # --- сценки ---
    def trick(self, kind=""):
        """Показать фокус или номер, для которого здесь и сейчас есть место. True, если нашлось что."""
        if self.on is None or self.scene is not None:
            return False
        if not self.deck:                               # новый круг: пока не покажет всё, что может, не повторяется
            self.deck = self.rnd.sample(("lasso", "strong", *shows.KINDS), 2 + len(shows.KINDS))
        for way in [kind] if kind else list(self.deck):
            if not self.stage(way):
                continue
            if way in self.deck:
                self.deck.remove(way)
            self.fun = self.between(45, 110) / SPEED[self.mood][1]
            return self.run() if self.errand and self.errand[0] in ("strong", "magic") else True
        if not kind:
            self.deck = []
        return False

    def stage(self, way):
        """Приготовить один номер: сценку сразу или поход к значку."""
        if way == "lasso" or way == "strong":
            to = scenes.lasso_for(self) if way == "lasso" else scenes.strong_for(self)
        elif way == "magic":
            to = shows.magic_target(self)
            if to is None:
                return shows.start(self, way)           # значков рядом нет: фокус со своим листком
        else:
            return shows.start(self, way)
        if to is None:
            return False
        if way == "lasso":
            self.scene = scenes.Lasso(self, to)
        else:
            self.facts.pop(to.key, None)
            if self.ask:
                self.ask(to)
            self.errand = [way, to, 8]
        return True

    def notice(self, new):
        """На столе появился файл. Под самый верх за ним не лезем."""
        if self.lofty(new):
            return
        if self.on is None or self.scene is not None:
            self.errand = ["new", new, 10]
        else:
            self.scene = scenes.Startle(self, new)

    def run(self):
        """Дойти до места сценки и начать её. False — не вышло, живём дальше."""
        kind, was, left = self.errand
        to = self.same(was)
        if to is None or left <= 0:
            self.errand = None
            return False
        spot = (kind in ("new", "magic") and scenes.beside(self, to)) or (to, clamp(to.x + to.w / 2, *to.edge))
        if self.on is spot[0] and abs(self.x - spot[1]) < 9:
            self.errand = None
            if kind == "magic":
                self.scene = shows.Magic(self, to, self.facts.pop(to.key, None))
            elif kind == "strong":
                self.scene = scenes.Strong(self, to, self.facts.pop(to.key, None))
            else:
                self.scene = scenes.Poke(self, to, spot[0] is not to)
            return True
        self.errand = [kind, to, left - 1]
        return self.reach(*spot)

    def reach(self, to, tx):
        """Шаг к цели: пешком, прыжком или прыжком через соседнюю опору."""
        a, b = self.on.edge
        if self.on is to:
            self.tx, self.dir = tx, 1 if tx > self.x else -1
            self.go("walk", 9)
            return True
        found = next((f for f in (self.plan(to, tx) for _ in range(5)) if f), None)
        if found is None:
            far = lambda x, y: math.hypot(x - tx, y - to.y)
            ways = [f for s in (self.floor, *self.stands()) if s is not self.on for _ in range(3) if (f := self.plan(s, self.between(*s.edge)))]
            found = min(ways, key=lambda f: far(f[3], f[2].y), default=None)
            if found is None or far(found[3], found[2].y) > far(self.x, self.y) - 20:
                aim = clamp(tx + self.between(-120, 120), a, b)
                if abs(aim - self.x) > 20:
                    self.tx, self.dir = aim, 1 if aim > self.x else -1
                    self.go("walk", 9)
                    return True
        if found is None:
            return False
        self.leap(found)
        return True

    def down(self):
        """На значке не разгуляешься: чаще спрыгнуть на пол и пройтись там."""
        if self.on is self.floor or self.on.w > 200 or self.rnd.random() < .25:
            return False
        for _ in range(3):
            found = self.plan(self.floor, clamp(self.x + self.between(-200, 200), *self.floor.edge))
            if found:
                self.leap(found)
                return True
        return False

    def stroll(self):
        """Пройтись пешком. По полу — далеко, чаще туда, где просторнее; на значке — до края."""
        here = self.on
        a, b = here.edge
        if here is self.floor:
            right = self.rnd.random() < clamp((b - self.x) / max(1.0, b - a), .15, .85)
            self.tx = clamp(self.x + self.between(150, 460) * (1 if right else -1), a, b)
        else:
            self.tx = self.between(a, b)
        if abs(self.tx - self.x) <= 14:
            return False
        self.dir = 1 if self.tx > self.x else -1
        self.belly = abs(self.tx - self.x) > 130 and self.slick() and self.rnd.random() < .7
        self.go("walk", 12)
        return True

    def slick(self):
        """Умеет ли герой кататься на пузе."""
        return bool((body.HEROES[self.hero].data or {}).get("slide"))

    def glide(self, d, pace):
        """Плюхнулся, едет, у цели тормозит и встаёт. Врезался в виджет — отскочил и смотрит на него."""
        if self.rise:
            self.slip -= d / .26
            if self.slip <= 0:
                self.slip, self.sq, self.sv = 0.0, .84, 3.0
                self.go("gaze" if self.wall else "idle", .7)
            return
        was, self.slip = self.slip, min(1.0, self.slip + d / .3)
        if was < .5 <= self.slip:
            self.sq = .8
            for _ in range(6):
                self.puffs.append([self.x + self.dir * 20, self.y - 2, self.dir * self.between(20, 90), self.between(-70, -20), 0.0, self.between(2, 5)])
        left = (self.tx - self.x) * self.dir
        self.x += self.dir * min(pace * 3.3, 34 + max(0.0, left) * 2.6) * d
        for w in self.walls:
            if w is not self.on and w.y + 8 < self.y and self.y - 22 < w.y + w.h and w.x < self.x + self.dir * 30 < w.x + w.w:
                self.x, self.wall, self.look = w.x - 30 if self.dir > 0 else w.x + w.w + 30, w, "up"
                self.sq, self.rise = .62, True
                return
        self.rise = left <= 3 or self.t < 0

    # --- зажали ---
    def squeeze(self):
        """Сплющился, хлопнул и вылез там, где свободно."""
        if self.st in AWAY:
            return
        if not math.isfinite(self.x + self.y):
            self.x, self.y = (self.left + self.right) / 2, self.floor.y
        self.x, self.y = clamp(self.x, self.left + 16, self.right - 16), clamp(self.y, self.top + 40, self.floor.y)
        self.on = self.goal = self.look = None
        self.vx = self.vy = 0.0
        self.go("squish", .55)

    def puff(self):
        for i in range(14):
            q, v = i / 14 * math.tau, self.between(60, 150)
            self.puffs.append([self.x, self.y - 16, math.cos(q) * v, math.sin(q) * v - 20, 0.0, self.between(4, 10)])

    def arrive(self):
        free = lambda x, y: not any(self.hits(w, x, y, 22, 3, 44) for w in self.walls)
        found = []
        for to in (*self.stands(), self.floor):
            for _ in range(4):
                x = self.between(*to.edge)
                if to.y > self.top + 70 and free(x, to.y):
                    found.append((to, x))
        far = [f for f in found if math.hypot(f[1] - self.x, f[0].y - self.y) > 220]
        to, x = self.rnd.choice(far or found or [(self.floor, (self.left + self.right) / 2)])
        near = min(self.walls, key=lambda w: math.hypot(w.x + w.w / 2 - self.x, w.y + w.h / 2 - self.y), default=None)
        self.x, self.y, self.on, self.sq, self.sv, self.look = x, to.y, to, .5, 9.0, near       # и косится на обидчика
        if near:
            self.dir = 1 if near.x + near.w / 2 > x else -1
        self.puff()
        self.go("pop", .35)

    def land(self, to):
        hit = self.vy
        a, b = to.edge
        self.x, self.y, self.vx, self.vy, self.on, self.goal = clamp(self.x, a, b), to.y, 0.0, 0.0, to, None
        self.spin, self.flip, self.open, self.may = 0, 0.0, False, False
        self.sv = -min(9.0, hit / 85)
        self.go("idle", self.between(.15, .6) / SPEED[self.mood][1])

    # --- мышь ---
    def grab(self):
        self.on = self.goal = self.look = self.scene = self.errand = self.words = None
        self.go("held", 9)

    def throw(self, vx, vy):
        self.vx, self.vy, self.fly = clamp(vx, -700, 700), clamp(vy, -800, 500), 0.0
        self.may = self.under() - self.y > HIGH_DROP    # отпустили высоко над столом
        self.go("air", 9)

    def nap(self, seconds=30):
        if self.on is not None:
            self.go("sleep", seconds)

    # --- шаг ---
    def step(self, d):
        self.t -= d
        self.age += d
        self.blink -= d
        if self.blink < -.13:
            self.blink = self.between(1.5, 4.5)
        self.par += ((1.0 if self.open else 0.0) - self.par) * min(1, d * (9 if self.open else 6))
        if self.par < .02:
            self.par = 0.0
        if self.st != "slide":
            self.slip, self.rise = 0.0, False
        if self.st not in ("air", "crouch"):
            self.open, self.spin, self.flip, self.may = False, 0, 0.0, False
        self.sv += (1 - self.sq) * 260 * d - self.sv * 13 * d
        self.sq = clamp(self.sq + self.sv * d, .55, 1.35)
        self.rush *= .9
        for one in self.puffs:
            one[0] += one[2] * d
            one[1] += one[3] * d
            one[2] *= 1 - 3 * d
            one[3] *= 1 - 3 * d
            one[4] += d
        self.puffs = [one for one in self.puffs if one[4] < .6]
        self.fun -= d
        self.miss -= d
        if self.words:
            self.words[1] -= d
            if self.words[1] <= 0:
                self.words = None
        if self.drag is None:
            self.let = False
        if (self.scene is None and self.drag and not self.let and self.miss <= 0 and self.on is not None and self.st not in AWAY
                and self.close(*self.drag)):
            self.errand, self.scene = None, scenes.Hang(self)
        if self.scene is not None:
            now = self.scene
            if now.step(d) and self.scene is now:
                self.scene = None
            if self.scene is not None:
                self.x, self.y, self.dir, self.st = now.x, now.y, now.dir, "scene"
            return
        if self.st == "held":
            return
        if self.st == "squish":
            if self.t < 0:
                self.puff()
                self.go("poof", .42)
            return
        if self.st == "poof":
            if self.t < 0:
                self.arrive()
            return
        if self.st == "pop":
            if self.t < 0:
                self.go("sit", 1.7)
            return
        if (self.y > self.floor.y + 1 and self.on is None or not math.isfinite(self.x + self.y) or not self.left + 10 <= self.x <= self.right - 10
                or any(w is not self.on and w is not self.wall and self.hits(w, self.x, self.y, -7, 12, 24) for w in self.walls)):
            return self.squeeze()
        if self.on is not None and self.stirred(d):
            return
        self.act(d)

    def stirred(self, d):
        """Опора и мышь рядом: True, если занятие сменилось."""
        self.y = self.on.y
        a, b = self.on.edge
        if not a - 9 <= self.x <= b + 9:
            self.fall()
            return True
        if self.mouse is None:
            return False
        mx, my = self.mouse
        near = math.hypot(mx - self.x, my - self.y + 20)
        if near < 150 and self.rush > 26:               # испугался резкого движения
            self.vy, self.vx = -430.0, 110.0 if self.x > mx else -110.0
            self.dir, self.on, self.may = 1 if mx > self.x else -1, None, False
            self.go("air", 9)
            return True
        if near < 130 and self.st in ("idle", "walk", "sit") and self.look != "mouse" and self.rnd.random() < d * 2.5:
            self.look, self.dir = "mouse", 1 if mx > self.x else -1
            self.go("sit", self.between(1.2, 2.2))
            return True
        return False

    def act(self, d):
        pace, quick = SPEED[self.mood]
        if self.st == "walk":
            self.x += self.dir * pace * d
            self.ph += pace * d / 15
            for w in self.walls:
                if w is not self.on and w.y + 8 < self.y and self.y - 30 < w.y + w.h and w.x < self.x + self.dir * 17 < w.x + w.w:
                    self.x, self.wall = clamp(w.x - 17 if self.dir > 0 else w.x + w.w + 17, self.left + 12, self.right - 12), w     # не за край экрана
                    return self.go("push", self.between(1, 1.8))
            if self.belly and self.t < 12 - 46 / pace:              # короткий разбег, и на пузо
                self.belly = False
                return self.go("slide", 6)
            if (self.tx - self.x) * self.dir <= 0 or self.t < 0:
                self.go("idle", self.between(.2, .8) / quick)
        elif self.st == "slide":
            self.glide(d, pace)
        elif self.st == "push":
            self.ph += d * 7
            if self.t < 0:
                self.look = "up"
                self.go("gaze", .7)
        elif self.st == "gaze":
            if self.t < 0:
                w, self.wall, self.look = self.wall, None, None
                found = w and not self.lofty(w) and self.plan(w, w.x + 22 if self.dir > 0 else w.x + w.w - 22)
                if found:
                    return self.leap(found)
                self.dir *= -1                          # высоко: передумал и пошёл обратно
                self.tx = clamp(self.x + self.dir * self.between(90, 260), *self.on.edge)
                self.go("walk", 6)
        elif self.st == "crouch":
            self.sq += (.68 - self.sq) * min(1, d * 16)
            if self.t < 0:
                self.take_off()
        elif self.st == "air":
            self.soar(d)
        elif self.t < 0:
            self.look = None
            self.think()

    def soar(self, d):
        was = self.y
        self.vy += G * d
        self.fly += d
        self.ph += d * 5
        if self.spin:
            v = clamp(self.fly / min(self.dur * .86, .8), 0, 1)
            self.flip = ease(v) * math.tau * self.spin
            if v >= 1:
                self.spin, self.flip = 0, 0.0
        if self.may and not self.open and not self.spin and self.vy > 330 and self.under() - self.y > HIGH_DROP:
            self.open, self.sv = True, 4.0
        if self.open:
            self.vy += (SOFT - self.vy) * min(1, d * 7)
            want = clamp((self.goal[3] - self.x) / max(.3, (self.goal[2].y - self.y) / SOFT), -70, 70) if self.goal else 0
            self.vx += (want + math.sin(self.fly * 2.2) * 26 - self.vx) * min(1, d * 3)
            if self.under() - self.y < 4:
                self.open = False
        self.x += self.vx * d
        self.y += self.vy * d
        if not self.left + 18 <= self.x <= self.right - 18:
            self.x = clamp(self.x, self.left + 18, self.right - 18)
            self.vx *= -.5
        for w in self.walls:
            if self.hits(w, self.x, self.y) and was > w.y + 4 and not (self.goal and self.goal[2] is w):
                self.x = w.x - 15 if self.x < w.x + w.w / 2 else w.x + w.w + 15
                self.vx *= -.45
        if self.y >= self.floor.y:
            return self.land(self.floor)
        if self.vy > 0:
            for s in self.stands():
                if was <= s.y + 3 and self.y >= s.y and s.x - 4 < self.x < s.x + s.w + 4:
                    return self.land(s)

    # --- для рисунка ---
    def gaze(self):
        """Куда смотрят глаза: в координатах персонажа, вперёд — плюс."""
        if self.look == "mouse" and self.mouse:
            x, y = self.mouse
        elif self.look == "up":
            x, y = self.x + self.dir * 60, self.y - 160
        elif isinstance(self.look, Stand):
            x, y = self.look.x + self.look.w / 2, self.look.y + self.look.h / 2
        else:
            x, y = self.x + self.dir * 200, self.y - 20
        a, b = x - self.x, y - self.y + 20
        far = math.hypot(a, b) or 1
        return a / far * 2.2 * self.dir, b / far * 2.2

    def pose(self, x=0.0, y=0.0):
        s = self.scene
        if s is not None:
            return body.Hero(st=s.st, t=1.0, sq=s.sq, dir=s.dir, ph=s.ph, blink=self.blink, vx=0.0, look=True, gz=s.gz, flip=0.0, par=0.0, x=x, y=y)
        return body.Hero(st=self.st, t=max(0.0, self.t), sq=self.sq, dir=self.dir, ph=self.ph, blink=self.blink, vx=self.vx, look=bool(self.look), gz=self.gaze(),
                         flip=self.flip, par=self.par, slip=self.slip, age=self.age, x=x, y=y)
