"""Лист по краям: белая бумага на светлом столе яркостью почти не отличается, зато её края — четыре
длинные прямые. Собираем прямые, перебираем четвёрки и берём ту, под которой края есть по всей длине.

Тот же расчёт живёт на телефоне (camera.html, поиск «lines»): меняешь здесь — меняй и там."""
import numpy as np
from PIL import Image
from scipy import ndimage

LONG = 240
WIPE = 9                        # окно, которым стираем строки, линейки и ноты: иначе их принимали за край листа
SLOPES = np.arange(-.5, .501, .025)
KEEP = 11                       # прямых каждого направления в переборе
AWAY = .62                      # сторона за кадром: края не видно, но и против ничего
WEAK, SURE = .5, .74            # сторона хуже всех и в среднем: доля длины, где край правда виден


def field(image):
    """Сила краёв 0…1 (слабый край бумаги считаем почти как сильный), их направление и сам чистый кадр."""
    k = LONG / max(image.size)
    small = image.convert("RGB").resize((max(8, round(image.width * k)), max(8, round(image.height * k))), Image.BOX)
    data = np.asarray(small, np.float32)
    clean = np.stack([ndimage.gaussian_filter(ndimage.minimum_filter(ndimage.maximum_filter(data[..., n], WIPE), WIPE), 1, truncate=3)
                      for n in range(3)], -1)
    across = (np.roll(clean, -1, 1) - np.roll(clean, 1, 1)) / 2
    down = (np.roll(clean, -1, 0) - np.roll(clean, 1, 0)) / 2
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


def find(image, rough=None):
    """Углы листа в долях кадра или None. rough — пятно, найденное по яркости: если его края
    подтвердились, оно и есть лист."""
    from . import paper
    force, gx, gy, clean, ink = field(image)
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
                    made.append((np.mean(marks) + .5 * min(marks) + .15 * part - .08 * sum(off), len(made), quad))
    best = None
    for score, _, quad in sorted(made, key=lambda one: -one[0])[:60]:       # дорогие проверки — только лучшим
        if best is not None and score <= best[0]:
            break
        if bright(clean, quad) <= .84:          # фото и рамка внутри листа темнее бумаги вокруг
            continue
        score -= .25 * max(0, .96 - even(clean, quad)) + 1.2 * left_out(ink, quad)
        if best is None or score > best[0]:
            best = score, quad
    if best is None:            # прямых не нашлось: пятну верим, если это не весь стол
        return None if rough is None or sum(outside(rough)) > 1 else np.asarray(rough, float)
    return np.clip((best[1] + .5) / size, 0, 1)


def cross(stand, lie, wide, high):
    """Где стоячая прямая x = m(y−h/2)+a встречает лежачую y = n(x−w/2)+b."""
    m, a = stand
    n, b = lie
    x = (m * (b - n * wide / 2 - high / 2) + a) / (1 - m * n)
    return x, n * (x - wide / 2) + b
