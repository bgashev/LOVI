"""Свои жесты: человек показывает позу, Visor запоминает 21 точку и сверяет с ней каждый кадр.
Нейросеть не переучивается, всё на компьютере. Без Qt: проверяется на числах."""
import math

import numpy as np

from . import gestures

MATCH, ALIKE = .24, .30         # ближе первой: это он; новый жест ближе второй к старому: слишком похож
MATCH_TWO, ALIKE_TWO = .30, .36  # то же для жеста двумя руками: двум рукам труднее совпасть случайно
TIPS = [4, 8, 12, 16, 20]
STEADY = .16                    # насколько поза может дрожать, пока её запоминают
LEARN, FRAMES = 1.6, 8          # сколько секунд и кадров держать позу
LIMIT = 6                       # своих жестов не больше: в общем наборе и в каждом наборе программы
SETS = 5                        # наборов для отдельных программ
ACTIONS = (("dictate", "Диктовка"), ("play", "Пауза и пуск"), ("next", "Следующий трек"), ("prev", "Предыдущий трек"), ("mute", "Без звука"),
           ("desktop", "Рабочий стол"), ("app_next", "Другое окно"), ("overview", "Все окна"), ("enter", "Enter"),
           ("space", "Пробел"), ("esc", "Esc"), ("lock", "Заблокировать"), ("shot", "Снимок экрана"),
           ("snip", "Снимок области"))


def trim(kept):
    """Не больше LIMIT жестов в наборе и SETS наборов программ."""
    out, sets = [], {}
    for one in kept:
        app = one.get("app", "")
        if app and app not in sets and sum(bool(name) for name in sets) >= SETS:
            continue
        if sets.get(app, 0) < LIMIT:
            sets[app] = sets.get(app, 0) + 1
            out.append(one)
    return out


def apps(kept):
    """Программы со своими наборами, в порядке появления."""
    return list(dict.fromkeys(one["app"] for one in kept if one.get("app")))


def active(kept, app=""):
    """Жесты, что работают сейчас: набор программы впереди и общие, чьи позы он не занял."""
    mine = [one for one in kept if app and one.get("app") == app]

    def same(one, other):
        if two(one) != two(other):
            return False
        far = apart(stored(one), stored(other))
        if two(one):
            far = (far + apart(stored(one["other"]), stored(other["other"]))) / 2
        return far < (ALIKE_TWO if two(one) else ALIKE)
    return mine + [one for one in kept if not one.get("app") and not any(same(one, other) for other in mine)]


def title(action, scenarios=()):
    """Как действие называется на карточке и в чёлке."""
    if action.startswith("hot:"):
        return next((name for ident, name in scenarios if ident == action[4:]), "Сценарий HotKey")
    return dict(ACTIONS).get(action, "Без действия")


def shape(world):
    """(21 точка в осях самой ладони, куда смотрит кисть): не зависит от размера руки и от того, левая она или правая."""
    w = np.asarray(world, np.float64) - world[0]
    size = max(float(np.linalg.norm(w[9])), 1e-6)
    up = w[9] / size
    over = w[17] - w[5]
    over = over - up * float(over @ up)
    across = over / max(float(np.linalg.norm(over)), 1e-6)
    local = w @ np.stack([across, up, np.cross(across, up)], 1) / size
    return local, np.array([abs(up[0]), up[1]])


def apart(one, two):
    """Насколько разные две позы: 0 — одна и та же."""
    (a, up), (b, down) = one, two
    near = min(float(np.linalg.norm(a - b * (1, 1, side), axis=1).mean()) for side in (1, -1))
    return near + .25 * float(np.linalg.norm(np.asarray(up) - down))


def tips(one, two):
    """Самое большое расхождение кончиков пальцев: средняя по 21 точке прощает целый разогнутый палец, а это нет."""
    a, b = one[0], two[0]
    return min(float(np.linalg.norm(a[TIPS] - (b * (1, 1, side))[TIPS], axis=1).max()) for side in (1, -1))


def stored(kept):
    """Запомненный жест из настроек → вид для сверки."""
    return np.array(kept["shape"], np.float64).reshape(21, 3), np.array(kept["up"], np.float64)


def good(one):
    """Целая ли запись из настроек."""
    def numbers(value, count):
        return isinstance(value, list) and len(value) == count and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)

    def hand(part):
        return isinstance(part, dict) and numbers(part.get("shape"), 63) and numbers(part.get("up"), 2) and numbers(part.get("dots"), 42)
    if not (isinstance(one, dict) and isinstance(one.get("id"), str) and isinstance(one.get("action"), str) and hand(one)
            and isinstance(one.get("app", ""), str)):
        return False
    return "other" not in one or hand(one["other"]) and numbers(one.get("gap"), 2)


def two(one):
    """Жест двумя руками?"""
    return "other" in one


def closest(world, kept, within=MATCH):
    """Свой жест одной рукой, на который похожа эта поза, или None."""
    kept = [one for one in kept if not two(one)]
    if not kept:
        return None
    now = shape(world)
    far, found = min(((apart(now, stored(one)), one) for one in kept), key=lambda pair: pair[0])
    return found if far < within else None


def between(points, other, aspect=16 / 9):
    """Где вторая рука относительно первой: в ладонях, по картинке."""
    def place(spots):
        spots = np.asarray(spots, np.float64) * (aspect, 1)
        size = max(float(np.linalg.norm(spots[9] - spots[0])), float(np.linalg.norm(spots[17] - spots[5])), 1e-3)
        return spots[[0, 5, 9, 17]].mean(0), size
    (a, one), (b, two_) = place(points), place(other)
    return (b - a) / ((one + two_) / 2)


