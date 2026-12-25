"""Глаз сканера: где в кадре лист, готов ли он к снимку, где на снимке мутно, и как сделать из
фото ровную белую страницу. Только numpy и scipy, чтобы живой кадр разбирался за миллисекунды."""
import math

import numpy as np
from PIL import Image
from scipy import ndimage

LIVE = 1080                     # длинная сторона живого кадра для разбора
CELLS = (20, 14)                # клеток качества по высоте и ширине листа
GOOD, SOFT, DARK, GLARE, EMPTY = 0, 1, 2, 3, 4
BLUR = .42                    # край линейки к промежутку: при .24 разбор держит 91% тактов без ошибок, при .52 уже 25%
WORDS = {SOFT: "размыто", DARK: "темно", GLARE: "блик"}


def grey(image, side=0):
    image = image.convert("L")
    if side and max(image.size) > side:
        k = side / max(image.size)
        image = image.resize((max(1, round(image.width * k)), max(1, round(image.height * k))), Image.BOX)
    return np.asarray(image, np.float32)


# --- лист в кадре --------------------------------------------------------------------
def otsu(values):
    """Порог между столом и бумагой."""
    count, edges = np.histogram(values, 64, (0, 256))
    middle = (edges[:-1] + edges[1:]) / 2
    low = np.cumsum(count).astype(float)
    high = low[-1] - low
    sums = np.cumsum(count * middle)
    with np.errstate(divide="ignore", invalid="ignore"):
        gain = low * high * (sums / low - (sums[-1] - sums) / high) ** 2
    gain = np.nan_to_num(gain)
    best = np.nonzero(gain >= gain.max() * .999)[0]
    return float(edges[int(best.mean()) + 1]), float(gain.max() / max(1.0, low[-1] ** 2))


def meet(p, q, r, s):
    """Где пересекутся прямые pq и rs."""
    a, b = q - p, s - r
    cross = a[0] * b[1] - a[1] * b[0]
    if abs(cross) < 1e-9:
        return None
    t = ((r[0] - p[0]) * b[1] - (r[1] - p[1]) * b[0]) / cross
    return p + a * t


def area(points):
    x, y = points[:, 0], points[:, 1]
    return abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))) / 2


def four(points):
    """Выпуклая оболочка пятна → четырёхугольник: убираем стороны, которые почти ничего не меняют."""
    from scipy.spatial import ConvexHull, QhullError
    try:
        ring = points[ConvexHull(points).vertices].astype(float)
    except (QhullError, ValueError):
        return None
    while len(ring) > 4:
        best = None
        for i in range(len(ring)):
            a, b, c, d = (ring[(i + k) % len(ring)] for k in (-1, 0, 1, 2))
            at = meet(a, b, d, c)
            if at is None or np.dot(at - b, b - a) < -1e-9 or np.dot(at - c, c - d) < -1e-9:
                continue
            extra = area(np.array([b, at, c]))
            if best is None or extra < best[0]:
                best = extra, i, at
        if best is None:
            return None
        _, i, at = best
        ring[i] = at
        ring = np.delete(ring, (i + 1) % len(ring), 0)
    return order(ring) if len(ring) == 4 else None


def order(points):
    """Углы по порядку: левый верхний, правый верхний, правый нижний, левый нижний."""
    points = np.asarray(points, float)
    centre = points.mean(0)
    turn = np.argsort(np.arctan2(points[:, 1] - centre[1], points[:, 0] - centre[0]))
    points = points[turn]
    return np.roll(points, -int(np.argmin(points.sum(1))), 0)


def find(data):
    """Углы листа в долях кадра или None. data — серый кадр (float)."""
    high, wide = data.shape
    k = max(1, round(max(high, wide) / 240))
    small = ndimage.uniform_filter(data, k)[::k, ::k] if k > 1 else data
    clean = ndimage.maximum_filter(small, 5)                # линейки и ноты тонкие: стираем их
    clean = ndimage.minimum_filter(clean, 5)
    clean = ndimage.gaussian_filter(clean, 1.2)
    level, _ = otsu(clean)
    if clean.max() - clean.min() < 24:
        return None
    best = None
    for part in (1, .84, .7, .58):          # на лист легла тень: порог ниже, пока лист не станет целым
        got = sheet_at(clean, level * part)
        if got is not None and part < 1 and not stands_out(clean, got[0]):
            got = None                      # порог опустился до стола: это уже не лист
        if got is not None and (best is None or got[1] > best[1]):
            best = got
            if got[1] > .95:
                break
    return best and best[0]


