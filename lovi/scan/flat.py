"""Лист из фото — ровно, даже если бумага загнулась, а её край потерялся.

Три опоры, и каждая проверяет остальные. Углы листа находит сеть. Край бумаги уточняет каждую сторону, но только
там, где он правда виден: дальше кривая идёт прямо к углу. Строки, линейки нот и таблиц показывают изгиб внутри
листа. Побеждает раскладка, на которой строки ровнее; ничего не помогло — остаётся простая перспектива."""
import numpy as np
from PIL import Image
from scipy import ndimage

from ..omr import leaf, paper, rows

AROUND = .055, .13      # столько вокруг листа смотрим, в долях стороны: рядом, а не нашли — шире
SAMPLES = 72
MOST = 3600
LOOK = 1100             # длинная сторона листа, на котором меряем строки
SIDES = "top", "bottom", "left", "right"


def size_of(image, quad, most=MOST):
    points = np.asarray(quad, float) * image.size
    side = lambda a, b: float(np.linalg.norm(points[a] - points[b]))
    wide, high = max(side(0, 1), side(3, 2)), max(side(0, 3), side(1, 2))
    long_, short = max(wide, high), max(1.0, min(wide, high))
    if 1.2 < long_ / short < 1.56:        # почти А4 — значит, А4: высоту съела перспектива
        wide, high = (short, short * 1.4142) if high > wide else (short * 1.4142, short)
    k = min(1.0, most / max(wide, high))
    return max(32, round(wide * k)), max(32, round(high * k))


def matrix(image, quad):
    """Доли листа → точки фото (проективное 3×3)."""
    return np.append(paper.solve(np.asarray(quad, float) * image.size, (1, 1)), 1).reshape(3, 3)


def through(m, x, y):
    w = m[2, 0] * x + m[2, 1] * y + m[2, 2]
    return (m[0, 0] * x + m[0, 1] * y + m[0, 2]) / w, (m[1, 0] * x + m[1, 1] * y + m[1, 2]) / w


