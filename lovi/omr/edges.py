"""Лист по краям: белая бумага на светлом столе яркостью почти не отличается, зато её края — четыре
длинные прямые. Собираем прямые, перебираем четвёрки и берём ту, под которой края есть по всей длине.

Тот же расчёт живёт на телефоне (camera.html, скрипт eye): меняешь здесь — меняй и там."""
import numpy as np
from PIL import Image
from scipy import ndimage

LONG = 240
WIPE = 9                        # окно, которым стираем строки, линейки и ноты: иначе их принимали за край листа
SLOPES = np.arange(-.5, .501, .025)
KEEP = 11                       # прямых каждого направления в переборе
AWAY = .62                      # сторона за кадром: края не видно, но и против ничего
WIDE = 8                        # шире этого меняется свет, а не край бумаги
WEAK, SURE = .5, .74            # сторона хуже всех и в среднем: доля длины, где край правда виден


def steep(clean, axis):
    """Крутизна вдоль оси без плавного склона. Фонарик светит пятном: яркость стола падает к краям,
    и этот склон принимали за край листа."""
    near = (np.roll(clean, -1, axis) - np.roll(clean, 1, axis)) / 2
    at = np.arange(clean.shape[axis])
    left, right = np.maximum(0, at - WIDE), np.minimum(len(at) - 1, at + WIDE)
    span = (right - left).reshape([-1 if n == axis else 1 for n in range(3)])
    far = (np.take(clean, right, axis) - np.take(clean, left, axis)) / span
    return np.where(near * far <= 0, near, np.sign(near) * np.maximum(0, np.abs(near) - np.abs(far)))


def field(image):
    """Сила краёв 0…1 (слабый край бумаги считаем почти как сильный), их направление и сам чистый кадр."""
    k = LONG / max(image.size)
    small = image.convert("RGB").resize((max(8, round(image.width * k)), max(8, round(image.height * k))), Image.BOX)
    data = np.asarray(small, np.float32)
    clean = np.stack([ndimage.gaussian_filter(ndimage.minimum_filter(ndimage.maximum_filter(data[..., n], WIPE), WIPE), 1, truncate=3)
                      for n in range(3)], -1)
    across, down = steep(clean, 1), steep(clean, 0)
    across[:, [0, -1]] = down[:, [0, -1]] = across[[0, -1]] = down[[0, -1]] = 0
    gx, gy = np.sqrt((across ** 2).sum(-1)), np.sqrt((down ** 2).sum(-1))
    force = np.sqrt(gx ** 2 + gy ** 2)
    ink = np.clip(clean.mean(-1) - data.mean(-1), 0, None) / np.maximum(clean.mean(-1), 40)
    return np.clip((force - 1.4) / 3.0, 0, 1), gx, gy, clean, np.where(ink > .12, ink, 0)


def lines(force, gx, gy, upright):
    """Самые длинные прямые: (наклон, место на середине кадра). Для лежачих кадр просто повёрнут."""
    if not upright:
        force, gx, gy = force.T, gy.T, gx.T
    high, wide = force.shape
    ridge = (force > .12) & (gx >= .9 * gy) & (gx >= np.roll(gx, 1, 1)) & (gx >= np.roll(gx, -1, 1))
    ys, xs = np.nonzero(ridge)
    if len(ys) < 20:
        return []
    power, votes = force[ys, xs], np.zeros((len(SLOPES), wide + 2), np.float32)
    for n, slope in enumerate(SLOPES):
        at = np.rint(xs - slope * (ys - high / 2)).astype(int)
        good = (at >= 0) & (at < wide)
        votes[n, :wide] = np.bincount(at[good], power[good], wide)
    votes[:, 1:-1] += .6 * (votes[:, :-2] + votes[:, 2:])        # край чуть гнутый: соседние места помогают
    found = []
    for _ in range(KEEP):
        n, at = np.unravel_index(int(votes.argmax()), votes.shape)
        if votes[n, at] < .16 * high:
            break
        found.append((float(SLOPES[n]), float(at)))
        votes[max(0, n - 3):n + 4, max(0, at - 4):at + 5] = 0
    return found


