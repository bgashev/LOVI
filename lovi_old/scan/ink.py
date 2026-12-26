"""Из фото листа — чистая страница: тени долой, бумага ровная, буквы чёткие, снимки на листе целы.

prepare() делает долгое один раз, finish() меняет вид за десятки миллисекунд: ползунки живые."""
from dataclasses import asdict, dataclass, replace

import numpy as np
from PIL import Image
from scipy import ndimage

VIEWS = (("photo", "Как есть"), ("color", "Документ"), ("vivid", "Яркий"),
         ("warm", "Тёплый"), ("grey", "Серый"), ("fine", "Ч/Б детали"),
         ("bw", "Ч/Б чёткий"), ("bold", "Ч/Б плотный"), ("pencil", "Карандаш"))
PLAIN = ("grey", "fine", "bw", "bold", "pencil", "warm")       # здесь ползунок цвета ничего не меняет
KNOBS = (("clean", "Белизна бумаги", 0, 100), ("contrast", "Контраст", -50, 50), ("light", "Яркость", -50, 50),
         ("sharp", "Резкость", 0, 100), ("colour", "Цвет", -50, 50))
START = {"photo": dict(clean=0, sharp=20), "color": dict(clean=65, sharp=40), "vivid": dict(clean=75, sharp=45),
         "grey": dict(clean=65, sharp=40), "bw": dict(clean=60, sharp=50), "fine": dict(clean=60, sharp=45),
         "bold": dict(clean=60, sharp=40), "pencil": dict(clean=55, sharp=45), "warm": dict(clean=60, sharp=40)}
CREAM, SEPIA = np.array([252, 244, 226], np.float32) / 255, np.array([46, 36, 28], np.float32) / 255


@dataclass(frozen=True)
class Look:
    view: str = "color"
    clean: int = 65
    contrast: int = 0
    light: int = 0
    sharp: int = 40
    colour: int = 0
    dust: bool = True           # убрать крапинки: грязь от ксерокса и пыль

    def turned(self, view):
        """Другой вид: ползунки встают в его начальные места."""
        return replace(Look(view=view, dust=self.dust), **START[view])

    def moved(self, name, value):
        return replace(self, **{name: value if name == "dust" else int(value)})

    def fresh(self):
        return self == self.turned(self.view)

    def pack(self):
        return asdict(self)


def look_of(saved):
    try:
        made = Look(**{k: v for k, v in (saved or {}).items() if k in Look.__dataclass_fields__})
        return made if made.view in START else Look()
    except TypeError:
        return Look()


def step(x, a, b):
    x = np.clip((x - a) / (b - a), 0, 1)
    return x * x * (3 - 2 * x)