def border(strip):
    """strip — полоса поперёк края: столбцы вдоль стороны, строки снаружи внутрь. Где начинается бумага.

    Возвращает (место края в долях полосы, насколько верим) по столбцам."""
    high = strip.shape[0]
    near = max(2, high // 14)
    total = np.cumsum(np.vstack([np.zeros((1, strip.shape[1])), strip]), 0)
    rows = np.arange(near, high - near)
    inside = (total[rows + near] - total[rows]) / near
    outside = (total[rows] - total[rows - near]) / near
    gain = (inside - outside) / np.maximum(inside, 30)
    far = np.abs(rows / high - .5) * 2
    gain = gain * np.exp(-(far / .85) ** 4)[:, None]
    best = gain.argmax(0)
    power = gain[best, np.arange(strip.shape[1])]
    return rows[best] / high, np.clip((power - .10) / .15, 0, 1)


STEPS = 1e7, 1e7, 1e4, 300, 30


def curve(places, trust, pull=.03):
    """Гладкая кривая через край, от угла до угла. Где края не видно, она не выдумывает: возвращается к прямой между углами."""
    if (trust > .3).mean() < .3:
        return np.zeros(SAMPLES)
    count = len(places)
    bow = np.diff(np.eye(count), 2, axis=0)
    line = np.polynomial.polynomial.polyfit
    t = np.linspace(-1, 1, count)
    weight, made = trust.copy(), None
    for stiff in STEPS:             # сначала прямая, изгиб — только если он там на самом деле
        made = np.linalg.solve(np.diag(weight + pull * (trust < .3)) + stiff * bow.T @ bow + 1e-6 * np.eye(count), weight * places)
        off = np.abs(places - made)
        scale = max(.0012, 1.5 * float(np.median(off[trust > .3])))
        weight = trust / (1 + (off / scale) ** 2)
    straight = np.polynomial.polynomial.polyval(t, line(t, places, 1, w=weight + 1e-4))
    if np.abs(made - straight)[trust > .3].max() <= .0022:      # прямая сторона: углам верим меньше, чем краю
        return np.clip(straight, -.02, .02) if np.abs(straight).max() > .02 and (trust > .3).mean() < .6 else straight
    return made


def edge(small, m, k, name, around):
    """Один край листа: (поправка в долях листа, какая часть края видна)."""
    along, deep = np.linspace(.015, .985, SAMPLES), np.linspace(-around, around, 90)
    a, b = np.meshgrid(along, deep)
    x, y = {"top": (a, b), "bottom": (a, 1 - b), "left": (b, a), "right": (1 - b, a)}[name]
    px, py = through(m, x, y)
    px, py = px / k, py / k
    strip = ndimage.map_coordinates(small, [py, px], order=1, mode="nearest")
    place, trust = border(ndimage.uniform_filter1d(strip, 3, axis=1))
    # край снимка — не край бумаги: где полоса вышла за кадр, судить не о чем
    out = (px < 1) | (py < 1) | (px > small.shape[1] - 2) | (py > small.shape[0] - 2)
    trust = trust * ~out[np.clip((place * 90).round().astype(int), 0, 89), np.arange(SAMPLES)]
    place = place * 2 * around - around
    found = curve(place, trust)
    near = (trust > .3) & (np.abs(place - found) < .006)
    return found, float(near.mean())


def sides(image, quad):
    """Поправки края в долях листа: верх, низ (по ширине), лево, право (по высоте) — и насколько каждый виден."""
    m, k = matrix(image, quad), max(1, max(image.size) // 1500)
    small = np.asarray(image.convert("L").reduce(k), np.float32)
    out, seen = [], []
    for name in SIDES:
        found, share = edge(small, m, k, name, AROUND[0])
        if share < .9 or np.abs(found).max() > .75 * AROUND[0]:     # лист загнулся сильнее обычного или рамка стоит неточно
            wide, more = edge(small, m, k, name, AROUND[1])
            if more > max(.45, share + .08):
                found, share = wide, more
        out.append(found if name in ("top", "left") else -found)
        seen.append(share)
    return out, seen


def holds(image, quad):
    """Лежит ли лист в этой рамке на самом деле: хотя бы у трёх сторон рядом виден край бумаги."""
    return sum(share > .5 for share in sides(image, quad)[1]) >= 3


class Lay:
    """Раскладка: где на фото лежит каждая точка ровной страницы. Все правки складываются здесь, а фото
    пересчитывается один раз, поэтому буквы не мылятся."""

    def __init__(self, image, quad, size, bends=None):
        self.m, self.size, self.bends = matrix(image, quad), size, bends
        self.ends = (0.0, 0.0, 1.0, 1.0)        # докуда точно бумага: слева, сверху, справа, снизу
        self.turn, self.move, self.lean, self.room = 0.0, None, None, (0.0, 0.0)

    def copy(self, **new):
        made = object.__new__(Lay)
        made.__dict__.update(self.__dict__, **new)
        return made

    def at(self, u, v):
        x, y = u, v * (1 + sum(self.room)) - self.room[0]
        if self.lean is not None:               # поля: левый и правый край строк встают вертикально
            left, right = (a * (y - .5) for a in self.lean)
            x = x + left * (1 - x) + right * x
        if self.move is not None:
            y = y + rows.spread(self.move, x, y)
        if self.turn:
            wide, high = self.size
            c, s = np.cos(np.radians(self.turn)), np.sin(np.radians(self.turn))
            dx, dy = (x - .5) * wide, (y - .5) * high
            x, y = (c * dx - s * dy) / wide + .5, (s * dx + c * dy) / high + .5
        x, y = np.clip(x, self.ends[0], self.ends[2]), np.clip(y, self.ends[1], self.ends[3])       # за листом стол: повторяем край бумаги
        if self.bends is not None:
            top, bottom, left, right = self.bends
            inset, along = .0022, np.linspace(0, 1, SAMPLES)
            line = lambda one, t: np.interp(t, along, one)
            x, y = (x + (1 - x) * (line(left, y) + inset) + x * (line(right, y) - inset),
                    y + (1 - y) * (line(top, x) + inset) + y * (line(bottom, x) - inset))
        return through(self.m, x, y)

    def draw(self, image, size=None, cells=(60, 44)):
        """Страница этого размера; cells — на сколько плиток делим по высоте и ширине."""
        size = size or (self.size[0], round(self.size[1] * (1 + sum(self.room))))
        ex, ey = (np.round(np.linspace(0, side, n + 1)).astype(int) for side, n in zip(size, cells[::-1]))
        px, py = self.at(*np.meshgrid(ex / size[0], ey / size[1]))
        px, py = np.clip(px, .5, image.width - 1.5), np.clip(py, .5, image.height - 1.5)       # за кадром чернота: тянем последний ряд точек
        mesh = [((int(ex[c]), int(ey[r]), int(ex[c + 1]), int(ey[r + 1])),
                 (px[r, c], py[r, c], px[r + 1, c], py[r + 1, c], px[r + 1, c + 1], py[r + 1, c + 1], px[r, c + 1], py[r, c + 1]))
                for r in range(cells[0]) for c in range(cells[1])]
        return image.transform(size, Image.MESH, mesh, Image.BICUBIC)

    def marks(self, small, k):
        """Чернила страницы для разбора строк. small — фото, уменьшенное в k раз."""
        long_ = LOOK / max(self.size)
        size = max(32, round(self.size[0] * long_)), max(32, round(self.size[1] * long_))
        lay = self.copy(m=np.diag([1 / k, 1 / k, 1]) @ self.m)
        return rows.ink(lay.draw(small, size, (40, 30)), LOOK)

    def folds(self):
        """Раскладка сложилась вдвое или растянула кусок страницы сильнее, чем умеет бумага."""
        u, v = np.meshgrid(np.linspace(0, 1, 25), np.linspace(0, 1, 33))
        def cells(lay):
            x, y = lay.copy(ends=(-1.0, -1.0, 2.0, 2.0)).at(u, v)
            ax, ay, bx, by = np.diff(x, axis=1)[:-1], np.diff(y, axis=1)[:-1], np.diff(x, axis=0)[:, :-1], np.diff(y, axis=0)[:, :-1]
            return ax * by - ay * bx
        mine = cells(self)[1:-1, 1:-1]
        share = mine / np.median(mine)
        plain = cells(self.copy(bends=None, turn=0.0, move=None, lean=None, room=(0.0, 0.0)))[1:-1, 1:-1]
        share = share / (plain / np.median(plain))
        return bool(share.min() < .4 or share.max() > 2.5)


def settle(image, quad, size, bend=True):
    """Лучшая раскладка листа: край, строки и поля."""
    k = max(1, int(max(np.linalg.norm(np.diff(np.asarray(quad, float) * image.size, axis=0), axis=1)) / LOOK))
    small = image.reduce(k) if k > 1 else image
    plain = Lay(image, quad, size)
    tries = [plain]
    if bend:
        bends, seen = sides(image, quad)
        # край без строк — единственный свидетель: берём только стороны, которые правда видны
        bends = [one if share > .45 else np.zeros(SAMPLES) for one, share in zip(bends, seen)]
        far = [0.0 if share > .45 else .12 for share in seen]       # где край не нашёлся, бумага может идти и дальше
        whole = plain.copy(bends=bends, ends=(-far[2], -far[0], 1 + far[3], 1 + far[1]))
        tries = [whole, plain] if not whole.folds() else [plain]
    best = None
    for lay in tries:
        marks = lay.marks(small, k)
        found = rows.slopes(marks)
        seen, even = rows.wave(found)[1], rows.even(found)
        if best is None or min(seen, best[3]) > .25 and even > best[1] + .1:
            best = lay, even, marks, seen, found
        if seen < rows.TRUST or even > .9:
            break
    lay, _, marks, seen, found = best
    if seen < rows.TRUST:
        return lay
    turn = rows.turn(found, quad is WHOLE)
    if turn:                                    # лист напечатан косо или рамка легла с поворотом
        lay = lay.copy(turn=turn)
        marks, found = lay.marks(small, k), None
    base = marks
    move = rows.level(marks, found)
    if move is not None:
        more = lay.copy(move=move)
        if not more.folds():
            lay, marks = more, more.marks(small, k)
            lay.room = rows.room(base, move)
    lean = rows.lean(marks)
    if lean is not None:
        more = lay.copy(lean=lean)
        lay = lay if more.folds() else more
    return lay


def straighten(image, quad, most=MOST, bend=True, size=None):
    """Фото и углы → расправленный лист. bend=False — рамку поставил человек: край не ищем, только строки."""
    image = image.convert("RGB")
    lay = settle(image, quad, size or size_of(image, quad, most), bend)
    made = lay.draw(image)
    return sweep(made) if lay.bends is not None else made


def sweep(image):
    """Узкие полоски стола у самого края: закрываем их соседней бумагой. Всё, что глубже процента, не трогаем."""
    data = np.array(image)
    for turn in range(4):
        view = np.rot90(data, turn)
        deep = max(4, view.shape[0] // 100)
        light = view[:2 * deep].mean(-1)
        usual = ndimage.uniform_filter1d(np.median(light[deep:], 0), max(3, view.shape[1] // 60))
        run = np.cumprod(light[:deep] < .74 * usual, 0).sum(0)
        bad = np.nonzero((run > 0) & (run < deep))[0]
        if not len(bad):
            continue
        rows = np.arange(deep)[:, None]
        end = run[bad][None] + 2
        source = np.where(rows < end, np.minimum(end + 1, 2 * deep - 1), rows)
        view[:deep, bad] = view[source, bad[None]]
    return Image.fromarray(data)


# --- наклон строк -----------------------------------------------------------------------
def ink_rows(image, side=900):
    data = paper.grey(image, side)
    light = ndimage.gaussian_filter(ndimage.maximum_filter(data, 15), 6)
    return np.clip(1 - data / np.maximum(light, 1), 0, 1)


def tilt(image, most=7.0):
    """На сколько градусов повернуть, чтобы строки легли ровно. 0 — строк не видно или и так ровно."""
    ink = ink_rows(image)
    ink = np.minimum(ink, .5)
    sheet = Image.fromarray((ink * 510).astype(np.uint8))

    def score(angle):
        rows = np.asarray(sheet.rotate(angle, Image.BILINEAR), np.float32).mean(1)
        return float((np.diff(rows) ** 2).sum())
    flat = score(0)
    wide = {a: score(a) for a in np.arange(-most, most + .1, 1.0)}
    best = max(wide, key=wide.get)
    fine = {best + d: score(best + d) for d in np.arange(-.75, .76, .25)}
    best = max(fine, key=fine.get)
    fine = {best + d: score(best + d) for d in (-.15, -.1, -.05, 0, .05, .1, .15)}
    best = max(fine, key=fine.get)
    return float(best) if fine[best] > 1.12 * flat and abs(best) >= .12 and abs(best) < most else 0.0


def sideways(image):
    """Строки идут сверху вниз: лист лежал боком. Смотрим, в какую сторону складываются строки, изгиб этому не мешает."""
    marks = rows.ink(image, 900)
    along, down = (rows.wave(rows.slopes(np.ascontiguousarray(one)))[1] for one in (marks, np.rot90(marks)))
    return down > .15 and down > 1.4 * along


WHOLE = np.array([(0, 0), (1, 0), (1, 1), (0, 1)], float)


def upright(image, quad):
    """Лист лежал боком — начинаем обход углов с другого, и страница сразу выйдет стоя."""
    size = size_of(image, quad, 900)
    small = image.transform(size, Image.PERSPECTIVE, paper.solve(np.asarray(quad, float) * image.size, size), Image.BILINEAR)
    return np.roll(quad, 1, 0) if sideways(small) else np.asarray(quad, float)


def sheet(image, quad=None, bend=None):
    """Фото или скан → (ровный лист, углы или None). quad — рамка: поставил человек (край не трогаем) или нашли
    раньше сами (bend=True)."""
    image, bend = image.convert("RGB"), quad is None if bend is None else bend
    if quad is None:
        quad = leaf.find(image)
        if quad is not None and paper.area(quad) > .965:
            quad = None
    if quad is not None:
        return straighten(image, upright(image, quad), bend=bend), np.asarray(quad, float)
    if sideways(image):
        image = image.transpose(Image.ROTATE_270)
    lay = settle(image, WHOLE, image.size, bend=False)      # скан: бумага и есть весь снимок
    if lay.move is None and lay.lean is None and not lay.turn:
        return image, None                                  # и так ровный: ни одной точки не пересчитываем
    return lay.draw(image), None
