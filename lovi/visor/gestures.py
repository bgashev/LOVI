"""Из 21 точки руки в действия мыши. Без Qt и без системы: всё проверяется на числах.

Позы: point (указательный), snipe (указательный и большой в сторону), two (два пальца), open (ладонь),
fist (кулак), pinch (большой с указательным), rpinch (большой со средним)."""
import math

import numpy as np

PINCH_ON, PINCH_OFF, NEAR = .30, .45, .55     # расстояние пальцев в долях ладони
HOLD = 1.0                                    # сколько держать ладонь или кулак
CALM_WITHIN, CALM_SPAN = .045, .25            # щипок начинается только у спокойной руки: не дальше этого за столько секунд
AFTER_SCROLL = .4                             # после прокрутки пальцы складываются, и это не клик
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
        out.append(span(world[4], world[tip]) / size if reach > 1.2 else 9.0)
    return out


def meant_right(world):
    """Правый щипок сделан нарочно: указательный открыт и хотя бы один из двух последних пальцев тоже.
    У руки, что просто указывает или листает, большой сам лежит на поджатом среднем: это не клик."""
    return straight(world, FINGERS[0]) and (straight(world, FINGERS[2]) or straight(world, FINGERS[3]))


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
    if up == [False, False, False, True] and span(world[4], world[5]) / palm_size(world) > .75:
        return "call"                    # большой и мизинец в стороны: «позвони мне»
    return "other"


MINE_NEAR, MINE_CLEAR = .24, .07      # твоя поза: ближе этого и заметно ближе остальных твоих


def learned(world, mine):
    """Поза по образцам твоей руки («Подстроить под руку») или "", если образцы не говорят ясно."""
    from . import custom
    now = custom.shape(world)
    far = sorted((custom.apart(now, custom.stored(one)), name) for name, one in mine.items())
    if not far or far[0][0] > MINE_NEAR or len(far) > 1 and far[1][0] - far[0][0] < MINE_CLEAR:
        return ""
    return far[0][1]


POINTED, SIGN_WITHIN, SIGN_AFTER = .85, .035, .3     # нарочный жест у лица: прямые пальцы, рука замерла


def shown(world):
    """Жест, который ни с чесанием, ни с поправлением очков не спутать: пальцы прямые как стрела."""
    shape = pose(world)
    fingers = {"point": (0,), "snipe": (0,), "two": (0, 1), "open": (0, 1, 2, 3)}.get(shape)
    if not fingers:
        return ""
    for i in fingers:
        mcp, pip, tip = FINGERS[i]
        if bend(world[mcp], world[pip], world[tip]) < POINTED:
            return ""
    return shape


class Euro:
    """Фильтр One Euro: гасит дрожь на медленных движениях и не отстаёт на быстрых."""

    def __init__(self, beta=14.0):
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
        self.speed += self._share(1.5, dt) * (speed - self.speed)
        self.value = self.value + self._share(cut + self.beta * self.speed, dt) * (value - self.value)
        return self.value.copy()


PAD = (.6, .5)      # тачпад: мера движения в долях кадра; рамка на скорость не влияет
# ускорение по скорости руки, как у тачпадов (libinput, «повышенная точность указателя» в Windows):
CREEP, CRUISE, FLICK = .10, .70, 2.2     # скорость руки в мерах PAD за секунду
FINE, FAR = .16, 2.2                     # во сколько раз тише на самом медленном ходу и дальше на взмахе
HUSH = .8           # сколько неподвижно держать палец у губ
CALL = .6           # сколько держать «позвони», чтобы началась или кончилась диктовка
GRACE = .45         # с зажатой кнопкой пропажу руки терпим дольше: перетаскивание не должно срываться
LEAP = .14          # скачок точки за кадр (в долях кадра): это не рука двигалась, а сеть промахнулась
BACK, SHIFT = .16, 34        # щипок: курсор возвращаем туда, где был столько секунд назад, если уехал не дальше
DOUBLE, SPOT = .55, 40       # второй щипок так скоро и так близко бьёт в ту же точку: двойной клик


