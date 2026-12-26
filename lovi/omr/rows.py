"""Куда на листе идут строки: по самим строкам видно, где бумага выгнулась, даже если её край потерян.

Лист делим на узкие полоски поперёк. Соседние полоски сдвигаем друг к другу под разными наклонами: под верным
наклоном полосы строк, нотных линеек или таблицы складываются, под чужим гасят друг друга. Из наклонов по всему
листу собирается гладкое поле сдвигов. Где строк нет (картинка, пустое поле), поле молчит и лист не трогает."""
import numpy as np
from PIL import Image
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

SIDE = 1200                 # длинная сторона листа для разбора
STRIPS, WINDOW = 60, 9      # полосок поперёк и сколько из них сравниваем за раз
MOST = .40                  # самый крутой наклон строки, который ищем: 22°
CELLS = 24, 18              # узлов поля по высоте и ширине
STIFF = .02                 # насколько поле упрямо: бумага гнётся плавно
LEAST = .25                 # градусов: наклон строк мельче глазу не виден
TRUST = .06                 # столько уверенных мест на листе нужно, чтобы вообще судить о строках


def ink(image, side=SIDE):
    """Чернила без света и теней, 0…½: жирный заголовок не перекрикивает мелкий текст."""
    from . import paper
    data = paper.grey(image, side)
    light = ndimage.gaussian_filter(ndimage.maximum_filter(data, 15), 6)
    return np.clip(1 - data / np.maximum(light, 1), 0, .5)


