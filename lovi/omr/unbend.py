"""Гнутая страница → ровная: линейки выпрямляются по ним же самим, до того как лист увидит нейросеть.

На снимке книга выгнута, и строка уходит вверх или вниз на полпромежутка: ноты съезжают на соседнюю линейку, а черта
системы теряется. Ищем пять равных линеек в узких полосках, ведём каждый стан через весь лист и сдвигаем столбцы
точек так, чтобы он лёг ровно. Линеек не видно или лист и так ровный — не трогаем ничего."""
import numpy as np

STRIPS = 56                 # на столько узких полосок делим лист поперёк
LEAST = .12                 # изгиб меньше этой доли промежутка сеть и не заметит


def lines(gray):
    """(полоска, строка) → есть ли тут линейка. Линейка темнее бумаги и сверху, и снизу от себя.

    В полоске берём середину по столбцам, а не среднее: головки, штили и рёбра занимают меньше половины
    столбцов и до ответа не доходят, даже когда линейка бледная и толщиной в одну точку."""
    from scipy.ndimage import gaussian_filter1d, uniform_filter1d
    high, wide = gray.shape
    g = gaussian_filter1d(gray.astype(np.float32), .6, axis=0)
    g = uniform_filter1d(g, 5, axis=1)
    d = max(2, int(round(high / 800)))
    up, down = np.roll(g, d, axis=0), np.roll(g, -d, axis=0)
    dark = np.clip(np.minimum(up, down) - g, 0, None)
    dark[:d], dark[-d:] = 0, 0
    edges = np.linspace(0, wide, STRIPS + 1).astype(int)
    rows = np.stack([np.quantile(dark[:, a:b:2], .45, axis=1) for a, b in zip(edges, edges[1:])])
    top = np.percentile(rows, 99.5)
    return np.clip(rows / max(1e-3, top), 0, 1.3), (edges[:-1] + edges[1:]) / 2