def pinch_level(values):
    """Личный порог щипка по замерам сомкнутых пальцев. None — пальцы не сомкнуты или замеров мало."""
    if len(values) < 12:
        return None
    closed = float(np.median(values))
    return None if closed > .5 else round(min(max(closed + .16, .24), .44), 3)
DRIVING = ("move", "snipe", "scroll", "drag", "click")   # в этих состояниях человек уже ведёт мышь
STEP_AWAY, SETTLED = .03, .8      # сдвиг (в долях кадра), считающийся движением, и пауза, после которой рука «встала»
STIR = .014         # сдвинулся сильнее (в долях кадра) — это не «тсс», а возня у лица
def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def pace_gain(speed):
    """Ведёшь еле-еле — курсор ползёт по точке (целиться удобно), обычным ходом — как есть, взмах — летит."""
    if speed <= CRUISE:
        return FINE + (1 - FINE) * ease((speed - CREEP) / (CRUISE - CREEP))
    return 1 + (FAR - 1) * ease((speed - CRUISE) / (FLICK - CRUISE))


def speed_gain(speed, pace):
    """Ползунок «Скорость». Верхняя половина добавляет ход только уверенным движениям (на максимуме ×2,25):
    прицельные остаются такими же точными, как были."""
    boost = 5.0 * max(speed - .5, 0.0) ** 2
    return (.6 + 1.4 * speed) * pace_gain(pace) * (1 + boost * ease((pace - CREEP) / (CRUISE - CREEP)))


def leap(dt):
    """Какой сдвиг за один разбор ещё похож на руку. Кадров мало — рука успевает уехать дальше."""
    return min(max(LEAP, 3.5 * dt), .4)


DEFAULTS = {"mode": "pad", "smooth": .55, "speed": .45, "freeze": True, "snipe": True, "nap": True, "shush": True, "magnet": True, "pinch": PINCH_ON}


def thumb(world):
    """"up" или "down", если остальные пальцы сжаты, а большой смотрит вверх или вниз; иначе ""."""
    if any(straight(world, finger) for finger in FINGERS):
        return ""
    palm = span(world[0], world[9])
    tip = world[4] - world[2]
    if span(world[4], world[5]) < .6 * palm or abs(float(tip[1])) < 1.4 * abs(float(tip[0])):
        return ""
    return "up" if tip[1] < 0 else "down"


class Remote:
    """Режим «Пульт»: плеер и YouTube. Ладонь — пауза, палец вверх или вниз — оценка, взмах — перемотка
    или следующее видео, щипок с поворотом кисти — громкость."""
    HELD = .6                # сколько держать ладонь или палец
    SWIPE, SPAN = .17, .3    # взмах: такой путь (в долях высоты кадра) за столько секунд
    CALM, TURN = .75, 8.0    # пауза после взмаха; градусов поворота на шаг громкости

    def __init__(self):
        self.path, self.quiet, self.back = [], 0.0, ("", 0.0)
        self.since, self.what, self.done = 0.0, "", False
        self.knob, self.turned, self.frames = None, 0.0, 0
        self.turned_at = 0.0         # когда ручку громкости в последний раз крутили

    def hold(self, what, now):
        """Держат одно и то же: True один раз, когда продержали достаточно."""
        if what != self.what:
            self.what, self.since, self.done = what, now if what else 0.0, False
        if not what or self.done or now - self.since < self.HELD:
            return False
        self.done = True
        return True

    def swipe(self, spot, now):
        """"left", "right", "up", "down" или ""."""
        self.path = [(t, p) for t, p in self.path if now - t <= self.SPAN] + [(now, spot)]
        if now < self.quiet:
            return ""
        d = spot - self.path[0][1]
        dx, dy = float(d[0]), float(d[1])
        if max(abs(dx), abs(dy)) < self.SWIPE or max(abs(dx), abs(dy)) < 1.7 * min(abs(dx), abs(dy)):
            return ""
        way = ("right" if dx > 0 else "left") if abs(dx) > abs(dy) else ("down" if dy > 0 else "up")
        self.path, self.quiet = [], now + self.CALM
        opposite = {"left": "right", "right": "left", "up": "down", "down": "up"}
        if way == opposite.get(self.back[0]) and now < self.back[1]:
            return ""            # рука возвращается на место: это не новый взмах
        self.back = (way, now + 1.3)
        return way

    def volume(self, angle):
        """Шаги громкости за поворот: плюс по часовой."""
        if self.knob is None:
            self.knob, self.turned = angle, 0.0
            return 0
        self.turned += (angle - self.knob + 180) % 360 - 180
        self.knob = angle
        steps = int(self.turned / self.TURN)
        self.turned -= steps * self.TURN
        return steps


