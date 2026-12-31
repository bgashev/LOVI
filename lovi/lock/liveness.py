"""Живой ли человек перед камерой и тот ли это. Без Qt и камеры: на вход лица, сетка и время.

Одной похожести мало: фотография похожа не хуже. Заданий Face ID не даёт: он узнаёт лицо и ждёт обычного
моргания. Моргание проверяется глубже, чем «глаза стали уже»: веко обязано сдвинуться отдельно от лица.
Фото, которое наклоняют и крутят, сплющивается вместе с веками целиком, и это не считается. Если голова при
этом сама повернулась, нос обязан сместиться отдельно от глаз и рта: у плоской картинки так не бывает.
Видео с хозяином на другом экране эти проверки не отличают, поэтому пока идёт узнавание, сеть из alive
смотрит на кадры и говорит, не экран ли это и не распечатка. Это тоже без заданий. Она тоже ошибается."""
from collections import deque

import numpy as np

from ..visor import owner, watch

WIDE = 90                      # лицо уже этого слишком далеко (кадр 640 точек)
MATCH = .40                    # похожесть прямо: строже, чем у Visor, здесь это вход
STRICT = .03                   # насколько строже сравниваем с образцами, где голова повёрнута
SHUT, OPENED = .68, .82        # доля от своего обычного раскрытия глаз: прикрыты / открыты
LID = .07                      # на столько веко сдвинулось само, в долях ширины глаза
BLINK_WITHIN = 1.2             # закрыл и открыл за столько секунд
CALM = .12                     # в миг моргания голова почти не повернулась
TURN, DEPTH = .17, .030        # повернулся настолько: нос обязан «отстать» от плоскости не меньше
FLAT_FRAMES = 6                # столько таких кадров без глубины — это картинка
LOOK, BLINK, PATIENCE = 8.0, 10.0, 20.0      # секунд найти лицо, дождаться моргания и на всё
GONE = 1.2                     # лицо пропало дольше — сначала
LIVE = .3                      # средняя по кадрам оценка «живое лицо», ниже которой это экран или фото
CLOSE = 130                    # лицо ниже этого (кадр 640 точек) для такой оценки мелковато
ENOUGH, JUDGE = 3, 12          # со скольких кадров верим «живой» и по скольким говорим «нет»

# точки сетки лица
PLANE = (33, 133, 362, 263, 61, 291, 10, 152)      # уголки глаз и рта, лоб и подбородок: веки сюда не входят
NOSE = (1, 4, 5, 195)
RIGHT_EYE, LEFT_EYE = (33, 133, 159, 145), (362, 263, 386, 374)      # уголки, верхнее и нижнее веко


def _gap(points, a, b):
    return float(np.linalg.norm(points[a] - points[b]))


def eyes_open(points):
    """Насколько раскрыты глаза: высота к ширине, в среднем по двум."""
    return sum(_gap(points, top, low) / max(_gap(points, a, b), 1e-6)
               for a, b, top, low in (RIGHT_EYE, LEFT_EYE)) / 2


def homography(source, target):
    """Преобразование плоскости, переносящее source на target (по наименьшим квадратам)."""
    def normal(pts):
        centre, spread = pts.mean(0), max(float(np.abs(pts - pts.mean(0)).mean()), 1e-6)
        matrix = np.array([[1 / spread, 0, -centre[0] / spread], [0, 1 / spread, -centre[1] / spread], [0, 0, 1]])
        return (pts - centre) / spread, matrix

    a, first = normal(np.asarray(source, np.float64))
    b, second = normal(np.asarray(target, np.float64))
    rows = []
    for (x, y), (u, v) in zip(a, b):
        rows.append((-x, -y, -1, 0, 0, 0, u * x, u * y, u))
        rows.append((0, 0, 0, -x, -y, -1, v * x, v * y, v))
    found = np.linalg.svd(np.array(rows))[2][-1].reshape(3, 3)
    return np.linalg.inv(second) @ found @ first


def _off(before, after, which):
    """Насколько точки which ушли от того места, где были бы на плоской картинке."""
    plane = homography(before[list(PLANE)], after[list(PLANE)])
    spots = np.c_[before[list(which)], np.ones(len(which))] @ plane.T
    spots = spots[:, :2] / spots[:, 2:3]
    return np.linalg.norm(spots - after[list(which)], axis=1)


def depth(before, after):
    """Насколько нос ушёл от плоскости; в долях расстояния между глазами."""
    return float(np.median(_off(before, after, NOSE))) / max(_gap(after, 33, 263), 1e-6)


def lids(before, after):
    """Насколько верхние веки сдвинулись сами по себе (меньшее из двух), в долях ширины глаза."""
    wide = (_gap(after, 33, 133) + _gap(after, 362, 263)) / 2
    return float(_off(before, after, (RIGHT_EYE[2], LEFT_EYE[2])).min()) / max(wide, 1e-6)


