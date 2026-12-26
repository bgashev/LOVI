"""Глаз для документов: лист в кадре, резкость букв, и сменил ли человек страницу.

Отличие от нот: линеек нет, а страницы одного договора похожи как близнецы. Поэтому новый снимок
разрешаем, только когда лист в кадре подвинули или убрали, и сверяем буквы, а не раскладку."""
import time

import numpy as np
from PIL import Image
from scipy import ndimage

from ..omr import paper

SIDE = 480, 672
SAME = .55


def crop(data, quad):
    high, wide = data.shape
    x0, y0 = np.clip(np.min(quad, 0), 0, 1) * [wide, high]
    x1, y1 = np.clip(np.max(quad, 0), 0, 1) * [wide, high]
    return data[int(y0 + .08 * (y1 - y0)):int(y1 - .08 * (y1 - y0)), int(x0 + .08 * (x1 - x0)):int(x1 - .08 * (x1 - x0))]


def sharpness(data):
    """Насколько крут край букв: 1 — перепад за одну точку. None — букв нет, судить не по чему."""
    if min(data.shape) < 40:
        return None
    steep = np.hypot(ndimage.sobel(data, 0), ndimage.sobel(data, 1)) / 8
    k = 12
    high, wide = data.shape[0] // k, data.shape[1] // k
    marks = []
    for r in range(k):
        for c in range(k):
            box = np.s_[r * high:(r + 1) * high, c * wide:(c + 1) * wide]
            light, ink = np.percentile(data[box], 95), np.percentile(data[box], 2)
            if light - ink > max(28, .25 * light):
                marks.append(np.percentile(steep[box], 99) / (light - ink))
    return float(np.median(marks)) if len(marks) >= 4 else None


CELLS = 10, 7
FOG = .22               # край букв мягче этого: слова уже читаются через одно