SEEK = {"left": ("key", "left"), "right": ("key", "right"), "up": ("key", "down"), "down": ("key", "up")}


def upright(points, aspect=16 / 9):
    """Кисть смотрит вверх, а не лежит боком или вниз, как на животе или коленях. Если рука направлена
    в камеру, наклона не видно: считаем, что всё в порядке."""
    across, along = points[17] - points[5], points[9] - points[0]
    dx, dy = float(along[0]) * aspect, float(along[1])
    if math.hypot(dx, dy) < .6 * math.hypot(float(across[0]) * aspect, float(across[1])):
        return True
    return dy < 0 and abs(dx) < 2.2 * abs(dy)        # до 65° от вертикали


class Duo:
    """Две руки в кадре: командует та, что показывает жест. Рука с телефоном, на колене или просто в кадре
    не мешает. Уже начатый жест не перебивается."""
    PATIENCE, STALE, COOL = .12, 1.2, .5     # сколько ждать нового жеста; поза дольше — уже не команда; пауза после смены

    def __init__(self):
        self.trail, self.kind, self.began = [[], []], ["", ""], [0.0, 0.0]
        self.want, self.rest = 0.0, 0.0

    def read(self, side, hand, brain, now, aspect):
        """Насколько рука сейчас похожа на командующую."""
        points, world = hand
        palm = points[[0, 5, 9, 17]].mean(0) * (aspect, 1)
        self.trail[side] = [(t, p) for t, p in self.trail[side] if now - t <= .4] + [(now, palm)]
        moving = float(max(abs(palm - self.trail[side][0][1]))) > .05
        kind, level = brain.reads(points, world, aspect)
        if kind != self.kind[side]:
            self.kind[side], self.began[side] = kind, now
        if kind and not moving and now - self.began[side] > self.STALE:     # так просто держат
            level = 1 if kind in ("point", "snipe", "two") else 0
        return level + (.5 if moving else 0)

    def choose(self, main, other, brain, now, aspect=16 / 9):
        """True — пора передать управление второй руке."""
        mine, theirs = self.read(0, main, brain, now, aspect), self.read(1, other, brain, now, aspect)
        if theirs <= mine or now < self.rest or brain.busy(now) or brain.held and mine > 0:
            self.want = 0.0
            return False
        self.want = self.want or now
        if now - self.want < self.PATIENCE:
            return False
        for kept in (self.trail, self.kind, self.began):
            kept.reverse()
        self.want, self.rest = 0.0, now + self.COOL
        return True