def slopes(marks, most=MOST, step=.03):
    """(x, y, наклон, вера) по сетке; x и y в точках marks."""
    high, wide = marks.shape
    edges = np.linspace(0, wide, STRIPS + 1).astype(int)
    total = np.cumsum(np.pad(marks, ((0, 0), (1, 0))), 1, dtype=np.float32)
    strips = np.ascontiguousarray(((total[:, edges[1:]] - total[:, edges[:-1]]) / np.diff(edges)).T, np.float32)
    strips = ndimage.gaussian_filter1d(strips, 1.1, axis=1, order=1)
    pitch, half = wide / STRIPS, WINDOW // 2
    tries = np.arange(-round(most / step), round(most / step) + 1) * step
    rows = np.arange(int(high / 160), high, max(4, high // 80))
    reach = max(2, high // 75)
    top, low_ = np.maximum(rows - reach, 0), np.minimum(rows + reach + 1, high)

    def around(power):              # сумма по высоте рядом с каждой строкой сетки
        run = np.cumsum(np.pad(power, ((0, 0), (1, 0))), 1, dtype=np.float64)
        return (run[:, low_] - run[:, top]).astype(np.float32)
    edge = int(most * half * pitch) + 3
    room = np.pad(strips, ((0, 0), (edge, edge)))
    agree = np.zeros((len(tries), STRIPS, len(rows)), np.float32)
    for n, slope in enumerate(tries):       # полоски окна, сдвинутые под этот наклон, складываем
        whole = strips.copy()
        for k in range(1, half + 1):
            shift = slope * k * pitch
            low = int(np.floor(shift))
            part = np.float32(shift - low)
            at = edge + low
            whole[:-k] += room[k:, at:at + high] * (1 - part) + room[k:, at + 1:at + 1 + high] * part
            at = edge - low
            whole[k:] += room[:-k, at:at + high] * (1 - part) + room[:-k, at - 1:at - 1 + high] * part
        agree[n] = around(whole * whole)
    one = around(strips * strips)
    count = np.array([min(STRIPS, n + half + 1) - max(0, n - half) for n in range(STRIPS)], np.float32)[:, None]
    power = np.stack([one[max(0, n - half):n + half + 1].sum(0) for n in range(STRIPS)])
    agree /= count * power + 1e-6                           # 1 — полоски совпали точь-в-точь, 1/count — ничего общего
    best = agree.argmax(0)
    inner = np.clip(best, 1, len(tries) - 2)
    pick = lambda d: np.take_along_axis(agree, (inner + d)[None], 0)[0]
    low, here, over = pick(-1), pick(0), pick(1)
    bow = low - 2 * here + over
    slope = tries[inner] + step * np.where(bow < -1e-6, np.clip(.5 * (low - over) / np.minimum(bow, -1e-6), -1, 1), 0)
    usual = np.median(agree, 0) if most > .3 else 1 / count + .08
    sure = np.clip((here - usual - .10) / .25, 0, 1) * (here > 1.8 / count + .1) * (best == inner)
    sure = sure * np.clip(power / count / (2 * reach) / 5e-5 - .6, 0, 1)       # гладкая картинка почти без чернил
    x = np.broadcast_to((np.arange(STRIPS)[:, None] + .5) * pitch, slope.shape)
    return x, np.broadcast_to(rows[None].astype(float), slope.shape), slope, sure


def field(x, y, slope, sure, size):
    """Наклоны → сдвиги в узлах CELLS (точки по высоте): строка с высоты y лежит на y + сдвиг."""
    high, wide = size
    rows, cols = CELLS
    gx, gy = np.clip(x / wide * (cols - 1), 0, cols - 1.001), np.clip(y / high * (rows - 1), 0, rows - 1.001)
    keep = sure > .05
    gx, gy, slope, sure = gx[keep], gy[keep], slope[keep], sure[keep]
    c, r = gx.astype(int), gy.astype(int)
    fy = gy - r
    cell = wide / (cols - 1)
    n = np.arange(len(c))
    node = lambda i, j: i * cols + j
    look = sparse.csr_matrix((np.concatenate([-(1 - fy), 1 - fy, -fy, fy]) / cell,
                              (np.tile(n, 4), np.concatenate([node(r, c), node(r, c + 1), node(r + 1, c), node(r + 1, c + 1)]))),
                             shape=(len(n), rows * cols))
    bend = lambda count: sparse.diags([1., -2., 1.], [0, 1, 2], shape=(count - 2, count))
    turn = lambda count: sparse.diags([-1., 1.], [0, 1], shape=(count - 1, count))
    flat = sparse.vstack([sparse.kron(sparse.eye(rows), bend(cols)), 1.6 * sparse.kron(bend(rows), sparse.eye(cols)),
                          1.4 * sparse.kron(turn(rows), turn(cols))]) / cell
    middle = sparse.kron(sparse.eye(rows), np.full((1, cols), 1 / cols)) / cell       # высота строки в среднем прежняя
    amount = max(1.0, sure.sum())
    stay = STIFF * amount / 60 * (flat.T @ flat) + amount / 60 * (middle.T @ middle)
    weight = sure.copy()
    made = np.zeros(rows * cols)
    for scale in (.10, .05, .03, .02):                      # чужие наклоны (подпись, рисунок) постепенно теряют голос
        made = spsolve((look.T @ sparse.diags(weight) @ look + stay).tocsc(), look.T @ (weight * slope))
        weight = sure / (1 + ((look @ made - slope) / scale) ** 2)
    return made.reshape(rows, cols)


def spread(move, x, y):
    """Поле в долях листа (узлы CELLS) → сдвиг в точках (x, y долями)."""
    rows, cols = move.shape
    at = [np.clip(y, 0, 1) * (rows - 1), np.clip(x, 0, 1) * (cols - 1)]
    return ndimage.map_coordinates(move, at, order=1 if min(move.shape) < 4 else 3, mode="nearest")


def bent(marks, move):
    """marks, расправленные полем move."""
    high, wide = marks.shape
    v, u = np.mgrid[:high, :wide]
    shift = np.asarray(Image.fromarray(spread(move, *np.meshgrid(np.linspace(0, 1, 49), np.linspace(0, 1, 65))).astype(np.float32))
                       .resize((wide, high), Image.BILINEAR)) * high
    return ndimage.map_coordinates(marks, [v + shift, u], order=1, mode="constant")


def wave(found):
    """Ответ slopes → (средний наклон строк в градусах, какая доля листа о нём говорит)."""
    _, _, slope, sure = found
    return float(np.degrees(np.arctan((sure * np.abs(slope)).sum() / max(1e-6, sure.sum())))), float(sure.mean())


def even(found):
    """Какая доля говорящих мест говорит «ровно»."""
    _, _, slope, sure = found
    return float((sure * np.exp(-(slope / .02) ** 2)).sum() / max(1e-6, sure.sum()))


def level(marks, found=None, rounds=6):
    """Поле, которое кладёт строки ровно: доли листа в узлах CELLS. None — строк не видно, и так ровно или вышло не лучше."""
    high, wide = marks.shape
    found = found or slopes(marks)
    before, seen = wave(found)
    if seen < TRUST or before < LEAST:
        return None
    was = even(found)
    v, u = np.meshgrid(np.linspace(0, 1, CELLS[0]), np.linspace(0, 1, CELLS[1]), indexing="ij")
    best, move, rough = None, np.zeros(CELLS), before
    for n in range(rounds):
        more = field(*found, (high, wide)) / high
        steep = lambda one: np.diff(one, axis=0) * (CELLS[0] - 1)
        while True:
            made = more + spread(move, u, v + more)
            pull = steep(made)
            if pull.min() > -.45 and pull.max() < .7 and np.abs(made).max() < .3 or np.abs(more).max() < 1e-4:
                break
            more = more * .7                                # бумага так не тянется: идём к цели шагом поменьше
        move = made
        found = slopes(bent(marks, move), *((MOST, .03) if rough > 2.5 else (.12, .015)))
        after, still = wave(found)
        rough = min(rough, after)                           # узким поиском начали — широким уже не меряем: числа разойдутся
        if still < .7 * seen or best is not None and after > .93 * best[0]:
            break
        best = after, move
        if after < .15:
            break
    if best is None or np.abs(best[1]).max() < .0012:
        return None
    # картинка и почерк тоже складываются в «строки», но ровно не ложатся; печать ложится почти вся
    now = even(slopes(bent(marks, best[1])))
    if now < (.94 if was > .8 else .6 if was < .2 else .7 if seen > .4 else .8) or now - was < .6 * (1 - was):
        return None
    return best[1]


def crooked(data):
    """Строки на готовой странице так и не легли: снимок лучше повторить. data — серая страница."""
    found = slopes(ink(Image.fromarray(data.clip(0, 255).astype(np.uint8)), 1000))
    return wave(found)[1] > .35 and even(found) < .45


def turn(found, loose=False):
    """На сколько градусов повёрнут весь лист целиком. 0 — ровно или строки идут вразнобой: тогда это изгиб.
    loose — рамки листа нет, и общий наклон почти наверняка поворот."""
    _, _, slope, sure = found
    keep = sure > .3
    if keep.sum() < 40:
        return 0.0
    order = np.argsort(slope[keep])
    share = np.cumsum(sure[keep][order])
    low, middle, high = (slope[keep][order][np.searchsorted(share, share[-1] * q)] for q in (.12, .5, .88))
    return float(np.degrees(np.arctan(middle))) if abs(middle) > .006 and high - low < (.06 if loose else .012) else 0.0


def room(marks, move):
    """Сколько страницы добавить сверху и снизу (в долях), чтобы выпрямленные строки не ушли за край."""
    high, wide = marks.shape
    x = (np.arange(wide) + .5) / wide
    dark = ndimage.uniform_filter(marks, (3, 3)) > .12
    rim, most = int(.012 * high), int(.16 * high)
    out = []
    for up in (True, False):
        shift = spread(move, x, np.full(wide, 0. if up else 1.)) * high * (1 if up else -1)    # столько строк столбца не попало бы на лист
        deep = np.where(dark[rim:most] if up else dark[::-1][rim:most], np.arange(rim, most)[:, None], most).min(0)  # до первых чернил от края
        solid = (dark if up else dark[::-1])[rim:rim + int(.03 * high)].mean(0) > .8       # тёмное от самого края — стол, а не буквы
        need = np.where((deep < shift) & ~solid, shift - deep, 0)
        need = np.sort(need[int(.015 * wide):-int(.015 * wide)])[::-1][:max(4, wide // 100)].min()
        out.append(float(min(.12, (need + .012 * high) / high)) if need > 1 else 0.0)
    return tuple(out)


def lean(marks):
    """Насколько поля завалены: (слева, справа) — сдвиг в долях ширины на всю высоту листа. None — стоят прямо.

    Абзацы и пункты начинаются с разных мест, но все их отступы идут параллельно: ищем наклон, под которым
    начала строк собираются в самые высокие столбики."""
    high, wide = marks.shape
    soft = ndimage.uniform_filter1d(ndimage.uniform_filter1d(marks, 3, axis=0), max(3, wide // 60), axis=1) > .05
    soft[:, :wide // 80], soft[:, -(wide // 80):] = False, False
    strong = ndimage.gaussian_filter1d(marks.mean(1), 1.2)
    peaks = np.flatnonzero((strong > np.roll(strong, 1)) & (strong >= np.roll(strong, -1)) & (strong > .15 * np.percentile(strong, 95)))
    peaks = [y for y in peaks if soft[y].sum() > .08 * wide]
    if len(peaks) < 9:
        return None
    y = np.array(peaks) / high - .5
    made, found = [], False
    for side in (0, 1):
        x = np.array([(np.flatnonzero(soft[p])[0] if side == 0 else np.flatnonzero(soft[p])[-1]) for p in peaks]) / wide
        tries = np.arange(-.16, .1601, .004)
        close = .006
        def score(a):
            off = x - a * y
            near = np.exp(-.5 * ((off[:, None] - off[None]) / close) ** 2).sum(1)
            return float((near ** 2).sum())
        power = np.array([score(a) for a in tries])
        best = int(power.argmax())
        a = float(tries[best])
        off = x - a * y
        near = np.abs(off[:, None] - off[None]) < 2 * close
        group = near[near.sum(1).argmax()]
        # правый край обычно рваный: верим ему, только когда набор выключен по ширине
        good = (abs(a) > .007 and power[best] > (1.35, 2)[side] * power[len(tries) // 2] and group.sum() >= max(8, (.35, .55)[side] * len(y))
                and np.ptp(y[group]) > .4 and 0 < best < len(tries) - 1)
        if good:
            a = float(np.polyfit(y[group], x[group], 1)[0])
        made.append(a if good else 0.0)
        found = found or good
    return tuple(made) if found else None
