"""Свои жесты: человек показывает позу, Visor запоминает 21 точку и сверяет с ней каждый кадр.
Нейросеть не переучивается, всё на компьютере. Без Qt: проверяется на числах."""
import math

import numpy as np

from . import gestures

MATCH, ALIKE = .24, .30         # ближе первой: это он; новый жест ближе второй к старому: слишком похож
STEADY = .16                    # насколько поза может дрожать, пока её запоминают
LEARN, FRAMES = 1.6, 8          # сколько секунд и кадров держать позу
LIMIT = 6                       # своих жестов не больше
ACTIONS = (("play", "Пауза и пуск"), ("next", "Следующий трек"), ("prev", "Предыдущий трек"), ("mute", "Без звука"),
           ("desktop", "Рабочий стол"), ("app_next", "Другое окно"), ("overview", "Все окна"), ("enter", "Enter"),
           ("space", "Пробел"), ("esc", "Esc"), ("lock", "Заблокировать"))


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


def stored(kept):
    """Запомненный жест из настроек → вид для сверки."""
    return np.array(kept["shape"], np.float64).reshape(21, 3), np.array(kept["up"], np.float64)


def good(one):
    """Целая ли запись из настроек."""
    def numbers(value, count):
        return isinstance(value, list) and len(value) == count and all(isinstance(v, (int, float)) and math.isfinite(v) for v in value)
    return (isinstance(one, dict) and isinstance(one.get("id"), str) and isinstance(one.get("action"), str)
            and numbers(one.get("shape"), 63) and numbers(one.get("up"), 2) and numbers(one.get("dots"), 42))


def closest(world, kept, within=MATCH):
    """Свой жест, на который похожа эта поза, или None."""
    if not kept:
        return None
    now = shape(world)
    far, found = min(((apart(now, stored(one)), one) for one in kept), key=lambda pair: pair[0])
    return found if far < within else None


def taken(world):
    """Поза уже занята самим Visor?"""
    return (gestures.pose(world) in ("open", "fist", "two", "point", "snipe") or bool(gestures.thumb(world))
            or min(gestures.pinches(world)) < gestures.NEAR)


class Record:
    """Запоминание: поза держится почти неподвижно LEARN секунд."""

    def __init__(self, kept=(), names=None):
        self.kept, self.names = list(kept), names or (lambda one: title(one["action"]))
        self.frames, self.since = [], 0.0
        self.progress, self.problem = 0.0, ""
        self.done = None

    def restart(self, problem=""):
        self.frames, self.since, self.progress, self.problem = [], 0.0, 0.0, problem

    def add(self, world, points, now):
        """world 21×3, points 21×2 в долях кадра; None — руки нет. Возвращает запись, когда жест запомнен."""
        if self.done is not None:
            return self.done
        if world is None:
            self.restart()
            return None
        if taken(world):
            self.restart("Это уже жест самого Visor: покажи другую позу")
            return None
        like = closest(world, self.kept, ALIKE)
        if like is not None:
            self.restart(f"Похоже на твой жест «{self.names(like)}»")
            return None
        now_shape = shape(world)
        if self.frames and apart(now_shape, self.frames[0]) > STEADY:
            self.restart()
        if not self.frames:
            self.since, self.problem = now, ""
        self.frames.append(now_shape)
        self.progress = min((now - self.since) / LEARN, 1.0)
        if self.progress < 1.0 or len(self.frames) < FRAMES:
            return None
        local = np.mean([f[0] for f in self.frames], axis=0)
        up = np.mean([f[1] for f in self.frames], axis=0)
        dots = np.asarray(points, np.float64)
        self.done = {"shape": [round(float(v), 4) for v in local.reshape(-1)], "up": [round(float(v), 4) for v in up],
                     "dots": [round(float(v), 4) for v in dots.reshape(-1)]}
        return self.done
