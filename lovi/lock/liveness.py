"""Живой ли человек перед камерой и тот ли это. Без Qt и камеры: на вход лица, сетка и время.

Одной похожести мало: фотография похожа не хуже. Без строгой проверки Face ID заданий не даёт: он узнаёт лицо и ждёт обычного
моргания, а в строгой проверке ещё двух действий наугад. Моргание проверяется глубже, чем «глаза стали уже»: веко обязано сдвинуться отдельно от лица.
Фото, которое наклоняют и крутят, сплющивается вместе с веками целиком, и это не считается. Если голова при
этом сама повернулась, нос обязан сместиться отдельно от глаз и рта: у плоской картинки так не бывает.
Видео с хозяином на другом экране эти проверки не отличают, поэтому пока идёт узнавание, сеть из alive
смотрит на кадры и говорит, не экран ли это и не распечатка. Это тоже без заданий. Она тоже ошибается."""
import random
from collections import deque

import numpy as np

from ..visor import owner, watch

WIDE = 90                      # лицо уже этого слишком далеко (кадр 640 точек)
MATCH = .40                    # похожесть прямо: строже, чем у Visor, здесь это вход
STRICT = .03                   # насколько строже сравниваем с образцами, где голова повёрнута
SHUT, OPENED = .76, .82        # доля от своего обычного раскрытия глаз: прикрыты / открыты
WINK = .62                     # подмигнул: один глаз закрыт сильнее этого
RECENT = 2.0                   # веко сравниваем с самым открытым кадром за столько секунд
LID = .045                     # на столько веко сдвинулось само, в долях ширины глаза
BLINK_WITHIN = 3.0             # закрыл и открыл за столько секунд: можно прикрыть глаза и подольше
SOFT = .86                     # сетка «недожимает» веки: тогда хватит этого, если и картинка глаз изменилась
GLOSS = .72                    # доля от обычной контрастности глаз: зрачок спрятался под веком
SOFT_LID = .035
SURE_SHUT, SURE_WINK, SURE_OPEN = .25, .15, .6     # что думает о глазе сеть из eyes: «открыт» от 0 до 1
CALM = .12                     # в миг моргания голова почти не повернулась
TURN, DEPTH = .17, .030        # повернулся настолько: нос обязан «отстать» от плоскости не меньше
FLAT_FRAMES = 6                # столько таких кадров без глубины — это картинка
LOOK, BLINK, PATIENCE = 8.0, 14.0, 26.0      # секунд найти лицо, дождаться моргания и на всё
GONE = 1.2                     # лицо пропало дольше — сначала
LIVE = .3                      # средняя по кадрам оценка «живое лицо», ниже которой это экран или фото
CLOSE = 130                    # лицо ниже этого (кадр 640 точек) для такой оценки мелковато
ENOUGH, JUDGE = 3, 12          # со скольких кадров верим «живой» и по скольким говорим «нет»
TASKS = ("left", "right", "mouth")     # после моргания — два из них наугад и в случайном порядке
ASKED = 2                              # запись заранее не угадаешь, а лишнее движение — отказ
REPLY = 7.0                    # секунд на задание
HOME = .12                     # голова снова прямо
NEAR = .30                     # похожесть, с которой неузнанный вид можно выучить после PIN-кода

# точки сетки лица
PLANE = (33, 133, 362, 263, 61, 291, 10, 152)      # уголки глаз и рта, лоб и подбородок: веки сюда не входят
NOSE = (1, 4, 5, 195)
RIGHT_EYE, LEFT_EYE = (33, 133, 159, 145), (362, 263, 386, 374)      # уголки, верхнее и нижнее веко


def _gap(points, a, b):
    return float(np.linalg.norm(points[a] - points[b]))


MOUTH = (13, 14, 78, 308)       # верхняя губа, нижняя губа и уголки рта
GAPE, CALM_MOUTH = .38, .18     # раскрытие рта к его ширине


def mouth(points):
    top, low, a, b = MOUTH
    return _gap(points, top, low) / max(_gap(points, a, b), 1e-6)


def eyes_open(points):
    """Насколько раскрыты глаза: высота к ширине, в среднем по двум."""
    return sum(_gap(points, top, low) / max(_gap(points, a, b), 1e-6)
               for a, b, top, low in (RIGHT_EYE, LEFT_EYE)) / 2


def each_eye(points):
    return tuple(_gap(points, top, low) / max(_gap(points, a, b), 1e-6) for a, b, top, low in (RIGHT_EYE, LEFT_EYE))


def reopened(value, low):
    """Открыл обратно: вернулась большая часть того, на что закрывал. Таращиться не нужно."""
    return value >= min(OPENED, low + .55 * (1 - low)) and value >= low + .08


def closed_by_net(net):
    """Какие глаза закрыты по мнению сети: () — никакие или сеть молчит."""
    if net is None:
        return ()
    if max(net) < SURE_SHUT:
        return (0, 1)
    return tuple(i for i in (0, 1) if net[i] < SURE_WINK and net[1 - i] > SURE_OPEN)