def paper_of(small):
    """Свет на пустой бумаге под каждой точкой и карта мест, где не бумага, а картинка.

    Буквы тонкие, их стирает местный максимум. Фото и плашки широкие: там бумагу дорисовываем от соседей,
    иначе картинка выцвела бы вместе с тенями."""
    reach = max(5, max(small.shape[:2]) // 22 | 1)
    # за край листа продолжаем свет по ходу, а не зеркалом: иначе косая тень у самого края оставляет пятно
    pad = min(2 * reach, *(n - 1 for n in small.shape[:2]))
    thin = np.stack([ndimage.minimum_filter(ndimage.maximum_filter(ndimage.median_filter(small[..., c], 3), 5), 5)
                     for c in range(3)], -1)
    thin = np.pad(thin, ((pad, pad), (pad, pad), (0, 0)), "reflect", reflect_type="odd").clip(8, 270)
    small = np.pad(small, ((pad, pad), (pad, pad), (0, 0)), "reflect")
    high, wide = small.shape[:2]
    top = np.stack([ndimage.minimum_filter(ndimage.maximum_filter(thin[..., c], reach), reach) for c in range(3)], -1)
    light = top.mean(-1)
    around = ndimage.gaussian_filter(ndimage.maximum_filter(light, max(high, wide) // 3 | 1), max(high, wide) / 12)
    hue = top / np.maximum(light[..., None], 1)
    bright = light > np.percentile(light, 60)
    usual = np.median(hue[bright], 0) if bright.any() else np.ones(3)
    away = np.abs(hue - usual).max(-1)
    # тень ровная, фотография пёстрая: по этому их и различаем, когда обе тёмные
    rough = ndimage.gaussian_filter(np.abs(small.mean(-1) - ndimage.median_filter(small.mean(-1), 5)), reach / 2) / np.maximum(light, 1)
    ours = (light > around * np.where(away > .07, .80, np.where(rough < .02, .22, .34))) & (away < .22)
    if ours.mean() < .2:                        # цветная бумага или сплошная картинка: считаем бумагой всё
        ours = np.ones_like(ours)
    # белая чашка на снимке — часть снимка: дырки и бухты в картинках закрываем, одиночные крошки не считаем
    theirs = ndimage.binary_closing(np.pad(~ours, reach), iterations=max(3, reach))[reach:-reach, reach:-reach]
    theirs = ndimage.binary_fill_holes(theirs)
    marks, count = ndimage.label(theirs)
    if count:
        size = ndimage.sum(theirs, marks, range(1, count + 1))
        theirs = np.isin(marks, 1 + np.nonzero(size >= reach ** 2 * .8)[0])
    ours = ndimage.binary_erosion(~theirs, iterations=2, border_value=1)
    weight = ours.astype(np.float32)
    made, trust = np.zeros_like(top), np.zeros_like(light)
    for size in (reach / 4.5, max(high, wide) / 14, max(high, wide) / 4):
        near = ndimage.gaussian_filter(weight, size) + 1e-6
        for c in range(3):
            level = ndimage.gaussian_filter(top[..., c] * weight, size) / near
            made[..., c] += (1 - trust) * np.clip(near * 1.6, 0, 1) * level
        trust = trust + (1 - trust) * np.clip(near * 1.6, 0, 1)
    made /= np.maximum(trust[..., None], 1e-3)
    picture = ndimage.gaussian_filter(1 - weight, 1.5)
    inner = np.s_[pad:high - pad, pad:wide - pad]
    return np.maximum(made[inner], 24), picture[inner]


def scaled(array, size):
    if array.ndim == 2:
        return np.asarray(Image.fromarray(array.astype(np.float32)).resize(size, Image.BILINEAR))
    return np.stack([scaled(array[..., c], size) for c in range(array.shape[-1])], -1)


@dataclass
class Sheet:
    """Лист, разложенный на яркость и цвет без теней."""
    source: Image.Image
    tone: np.ndarray            # яркость относительно бумаги, 1 — чистая бумага
    tint: np.ndarray            # цвет: отклонение каналов от яркости
    picture: np.ndarray         # 1 — картинка на листе, 0 — бумага
    black: float                # насколько тёмные на листе буквы
    reach: float                # размер мелочи: от него радиус резкости
    clear: np.ndarray = None    # яркость без крапинок: считается один раз, когда понадобится

    def light(self, dust):
        if not dust:
            return self.tone
        if self.clear is None:
            self.clear = dusted(self)
        return self.clear


def dusted(sheet):
    """Без крапинок: стираем мелкие бледные пятна, рядом с которыми нет ничего написанного. Точки, запятые
    и «ё» стоят у букв, а карандаш и линейки длинные, поэтому остаются."""
    tone, reach = sheet.tone, sheet.reach
    marks, count = ndimage.label(tone < .87, np.ones((3, 3)))
    if not count:
        return tone
    size = np.bincount(marks.ravel())
    deep = np.full(count + 1, 1.0)
    deep[1:] = ndimage.minimum(tone, marks, range(1, count + 1))
    small = size <= max(6, (6.5 * reach) ** 2)
    small[0] = False
    k = max(1, round(3 * reach))                     # соседей ищем на уменьшенном листе: так в разы быстрее
    high, wide = tone.shape
    real = np.pad(~small[marks] & (marks > 0), ((0, -high % k), (0, -wide % k)))
    real = real.reshape(real.shape[0] // k, k, -1, k).any((1, 3))
    near = ndimage.binary_dilation(real, np.ones((3, 3)), iterations=3).repeat(k, 0).repeat(k, 1)[:high, :wide]
    beside = np.zeros(count + 1, bool)
    beside[np.unique(marks[near])] = True
    gone = small & ~beside & (deep > .30)
    gone[0] = False
    spot = ndimage.binary_dilation(gone[marks], np.ones((3, 3)), iterations=max(1, round(reach))) & ((marks == 0) | gone[marks])
    return np.where(spot & (sheet.picture < .2), np.maximum(tone, 1), tone).astype(np.float32)


def prepare(image):
    image = image.convert("RGB")
    k = max(1, max(image.size) // 300)
    small = np.asarray(image.reduce(k), np.float32)
    paper, picture = paper_of(small)
    data = np.asarray(image, np.float32)
    share = data / scaled(paper, image.size)
    tone = share @ np.array([.30, .59, .11], np.float32)
    tint = share - tone[..., None]
    # у самого обреза тень не с чем сравнить: лёгкую серость там прощаем
    high, wide = tone.shape
    side = max(2, round(.014 * min(high, wide)))
    ramp = lambda size: np.clip(1 - np.minimum(np.arange(size), np.arange(size)[::-1]) / side, 0, 1).astype(np.float32)
    rim = np.maximum(ramp(high)[:, None], ramp(wide)[None])
    tone = tone + .16 * rim * step(tone, .66, .84)
    probe = tone[::5, ::5]
    black = float(np.clip(np.percentile(probe, .6), .04, .42))
    return Sheet(image, tone, tint, scaled(picture, image.size).clip(0, 1), black, max(image.size) / 1700)


def edges(tone, sheet, power):
    """Резкость: только по краям букв, ровная бумага и шум на ней не трогаются."""
    if power <= 0:
        return tone
    edge = tone - ndimage.gaussian_filter(tone, max(.6, 1.15 * sheet.reach))
    keep = step(np.abs(edge), .012, .05)
    return tone + edge * keep * (2.6 * power / 100)


def letters(tone, sheet, look):
    """Чёрные буквы на белом: порог свой в каждом месте, поэтому бледный карандаш не теряется."""
    ink = 1 - tone
    # бледная сплошная заливка (маркер, серая графа) в двух цветах стала бы кляксой: считаем её бумагой
    k = max(1, round(5 * sheet.reach))
    high, wide = ink.shape
    flat = ink[:high // k * k, :wide // k * k].reshape(high // k, k, wide // k, k).mean((1, 3))
    fill = ndimage.maximum_filter(ndimage.minimum_filter(flat, 4), 6)
    ink = np.clip(ink - scaled(fill * (1 - step(fill, .3, .5)), (wide, high)), 0, 1)
    k = max(1, round(6 * sheet.reach))
    high, wide = ink.shape
    small = ink[:high // k * k, :wide // k * k].reshape(high // k, k, wide // k, k).max((1, 3))
    strong = ndimage.gaussian_filter(ndimage.maximum_filter(small, 7), 2)
    level = np.clip(scaled(strong, (wide, high)) * .46, .13 + .13 * look.clean / 100, .5)
    level = level + look.light / 260 - look.contrast / 1000
    return np.clip((level - ink) / .10 + .5, 0, 1)


def bolder(tone, sheet, look):
    """Плотные буквы: бледная печать и выцветший чек читаются. Штрих чуть толще, а мелкие просветы целы."""
    thick = ndimage.grey_erosion(tone, footprint=ndimage.generate_binary_structure(2, 1)) if sheet.reach >= 1 else tone
    mixed = tone * .45 + thick * .55
    lifted = replace(look, light=max(-50, look.light - 14), clean=max(0, look.clean - 15))
    return letters(mixed, sheet, lifted)


def fine(tone, sheet, look, faint=False):
    """Ч/Б с полутонами: у каждого места свой контраст, поэтому видны и бледный карандаш, и складки на снимке."""
    ink = np.clip(1 - tone, 0, 1)
    high, wide = ink.shape
    k = max(1, round(5 * sheet.reach))
    cells = ink[:high // k * k, :wide // k * k].reshape(high // k, k, wide // k, k)
    # ровная заливка (маркер, серая графа) — фон: усиливаем только то, что нарисовано поверх неё
    fill = ndimage.maximum_filter(ndimage.minimum_filter(cells.mean((1, 3)), 5), 5)
    small = np.clip(cells.max((1, 3)) - fill, 0, 1)
    fill = scaled(fill, (wide, high))
    wide_, soft = (5, 2) if faint else (11, 4)                  # карандаш рядом с жирной строкой не должен тонуть
    strong = ndimage.gaussian_filter(ndimage.maximum_filter(small, wide_), soft)
    strong = scaled(strong, (wide, high))
    goal, floor = (1.0, .10) if faint else (.96, .30)
    gain = goal / np.clip(strong, floor, 1)
    quiet = .016 + .05 * look.clean / 100                       # тише этого — фактура бумаги, а не рисунок
    drawn = np.clip(ink - fill - quiet, 0, 1) * gain / (1 - quiet)
    drawn = np.clip(drawn, 0, 1) ** (.56 if faint else .86)
    drawn = np.clip(drawn + np.clip(fill - quiet, 0, 1) * (1 - drawn), 0, 1)
    middle = ndimage.gaussian_filter(tone, 14 * sheet.reach)
    relief = np.clip(tone + (tone - middle) * .55, 0, 1)        # картинкам добавляем рельеф вместо белизны
    relief = np.clip((relief - .03) / .94, 0, 1)
    share = step(sheet.picture, .25, .75)
    page = (1 - drawn) * (1 - share) + relief * share
    page = page + (page - .5) * page * (1 - page) * 4 * (look.contrast / 60)
    return np.clip(page, 0, 1) ** (2 ** (-look.light / 42))


def finish(sheet, look, bits=False):
    """Готовая страница. bits — для «Ч/Б» отдать настоящие два цвета (картинки — точками)."""
    if look.view == "photo":
        return photo(sheet, look)
    tone = edges(sheet.light(look.dust), sheet, look.sharp)
    if look.view in ("fine", "pencil"):
        return Image.fromarray((fine(tone, sheet, look, look.view == "pencil") * 255 + .5).astype(np.uint8))
    if look.view in ("bw", "bold"):
        made = (letters if look.view == "bw" else bolder)(tone, sheet, look)
        soft = step(sheet.picture, .35, .65)
        whole = made * (1 - soft) + np.clip(tone, 0, 1) * soft
        page = Image.fromarray((whole * 255 + .5).astype(np.uint8))
        if not bits:
            return page
        hard = np.asarray(page) > 127
        if soft.max() > .5:
            dots = np.asarray(page.convert("1"))
            hard = np.where(soft > .5, dots, hard)
        return Image.fromarray(hard)
    white = 1.0 - .22 * look.clean / 100
    black = sheet.black * (.55 + .008 * look.contrast)
    page = np.clip((tone - black) / max(.2, white - black), 0, 1.02)
    page = page + (page - .5) * page * (1 - page) * 4 * (look.contrast / 60)
    # на картинках тени и света оставляем свои: белизна им не нужна
    own = np.clip(tone * (1 + look.contrast / 260) - look.contrast / 520, 0, 1.02)
    page = page + (own - page) * step(sheet.picture, .25, .75)
    page = np.clip(page, 0, 1.02) ** (2 ** (-look.light / 42))
    if look.view in ("grey", "warm"):
        page = page.clip(0, 1)
        if look.view == "grey":
            return Image.fromarray((page * 255 + .5).astype(np.uint8))
        return save(SEPIA + (CREAM - SEPIA) * page[..., None])
    # цвет: на самой бумаге его гасим (там только шум), в чернилах и картинках усиливаем
    power = np.abs(sheet.tint).max(-1)
    grow = (1.62 if look.view == "vivid" else 1.12) * (1 + look.colour / 50)
    keep = np.maximum(step(power, .025, .075), step(sheet.picture, .2, .6)) * grow
    return save(page[..., None] + sheet.tint * keep[..., None])


def photo(sheet, look):
    """«Как есть»: свет настоящий, меняются только ручки."""
    data = np.asarray(sheet.source, np.float32) / 255
    tone = data @ np.array([.30, .59, .11], np.float32)
    tint = (data - tone[..., None]) * (1 + look.colour / 50)
    if look.dust:               # крапинки видны на листе без теней; поправку переносим на настоящий снимок
        tone = tone * np.clip(sheet.light(True) / np.maximum(sheet.tone, .05), 1, 3)
    tone = edges(tone, sheet, look.sharp)
    if look.clean:
        tone = tone / max(.3, 1 - .35 * look.clean / 100 * (1 - float(np.percentile(tone[::9, ::9], 90))) * 2)
    tone = tone + (tone - .5) * look.contrast / 70
    return save(np.clip(tone, 0, 1)[..., None] ** (2 ** (-look.light / 42)) + tint)


def save(data):
    return Image.fromarray((np.clip(data, 0, 1) * 255 + .5).astype(np.uint8))