def apart_two(first, second, gap, kept):
    """Насколько пара рук не похожа на запомненную: порядок рук не важен."""
    a, b = stored(kept), stored(kept["other"])
    want = np.array(kept["gap"], np.float64)
    reach = max(1.4, .35 * float(np.linalg.norm(want)))        # расставить руки точь-в-точь нельзя
    far = 9.0
    for one, other, sign in ((first, second, 1), (second, first, -1)):
        if float(np.linalg.norm(gap * sign - want)) <= reach:
            x, y = apart(one, a), apart(other, b)
            fingers = max(tips(one, a), tips(other, b)) < .75      # те же пальцы разогнуты и сжаты
            far = min(far, (x + y) / 2 if fingers and max(x, y) < 1.4 * MATCH_TWO else 9.0)
    return far


def closest_two(hands, kept, aspect=16 / 9, within=MATCH_TWO):
    """hands — ((points, world), (points, world)). Свой жест двумя руками, на который они похожи, или None."""
    kept = [one for one in kept if two(one)]
    if not kept:
        return None
    (points, world), (more, other) = hands
    first, second, gap = shape(world), shape(other), between(points, more, aspect)
    far, found = min(((apart_two(first, second, gap, one), one) for one in kept), key=lambda pair: pair[0])
    return found if far < within else None


def fist(world):
    return gestures.pose(world) == "fist"


def taken(world, other=None):
    """Поза уже занята самим Visor? Двумя руками заняты только масштаб (два щипка) и выключение (два кулака)."""
    if other is not None:
        return (max(min(gestures.pinches(world)), min(gestures.pinches(other))) < gestures.NEAR
                or fist(world) and fist(other))
    return (gestures.pose(world) in ("open", "fist", "two", "point", "snipe") or bool(gestures.thumb(world))
            or min(gestures.pinches(world)) < gestures.NEAR)


class Record:
    """Запоминание: поза держится почти неподвижно LEARN секунд. Обе руки в кадре — жест двумя руками."""
    BLINK = .6              # на столько вторая рука может пропасть из виду, не сбивая запись

    def __init__(self, kept=(), names=None):
        self.kept, self.names = list(kept), names or (lambda one: title(one["action"]))
        self.frames, self.since = [], 0.0
        self.progress, self.problem = 0.0, ""
        self.done = None
        self.hands, self.paired = 0, -1e9

    def restart(self, problem=""):
        self.frames, self.since, self.progress, self.problem = [], 0.0, 0.0, problem

    def add(self, world, points, now, other=None, aspect=16 / 9):
        """world 21×3, points 21×2 в долях кадра; None — руки нет. other — (points, world) второй руки.
        Возвращает запись, когда жест запомнен."""
        if self.done is not None:
            return self.done
        if world is None:
            self.hands = 0
            self.restart()
            return None
        if other is None and self.hands == 2 and now - self.paired < self.BLINK:
            return None                     # вторая рука мигнула: ждём, запись не сбиваем
        hands = 1 if other is None else 2
        if hands != self.hands:
            self.hands = hands
            self.restart()
        if other is None:
            if taken(world):
                self.restart("Это уже жест самого Visor: покажи другую позу или подними вторую руку")
                return None
            like = closest(world, self.kept, ALIKE)
            seen = shape(world)
        else:
            self.paired = now
            if taken(world, other[1]):
                self.restart("Это уже жест самого Visor: покажи другую позу")
                return None
            like = closest_two(((points, world), other), self.kept, aspect, ALIKE_TWO)
            seen = (shape(world), shape(other[1]), between(points, other[0], aspect))
        if like is not None:
            self.restart(f"Похоже на твой жест «{self.names(like)}»")
            return None
        if self.frames and other is not None:
            first = self.frames[0]
            if apart(seen[0], first[0]) > apart(seen[0], first[1]) + .05:        # руки поменялись местами в списке
                seen, points, other = (seen[1], seen[0], -seen[2]), other[0], (points, world)
            if (max(apart(seen[0], first[0]), apart(seen[1], first[1])) > STEADY * 1.4
                    or float(np.linalg.norm(seen[2] - first[2])) > .7):
                self.restart()
        elif self.frames and apart(seen, self.frames[0]) > STEADY:
            self.restart()
        if not self.frames:
            self.since, self.problem = now, ""
        self.frames.append(seen + (points, other[0]) if other is not None else seen)
        self.progress = min((now - self.since) / LEARN, 1.0)
        if self.progress < 1.0 or len(self.frames) < FRAMES:
            return None

        def kept_hand(shapes, dots):
            local = np.mean([f[0] for f in shapes], axis=0)
            up = np.mean([f[1] for f in shapes], axis=0)
            dots = np.asarray(dots, np.float64)
            return {"shape": [round(float(v), 4) for v in local.reshape(-1)], "up": [round(float(v), 4) for v in up],
                    "dots": [round(float(v), 4) for v in dots.reshape(-1)]}
        if other is None:
            self.done = kept_hand(self.frames, points)
        else:
            last = self.frames[-1]
            self.done = {**kept_hand([f[0] for f in self.frames], last[3]),
                         "other": kept_hand([f[1] for f in self.frames], last[4]),
                         "gap": [round(float(v), 3) for v in np.mean([f[2] for f in self.frames], axis=0)]}
        return self.done
