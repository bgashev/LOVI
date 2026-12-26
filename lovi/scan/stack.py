"""Серия снимков одного листа → один, чёткий везде, и снимок поближе → на своё место в странице.

Рука дрожит, и у каждого кадра серии мутно в своём месте. Кадры кладём друг на друга с точностью до доли точки и
в каждом месте берём тот, где буквы резче; поровну резкие усредняем, и уходит шум. Не совпало — этому кадру в этом
месте не верим: двоиться буквам нельзя."""
import numpy as np
from PIL import Image
from scipy import ndimage

from ..omr import paper

GRID = 12, 9            # кусков листа по высоте и ширине
CLEAR = 1.12            # во столько раз кусок другого кадра должен быть резче, чтобы заменить свой
MOST = 3000             # длинная сторона снимка поближе
ALIKE = .80             # похожесть кусков после укладки: ниже — не то место или лист сдвинули


def grey(image, k=1):
    image = image.convert("L")
    return np.asarray(image.reduce(k) if k > 1 else image, np.float32)


def fine(data, wide=9):
    """Рисунок без света и теней."""
    return data - ndimage.uniform_filter(data, wide)


def shift(one, two, most):
    """На сколько точек two сдвинут против one: (по y, по x, похожесть)."""
    window = np.hanning(one.shape[0])[:, None] * np.hanning(one.shape[1])[None]
    a, b = np.fft.rfft2(one * window), np.fft.rfft2(two * window)
    hit = np.fft.irfft2(np.conj(a) * b, one.shape)
    most = min(most, min(one.shape) // 2 - 2)
    near = np.roll(hit, (most, most), (0, 1))[:2 * most + 1, :2 * most + 1]
    y, x = np.unravel_index(int(near.argmax()), near.shape)
    power = near[y, x] / max(1e-6, float(np.sqrt(((one * window) ** 2).sum() * ((two * window) ** 2).sum())))

    def bow(low, here, over):
        deep = low - 2 * here + over
        return .5 * (low - over) / deep if deep < 0 else 0.0
    dy = bow(near[y - 1, x], near[y, x], near[y + 1, x]) if 0 < y < 2 * most else 0.0
    dx = bow(near[y, x - 1], near[y, x], near[y, x + 1]) if 0 < x < 2 * most else 0.0
    return y - most + dy, x - most + dx, float(power)


def tiles(size, grid=GRID, grow=1.0):
    """Середины кусков и половины их сторон."""
    high, wide = size
    ys, xs = (np.arange(grid[0]) + .5) * high / grid[0], (np.arange(grid[1]) + .5) * wide / grid[1]
    return ys, xs, int(high / grid[0] / 2 * grow), int(wide / grid[1] / 2 * grow)


def cut(data, y, x, h, w):
    y, x = int(np.clip(y - h, 0, data.shape[0] - 2 * h)), int(np.clip(x - w, 0, data.shape[1] - 2 * w))
    return data[y:y + 2 * h, x:x + 2 * w]


def lay(image, field, size):
    """Кадр, уложенный по сетке сдвигов field (12×9×2 точек: y, x)."""
    cells = 24, 18
    ex, ey = np.round(np.linspace(0, size[0], cells[1] + 1)).astype(int), np.round(np.linspace(0, size[1], cells[0] + 1)).astype(int)
    v, u = np.meshgrid(ey / size[1] * GRID[0] - .5, ex / size[0] * GRID[1] - .5, indexing="ij")
    sy, sx = (beyond(field[..., n], v, u) for n in (0, 1))
    x, y = ex[None] + sx, ey[:, None] + sy
    mesh = [((int(ex[c]), int(ey[r]), int(ex[c + 1]), int(ey[r + 1])),
             (x[r, c], y[r, c], x[r + 1, c], y[r + 1, c], x[r + 1, c + 1], y[r + 1, c + 1], x[r, c + 1], y[r, c + 1]))
            for r in range(cells[0]) for c in range(cells[1])]
    return image.transform(size, Image.MESH, mesh, Image.BICUBIC)


def beyond(grid, v, u):
    """Сетка в любой точке; за крайними кусками продолжаем её прямо."""
    high, wide = grid.shape
    r, c = np.clip(np.floor(v).astype(int), 0, high - 2), np.clip(np.floor(u).astype(int), 0, wide - 2)
    fy, fx = np.clip(v - r, -.6, 1.6), np.clip(u - c, -.6, 1.6)
    return ((grid[r, c] * (1 - fx) + grid[r, c + 1] * fx) * (1 - fy) + (grid[r + 1, c] * (1 - fx) + grid[r + 1, c + 1] * fx) * fy)


def smooth(field, sure):
    """Сдвиги кусков → общее движение кадра плюс мягкая поправка; пустые и сомнительные куски слушаются соседей."""
    high, wide = sure.shape
    v, u = np.mgrid[:high, :wide].astype(float)
    v, u = v / high - .5, u / wide - .5
    basis = np.stack([np.ones_like(v), v, u, u * v, u * u, v * v], -1).reshape(-1, 6)
    out, weight = np.zeros_like(field), sure.copy()
    for _ in range(6):
        w = weight.reshape(-1)[:, None]
        fit = np.linalg.solve((basis * w).T @ basis + 1e-3 * np.eye(6), (basis * w).T @ field.reshape(-1, 2))
        out = (basis @ fit).reshape(field.shape)
        off = np.hypot(*np.moveaxis(field - out, -1, 0))
        weight = sure / (1 + (off / 1.5) ** 2)
    rest, share = (field - out) * weight[..., None], weight
    soft = lambda one: ndimage.gaussian_filter(one, .8, mode="nearest")
    return out + np.stack([soft(rest[..., n]) for n in (0, 1)], -1) / (soft(share) + .15)[..., None]


def match(base, other, size, blur=0.0):
    """Сетка сдвигов другого кадра против главного или None. blur — главный мутный: сравниваем пятнами, а не волосками."""
    # смаз раздваивает края букв, и волоски сошлись бы не с тем краем: сравниваем пятнами
    look = lambda data: fine(ndimage.gaussian_filter(data, blur or 2), 31 if blur else 21)
    field = np.zeros((*GRID, 2))
    if not blur:                                    # крупный снимок уже положен на место, а кадр серии мог уехать весь
        k = max(1, max(size) // 480)
        one, two = fine(grey(base, k)), fine(grey(other, k))
        y, x, power = shift(one, two, max(one.shape) // 6)
        if power < .25:
            return None
        field[..., 0], field[..., 1] = y * k, x * k
    sure = None
    for k, most in ((max(1, max(size) // 1500), 14), (2, 8) if blur else (1, 7)):
        a = base.reduce(k) if k > 1 else base                                   # сначала мельче, потом точка в точку
        one, two = look(grey(a)), look(grey(lay(other.reduce(k) if k > 1 else other, field / k, a.size)))
        ys, xs, h, w = tiles(one.shape, grow=.9 if k > 1 or blur else .5)
        more, sure = np.zeros_like(field), np.zeros(GRID)
        for r, y in enumerate(ys):
            for c, x in enumerate(xs):
                a, b = cut(one, y, x, h, w), cut(two, y, x, h, w)
                if a.std() < 1.5:                    # чистая бумага ничего не скажет
                    continue
                dy, dx, power = shift(a, b, most)
                more[r, c], sure[r, c] = (dy * k, dx * k), max(0.0, power - .4) * min(1.0, a.std() / 8)
        if (sure > 0).sum() < (4 if blur else 8):
            return None
        field = field + smooth(more, sure)
    return field


def clear(data):
    """Резкость по местам (восьмая доля снимка): худшее из двух направлений, как в crisp на телефоне."""
    soft = ndimage.gaussian_filter(data, .7)
    across, along = np.diff(soft, axis=1)[:-1] ** 2, np.diff(soft, axis=0)[:, :-1] ** 2
    small = lambda one: np.asarray(Image.fromarray(one.astype(np.float32)).reduce(4), np.float32)
    across, along = small(across), small(along)
    reach = max(3, max(across.shape) / 60)
    return np.minimum(ndimage.gaussian_filter(across, reach), .8 * ndimage.gaussian_filter(along, reach))


def tone(image, model):
    """Свет у снимков разный: подгоняем бумагу к бумаге, плавно по листу."""
    k = max(1, max(image.size) // 160)
    paper = lambda one: ndimage.gaussian_filter(ndimage.maximum_filter(np.asarray(one.reduce(k), np.float32), (3, 3, 1)), (5, 5, 0))
    share = np.clip(paper(model) / np.maximum(paper(image), 8), .5, 2)
    if np.abs(share - 1).max() < .03:
        return np.asarray(image, np.float32)
    big = np.stack([np.asarray(Image.fromarray(share[..., n]).resize(image.size, Image.BILINEAR)) for n in range(3)], -1)
    return np.asarray(image, np.float32) * big


def merge(shots, only=None, better=CLEAR, blur=.8, alike=ALIKE):
    """shots — кадры серии, первый главный. only — где у второго кадра есть бумага (картинка L);
    blur — насколько мутным может быть главный: сравниваем не мельче этого.
    Возвращает (снимок, какую долю листа взяли из других кадров)."""
    base = shots[0].convert("RGB")
    size, dim = base.size, base.convert("L")
    small = dim.reduce(2)                               # резкость и похожесть видно и на половине
    far = lambda image: fine(ndimage.gaussian_filter(np.asarray(image, np.float32)[::2, ::2], blur), 25 if blur < 2 else 41)
    marks, laid, low = [clear(grey(small))], [base], far(small)
    soft = lambda one: ndimage.gaussian_filter(one, 7)
    for other in shots[1:]:
        other = other.convert("RGB")
        field = match(dim, other.convert("L"), size, blur if blur > 1 else 0) if other.size == size else None
        if field is None:
            continue
        near = lay(other.convert("L").reduce(2), field / 2, small.size)
        light = far(near)
        both = soft(low ** 2) * soft(light ** 2)
        like = soft(low * light) / np.sqrt(both + 4)
        if only is None and (like > alike)[both > 400].mean() < .7:         # кое-что совпало, но лист другой
            continue
        power = clear(grey(near))
        like = np.asarray(Image.fromarray(like.astype(np.float32)).resize(power.shape[::-1], Image.BILINEAR))
        power = np.where(ndimage.minimum_filter(like, 7) > alike, power, 0)
        if only is not None:
            held = np.asarray(lay(only.reduce(2), field / 2, small.size).resize(power.shape[::-1], Image.BILINEAR))
            held = ndimage.minimum_filter(held, 5) > 250
            # вокруг мутного места буквы видны: там снимок обязан совпасть с листом до мелочей, иначе это другой кусок
            one, two = (fine(ndimage.gaussian_filter(np.asarray(image, np.float32)[::2, ::2], .8), 25) for image in (small, near))
            both = soft(one ** 2) * soft(two ** 2)
            same = np.where(both > 400, soft(one * two) / np.sqrt(both + 4), np.nan)
            same = np.asarray(Image.fromarray(same.astype(np.float32)).resize(power.shape[::-1], Image.NEAREST))
            near = held & ~np.isnan(same) & (marks[0] > .5 * clear(grey(near)))
            if near.sum() > 60 and (same[near] > ALIKE).mean() < .5:
                continue
            power = np.where(held, power, 0)
        marks.append(power)
        laid.append((other, field))
    if len(laid) == 1:
        return base, 0.0
    marks = np.stack(marks)
    top = marks.max(0)
    keep = marks[0] * better ** 2 >= top                # свой кусок не хуже — чужого не берём: незачем рисковать
    weight = np.where(keep, 0, (marks / (top + 1e-6)) ** 6)
    weight[0] = np.where(keep, 1, weight[0])
    weight = np.stack([ndimage.gaussian_filter(one, 2) for one in weight])
    weight /= weight.sum(0) + 1e-6
    if weight[0].min() > .9:
        return base, 0.0
    out = np.asarray(base, np.float32) * np.asarray(Image.fromarray(weight[0]).resize(size, Image.BILINEAR))[..., None]
    for share, (image, field) in zip(weight[1:], laid[1:]):
        if share.max() > .02:
            out += np.asarray(Image.fromarray(share).resize(size, Image.BILINEAR))[..., None] * tone(lay(image, field, size), base)
    return Image.fromarray(np.clip(out + .5, 0, 255).astype(np.uint8)), float((weight[0] < .5).mean())


# --- снимок поближе --------------------------------------------------------------------
def close(page, shot, spot):
    """Вклеить в страницу крупный снимок куска. Возвращает (новая страница, доля нового) или None, если место не нашлось.

    Снимок сначала ложится ровно по своим строкам, потом ищем масштаб и место рядом с тем, что просили снять."""
    from . import flat
    shot = shot.convert("RGB")
    if max(shot.size) > MOST:
        shot.thumbnail((MOST, MOST), Image.LANCZOS)
    held = paper.only_paper(shot)
    level = flat.settle(shot, flat.WHOLE, shot.size, bend=False)
    shot, held = level.draw(shot, shot.size), level.draw(held, shot.size)
    side, best = 520, None
    for exact, zooms in ((False, 1.06 ** np.arange(-24, 5)), (True, 1.015 ** np.arange(-4, 5))):
        # чужой стол вокруг бумаги в совпадении только мешает; мутной странице и чёткому куску нужна одинаковая мягкость
        k = side / max(page.size) * (1.7 if exact else 1)
        there, piece = page.convert("L"), Image.composite(shot.convert("L"), Image.new("L", shot.size, 235), held.point(lambda v: 255 * (v > 200)))
        base = ndimage.gaussian_filter(paper._ink(there, k), 1.2)
        for zoom in zooms * (best[1] if exact else page.width / shot.width):
            if min(shot.size) * zoom * k < 40:
                continue
            bit = ndimage.gaussian_filter(paper._ink(piece, zoom * k), 2.2)
            if bit.std() < .01:
                continue
            score, (top, left) = paper._place(base, bit, spot)
            if best is None or exact and len(best) < 5 or score > best[0]:
                best = (score, zoom, left / k, top / k) + ((k,) if exact else ())
        if best is None or exact and len(best) < 5 or best[0] < (.6 if exact else .3):      # своё место даёт .8 и больше, чужое — около половины
            return None
    _, zoom, left, top, _ = best
    way = (1 / zoom, 0, -left / zoom, 0, 1 / zoom, -top / zoom)
    laid = shot.transform(page.size, Image.AFFINE, way, Image.BICUBIC, fillcolor=(235, 235, 235))
    mask = held.transform(page.size, Image.AFFINE, way, Image.BILINEAR, fillcolor=0)
    empty = Image.fromarray(np.full(page.size[::-1], 235, np.uint8)).convert("RGB")
    laid = Image.composite(laid, empty, mask.point(lambda v: 255 * (v > 200)))
    made, share = merge([page, laid], only=mask, better=1.05, blur=3.2, alike=.55)
    return (made, share) if share > .002 else None