def under(near, a, b, count=36):
    """Доля отрезка, под которой есть край."""
    t = (np.arange(count) + .5) / count
    x = np.rint(a[0] + (b[0] - a[0]) * t).astype(int)
    y = np.rint(a[1] + (b[1] - a[1]) * t).astype(int)
    high, wide = near.shape
    inside = (x >= 1) & (y >= 1) & (x < wide - 1) & (y < high - 1)
    return float((near[y[inside], x[inside]] > .22).sum() / count)


def bright(clean, quad):
    """Бумага внутри против того, что сразу за краями."""
    middle, light = quad.mean(0), clean.mean(-1)
    high, wide = light.shape
    sets = []
    for k in (.93, 1.08):
        ring = []
        for i in range(4):
            a, b = middle + (quad[i] - middle) * k, middle + (quad[(i + 1) % 4] - middle) * k
            for t in np.linspace(.08, .92, 12):
                x, y = np.rint(a + (b - a) * t).astype(int)
                if 0 <= x < wide and 0 <= y < high:
                    ring.append(light[y, x])
        sets.append(np.median(ring) if len(ring) > 6 else None)
    return 1.0 if sets[1] is None else sets[0] / max(sets[1], 1)


def left_out(ink, quad):
    """Сколько написанного лежит сразу за рамкой: режущая строки рамка — не край листа. Всё, что
    дальше (вещи на столе), не в счёт."""
    ys, xs = np.nonzero(ink)
    if len(ys) < 60:
        return 0.0
    far = np.full(len(ys), -99.0)
    for i in range(4):
        (ax, ay), (bx, by) = quad[i], quad[(i + 1) % 4]
        far = np.maximum(far, -((bx - ax) * (ys - ay) - (by - ay) * (xs - ax)) / max(1e-6, np.hypot(bx - ax, by - ay)))
    power = ink[ys, xs]
    return float(power[(far > 2) & (far < 11)].sum() / power.sum())


def even(clean, quad):
    """Бумага у каждого края такая же, как глубже. Тень от листа рядом с ним прямая, как край, но тёмная."""
    middle, light = quad.mean(0), clean.mean(-1)
    high, wide = light.shape
    worst = 1.0
    for i in range(4):
        rows = []
        for k in (.965, .74):
            a, b = middle + (quad[i] - middle) * k, middle + (quad[(i + 1) % 4] - middle) * k
            at = np.rint(a + (b - a) * np.linspace(.12, .88, 14)[:, None]).astype(int)
            rows.append(np.median(light[at[:, 1].clip(0, high - 1), at[:, 0].clip(0, wide - 1)]))
        worst = min(worst, rows[0] / max(rows[1], 1))
    return float(worst)


def supports(near, quad):
    return [under(near, quad[i], quad[(i + 1) % 4]) for i in range(4)]


def outside(quad):
    """Какие стороны лежат на самом краю кадра (углы в долях)."""
    return [any(abs(quad[i][n] - side) < .012 and abs(quad[(i + 1) % 4][n] - side) < .012 for n in (0, 1) for side in (0, 1))
            for i in range(4)]


def first_look(marks, share, off):
    return np.mean(marks) + .5 * min(marks) + .15 * share - .08 * sum(off)


def close_look(clean, ink, quad, score):
    """Дорогие проверки: бумага внутри, стол снаружи, строки не отрезаны. None — не лист."""
    if bright(clean, quad) <= .84:              # фото и рамка внутри листа темнее бумаги вокруг
        return None
    return score - .25 * max(0, .96 - even(clean, quad)) - 1.2 * left_out(ink, quad)


def weigh(seen, quad):
    """Насколько рамка (в точках) похожа на лист; None — не лист."""
    from . import paper
    force, _, _, clean, ink = seen
    size = np.array(force.shape[::-1], float)
    off = outside(np.clip((quad + .5) / size, 0, 1))
    if sum(off) > 2 or not paper.regular(quad):
        return None
    marks = [AWAY if o else m for o, m in zip(off, supports(ndimage.maximum_filter(force, 3), quad))]
    if min(marks) < WEAK or np.mean(marks) < SURE:
        return None
    return close_look(clean, ink, quad, first_look(marks, paper.area(quad) / size.prod(), off))