class Brain:
    """Состояния: спит, работает. update() получает руку и отдаёт список действий."""

    def __init__(self, settings=None, screen=(0, 0, 1920, 1080)):
        self.settings = {**DEFAULTS, **(settings or {})}
        self.screen = screen
        self.euro = Euro()
        self.awake = False
        self.hush = False          # калибровка: руку видим, мышь не трогаем
        self.grip = 1.0            # притяжение к кнопке под курсором (magnet.py)
        self.reset()

    def reset(self):
        self.held = False           # левая кнопка зажата щипком
        self.right = False          # правый щипок уже отработал
        self.pinch_frames = [0, 0]
        self.still = None           # точка руки в миг щипка: до сдвига курсор стоит
        self.last = None            # прошлая точка руки для режима «тачпад»
        self.pace = 0.0             # сглаженная скорость руки
        self.paired = -1e9          # когда в последний раз видели свой жест двумя руками
        self.base = None            # начало прокрутки или снайпера
        self.pose, self.state = "none", "sleep"
        self.since, self.long = 0.0, HOLD      # с какого мига держится ладонь или кулак и сколько нужно
        self.progress = 0.0         # 0..1 кольцо удержания
        self.seen = 0.0
        self.wait_open = False      # после кулака ладонь должна сначала убраться
        self.shushed = False        # «тсс» уже сработал, ждём, пока палец уйдёт от губ
        self.quiet_at = None        # где был кончик пальца, когда начали считать «тсс»
        self.remote = Remote()
        self.mark, self.stirred = None, 0.0    # где рука была, когда в последний раз заметно двигалась, и когда
        self.zoom, self.rearm = None, False      # расстояние между щипками; ждём, пока разожмут
        self.other_since = 0.0      # когда щипнула вторая рука
        self.recent, self.scrolled = [], -1e9      # путь ладони за миг и когда в последний раз листали
        self.shapes = []            # «Пульт»: годилась ли поза для взмаха в последние мгновения
        self.faced_till = 0.0       # до этого мига рука считается у лица, даже если на кадр отошла
        self.sure, self.sign = False, None      # у лица показали жест нарочно; (когда замерли, где)
        self.made, self.fired = "", ""           # свой жест: какой держат и какой уже сработал
        self.open_frames, self.trail = 0, []     # кадры с разжатыми пальцами при зажатой кнопке; где был курсор
        self.tapped = (-1e9, (0, 0))             # когда и где щипнули в прошлый раз
        self.called = False                      # «позвони» уже сработал, ждём, пока руку сменят
        self.euro.reset()

    @property
    def on_(self):
        return self.settings.get("pinch", PINCH_ON)

    @property
    def off(self):
        return self.on_ + PINCH_OFF - PINCH_ON

    @property
    def close(self):
        return self.on_ + NEAR - PINCH_ON

    def _press(self, cursor, now):
        """Сомкнутые пальцы чуть уводят руку: курсор возвращаем, откуда начали щипать."""
        aim = next((p for t, p in reversed(self.trail) if now - t >= BACK), self.trail[0][1] if self.trail else cursor)
        when, last = self.tapped
        if now - when < DOUBLE and math.dist(last, cursor) < SPOT:
            aim = last
        elif math.dist(aim, cursor) > SHIFT:
            aim = cursor
        self.tapped = (now, aim)
        return [("snap", *aim)] if math.dist(aim, cursor) >= 1 else []

    def pose_of(self, world):
        """Сначала сеть, обученная на твоей руке, потом твои образцы, потом общие правила."""
        model = self.settings.get("model") if self.settings.get("smart", True) else None
        seen = model.guess(world) if model else ""
        if seen == "pinch" or model and pose(world) == "call":     # щипок и «позвони» считаются по своим правилам
            seen = ""
        if seen == "idle":                    # расслабленная рука: не команда, как бы ни легли пальцы
            return "other"
        if seen:
            return "snipe" if seen == "point" and pose(world) == "snipe" else seen
        mine = self.settings.get("mine")
        return mine and learned(world, mine) or pose(world)

    def reads(self, points, world, aspect=16 / 9):
        """(что показывает рука, насколько это похоже на команду): чтобы из двух рук выбрать говорящую."""
        from . import custom
        media = self.settings["mode"] == "media"
        liked = thumb(world) if media else ""
        if liked:
            return liked, 3
        if not upright(points, aspect):
            return "", 0
        shape, near = self.pose_of(world), pinches(world)
        if not self.awake:
            return (shape, 3) if shape == "open" else ("", 0)
        kept = self.mine_now()
        found = custom.closest(world, kept) if kept and min(near) > self.on_ else None
        if found is not None:
            return found["id"], 3
        if shape != "fist" and (near[0] if media else min(near)) < self.on_:
            return "pinch", 1                     # с телефоном пальцы часто сложены так же: щипок не в счёт
        levels = {"open": 2, "call": 2} if media else {"point": 2, "snipe": 2, "two": 2, "open": 1, "call": 2}     # кулак тоже похож на телефон
        return (shape, levels[shape]) if shape in levels else ("", 0)

    def mine_now(self):
        """Свои жесты для программы, что сейчас впереди."""
        kept = self.settings.get("custom") or []
        if not kept:
            return []
        from . import custom
        return custom.active(kept, self.settings.get("app", ""))

    def busy(self, now):
        """Жест уже идёт: руку менять нельзя."""
        if self.zoom is not None:
            return True
        if self.remote.knob is not None:
            return now - self.remote.turned_at < .8
        # кулак «уснуть» перебивается: рука с телефоном легко похожа на кулак
        return 0 < self.progress < 1 and self.state != "tosleep"

    def switch(self, trail=()):
        """Командует другая рука: всё начатое прежней забыть. Возвращает, что нужно отпустить."""
        out = self.let_go()
        self.right, self.pinch_frames, self.mark, self.wait_open = False, [0, 0], None, False
        self.since, self.progress, self.made, self.fired, self.pose = 0.0, 0.0, "", "", "none"
        self.zoom, self.other_since = None, 0.0
        self.recent, self.shapes, self.faced_till = [], [], 0.0
        self.sure, self.sign = False, None
        self.euro.reset()
        remote = self.remote
        remote.knob, remote.frames, remote.what, remote.done = None, 0, "", False
        remote.path = list(trail)          # взмах, начатый этой рукой, не теряется
        return out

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
        self.long = long
        self.progress = min((now - self.since) / long, 1.0)
        return self.progress >= 1.0

    def _on_purpose(self, points, world, face, liked, near, now, aspect):
        """Рука у лица, но это нарочный жест: ясная поза кистью вверх, пальцы не на лице, и рука на миг замерла.
        Раз поверили — верим, пока пальцы держат жест (можно вести, щипать, листать)."""
        from . import custom
        kept = self.mine_now()
        mine = bool(kept) and min(near) > self.on_ and custom.closest(world, kept) is not None
        level = liked or upright(points, aspect)
        if self.sure:
            self.sure = bool(level and (self.held or self.right or mine or liked or min(near) < self.close
                                        or self.pose_of(world) in ("point", "snipe", "two", "open")
                                        or bend(world[5], world[6], world[8]) > .75))      # согнутый палец — это уже чешут
            if self.sure:
                return True
            self.sign = None
        if face is True or not level or not (mine or liked or shown(world)):
            self.sign = None
            return False
        spot = points[5].astype(np.float64)
        if self.sign is None or span(spot, self.sign[1]) > SIGN_WITHIN:
            self.sign = (now, spot)
        self.sure = now - self.sign[0] >= SIGN_AFTER
        return self.sure

    def _custom(self, world, near, now):
        """Свой жест: держать полсекунды; пока рука не сменит позу, второй раз не срабатывает."""
        from . import custom
        kept = self.mine_now()
        found = None
        if kept and not self.held and not self.right and min(near) > self.on_:
            found = custom.closest(world, kept)
        if found is None:
            if self.made:
                self.since, self.progress, self.made, self.fired = 0.0, 0.0, "", ""
            return None
        if found["id"] != self.made:
            self.made, self.since = found["id"], 0.0
        self.pose, self.state, self.pinch_frames = "custom", "custom", [0, 0]
        self.last, self.base = None, None
        if self._hold(now, .7) and self.fired != found["id"]:
            self.fired = found["id"]
            return [("custom", found["action"])]
        return []

    def _two(self, points, world, other, now, aspect):
        """Свой жест двумя руками. None — это не он, идём дальше."""
        from . import custom
        kept = [one for one in self.mine_now() if custom.two(one)]
        if not kept or self.held or self.right:
            return None
        mine = self.made in {one["id"] for one in kept}
        found = None
        if other is not None:
            hands = ((points, world), other)
            found = custom.closest_two(hands, kept, aspect)
            if found is None and not mine and custom.closest_two(hands, kept, aspect, custom.MATCH_TWO * 1.3):
                # руки почти сложились: не водим курсор и не щёлкаем, пока не понятно
                self.pose, self.state, self.pinch_frames = "rest", "rest", [0, 0]
                self.since, self.progress, self.last, self.base = 0.0, 0.0, None, None
                return []
        if found is None:
            if mine and now - self.paired < .3:          # на кадр-другой одна рука потерялась или дрогнула
                return []
            if mine:
                self.since, self.progress, self.made, self.fired = 0.0, 0.0, "", ""
            return None
        self.paired = now
        if found["id"] != self.made:
            self.made, self.since = found["id"], 0.0
        self.pose, self.state, self.pinch_frames = "custom", "custom", [0, 0]
        self.last, self.base = None, None
        if self._hold(now, .7) and self.fired != found["id"]:
            self.fired = found["id"]
            return [("custom", found["action"])]
        return []

    def shush(self, points, lips, now):
        """Палец у губ. None — это не «тсс». Мышь жест не трогает, поэтому работает и на паузе."""
        if not (lips and self.awake and self.settings["shush"] and not self.held and not self.right):
            if self.state == "shush":
                self.since, self.state = 0.0, "move"
            self.shushed = False
            return None
        tip = points[8].astype(np.float64)
        if self.state != "shush" or self.quiet_at is None or span(tip, self.quiet_at) > STIR:
            self.since, self.quiet_at = 0.0, tip
        self.pose, self.state, self.pinch_frames = "shush", "shush", [0, 0]
        self.last, self.base = None, None
        if self._hold(now, HUSH) and not self.shushed:
            self.shushed = True
            return [("mute",)]
        return []

    def update(self, hand, now, dt, cursor=(0, 0), lips=False, face=False, aspect=16 / 9, other=None):
        """hand — (points 21×2 в долях кадра, world 21×3) или None. cursor — где мышь сейчас.
        lips — указательный лежит поперёк губ, face — рука у самого лица (и то и то видно вместе с лицом)."""
        dt = min(max(dt, 1 / 120), .1)
        if hand is None:
            if now - self.seen > LOST:
                self.made = self.fired = ""
            self.pose, self.pinch_frames = "none", [0, 0]
            self.since, self.progress = 0.0, 0.0
            if now - self.seen > LOST:
                self.sure, self.sign = False, None
            out = []
            if now - self.seen > (GRACE if self.held else LOST):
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
        shape = self.pose_of(world)
        near = pinches(world)
        media = self.settings["mode"] == "media"
        liked = thumb(world) if media else ""           # палец вверх держат кистью набок: это не «лежит»
        if self.mark is None or span(points[5], self.mark) > STEP_AWAY:
            self.mark, self.stirred = points[5].copy(), now
        # ведёт и не остановился: пронести руку мимо лица или наклонить кисть на ходу — не повод замирать
        going = (self.awake and self.state in DRIVING and now - self.stirred < SETTLED
                 and (shape in ("point", "snipe", "two") or self.held or shape == "other" and straight(world, FINGERS[0])))
        # случайные движения: рука у лица, лежит боком или вниз — это не команда
        near_face = bool(face) or now < self.faced_till
        if near_face and self._on_purpose(points, world, face, liked, near, now, aspect):
            near_face = False
            self.faced_till = 0.0
        elif not near_face:
            self.sure, self.sign = False, None
        if self.awake and not lips:            # жест двумя руками: сложен точно, поэтому годится и у лица
            both = self._two(points, world, other, now, aspect)
            if both is not None:
                return both
        if not going and not (lips and self.awake) and (near_face or not self.held and not liked and not upright(points, aspect)):
            if face and near_face and self.awake:
                self.faced_till = now + .5
            self.since, self.progress, self.pinch_frames = 0.0, 0.0, [0, 0]
            self.last, self.base, self.right = None, None, False
            self.pose = "none"
            self.state = "sleep" if not self.awake else "face" if near_face else "rest"
            if self.held and near[0] > self.off:          # тащил и разжал уже у лица: отпускаем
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
        hushed = self.shush(points, lips, now)
        if hushed is not None:
            return hushed
        if shape != "call":
            if self.called or self.state == "dictate":
                self.since, self.progress, self.state = 0.0, 0.0, "rest"
            self.called = False
        elif not self.held and not self.right:
            self.pose, self.state, self.pinch_frames = "call", "dictate", [0, 0]
            self.last, self.base = None, None
            if self._hold(now, CALL) and not self.called:
                self.called = True
                return [("custom", "dictate")]
            return []
        made = self._custom(world, near, now)
        if made is not None:
            return made
        if media:
            return self._media(points, shape, near, liked, now, aspect)
        out = self._zoom(points, near, other, aspect, now)
        if out is not None:
            return out
        out = []
        # щипки: двумя кадрами подряд, отпускание с запасом
        spot = points[[0, 5, 9, 17]].mean(0) * (aspect, 1)
        self.recent = [(t, p) for t, p in self.recent if now - t <= CALM_SPAN] + [(now, spot)]
        calm = float(max(abs(spot - self.recent[0][1]))) < CALM_WITHIN
        first = 0 if near[0] <= near[1] else 1
        for i in (0, 1):
            closed = near[i] < self.on_ and i == first and (i == 0 or meant_right(world))
            # новый щипок: только у спокойной руки и не сразу после прокрутки; уже нажатое так не отпускаем
            if closed and not (self.held if i == 0 else self.right):
                closed = calm and now - self.scrolled > AFTER_SCROLL
            self.pinch_frames[i] = self.pinch_frames[i] + 1 if closed else 0
        anchor = self.euro(points[5].astype(np.float64), dt, 4.0 - 3.4 * self.settings["smooth"])

        self.trail = [(t, p) for t, p in self.trail if now - t <= .4] + [(now, (float(cursor[0]), float(cursor[1])))]
        if self.held:
            self.open_frames = self.open_frames + 1 if near[0] > self.off else 0      # один плохой кадр не в счёт
            if self.open_frames >= 2:
                self.open_frames = 0
                self.held, self.still = False, None
                out.append(("up", "left"))
        elif self.pinch_frames[0] >= 2 and not self.right:
            self.held, self.still, self.base, self.open_frames = True, anchor, None, 0
            out += self._press(cursor, now)
            out.append(("down", "left"))
        if self.right:
            if near[1] > self.off:
                self.right = False
        elif self.pinch_frames[1] >= 3 and not self.held:       # правый клик строже левого: три кадра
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
            self.scrolled = now
            out += self._scroll(anchor, now, dt)
            self.state = "scroll"
        elif shape in ("point", "snipe", "pinch") or shape == "other" and straight(world, FINGERS[0]):
            slow = shape == "snipe" and self.settings["snipe"]
            frozen = self.settings["freeze"] and (
                self.held and self.still is not None and span(anchor, self.still) < .03
                or not self.held and near[0] < self.close)
            if self.held and self.still is not None and span(anchor, self.still) >= .03:
                self.still = None
                self.last = anchor          # начинаем тащить без скачка
            if frozen:
                self.last = anchor
            else:
                out += self._move(anchor, cursor, slow, dt)
            self.state = ("drag" if self.still is None else "click") if self.held else "snipe" if slow else "move"
        else:
            self.last, self.base = None, None
            self.state = "right" if shape == "rpinch" else "rest"
        return out

    def _zoom(self, points, near, other, aspect, now):
        """Обе руки щипнули: развёл — крупнее, свёл — мельче. None — щипков на двух руках нет."""
        second = None if other is None else pinches(other[1])[0]
        if second is None or second > self.off:
            self.other_since = 0.0
        elif second < self.on_ and not self.other_since:
            self.other_since = now
        if self.zoom is None:
            # вторая давно «щипает» или опущена — это телефон в руке, а не масштаб
            if (second is None or second >= self.on_ or near[0] >= self.on_ or now - self.other_since > 1.0
                    or not upright(other[0], aspect)):
                if self.rearm and near[0] <= self.off:          # после масштаба щипок не становится кликом
                    self.state = "rest"
                    return []
                self.rearm = False
                return None
        elif second is None or second > self.off or near[0] > self.off:
            self.zoom, self.rearm, self.state = None, True, "rest"
            return []
        out = self.let_go()
        between = (points[4] + points[8] - other[0][4] - other[0][8]) / 2
        gap = math.hypot(float(between[0]) * aspect, float(between[1]))
        self.pose, self.state, self.pinch_frames = "zoom", "zoom", [0, 0]
        if self.zoom is None:
            self.zoom = max(gap, .05)
            return out
        steps = int(math.log(max(gap, .05) / self.zoom) / math.log(1.12))
        if steps:
            self.zoom *= 1.12 ** steps
            out.append(("zoom", steps))
        return out

    def _media(self, points, shape, near, liked, now, aspect):
        remote = self.remote
        palm = points[[0, 5, 9, 17]].mean(0) * (aspect, 1)
        first = near[0] <= near[1]
        if shape != "open":
            self.wait_open = False
        if remote.knob is not None and near[0] > self.off:
            remote.knob = None
        remote.frames = remote.frames + 1 if first and near[0] < self.on_ and not liked and shape != "fist" else 0
        if remote.knob is not None or remote.frames >= 2:
            if remote.knob is None:
                remote.turned_at = now
            across = (points[17] - points[5]) * (aspect, 1)
            steps = remote.volume(math.degrees(math.atan2(float(across[1]), float(across[0]))))
            remote.path, remote.what = [], ""
            self.pose, self.state, self.since, self.progress = "knob", "volume", 0.0, 0.0
            if steps:
                remote.turned_at = now
            return [("media", "louder" if steps > 0 else "quieter")] * abs(steps)
        if shape == "fist" and not liked:
            self.state = "tosleep"
            remote.hold("", now)
            return self.sleep() if self._hold(now) else []
        self.shapes = [(t, ok) for t, ok in self.shapes if now - t <= .4] + [(now, shape in ("open", "two", "point"))]
        way = "" if liked else remote.swipe(palm, now)
        if way and (sum(ok for _, ok in self.shapes) * 2 < len(self.shapes) or way == "down" and float(palm[1]) > .8):
            way = ""
        if way:
            remote.hold("", now)
            self.since, self.progress, self.state = 0.0, 0.0, "swipe_" + way
            return [SEEK[way]]
        still = len(remote.path) > 1 and float(max(abs(palm - remote.path[0][1]))) < .045
        what = "like" if liked == "up" else "dislike" if liked == "down" else (
            "play" if shape == "open" and still and not self.wait_open else "")
        fired = remote.hold(what, now)
        self.pose = what or shape
        if what:
            self.state, self.since, self.long = what, remote.since, remote.HELD
            self.progress = min((now - remote.since) / remote.HELD, 1.0)
        else:
            self.state, self.since, self.progress = "rest", 0.0, 0.0
        if not fired:
            return []
        return [("media", "play")] if what == "play" else [(what,)]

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

    def _move(self, anchor, cursor, slow, dt):
        width, height = self.screen[2:]
        speed = self.settings["speed"]
        self.base = None
        if self.last is None:
            self.last, self.pace = anchor, 0.0
            return []
        d = anchor - self.last
        self.last = anchor
        if float(np.linalg.norm(d)) > leap(dt):
            return []
        dx, dy = float(d[0]) / PAD[0], float(d[1]) / PAD[1]
        self.pace += Euro._share(5.0, dt) * (math.hypot(dx, dy) / dt - self.pace)      # скорость, а не шаг: не зависит от fps
        gain = speed_gain(speed, self.pace)
        if slow:
            gain *= .25
        gain *= self.grip          # над кнопкой курсор идёт медленнее: в неё легче попасть
        dx, dy = dx * width * gain, dy * height * gain
        return [("by", dx, dy)] if dx or dy else []
