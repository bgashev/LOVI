"""Лист из фото — ровно по своему краю, даже если бумага загнулась.

Глаз находит четыре угла с точностью до процента. Здесь каждая сторона уточняется по самому краю бумаги
и описывается кривой, а страница расправляется сеткой между четырьмя кривыми."""
import numpy as np
from PIL import Image
from scipy import ndimage

from ..omr import edges, paper

AROUND = .055           # столько вокруг листа смотрим, в долях стороны
SAMPLES = 72
MOST = 3600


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


def curve(places, trust):
    """Гладкая кривая через край, от угла до угла: сначала прямая, изгиб — только если он там на самом деле."""
    t = np.linspace(-.97, .97, len(places))
    whole = np.linspace(-1, 1, SAMPLES)
    if (trust > .3).mean() < .35:
        return np.zeros(SAMPLES)
    fit, value = np.polynomial.polynomial.polyfit, np.polynomial.polynomial.polyval
    weight, poly = trust.copy(), None
    for power in (1, 1, 4, 5, 5):
        poly = fit(t, places, power, w=weight + 1e-4)
        off = np.abs(places - value(t, poly))
        scale = max(.0012, 1.5 * float(np.median(off[trust > .3])))
        weight = trust / (1 + (off / scale) ** 2)
    made = value(whole, poly)
    line = value(whole, fit(t, places, 1, w=weight + 1e-4))
    return made if np.abs(made - line).max() > .0022 else line


def sides(image, quad):
    """Поправки края в долях листа: верх, низ (по ширине) и лево, право (по высоте)."""
    m, k = matrix(image, quad), max(1, max(image.size) // 1500)
    small = np.asarray(image.convert("L").reduce(k), np.float32)
    along, deep = np.linspace(.015, .985, SAMPLES), np.linspace(-AROUND, AROUND, 90)
    out = []
    for name in ("top", "bottom", "left", "right"):
        a, b = np.meshgrid(along, deep)
        x, y = {"top": (a, b), "bottom": (a, 1 - b), "left": (b, a), "right": (1 - b, a)}[name]
        px, py = through(m, x, y)
        strip = ndimage.map_coordinates(small, [py / k, px / k], order=1, mode="constant", cval=0)
        strip = ndimage.uniform_filter1d(strip, 3, axis=1)
        place, trust = border(strip)
        found = curve(place * 2 * AROUND - AROUND, trust)
        out.append(found if name in ("top", "left") else -found)
    return out


def straighten(image, quad, most=MOST, bend=True):
    """Фото и углы → расправленный лист."""
    image = image.convert("RGB")
    size = size_of(image, quad, most)
    m = matrix(image, quad)
    if not bend:
        return image.transform(size, Image.PERSPECTIVE, paper.solve(np.asarray(quad, float) * image.size, size), Image.BICUBIC)
    top, bottom, left, right = sides(image, quad)
    inset, along = .0022, np.linspace(0, 1, SAMPLES)
    at = lambda line, t: np.interp(t, along, line)
    cells = 28
    u, v = np.meshgrid(np.linspace(0, 1, cells + 1), np.linspace(0, 1, cells + 1))
    x = u + (1 - u) * (at(left, v) + inset) + u * (at(right, v) - inset)
    y = v + (1 - v) * (at(top, u) + inset) + v * (at(bottom, u) - inset)
    px, py = through(m, x, y)
    ex, ey = np.round(np.linspace(0, size[0], cells + 1)).astype(int), np.round(np.linspace(0, size[1], cells + 1)).astype(int)
    mesh = []
    for r in range(cells):
        for c in range(cells):
            corner = lambda i, j: (float(px[i, j]), float(py[i, j]))
            mesh.append(((int(ex[c]), int(ey[r]), int(ex[c + 1]), int(ey[r + 1])),
                         (*corner(r, c), *corner(r + 1, c), *corner(r + 1, c + 1), *corner(r, c + 1))))
    return sweep(image.transform(size, Image.MESH, mesh, Image.BICUBIC))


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
    """Строки идут сверху вниз: лист лежал боком."""
    ink = np.minimum(ink_rows(image, 700), .5)
    line = lambda a: float((np.diff(ink.mean(a)) ** 2).sum()) * ink.shape[1 - a] / 100
    across, down = line(1), line(0)
    return down > 2.2 * across and down > .002


def level(image):
    angle = tilt(image)
    if not angle:
        return image
    edge = np.asarray(image.resize((60, 60)), np.float32).reshape(-1, 3)
    fill = tuple(int(v) for v in np.percentile(edge, 85, 0))
    return image.rotate(angle, Image.BICUBIC, fillcolor=fill)


def sheet(image, quad=None, bend=True):
    """Фото или скан → (ровный лист, углы или None). quad — если человек поставил рамку сам."""
    own = quad is not None
    if not own:
        quad = edges.find(image, paper.find(paper.grey(image, 720)))
        if quad is not None and paper.area(quad) > .965:
            quad = None
    if quad is None:
        flat = level(image.convert("RGB"))
    else:
        flat = straighten(image, quad, bend=bend and not own)
        if not own:
            angle = tilt(flat, 3.0)
            flat = level(flat) if abs(angle) > .4 else flat
    return flat, None if quad is None else np.asarray(quad, float)