class Check:
    def __init__(self, known, views, now):
        self.known, self.views = known, views or []
        self.born = now
        self.stage, self.since = "find", now
        self.reason = ""
        self.matched, self.strangers, self.sampled, self.confirmed = 0, 0, 0.0, False
        self.usual = 0.0                        # обычное раскрытие глаз этого человека
        self.opened, self.open_yaw = None, 0.0  # последний кадр с открытыми глазами
        self.first = None                       # (поворот, сетка) для проверки объёма
        self.shut, self.blinked = None, False
        self.flat, self.deep = 0, 0.0
        self.seen, self.centre, self.last = now, None, now
        self.lives, self.lived, self.dim = deque(maxlen=JUDGE), 0.0, False

    def like(self, vector):
        return max([owner.like(vector, self.known), *(owner.like(vector, v) - STRICT for v in self.views)])

    def fail(self, reason):
        self.stage, self.reason = "failed", reason

    def update(self, faces, points, now, numbers, live=None):
        """faces — лица кадра, крупные первыми; points — сетка (468, 2) главного лица или None;
        numbers(пять точек) → 128 чисел; live(рамка) → (оценка «живое лицо», темно ли).
        Возвращает состояние для экрана."""
        hint = ""
        if self.stage not in ("done", "failed"):
            hint = self._step(faces, points, now, numbers, live) or ""
        return {"stage": self.stage, "action": "blink" if self.stage == "act" else "", "hint": hint,
                "reason": self.reason, "box": faces[0]["box"] if faces else None, "depth": self.deep}

    def _step(self, faces, points, now, numbers, live):
        step_dt, self.last = now - self.last, now
        if now - self.born > PATIENCE:
            return self.fail("slow")
        if not faces or points is None:
            if not self.matched:
                if now - self.since > LOOK:
                    self.fail("nobody")
            elif now - self.seen > GONE:
                self.fail("lost")
            return "lost"
        main = faces[0]
        x, y, wide, high = main["box"]
        centre = np.array((x + wide / 2, y + high / 2))
        if (self.matched and step_dt < .3
                and float(np.linalg.norm(centre - self.centre)) > .55 * wide):
            return self.fail("jump")            # лицо перескочило: подменили картинку
        self.centre, self.seen = centre, now
        yaw, _pitch = watch.turn(main["marks"])
        if not self.matched:
            if wide < WIDE:
                return self._late(now, "far")
            if abs(yaw) >= .3:
                return self._late(now, "straight")
        if live is not None and high >= CLOSE and now - self.lived >= .12:
            self.lived = now
            score, self.dim = live(main["box"])
            self.lives.append(score)
        eyes = eyes_open(points)
        self.usual = max(eyes, self.usual * .995)
        ratio = eyes / max(self.usual, .15)
        self._blink(points, ratio, yaw, now)
        if ratio >= OPENED:
            self.opened, self.open_yaw = points.copy(), yaw
            if self.first is None:
                self.first = (yaw, points.copy())
            elif abs(yaw - self.first[0]) >= TURN:          # сам повернул голову: заодно проверим объём
                found = depth(self.first[1], points)
                self.deep = max(self.deep, found)
                self.flat = self.flat + 1 if self.deep < DEPTH else 0
                if self.flat >= FLAT_FRAMES:
                    return self.fail("flat")
            # два совпадения, а после моргания ещё одно: это он, и он живой
            if now - self.sampled >= .12 and (self.matched < 2 or self.blinked and not self.confirmed):
                self.sampled = now
                likeness = self.like(numbers(main["marks"]))
                if likeness >= MATCH:
                    self.matched += 1
                    self.confirmed = self.blinked
                elif likeness < owner.OTHER:
                    self.strangers += 1
                    if self.strangers >= 6:
                        return self.fail("stranger")
        real = float(np.median(self.lives)) if self.lives else 0.0
        if self.matched >= 2 and len(self.lives) >= JUDGE and real < LIVE:
            return self.fail("dark" if self.dim else "screen")
        alive = live is None or (len(self.lives) >= ENOUGH and real >= LIVE)
        if self.confirmed and self.matched >= 2 and alive:
            self.stage = "done"
        elif self.stage == "find":
            if self.matched >= 2:
                self.stage, self.since = "act", now
            else:
                return self._late(now, "")
        elif now - self.since > BLINK:
            self.fail("slow")
        return "far" if live is not None and not alive and high < CLOSE else ""

    def _late(self, now, hint):
        if now - self.since > LOOK:
            return self.fail("stranger" if self.strangers else "nobody")
        return hint

    def _blink(self, points, ratio, yaw, now):
        """Веко опустилось само, а не вместе со всей картинкой, и снова поднялось."""
        if self.blinked or self.opened is None:
            return
        if self.shut is not None and now - self.shut > BLINK_WITHIN:
            self.shut = None
        if ratio < SHUT:
            if abs(yaw - self.open_yaw) < CALM and lids(self.opened, points) >= LID and self.shut is None:
                self.shut = now
        elif ratio >= OPENED and self.shut is not None:
            self.blinked, self.shut = True, None
