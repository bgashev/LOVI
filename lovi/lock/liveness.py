"""Живой ли человек перед камерой и тот ли это. Без Qt и камеры: на вход лица, сетка и время.

Одной похожести мало: фотография похожа не хуже. Поэтому после взгляда прямо Face ID просит три действия
из четырёх в случайном порядке и со случайной паузой перед каждым: повернуть голову в названную сторону,
закрыть глаза, открыть рот. Записанное видео не знает, что попросят, а чужое действие не вовремя — провал.
Глубину проверяет поворот: у плоской картинки все точки лица переезжают вместе, а у настоящей головы нос
смещается отдельно от глаз и рта, потому что он ближе к камере."""
import math
import random

import numpy as np

from ..visor import owner, watch

ACTIONS = ("left", "right", "blink", "mouth")
STEPS = 3
WIDE = 90                      # лицо уже этого слишком далеко (кадр 640 точек)
MATCH = .42                    # похожесть прямо: строже, чем у Visor, здесь это вход
ASIDE = .28                    # похожесть в повороте и с открытым ртом
STRICT = .03                   # насколько строже сравниваем с образцами, где голова повёрнута
TURN = .17                     # поворот, который засчитывается
WRONG = .20                    # такой поворот, когда не просили, — провал
CALM = .09                     # голова «прямо»
SHUT, OPENED = .62, .80        # доля от своего обычного раскрытия глаз: закрыты / открыты
AGAPE, CLOSED = .38, .15       # раскрытие рта к его ширине: открыт / закрыт
EYES_HOLD, MOUTH_HOLD = .25, .2
DEPTH = .060                   # насколько нос должен «отстать» от плоскости, доля расстояния между глазами
FLAT_FRAMES = 6                # столько кадров поворота без глубины — это картинка
LOOK, STEP, PATIENCE = 8.0, 6.0, 30.0      # секунд найти лицо, на одно действие и на всё
GONE = .7                      # лицо пропало дольше — сначала
PAUSE = (.35, .9)              # случайная пауза перед действием

# точки сетки лица
PLANE = (33, 133, 362, 263, 61, 291, 10, 152)      # уголки глаз и рта, лоб и подбородок
NOSE = (1, 4, 5, 195)
RIGHT_EYE, LEFT_EYE = (33, 133, 159, 145), (362, 263, 386, 374)      # уголки, верхнее и нижнее веко
LIPS = (61, 291, 13, 14)


def _gap(points, a, b):
    return float(np.linalg.norm(points[a] - points[b]))


def eyes_open(points):
    """Насколько раскрыты глаза: высота к ширине, в среднем по двум."""
    return sum(_gap(points, top, low) / max(_gap(points, a, b), 1e-6)
               for a, b, top, low in (RIGHT_EYE, LEFT_EYE)) / 2


def mouth_open(points):
    a, b, top, low = LIPS
    return _gap(points, top, low) / max(_gap(points, a, b), 1e-6)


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


def depth(before, after):
    """Насколько нос ушёл от того места, где был бы на плоской картинке; в долях расстояния между глазами."""
    plane = homography(before[list(PLANE)], after[list(PLANE)])
    spots = np.c_[before[list(NOSE)], np.ones(len(NOSE))] @ plane.T
    spots = spots[:, :2] / spots[:, 2:3]
    off = float(np.median(np.linalg.norm(spots - after[list(NOSE)], axis=1)))
    return off / max(_gap(after, 33, 263), 1e-6)


def plan(rng):
    """Три разных действия из четырёх в случайном порядке: поворот есть всегда."""
    return rng.sample(ACTIONS, STEPS)