def eye_gloss(gray, points):
    """Насколько «пёстрые» глаза на картинке: у открытых зрачок рядом с белком, у закрытых ровная кожа."""
    found = []
    for a, b, _top, _low in (RIGHT_EYE, LEFT_EYE):
        centre = (points[a] + points[b]) / 2
        wide = _gap(points, a, b)
        x0, x1 = int(centre[0] - wide * .35), int(centre[0] + wide * .35)
        y0, y1 = int(centre[1] - wide * .16), int(centre[1] + wide * .16)
        patch = gray[max(y0, 0):max(y1, 0), max(x0, 0):max(x1, 0)]
        if patch.size < 12:
            return None
        found.append(float(patch.std()) / (float(patch.mean()) + 16.0))
    return sum(found) / 2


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
    """Насколько каждое верхнее веко сдвинулось само по себе, в долях ширины глаза."""
    wide = (_gap(after, 33, 133) + _gap(after, 362, 263)) / 2
    return [float(v) / max(wide, 1e-6) for v in _off(before, after, (RIGHT_EYE[2], LEFT_EYE[2]))]


class Check:
    def __init__(self, known, views, now, extra=None):
        """extra — задания после моргания: None (без них), "random" или перечень из TASKS."""
        self.known, self.views = known, views or []
        rng = random.SystemRandom()
        self.tasks = rng.sample(TASKS, ASKED) if extra == "random" else list(extra or ())
        self.total = 1 + len(self.tasks)     # моргание и задания: доли кольца на экране
        self.asked = None                    # когда задали, с какого положения головы и кадр
        self.back = True
        self.near = []                       # похожие, но не узнанные виды: на случай входа по PIN
        self.born = now
        self.stage, self.since = "find", now
        self.reason = ""
        self.matched, self.strangers, self.sampled, self.confirmed = 0, 0, 0.0, False
        self.opens = deque(maxlen=45)           # раскрытие каждого глаза в последних кадрах
        self.shines = deque(maxlen=40)          # и контрастность глаз в них
        self.recent = deque(maxlen=45)          # (когда, раскрытие, поворот, сетка) открытых кадров
        self.first = None                       # (поворот, сетка) для проверки объёма
        self.shut, self.blinked = None, False
        self.which, self.low, self.soft = (0, 1), 1.0, False      # что закрыто и как это увидели
        self.by_net, self.net = False, None
        self.flat, self.deep = 0, 0.0
        self.seen, self.centre, self.last = now, None, now
        self.lives, self.lived, self.dim = deque(maxlen=JUDGE), 0.0, False

    def like(self, vector):
        return max([owner.like(vector, self.known), *(owner.like(vector, v) - STRICT for v in self.views)])

    def fail(self, reason):
        self.stage, self.reason = "failed", reason

    def update(self, faces, points, now, numbers, live=None, gloss=None, net=None):
        """faces — лица кадра, крупные первыми; points — сетка (468, 2) главного лица или None;
        numbers(пять точек) → 128 чисел; live(рамка) → (оценка «живое лицо», темно ли); net — открыты ли глаза по сети.
        Возвращает состояние для экрана."""
        self.net = net
        hint = ""
        if self.stage not in ("done", "failed"):
            hint = self._step(faces, points, now, numbers, live, gloss) or ""
            if self.stage == "act" and self.shut is not None:
                hint = "open"                   # увидел закрытые глаза: говорим открыть
        action = "" if self.stage != "act" else self.tasks[0] if self.asked else "blink"
        passed = self.total if self.stage == "done" else int(self.blinked) + self.total - 1 - len(self.tasks)
        return {"stage": self.stage, "action": action, "progress": passed / self.total, "near": list(self.near), "hint": hint,
                "reason": self.reason, "box": faces[0]["box"] if faces else None, "depth": self.deep}

    def _step(self, faces, points, now, numbers, live, gloss):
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
        eyes = each_eye(points)
        self.opens.append(eyes)
        usual = np.percentile(self.opens, 70, axis=0)
        ratios = [n / max(float(u), .15) for n, u in zip(eyes, usual)]
        ratio = sum(ratios) / 2
        shine = 1.0
        if gloss is not None:
            if ratio >= OPENED and self.shut is None:
                self.shines.append(gloss)
            if len(self.shines) >= 3:
                shine = gloss / max(float(np.median(self.shines)), 1e-6)
        self._blink(points, ratios, shine, yaw, now)
        if ratio >= OPENED and self.shut is None:
            self.recent.append((now, ratio, yaw, points.copy()))
            if self.first is None:
                self.first = (yaw, points.copy())
            elif abs(yaw - self.first[0]) >= TURN:          # сам повернул голову: заодно проверим объём
                found = depth(self.first[1], points)
                self.deep = max(self.deep, found)
                self.flat = self.flat + 1 if self.deep < DEPTH else 0
                if self.flat >= FLAT_FRAMES:
                    return self.fail("flat")
            # два совпадения, а после моргания ещё одно: это он, и он живой
            if now - self.sampled >= .12 and (self.matched < 2 or self.blinked and not self.confirmed) \
                    and (self.back or abs(yaw - self.first[0]) < HOME and mouth(points) <= CALM_MOUTH):
                self.sampled = now
                vector = numbers(main["marks"])
                likeness = self.like(vector)
                if NEAR <= likeness < MATCH and (live is None or (self.lives and np.median(self.lives) >= LIVE)):
                    self.near = [*self.near, [float(v) for v in vector]][-5:]
                if likeness >= MATCH:
                    self.matched += 1
                    self.confirmed = self.blinked
                    self.back = True
                elif likeness < owner.OTHER:
                    self.strangers += 1
                    if self.strangers >= 6:
                        return self.fail("stranger")
        real = float(np.median(self.lives)) if self.lives else 0.0
        if self.matched >= 2 and len(self.lives) >= JUDGE and real < LIVE:
            return self.fail("dark" if self.dim else "screen")
        alive = live is None or (len(self.lives) >= ENOUGH and real >= LIVE)
        if self.blinked and self.confirmed and self.tasks:
            if self.asked:
                self._task(points, yaw, now)
            elif abs(yaw - self.first[0]) < HOME and mouth(points) <= CALM_MOUTH:     # начинаем с покоя
                self.asked, self.since = (now, yaw, points.copy()), now
        if self.stage == "failed":
            return ""
        if self.confirmed and self.matched >= 2 and alive and not self.tasks:
            self.stage = "done"
        elif self.stage == "find":
            if self.matched >= 2:
                self.stage, self.since = "act", now
            else:
                return self._late(now, "")
        elif now - self.since > (REPLY if self.tasks and self.blinked else BLINK):
            self.fail("slow")
        return "far" if live is not None and not alive and high < CLOSE else ""

    def _task(self, points, yaw, now):
        """Делают ровно то, что просили. Потом снова сверяем лицо: выполнить мог и кто-то другой."""
        when, start, before = self.asked
        wanted, turned, gap = self.tasks[0], yaw - start, mouth(points)
        if wanted == "mouth":
            if abs(turned) >= TURN:
                return self.fail("wrong")
            done = gap >= GAPE
        else:
            turned *= 1 if wanted == "right" else -1
            if turned <= -TURN or gap >= GAPE:
                return self.fail("wrong")
            done = turned >= TURN
            if done and depth(before, points) < DEPTH:
                return self.fail("flat")            # повернули лист или экран: объёма нет
        if done:
            self.tasks.pop(0)
            self.asked, self.confirmed, self.back, self.since = None, False, False, when + REPLY / 2   # ещё вернуться прямо

    def _late(self, now, hint):
        if now - self.since > LOOK:
            return self.fail("stranger" if self.strangers else "nobody")
        return hint

    def _blink(self, points, ratios, shine, yaw, now):
        """Веко опустилось само, а не вместе со всей картинкой, и снова поднялось."""
        if self.blinked or not self.recent:
            return
        if self.shut is not None and now - self.shut > BLINK_WITHIN:
            self.shut = None
        if self.shut is not None:
            value = sum(ratios[i] for i in self.which) / len(self.which)
            self.low = min(self.low, value)
            seen_open = self.net is not None and min(self.net[i] for i in self.which) > SURE_OPEN
            if self.by_net:
                back = seen_open
            else:
                back = (reopened(value, self.low) or seen_open and value >= self.low + .04) \
                    and (not self.soft or shine >= GLOSS)
            if back:
                self.blinked, self.shut = True, None
            return
        mean, eye = sum(ratios) / 2, ratios.index(min(ratios))
        soft = mean < SOFT and shine < GLOSS
        net = closed_by_net(self.net)
        if not (net or mean < SHUT or soft or ratios[eye] < WINK):
            return
        fresh = [f for f in self.recent if now - f[0] <= RECENT]
        if not fresh:
            return
        _when, _ratio, was_yaw, before = max(fresh, key=lambda f: f[1])
        if abs(yaw - was_yaw) >= CALM:
            return
        moved = lids(before, points)
        self.by_net = False
        if mean < SHUT and min(moved) >= LID:
            self.which, self.low, self.soft = (0, 1), mean, False
        elif ratios[eye] < WINK and moved[eye] >= LID:
            self.which, self.low, self.soft = (eye,), ratios[eye], False
        elif soft and min(moved) >= SOFT_LID:
            self.which, self.low, self.soft = (0, 1), mean, True
        # сеть видит закрытый глаз, а веко хоть немного опустилось само: фото так не умеет
        elif net and min(moved[i] for i in net) >= SOFT_LID:
            self.which, self.low, self.soft, self.by_net = net, sum(ratios[i] for i in net) / len(net), False, True
        else:
            return
        self.shut = now