def settle(seen, quad, reach):
    """Сдвинуть каждую сторону на ближайший край: до reach точек, дальше — точнее точки. Рамка в точках."""
    from . import paper
    force, gx, gy = seen[:3]
    high, wide = force.shape
    off = outside(np.clip((quad + .5) / [wide, high], 0, 1))
    t, steps, sides = np.linspace(.06, .94, 30), np.arange(-reach, reach + 1), []
    for i in range(4):
        a, b = quad[i], quad[(i + 1) % 4]
        if off[i]:
            sides.append((a, b))
            continue
        way = b - a
        out = np.array([-way[1], way[0]]) / max(1e-6, np.linalg.norm(way))
        at = a + way * t[:, None, None] + out * steps[:, None]
        x, y = np.rint(at[..., 0]).astype(int), np.rint(at[..., 1]).astype(int)
        inside = (x >= 1) & (y >= 1) & (x < wide - 1) & (y < high - 1)
        x, y = x.clip(0, wide - 1), y.clip(0, high - 1)
        along = np.minimum(1, (abs(out[0]) * gx[y, x] + abs(out[1]) * gy[y, x]) / np.maximum(1e-6, np.hypot(gx[y, x], gy[y, x])))
        row = np.where(inside, force[y, x] * along, 0)
        p, r = (one.ravel() for one in np.meshgrid(steps, steps, indexing="ij"))
        k = p[:, None] + (r - p)[:, None] * t + reach
        j = np.floor(k).astype(int)
        z, n = k - j, np.arange(len(t))
        total = (row[n, j] * (1 - z) + row[n, np.minimum(j + 1, 2 * reach)] * z).sum(1) * (1 - .012 * (np.abs(p) + np.abs(r)))
        best = int(total.argmax())
        ends = np.array([p[best], r[best]], float)
        mid = ends[0] + (ends[1] - ends[0]) * t             # середина края у каждой точки, по ним прямая
        close = np.where(np.abs(steps - np.rint(mid)[:, None]) <= 2, row, 0)
        power = close.sum(1)
        good = power >= .3
        if good.sum() > 6:
            gap = (close[good] * steps).sum(1) / power[good] - mid[good]
            m, c = np.polyfit(t[good], gap, 1, w=np.sqrt(np.minimum(1.5, power[good]))) if np.ptp(t[good]) > .4 else (0.0, 0.0)
            ends += np.clip([c, c + m], -2, 2)
        sides.append((a + out * ends[0], b + out * ends[1]))
    made = [paper.meet(*sides[i - 1], *sides[i]) for i in range(4)]
    if any(one is None for one in made):
        return None
    made = np.array(made)
    return made if np.linalg.norm(made - quad, axis=1).max() <= 3 * reach + 3 else None


def find(image, rough=None):
    """Углы листа в долях кадра или None. rough — пятно, найденное по яркости: если его края
    подтвердились, оно и есть лист."""
    return search(field(image), rough)