def stands_out(clean, quad):
    """Лист заметно светлее того, что вокруг, и не занимает весь кадр."""
    if area(quad) > .9:
        return False
    h, w = clean.shape
    inside = np.ones((h, w), bool)
    yy, xx = np.mgrid[:h, :w]
    for i in range(4):
        (ax, ay), (bx, by) = quad[i] * [w, h], quad[(i + 1) % 4] * [w, h]
        inside &= (bx - ax) * (yy - ay) - (by - ay) * (xx - ax) >= 0
    return bool(inside.any()) and np.median(clean[inside]) > 1.35 * np.median(clean[~inside])


def sheet_at(clean, level):
    """(углы в долях, насколько пятно заполняет свой четырёхугольник) при этом пороге или None."""
    marks, count = ndimage.label(clean > level)
    if not count:
        return None
    h, w = clean.shape
    yy, xx = np.mgrid[:h, :w]
    near = np.exp(-(((yy / h - .5) ** 2 + (xx / w - .5) ** 2) / .18))   # лист человек держит посередине
    weight = ndimage.sum(near, marks, range(1, count + 1))
    pick = marks == int(np.argmax(weight)) + 1
    pick = ndimage.binary_opening(pick, iterations=2)
    if pick.sum() < .12 * h * w:
        return None
    edge = pick & ~ndimage.binary_erosion(pick, border_value=0)
    ys, xs = np.nonzero(edge)
    quad = four(np.stack([xs, ys], 1))
    if quad is None:
        return None
    size = area(quad)
    full = ndimage.binary_fill_holes(pick).sum() / max(size, 1)
    if size < .12 * h * w or full < .8 or not regular(quad):
        return None
    return (quad + .5) / [w, h], min(full, 1.0)


def regular(quad):
    """Похоже ли на лист: углы не острые, противоположные стороны сравнимы."""
    sides = [np.linalg.norm(quad[(i + 1) % 4] - quad[i]) for i in range(4)]
    if min(sides) < 8 or max(sides[0], sides[2]) > 2.2 * min(sides[0], sides[2]) \
            or max(sides[1], sides[3]) > 2.2 * min(sides[1], sides[3]):
        return False
    for i in range(4):
        a, b = quad[i - 1] - quad[i], quad[(i + 1) % 4] - quad[i]
        if abs(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b))) > .72:
            return False
    return True