def space(rows):
    """Промежуток между линейками: на такой сдвиг рисунок линеек ложится сам на себя лучше всего."""
    high = rows.shape[1]
    most = min(90, high // 8)
    match = np.array([float((rows[:, :-k] * rows[:, k:]).mean()) for k in range(1, most)])
    k = int(match[4:].argmax()) + 4
    if match[k] < 1e-6:
        return 0.0
    low, here, over = match[k - 1], match[k], match[min(k + 1, most - 2)]
    bow = low - 2 * here + over
    return k + 1 + (.5 * (low - over) / bow if bow < 0 else 0)


def comb(rows, sp):
    """(полоска, строка) → насколько здесь середина стана: пять линеек через равные промежутки."""
    from scipy.ndimage import gaussian_filter1d
    rows = gaussian_filter1d(rows, max(.7, .09 * sp), axis=1)
    at = np.arange(rows.shape[1])
    best = np.zeros_like(rows)
    for scale in (.97, 1.0, 1.03):
        teeth = np.stack([np.stack([np.interp(at + (k - 2) * sp * scale, at, row, 0, 0) for k in range(5)]) for row in rows])
        # одна линейка может пропасть под лигой, но не две; а с пятью путь всегда лучше, чем съехавший на строку
        best = np.maximum(best, .5 * np.sort(teeth, axis=1)[:, 1] + .5 * teeth.mean(axis=1))
    return best


def follow(score, sp):
    """Станы листа: [(середина по каждой полоске, вес)]."""
    count, high = score.shape
    field, staves = score.copy(), []
    reach, wipe = max(1, int(round(.3 * sp))), int(round(3.2 * sp))
    shift = np.arange(-reach, reach + 1)
    fine = .15 * (shift / reach) ** 2
    floor = .38 * np.percentile(score.max(axis=1), 80)
    for _ in range(40):
        # лучший путь слева направо: у каждой полоски своя строка, соседние почти на одной высоте
        cost = np.zeros((count, high), np.float32)
        back = np.zeros((count, high), np.int16)
        cost[0] = field[0]
        for n in range(1, count):
            pad = np.pad(cost[n - 1], reach, constant_values=-1e9)
            options = np.stack([pad[reach + s:reach + s + high] for s in shift]) - fine[:, None] * floor * 4
            k = options.argmax(axis=0)
            back[n] = shift[k]
            cost[n] = field[n] + options[k, np.arange(high)]
        y = int(cost[-1].argmax())
        way = np.zeros(count, int)
        for n in range(count - 1, -1, -1):
            way[n] = y
            if n:
                y = int(np.clip(y + back[n][y], 0, high - 1))
        weight = field[np.arange(count), way]
        if (weight > floor).mean() < .25:
            break
        staves.append((way.astype(float), np.where(weight > floor, weight, 0)))
        for n, y in enumerate(way):
            field[n, max(0, y - wipe):y + wipe + 1] = 0
    return sorted(staves, key=lambda one: np.average(one[0], weights=one[1]))


def smooth(way, weight):
    """Плавная кривая стана: сплайн по полоскам, выбросы не в счёт."""
    n = np.arange(len(way), dtype=float) / max(1, len(way) - 1) * 2 - 1
    good = weight > 0
    order = min(7, max(1, int(good.sum()) // 4))
    fit = None
    for _ in range(3):
        if good.sum() < order + 2:
            break
        fit = np.polynomial.chebyshev.Chebyshev.fit(n[good], way[good], order, w=np.sqrt(weight[good]), domain=(-1, 1))
        off = np.abs(fit(n) - way)
        good = (weight > 0) & (off <= max(1.0, 2.5 * np.median(off[good])))
    if fit is None:
        return np.full(len(way), np.average(way, weights=weight + 1e-6))
    line = fit(n)
    seen = np.flatnonzero(weight > 0)
    line[:seen[0]], line[seen[-1] + 1:] = line[seen[0]], line[seen[-1]]     # за краем стана кривую не выдумываем
    return line


def bend(gray):
    """(кривые станов, середины полосок, промежуток) или None."""
    rows, xs = lines(gray)
    sp = space(rows)
    if sp < 5:
        return None
    ways = []
    for way, weight in follow(comb(rows, sp), sp):
        line = smooth(way, weight)
        good = weight > 0
        if np.median(np.abs(line - way)[good]) < .3 * sp and np.ptp(line) < 4 * sp:     # лига и ребро так ровно не идут
            ways.append(line)
    return (np.stack(ways), xs, sp) if ways else None


def staves(gray):
    """Станы ровного листа: [(верх, низ, слева, справа)] или []. Каждый стан ведём через весь лист, поэтому бледные,
    перечёркнутые рёбрами и короткие линейки не теряются, а рамкам сети верить не нужно."""
    rows, xs = lines(gray)
    sp = space(rows)
    if sp < 5:
        return []
    out = []
    for way, weight in follow(comb(rows, sp), sp):
        line = smooth(way, weight)
        good = np.flatnonzero(weight > 0)
        if np.median(np.abs(line - way)[good]) >= .3 * sp or np.ptp(line) >= 1.2 * sp or len(good) < .3 * len(way):
            continue
        runs = np.split(good, np.flatnonzero(np.diff(good) > 4) + 1)        # отдельная полоска на полях — не стан
        run = max(runs, key=len)
        half = (xs[1] - xs[0]) / 2
        mid = float(np.average(way[run], weights=weight[run]))
        out.append((mid - 2 * sp, mid + 2 * sp, float(xs[run[0]] - half), float(xs[run[-1]] + half), float(weight.sum())))
    # ряд высоких нот на добавочных линейках похож на стан, но станы впритык не печатают
    kept = [a for a in out if not any(b is not a and abs(a[0] - b[0]) < 5.5 * sp and b[4] > a[4] for b in out)]
    return [one[:4] for one in kept]


def straight(image):
    """Картинка «L» с ровными линейками; уже ровная возвращается как есть."""
    from PIL import Image
    from scipy.ndimage import map_coordinates
    gray = np.asarray(image.convert("L"))
    found = bend(gray)
    if found is None:
        return image
    ways, xs, sp = found
    home = np.median(ways, axis=1)
    off = ways - home[:, None]
    if np.abs(off).max() < LEAST * sp:
        return image
    high, wide = gray.shape
    order = np.argsort(home)
    home, off = home[order], off[order]
    columns = np.stack([np.interp(np.arange(wide), xs, row) for row in off])         # стан × столбец
    rows = np.arange(high, dtype=float)
    k = np.clip(np.searchsorted(home, rows) - 1, 0, max(0, len(home) - 2))
    if len(home) > 1:
        t = np.clip((rows - home[k]) / np.maximum(1.0, home[k + 1] - home[k]), 0, 1)[:, None]
        move = columns[k] * (1 - t) + columns[k + 1] * t
    else:
        move = np.repeat(columns, high, axis=0)
    out = map_coordinates(gray.astype(np.float32), [rows[:, None] + move, np.broadcast_to(np.arange(wide, dtype=float), (high, wide))],
                          order=3, mode="nearest")
    return Image.fromarray(np.clip(out + .5, 0, 255).astype(np.uint8))