class Check:
    def __init__(self, known, views, now, rng=None):
        self.known, self.views = known, views or []
        self.rng = rng or random.SystemRandom()
        self.steps = plan(self.rng)
        self.born = now
        self.reset(now)

    def reset(self, now):
        self.stage, self.at, self.since = "find", 0, now
        self.reason = ""
        self.base = None               # (поворот, наклон, глаза, сетка, рот) спокойного лица
        self.samples, self.sampled = [], 0.0
        self.calm_since, self.pause = None, 0.0
        self.held, self.flat, self.deep, self.shut = None, 0, 0.0, None
        self.seen, self.centre, self.last = now, None, now

    def like(self, vector):
        return max([owner.like(vector, self.known), *(owner.like(vector, v) - STRICT for v in self.views)])

    def fail(self, reason):
        self.stage, self.reason = "failed", reason

    def update(self, faces, points, now, numbers):
        """faces — лица кадра, крупные первыми; points — сетка (468, 2) главного лица или None;
        numbers(пять точек) → 128 чисел. Возвращает состояние для экрана."""
        hint = ""
        if self.stage not in ("done", "failed"):
            hint = self._step(faces, points, now, numbers)
        return {"stage": self.stage, "action": self.steps[self.at] if self.stage == "act" else "",
                "step": self.at, "total": STEPS, "hint": hint, "reason": self.reason,
                "box": faces[0]["box"] if faces else None, "depth": self.deep}

    def _step(self, faces, points, now, numbers):
        step_dt, self.last = now - self.last, now
        if now - self.born > PATIENCE:
            return self.fail("slow") or ""
        if not faces or points is None:
            if self.stage == "find":
                if now - self.since > LOOK:
                    self.fail("nobody")
                return "lost"
            if now - self.seen > GONE:
                self.fail("lost")
            return "lost"
        main = faces[0]
        x, y, wide, high = main["box"]
        centre = np.array((x + wide / 2, y + high / 2))
        if (self.stage != "find" and self.centre is not None and step_dt < .3
                and float(np.linalg.norm(centre - self.centre)) > .55 * wide):
            return self.fail("jump") or ""             # лицо перескочило: подменили картинку
        self.centre, self.seen = centre, now
        yaw, pitch = watch.turn(main["marks"])
        if self.stage == "find":
            return self._find(main, points, wide, yaw, pitch, now, numbers)
        turned = yaw - self.base[0]
        eyes, mouth = eyes_open(points) / self.base[2], mouth_open(points)
        calm = abs(turned) < CALM and eyes > OPENED and mouth < max(CLOSED + .05, self.base[4] + .08)
        if self.stage == "ready":
            if not calm:
                self.calm_since = None
                if now - self.since > STEP:
                    self.fail("slow")
                return "straight"
            self.calm_since = self.calm_since or now
            if now - self.calm_since >= self.pause:
                self.stage, self.since, self.held, self.flat = "act", now, None, 0
                self.base = (yaw, pitch, self.base[2], points.copy(), self.base[4])     # от этого кадра меряем глубину
            return ""
        if self.stage == "back":
            if calm and now - self.sampled >= .12:
                self.sampled = now
                if self.like(numbers(main["marks"])) >= MATCH:
                    self.stage = "done"
                else:
                    self.samples.append(0)
                    if len(self.samples) > 6:
                        self.fail("stranger")
            if now - self.since > STEP:
                self.fail("slow")
            return "straight"
        return self._act(main, points, turned, eyes, mouth, now, numbers)

    def _find(self, main, points, wide, yaw, pitch, now, numbers):
        if now - self.since > LOOK:
            self.fail("nobody" if not self.samples else "stranger")
            return ""
        if wide < WIDE:
            return "far"
        if abs(yaw) >= .2:
            return "straight"
        eyes, mouth = eyes_open(points), mouth_open(points)
        if eyes < .12 or mouth > AGAPE or now - self.sampled < .2:
            return ""
        self.sampled = now
        likeness = self.like(numbers(main["marks"]))
        if likeness < MATCH:
            self.samples.append(likeness)
            if len([s for s in self.samples if s < owner.OTHER]) >= 6:
                self.fail("stranger")
            return ""
        if self.base is None:
            self.base = (yaw, pitch, eyes, points.copy(), mouth)
            return ""                  # два совпадения подряд, не одно
        self.base = (yaw, pitch, max((eyes + self.base[2]) / 2, .15), points.copy(), min(mouth, self.base[4]))
        self._next(now)
        return ""

    def _next(self, now):
        self.stage, self.since, self.calm_since = "ready", now, None
        self.pause = self.rng.uniform(*PAUSE)

    def _passed(self, now):
        self.at += 1
        if self.at >= STEPS:
            self.at = STEPS - 1
            self.stage, self.since, self.samples = "back", now, []
        else:
            self._next(now)

    def _act(self, main, points, turned, eyes, mouth, now, numbers):
        action = self.steps[self.at]
        if now - self.since > STEP:
            return self.fail("slow") or ""
        way = {"right": 1, "left": -1}.get(action, 0)
        # не то действие
        if (way and turned * way <= -WRONG) or (not way and abs(turned) > WRONG + .04):
            return self.fail("wrong") or ""
        if action != "blink" and eyes < SHUT:          # долго с закрытыми, когда не просили
            self.shut = self.shut or now
            if now - self.shut > .7:
                return self.fail("wrong") or ""
        else:
            self.shut = None
        agape = max(AGAPE, self.base[4] + .2)
        if action != "mouth" and mouth > agape + .07:
            return self.fail("wrong") or ""
        if way:
            if turned * way >= TURN * .7:
                self.deep = max(self.deep, depth(self.base[3], points))
            if turned * way >= TURN:
                if self.deep >= DEPTH:
                    if self.like(numbers(main["marks"])) >= ASIDE:
                        self._passed(now)
                    else:
                        self.flat += 1
                        if self.flat >= FLAT_FRAMES * 2:
                            self.fail("stranger")
                else:
                    self.flat += 1
                    if self.flat >= FLAT_FRAMES:
                        self.fail("flat")
            return ""
        if action == "blink":
            if eyes < SHUT:
                self.held = self.held or now
            elif eyes > OPENED:
                if self.held is not None and now - self.held >= EYES_HOLD:
                    if self.like(numbers(main["marks"])) >= ASIDE:
                        self._passed(now)
                    else:
                        self.fail("stranger")
                self.held = None
            return "open" if self.held and now - self.held >= EYES_HOLD else ""
        if mouth > agape:
            self.held = self.held or now
            if now - self.held >= MOUTH_HOLD:
                if self.like(numbers(main["marks"])) >= ASIDE:
                    self._passed(now)
                else:
                    self.fail("stranger")
        else:
            self.held = None
        return ""