def fog(data):
    """Карта страницы CELLS: где буквы чёткие (GOOD), где смазаны (SOFT), где их нет (EMPTY). data — страница около 1100 точек.

    Смаз от руки гасит края только в одну сторону, поэтому смотрим на худшую из двух; общая крутизна его не видит."""
    across, along = np.abs(ndimage.sobel(data, 1)) / 8, np.abs(ndimage.sobel(data, 0)) / 8
    steep = np.hypot(across, along)
    out = np.full(CELLS, paper.EMPTY, np.uint8)
    for r in range(CELLS[0]):
        for c in range(CELLS[1]):
            box = np.s_[data.shape[0] * r // CELLS[0]:data.shape[0] * (r + 1) // CELLS[0], data.shape[1] * c // CELLS[1]:data.shape[1] * (c + 1) // CELLS[1]]
            light, mark = np.percentile(data[box], (95, 2))
            deep = light - mark
            # буквы — это много краёв и мало тёмного; у картинки, печати и крупной надписи свой рисунок, его не судим
            if deep < max(28, .25 * light) or steep[box].mean() < .03 * deep or (data[box] < light - .5 * deep).mean() > .3:
                continue
            one, two = (np.percentile(part[box], 99) / deep for part in (across, along))
            if min(one, two) < .06:             # одна линейка таблицы: про резкость молчит
                continue
            out[r, c] = paper.SOFT if min(one, two) < FOG else paper.GOOD
    return out


def foggy(cells):
    """Мутные места: [(x0, y0, x1, y1 в долях, чем плохо)]. Одинокая клетка — не место, а случайность."""
    marks, count = ndimage.label(cells == paper.SOFT, np.ones((3, 3)))
    found = []
    for n, (ys, xs) in enumerate(ndimage.find_objects(marks), 1):
        if (marks[ys, xs] == n).sum() >= 2:
            found.append((xs.start / CELLS[1], ys.start / CELLS[0], xs.stop / CELLS[1], ys.stop / CELLS[0], paper.WORDS[paper.SOFT]))
    return found


def face(data, quad=None):
    """Приметы страницы: сами буквы, приведённые к одному размеру."""
    image = Image.fromarray(data.clip(0, 255).astype(np.uint8))
    if quad is None:
        image = image.resize(SIDE, Image.BOX)
    else:
        image = image.transform(SIDE, Image.PERSPECTIVE, paper.solve(np.asarray(quad, float) * image.size, SIDE), Image.BICUBIC)
    small = np.asarray(image, np.float32)
    light = ndimage.gaussian_filter(ndimage.maximum_filter(small, 15), 6)
    ink = ndimage.gaussian_filter(np.clip(1 - small / np.maximum(light, 1), 0, 1), 1.6)[14:-14, 14:-14]
    # строки у страниц лежат одинаково: убираем их полосы, остаётся рисунок самих букв
    ink -= ndimage.gaussian_filter1d(ink, 10, axis=1)
    return ink


def alike(a, b):
    """Похожесть по кускам: каждый кусок ищет себя рядом, поэтому лёгкий сдвиг и изгиб не мешают."""
    marks, k, far = [], 5, 9
    high, wide = a.shape[0] // k, a.shape[1] // k
    for r in range(k):
        for c in range(k):
            y, x = r * high, c * wide
            bit = a[y + far:y + high - far, x + far:x + wide - far]
            room = b[y:y + high, x:x + wide]
            if bit.std() < .012:
                continue
            bit = bit - bit.mean()
            shape = room.shape
            hit = np.fft.irfft2(np.fft.rfft2(room) * np.conj(np.fft.rfft2(bit, shape)), shape)[:2 * far + 1, :2 * far + 1]
            power = np.fft.irfft2(np.fft.rfft2(room ** 2) * np.conj(np.fft.rfft2(np.ones_like(bit), shape)), shape)[:2 * far + 1, :2 * far + 1]
            marks.append(float((hit / np.sqrt(np.maximum(power, 1e-4) * (bit ** 2).sum())).max()))
    return float(np.median(marks)) if len(marks) >= 3 else 0.0


class Watcher(paper.Watcher):
    CALM, HOLD = .012, 6
    ENOUGH = .8             # с: на медленном компьютере кадров мало, хватит и времени
    MOVED = .05             # угол ушёл дальше этого — лист трогали
    NEW = 3                 # столько чётких кадров подряд лист должен быть незнакомым: один кадр ошибается

    def __init__(self):
        super().__init__()
        self.away, self.stay, self.since, self.strange = 0, None, 0.0, 0

    def taken(self, faces):
        super().taken(faces)
        self.away, self.strange, self.stay = 0, 0, None if self.quad is None else self.quad.copy()

    def look(self, data):
        shake, wave = self.follow(data)
        hint = self.advise(data)
        if self.fired:
            gone = self.quad is None or wave > .30 or (
                self.stay is not None and np.abs(self.quad - self.stay).max() > self.MOVED)
            self.away += gone
            if self.away >= 2 and hint == "ok" and shake < self.quiet:
                if self.known(data):
                    self.away, self.strange, self.stay = 0, 0, self.quad.copy()     # подвинули тот же лист
                else:
                    self.strange += 1
                    if self.strange >= self.NEW:
                        self.strange = 0
                        self.rearm()
            if self.fired:
                return {"quad": self.quad, "hint": "next", "share": 0.0, "staves": 0}
        if hint == "ok":
            if self.steady(shake):
                self.since = self.since or time.monotonic()
            else:
                self.since, hint = 0.0, "hold"
        else:
            self.calm, self.since = 0, 0.0
        share = self.calm / self.HOLD
        if self.calm >= 3:
            share = max(share, (time.monotonic() - self.since) / self.ENOUGH)
        return {"quad": self.quad, "hint": hint, "share": min(1.0, share), "staves": 0}

    def look_close(self, data, usual):
        """Просили поднести телефон к мутному месту: ждём, пока лист перестанет помещаться целиком и буквы станут чёткими."""
        self.spot(data)
        thumb = np.asarray(Image.fromarray(data.clip(0, 255).astype(np.uint8)).resize((48, 48), Image.BOX), np.float32)
        shake = 1.0 if self.last is None else float(np.abs(thumb - self.last).mean() / 40)
        self.last = thumb
        sharp = sharpness(data)
        if float(np.percentile(data, 90)) < 62:
            hint = "dark"
        elif self.whole_quad is not None and paper.area(self.whole_quad) < .85 or sharp is None:
            hint = "close"
        elif sharp < .22:
            hint = "blur"
        else:
            hint = "ok" if shake < self.STILL else "hold"
        self.calm = self.calm + 1 if hint == "ok" else max(0, self.calm - 3) if hint == "hold" else 0
        return {"quad": None, "hint": hint, "share": min(1.0, self.calm / self.HOLD), "staves": 0}

    def spot(self, data):
        self.whole_quad = super().spot(data)
        return self.whole_quad

    def known(self, data):
        mine = face(data, self.quad)
        return any(alike(mine, one) > SAME for one in self.sign)

    def advise(self, data):
        if float(np.percentile(data, 90)) < 62:
            return "dark"
        if self.quad is None:
            return "back" if self.cropped else "page"
        if paper.cut(data, self.quad):
            return "back"
        if paper.area(self.quad) < .20:
            return "closer"
        sharp = sharpness(crop(data, self.quad))
        return "blur" if sharp is not None and sharp < .19 else "ok"