def search(seen, rough=None):
    from . import paper
    force, gx, gy, clean, ink = seen
    high, wide = force.shape
    size = np.array([wide, high], float)
    near = ndimage.maximum_filter(force, 3)
    if rough is not None:
        gone = outside(rough)
        marks = supports(near, np.asarray(rough) * size - .5)
        if sum(gone) == 1:                      # лист чуть не влез одной стороной: там краю взяться неоткуда
            marks = [m for m, off in zip(marks, gone) if not off]
        if min(marks) >= WEAK and np.mean(marks) >= SURE:
            return np.asarray(rough, float)
    # лист мог не влезть: тогда его стороной служит край кадра
    stand = lines(force, gx, gy, True) + [(0.0, 0.0), (0.0, wide - 1.0)]
    lie = lines(force, gx, gy, False) + [(0.0, 0.0), (0.0, high - 1.0)]
    borders = len(stand) - 2, len(lie) - 2
    made = []
    for i, (m1, x1) in enumerate(stand):
        for i2, (m2, x2) in list(enumerate(stand))[i + 1:]:
            if abs(x1 - x2) < .25 * wide:
                continue
            left, right = ((m1, x1, i), (m2, x2, i2)) if x1 < x2 else ((m2, x2, i2), (m1, x1, i))
            for j, (n1, y1) in enumerate(lie):
                for j2, (n2, y2) in list(enumerate(lie))[j + 1:]:
                    if abs(y1 - y2) < .25 * high:
                        continue
                    top, low = ((n1, y1, j), (n2, y2, j2)) if y1 < y2 else ((n2, y2, j2), (n1, y1, j))
                    off = [top[2] >= borders[1], right[2] >= borders[0], low[2] >= borders[1], left[2] >= borders[0]]
                    if sum(off) > 2:
                        continue
                    quad = np.array([cross(s[:2], l[:2], wide, high) for s, l in ((left, top), (right, top), (right, low), (left, low))])
                    if quad.min() < -.06 * high or (quad > size * 1.06).any():
                        continue
                    part = paper.area(quad) / (wide * high)
                    if part < .15 or not paper.regular(quad):
                        continue
                    marks = [AWAY if o else m for o, m in zip(off, supports(near, quad))]
                    if min(marks) < WEAK or np.mean(marks) < SURE:
                        continue
                    made.append((first_look(marks, part, off), len(made), quad))
    best = None
    for first, _, quad in sorted(made, key=lambda one: -one[0])[:60]:       # дорогие проверки — только лучшим
        if best is not None and first <= best[0]:
            break
        score = close_look(clean, ink, quad, first)
        if score is not None and (best is None or score > best[0]):
            best = score, quad
    if best is None:            # прямых не нашлось: пятну верим, если это не весь стол
        return None if rough is None or sum(outside(rough)) > 1 else np.asarray(rough, float)
    return np.clip((best[1] + .5) / size, 0, 1)


class Holder:
    """Рамка держится за свой лист: в новом кадре ищем край рядом с прошлым местом, а весь кадр
    перебираем изредка. На другое место рамка уходит, только если оно лучше несколько раз подряд."""
    EVERY, NEAR, BETTER = 5, .03, .05

    def __init__(self):
        self.quad, self.rival, self.votes, self.tick = None, None, 0, 0

    def look(self, image, rough):
        """rough() — пятно по яркости; считаем его, только когда перебираем весь кадр."""
        seen = field(image)
        size = np.array(seen[0].shape[::-1], float)
        points = lambda quad: quad * size - .5
        share = lambda quad: np.clip((quad + .5) / size, 0, 1)
        own, sure = None, None
        if self.quad is not None:
            moved = settle(seen, points(self.quad), 6)
            sure = None if moved is None else weigh(seen, moved)
            own = None if sure is None else share(moved)
        self.tick += 1
        if own is not None and self.tick % self.EVERY and not self.votes:      # появился соперник — проверяем его сразу
            self.quad = own
            return own
        got = search(seen, rough())
        if got is not None:
            exact = settle(seen, points(got), 3)
            if exact is not None and weigh(seen, exact) is not None:
                got = share(exact)
        if got is None:
            self.rival, self.votes = None, 0
            if own is not None:
                self.quad = own
            return own
        if self.quad is None or np.abs(got - (self.quad if own is None else own)).max() < self.NEAR:
            self.rival, self.votes, self.quad = None, 0, got if own is None else own
            return self.quad
        same = self.rival is not None and np.abs(got - self.rival).max() < .04
        better = own is None or (weigh(seen, points(got)) or 0) > sure + self.BETTER
        self.votes, self.rival = (self.votes + 1 if same else 1, got) if better else (0, None)
        if self.votes >= (2 if own is None else 3):
            self.quad, self.rival, self.votes = got, None, 0
        elif own is not None:
            self.quad = own
        return self.quad


def cross(stand, lie, wide, high):
    """Где стоячая прямая x = m(y−h/2)+a встречает лежачую y = n(x−w/2)+b."""
    m, a = stand
    n, b = lie
    x = (m * (b - n * wide / 2 - high / 2) + a) / (1 - m * n)
    return x, n * (x - wide / 2) + b