# --- линейки ------------------------------------------------------------------------
def staves(data, columns=9):
    """[(x, y, промежуток, сила линеек)] — нотные станы, найденные в узких вертикальных полосках.

    Полоска узкая, поэтому наклон и изгиб листа не мешают."""
    high, wide = data.shape
    band = max(2, wide // 120)
    found = []
    for n in range(columns):
        x = int(wide * (n + 1) / (columns + 1))
        line = data[:, x - band:x + band + 1].mean(1)
        light = ndimage.maximum_filter1d(line, max(7, high // 40)) + 1
        depth = 1 - line / light
        strong = ndimage.maximum_filter1d(depth, max(7, high // 30))     # рядом с линейками шум не в счёт
        peak = np.nonzero((depth > np.maximum(.05, .4 * strong)) & (depth >= np.roll(depth, 1))
                          & (depth > np.roll(depth, -1)))[0]
        i = 0
        while i + 4 < len(peak):
            five = peak[i:i + 5]
            steps = np.diff(five)
            mean = steps.mean()
            if mean >= 2.4 and mean < high / 12 and np.abs(steps - mean).max() <= max(1.01, .22 * mean):
                found.append((x, float(five.mean()), float(mean), float(depth[five].mean())))
                i += 5
            else:
                i += 1
    return found


# --- один и тот же лист ----------------------------------------------------------------
def face(data, quad=None):
    """Приметы листа: где на нём чернила. От наклона, света и расстояния не зависят."""
    image = Image.fromarray(data.astype(np.uint8))
    size = 360, 509
    if quad is not None:
        points = np.asarray(quad, float) * image.size
        k = max(1, int(min(np.linalg.norm(points[1] - points[0]), np.linalg.norm(points[3] - points[0])) / 360))
        if k > 1:
            image = image.reduce(k)
            points = points / k
        image = image.transform(size, Image.PERSPECTIVE, solve(points, size), Image.BICUBIC)
    else:
        image = image.resize(size, Image.BOX)
    small = np.asarray(image, np.float32)
    light = ndimage.gaussian_filter(ndimage.maximum_filter(small, 15), 6)
    ink = np.clip(1 - small / np.maximum(light, 1), 0, 1)
    # линейки есть на каждом листе и ничего не говорят: оставляем то, что толще них
    ink = ndimage.minimum_filter1d(ink, 3, axis=0)
    ink = ndimage.gaussian_filter(ink, 3.2)[12:-12:3, 12:-12:3]
    ink -= ndimage.uniform_filter(ink, 25)
    return ink / (np.linalg.norm(ink) + 1e-6)


def alike(a, b):
    """Насколько похожи приметы (1 — тот же лист). Допускаем сдвиг на пару точек."""
    best = -1.0
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            one = a[max(0, dy):a.shape[0] + min(0, dy), max(0, dx):a.shape[1] + min(0, dx)]
            two = b[max(0, -dy):b.shape[0] + min(0, -dy), max(0, -dx):b.shape[1] + min(0, -dx)]
            best = max(best, float((one * two).sum() / (np.linalg.norm(one) * np.linalg.norm(two) + 1e-6)))
    return best


SAME = .72


# --- живой кадр ---------------------------------------------------------------------
class Watcher:
    """Смотрит за потоком кадров и говорит, что делать: приблизить, замереть, снять."""
    CALM, HOLD = .014, 7        # на какую долю кадра может сдвинуться угол; столько спокойных кадров до снимка
    STILL = .10                 # то же для снимка поближе, где углов не видно

    RARE = .06                  # телефон следит за дрожью сам и шлёт кадры реже: между ними лист успевает уплыть
    rare = False

    colour = None               # тот же кадр в цвете: сеть, которая ищет лист, училась на цветных
    cropped = False             # лист в кадре есть, но не влез

    def spot(self, data):
        from . import leaf
        seen = leaf.look(self.colour or Image.fromarray(data.clip(0, 255).astype(np.uint8)))
        self.cropped = seen["there"] and not seen["whole"]
        return seen["quad"]

    def follow(self, data):
        """Новый кадр: рамка идёт за листом. Возвращает (сдвиг рамки, перемена всего кадра)."""
        got = self.spot(data)
        thumb = np.asarray(Image.fromarray(data.astype(np.uint8)).resize((48, 48), Image.BOX), np.float32)
        wave = 1.0 if self.last is None else float(np.abs(thumb - self.last).mean() / 40)
        self.last = thumb
        if got is None:
            self.lost += 1
            if self.lost > 2:
                self.quad = None
            return wave, wave
        step = 1.0 if self.quad is None else float(np.abs(got - self.quad).max())
        # контур не скачет: мелкую дрожь глушим сильно, большое движение пускаем сразу
        self.quad = got if self.quad is None else self.quad + (got - self.quad) * min(1.0, .25 + step * 9)
        self.lost = 0
        return step, wave

    def steady(self, shake):
        """Замер ли человек. Замирать — строже, а начатый отсчёт лёгкая дрожь только притормозит."""
        if shake < self.quiet * (1.7 if self.calm else 1):
            self.calm += 1
            return True
        far = shake > 3 * self.quiet
        self.calm = max(0, self.calm - (3 if far else 1))
        return self.calm > 0 and not far

    @property
    def quiet(self):
        return self.RARE if self.rare else self.CALM

    def __init__(self):
        self.quad, self.calm, self.last, self.lost = None, 0, None, 0
        self.fired = False      # эту страницу уже сняли: ждём, пока её сменят
        self.sign = []

    def rearm(self):
        self.fired, self.calm, self.sign = False, 0, []

    def taken(self, faces):
        """Страница снята. faces — приметы всех снятых: снимаем дальше, когда увидим новую."""
        self.fired, self.calm, self.sign = True, 0, list(faces)

    def seen_before(self, data):
        if self.quad is None:
            return True             # листа в кадре нет — и снимать нечего
        return any(alike(face(data, self.quad), one) > SAME for one in self.sign)

    def look(self, data):
        """data — серый кадр (float32). Возвращает {quad, hint, share}."""
        shake, _ = self.follow(data)
        rows = staves(data)
        hint = self.advise(data, rows)
        if self.fired:
            # узнаём лист не в каждом кадре, а когда он лежит спокойно: на лету приметы смазаны
            if hint == "ok" and shake < self.quiet and not self.seen_before(data):
                self.rearm()
            else:
                return {"quad": self.quad, "hint": "next", "share": 0.0, "staves": len(rows)}
        if hint != "ok":
            self.calm = 0
        elif not self.steady(shake):
            hint = "hold"
        share = min(1.0, self.calm / self.HOLD)
        return {"quad": self.quad, "hint": hint, "share": share, "staves": len(rows)}

    def look_close(self, data, usual):
        """Снимаем кусок поближе. usual — промежуток линеек на листе в долях его ширины."""
        rows = staves(data)
        thumb = np.asarray(Image.fromarray(data.astype(np.uint8)).resize((48, 48), Image.BOX), np.float32)
        shake = 1.0 if self.last is None else float(np.abs(thumb - self.last).mean() / 40)
        self.last = thumb
        if float(np.percentile(data, 90)) < 70:
            hint = "dark"
        elif len(rows) < 4:
            hint = "music"
        elif np.median([r[2] for r in rows]) / data.shape[1] < usual * 1.25:
            hint = "close"
        elif np.median([r[3] for r in rows]) < .085:
            hint = "blur"
        else:
            hint = "ok" if shake < self.STILL else "hold"
        self.calm = self.calm + 1 if hint == "ok" else max(0, self.calm - 3) if hint == "hold" else 0
        return {"quad": None, "hint": hint, "share": min(1.0, self.calm / self.HOLD), "staves": len(rows)}

    def advise(self, data, rows):
        light = float(np.percentile(data, 90))
        if light < 70:
            return "dark"
        if self.quad is None:
            return "back" if self.cropped else "page" if len(rows) < 6 else "edges"
        q = self.quad
        if cut(data, q):
            return "back"
        if area(q) < .30:
            return "closer"
        if len(rows) < 4:
            return "music"
        if np.median([r[3] for r in rows]) < .085:
            return "blur"
        return "ok"


def cut(data, quad):
    """Обрезан ли лист краем кадра так, что задеты ноты. Белое поле за краем — не беда."""
    high, wide = data.shape
    deep = max(3, round(max(high, wide) * .012))
    sides = ((quad[:, 0] < .006, data[:, :deep]), (quad[:, 0] > .994, data[:, -deep:]),
             (quad[:, 1] < .006, data[:deep]), (quad[:, 1] > .994, data[-deep:]))
    for near, strip in sides:
        if near.sum() < 2:
            continue
        line = strip.min(1) if strip.shape[0] > strip.shape[1] else strip.min(0)
        light = np.percentile(strip, 92)
        if (line < light * .72).mean() > .035:
            return True
    return False


# --- снимок -------------------------------------------------------------------------
def solve(quad, size):
    """Коэффициенты Pillow для перспективы: точка ровной страницы → точка фото."""
    w, h = size
    rows, right = [], []
    for (x, y), (u, v) in zip(((0, 0), (w, 0), (w, h), (0, h)), quad):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        right += [u, v]
    return np.linalg.solve(np.array(rows, float), np.array(right, float))


def flatten(image, quad, most=3600):
    """Лист из фото — ровным прямоугольником. quad — углы в долях кадра."""
    points = np.asarray(quad, float) * image.size
    side = lambda a, b: float(np.linalg.norm(points[a] - points[b]))
    wide, high = max(side(0, 1), side(3, 2)), max(side(0, 3), side(1, 2))
    long_, short = max(wide, high), min(wide, high)
    if 1.1 < long_ / short < 1.62:        # почти А4 — значит, А4: высоту съела перспектива
        wide, high = (short, short * 1.414) if high > wide else (short * 1.414, short)
    k = min(1.0, most / max(wide, high))
    size = max(32, round(wide * k)), max(32, round(high * k))
    return image.convert("RGB").transform(size, Image.PERSPECTIVE, solve(points, size), Image.BICUBIC)


def turn_of(data):
    """Наклон линеек в градусах: по станам, найденным в соседних полосках."""
    rows = staves(data, 15)
    slopes = []
    for a in rows:
        near = [b for b in rows if 0 < b[0] - a[0] <= data.shape[1] / 6 and abs(b[1] - a[1]) < 2 * a[2]]
        slopes += [math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) for b in near]
    return float(np.median(slopes)) if len(slopes) >= 3 else 0.0


def upright(image):
    """Лист лежал боком? Линейки должны идти поперёк."""
    data = grey(image, 1400)
    flat, side = len(staves(data)), len(staves(np.rot90(data).copy()))
    return image.transpose(Image.ROTATE_270) if side > 2 * flat + 4 else image


def level(image):
    """Подровнять скан: линейки строго горизонтально."""
    turn = turn_of(grey(image, 1800))
    return image.rotate(turn, Image.BICUBIC, expand=True, fillcolor=image.getpixel((2, 2))) if abs(turn) > .15 else image


def whiten(image, strength=.7):
    """Тени прочь, бумага белая, ноты чёрные: делим на оценку бумаги под каждой точкой."""
    data = np.asarray(image.convert("L"), np.float32)
    high, wide = data.shape
    k = max(1, max(high, wide) // 260)
    small = np.asarray(Image.fromarray(data.astype(np.uint8)).resize((max(1, wide // k), max(1, high // k)), Image.BOX),
                       np.float32)
    reach = max(5, small.shape[1] // 32 | 1)
    paper = ndimage.gaussian_filter(ndimage.maximum_filter(small, reach), reach / 2)
    paper = np.asarray(Image.fromarray(paper).resize((wide, high), Image.BILINEAR), np.float32)
    share = data / np.maximum(paper, 1)
    white = float(np.clip(np.percentile(share[::7, ::7], 50) - .06, .78, .95))
    clean = np.clip((share - .22) / (white - .22), 0, 1) ** 1.15
    made = clean * strength + np.clip(share, 0, 1) * (1 - strength)
    return Image.fromarray((made * 255 + .5).astype(np.uint8))


# --- качество снимка ------------------------------------------------------------------
def quality(image):
    """Карта листа: клетки CELLS с метками GOOD…EMPTY и промежуток линеек в точках.

    Резкость меряем шириной края: перепад яркости, делённый на крутизну. Мутный край шире."""
    data = grey(image, 1800)
    high, wide = data.shape
    rows = [r for r in staves(data, 15) if r[2] < high / 55]
    space = float(np.median([r[2] for r in rows])) if len(rows) >= 6 else max(4.0, high / 200)
    steep = np.hypot(ndimage.sobel(data, 0), ndimage.sobel(data, 1)) / 8
    out = np.full(CELLS, EMPTY, np.uint8)
    wides = np.zeros(CELLS, np.float32)
    for r in range(CELLS[0]):
        for c in range(CELLS[1]):
            cut = np.s_[high * r // CELLS[0]:high * (r + 1) // CELLS[0], wide * c // CELLS[1]:wide * (c + 1) // CELLS[1]]
            part = data[cut]
            light, ink = np.percentile(part, 92), np.percentile(part, 1.5)
            if light > 251 and (part > 250).mean() > .75 and light - ink < 40:
                out[r, c] = GLARE
                continue
            if light - ink < max(14, .16 * light):          # пустое поле
                continue
            if light < 62:
                out[r, c] = DARK
                continue
            wides[r, c] = (light - ink) / max(.5, np.percentile(steep[cut], 99.3)) / space
            out[r, c] = SOFT if wides[r, c] > BLUR else GOOD
    # белое пятно — блик, только если через него шли линейки: слева и справа стан виден, а здесь пропал
    for r, c in zip(*np.nonzero(out == GLARE)):
        y0, y1 = high * r / CELLS[0], high * (r + 1) / CELLS[0]
        x0, x1 = wide * c / CELLS[1], wide * (c + 1) / CELLS[1]
        level = [row for row in rows if y0 <= row[1] <= y1]
        if not (any(row[0] < x0 for row in level) and any(row[0] > x1 for row in level)) \
                or any(x0 <= row[0] <= x1 for row in level):
            out[r, c] = EMPTY
    return out, space, wides


STEADY = (.66, 1.32)            # чёткий лист держится в .84–1.03; смаз на 5 точек вбок даёт .56–.74, вверх-вниз от 1.16


def shaken(image):
    """Рука дрогнула: края поперёк движения мягче краёв вдоль него. Общая резкость этого не замечает: линейки чёткие,
    а штили и головки уже поплыли. Возвращает "", "вбок" или "вверх"."""
    data = grey(image, 1800)
    across, along = np.abs(ndimage.sobel(data, 1)), np.abs(ndimage.sobel(data, 0))
    high, wide = data.shape
    marks = []
    for r in range(10):
        for c in range(7):
            cut = np.s_[high * r // 10:high * (r + 1) // 10, wide * c // 7:wide * (c + 1) // 7]
            light, ink = np.percentile(data[cut], (92, 1.5))
            if light - ink > 40:
                marks.append(np.percentile(across[cut], 99.7) / max(1.0, np.percentile(along[cut], 99.7)))
    if len(marks) < 8:
        return ""
    middle = float(np.median(marks))
    return "вбок" if middle < STEADY[0] else "вверх" if middle > STEADY[1] else ""


def spots(cells):
    """Плохие места листа: [(x0, y0, x1, y1 в долях, чем плохо)] — соседние клетки вместе."""
    bad = np.isin(cells, (SOFT, DARK, GLARE))
    marks, count = ndimage.label(bad, np.ones((3, 3)))
    found = []
    for n, box in enumerate(ndimage.find_objects(marks), 1):
        inside = marks[box] == n
        if inside.sum() < 3:
            continue
        kinds = np.bincount(cells[box][inside], minlength=5)
        ys, xs = box
        found.append((xs.start / CELLS[1], ys.start / CELLS[0], xs.stop / CELLS[1], ys.stop / CELLS[0],
                      WORDS[int(kinds.argmax())]))
    return found


# --- снимок поближе --------------------------------------------------------------------
def patch(page, close, spot):
    """Вклеить в страницу крупный снимок куска. Возвращает новую страницу или None, если не сошлось.

    Масштаб и наклон берём по линейкам, место ищем совпадением, потом подгоняем по сетке кусочков."""
    own = staves(grey(page, 1800), 15)
    k_page = max(1.0, max(page.size) / 1800)
    sheet = only_paper(close)
    close = Image.composite(close.convert("RGB"), Image.new("RGB", close.size, (236, 233, 226)), sheet)
    data = grey(close, 1800)
    k_close = max(1.0, max(close.size) / 1800)
    near = staves(data, 15)
    if len(own) < 4 or len(near) < 3:
        return None
    space_page = np.median([r[2] for r in own]) * k_page
    space_close = np.median([r[2] for r in near]) * k_close
    zoom = space_page / space_close
    if not .1 < zoom < 1.6:
        return None
    tilt = turn_of(data)
    turned = close.convert("L").rotate(tilt, Image.BICUBIC, expand=True, fillcolor=255)
    # общий рабочий масштаб: линейки через 6 точек
    work = 6 / space_page
    soft = lambda ink: ndimage.gaussian_filter(ink, 1.5)        # пятнами сходится легче, чем волосками
    base = soft(_ink(page.convert("L"), work))
    best = None
    for fine in (.95, 1.0, 1.05):
        for wide in (.94, 1.0, 1.06):
            piece = _ink(turned, work * zoom * fine * wide, work * zoom * fine)
            if min(piece.shape) < 24:
                continue
            score, at = _place(base, soft(piece), spot)
            if best is None or score > best[0]:
                best = score, at, fine, wide
    if best is None or best[0] < .24:
        return None
    _, (top, left), fine, wide = best
    ky = zoom * fine
    shift = np.array([[ky * wide, 0, left / work], [0, ky, top / work]])
    for _ in range(2):          # вторая подгонка точнее: первая уже поправила растяжение
        shift = _settle(page.convert("L"), turned, shift, space_page)
    back = np.linalg.inv(np.vstack([shift, [0, 0, 1]]))
    colour = close.convert("RGB").rotate(tilt, Image.BICUBIC, expand=True, fillcolor=(255, 255, 255))
    size = page.size
    laid = colour.transform(size, Image.AFFINE, tuple(back[:2].ravel()), Image.BICUBIC)
    hold = sheet.rotate(tilt, Image.NEAREST, expand=True, fillcolor=0)
    mask = np.asarray(hold.transform(size, Image.AFFINE, tuple(back[:2].ravel()), Image.NEAREST)) > 128
    mask = ndimage.binary_erosion(mask[::4, ::4], iterations=max(2, int(space_page / 4)), border_value=0)
    veil = ndimage.gaussian_filter(mask.astype(np.float32), max(1.0, space_page / 4))
    veil = np.where(mask, veil, veil * .6)
    veil = Image.fromarray((veil.clip(0, 1) * 255).astype(np.uint8)).resize(size, Image.BILINEAR)
    old, new = np.asarray(page.convert("RGB"), np.float32), np.asarray(laid, np.float32)
    inside = np.asarray(veil) > 200
    if inside.any():        # свет у снимков разный: подгоняем бумагу к бумаге
        new *= np.clip(np.percentile(old[inside], 85, 0) / np.maximum(1, np.percentile(new[inside], 85, 0)), .5, 2)
    return Image.composite(Image.fromarray(new.clip(0, 255).astype(np.uint8)), page.convert("RGB"), veil)


def only_paper(image):
    """Где на крупном снимке бумага (белое), а где стол. Стол в совпадении только мешает."""
    k = max(1, max(image.size) // 300)
    small = grey(image, max(image.size) // k)
    clean = ndimage.gaussian_filter(ndimage.minimum_filter(ndimage.maximum_filter(small, 7), 7), 1.5)
    level, _ = otsu(clean)
    dark, light = clean[clean <= level], clean[clean > level]
    if not dark.size or not light.size or dark.mean() > .62 * light.mean():
        return Image.new("L", image.size, 255)          # всё бумага: тени столом не считаем
    marks, count = ndimage.label(clean > level)
    pick = marks == int(np.argmax(ndimage.sum(np.ones_like(clean), marks, range(1, count + 1)))) + 1
    pick = ndimage.binary_erosion(ndimage.binary_fill_holes(pick), iterations=3, border_value=1)
    return Image.fromarray((pick * 255).astype(np.uint8)).resize(image.size, Image.BILINEAR).point(lambda v: 255 if v > 128 else 0)


def _ink(image, k, ky=0):
    """Чернила без света и теней, в рабочем масштабе."""
    ky = ky or k
    size = max(8, round(image.width * k)), max(8, round(image.height * ky))
    data = np.asarray(image.resize(size, Image.BOX if k < 1 else Image.BICUBIC), np.float32)
    paper = ndimage.gaussian_filter(ndimage.maximum_filter(data, 13), 5)
    return np.clip(1 - data / np.maximum(paper, 1), 0, 1)


def _place(base, piece, spot):
    """Нормированное совпадение через БПФ; ищем только рядом с местом, которое просили снять."""
    from scipy.fft import irfft2, next_fast_len, rfft2
    shape = [next_fast_len(a + b, True) for a, b in zip(base.shape, piece.shape)]
    one = piece - piece.mean()
    pad = rfft2(base, shape)
    hit = irfft2(pad * np.conj(rfft2(one, shape)), shape)
    flat = np.conj(rfft2(np.ones_like(piece), shape))
    mean = irfft2(pad * flat, shape)
    power = irfft2(rfft2(base ** 2, shape) * flat, shape)
    spread = np.sqrt(np.maximum(power - mean ** 2 / piece.size, 1e-3) * max(1e-3, (one ** 2).sum()))
    score = hit / spread
    ys, xs = np.fft.fftfreq(shape[0], 1 / shape[0]), np.fft.fftfreq(shape[1], 1 / shape[1])
    cy, cx = (spot[1] + spot[3]) / 2 * base.shape[0], (spot[0] + spot[2]) / 2 * base.shape[1]
    far = np.hypot((ys[:, None] + piece.shape[0] / 2 - cy) / base.shape[0],
                   (xs[None] + piece.shape[1] / 2 - cx) / base.shape[1])
    score = np.where(far < .28, score, -1)
    y, x = np.unravel_index(int(score.argmax()), score.shape)
    return float(score[y, x]), (float(ys[y]), float(xs[x]))


def _settle(page, piece, shift, space):
    """Подгонка: сетка кусочков находит своё место, по ним — точное аффинное преобразование."""
    work = 10 / space
    base = _ink(page, work)
    # снимок сразу кладём на лист по нынешней оценке: дальше ищем только малые сдвиги
    back = np.linalg.inv(np.vstack([shift, [0, 0, 1]]))
    grow = np.diag([1 / work, 1 / work, 1])
    size = base.shape[1], base.shape[0]
    whole = tuple((back @ grow)[:2].ravel())
    laid = piece.transform(size, Image.AFFINE, whole, Image.BICUBIC, fillcolor=255)
    there = np.asarray(Image.new("L", piece.size, 255).transform(size, Image.AFFINE, whole, Image.NEAREST)) > 128
    own = _ink(laid, 1)
    half, reach, pairs = 26, 14, []
    ys, xs = np.nonzero(there)
    if not len(ys):
        return shift
    for cy in np.linspace(ys.min() + half, ys.max() - half, 8).astype(int):
        for cx in np.linspace(xs.min() + half, xs.max() - half, 8).astype(int):
            y0, x0 = cy - half - reach, cx - half - reach
            bit = own[max(0, cy - half):cy + half, max(0, cx - half):cx + half]
            room = base[max(0, y0):cy + half + reach, max(0, x0):cx + half + reach]
            if y0 < 0 or x0 < 0 or room.shape != (2 * (half + reach),) * 2 or bit.std() < .05 or room.std() < .02 \
                    or not there[cy - half:cy + half, cx - half:cx + half].all():
                continue
            made = np.fft.irfft2(np.fft.rfft2(room - room.mean()) *
                                 np.conj(np.fft.rfft2(bit - bit.mean(), room.shape)), room.shape)
            made = made[:2 * reach + 1, :2 * reach + 1]
            y, x = np.unravel_index(int(made.argmax()), made.shape)
            pairs.append((cx / work, cy / work, (cx + x - reach) / work, (cy + y - reach) / work))
    if len(pairs) < 5:
        return shift
    pairs = np.array(pairs)
    keep, made = np.ones(len(pairs), bool), None
    for _ in range(8):
        if keep.sum() < 5:
            return shift
        side = np.c_[pairs[keep, :2], np.ones(keep.sum())]
        made = np.linalg.lstsq(side, pairs[keep, 2:], rcond=None)[0].T
        off = np.hypot(*(np.c_[pairs[:, :2], np.ones(len(pairs))] @ made.T - pairs[:, 2:]).T)
        fresh = off <= max(.2 * space, 1.6 * np.median(off))
        if (fresh == keep).all():
            break
        keep = fresh
    stretch = np.linalg.svd(made[:, :2])[1]
    if not (.85 < stretch.min() and stretch.max() < 1.18):
        return shift
    return (np.vstack([made, [0, 0, 1]]) @ np.vstack([shift, [0, 0, 1]]))[:2]
