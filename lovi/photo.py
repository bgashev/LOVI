"""Обработка для «Фоторедактора»: кадр, свет, цвет, выцветание, виньетка, зерно и фильтры.

Всё считается на numpy. Крупность зерна и виньетка привязаны к кадру, а не к пикселям,
поэтому сохранённый файл выглядит так же, как уменьшенный на экране."""
import math
import os

from .toolwork import Cancelled, _never, _stem, draft, free_path, load_picture

# ключ: подпись, минимум, максимум, значение по умолчанию
CONTROLS = {
    "ex": ("Свет", -100, 100, 0), "co": ("Контраст", -100, 100, 0),
    "hi": ("Света", -100, 100, 0), "sh": ("Тени", -100, 100, 0),
    "sa": ("Насыщенность", -100, 100, 0), "te": ("Тепло", -100, 100, 0),
    "ti": ("Оттенок", -100, 100, 0), "fd": ("Выцветание", 0, 100, 0),
    "vg": ("Виньетка", 0, 100, 0), "g": ("Сила", 0, 100, 0), "gs": ("Размер", 0, 100, 30),
    "k": ("Сила фильтра", 0, 100, 100),
    "sp": ("Резкость", 0, 100, 0),
    "tilt": ("Наклон", -150, 150, 0),  # в десятых долях градуса
}
SECTIONS = (("Свет", ("ex", "co", "hi", "sh")), ("Цвет", ("sa", "te", "ti", "fd", "vg")),
            ("Детали", ("sp",)), ("Зерно", ("g", "gs")))
GRAINS = ("Плёнка", "Крупное", "Цветное")
# «Фильтры»: шесть разделов по девять. Помимо ползунков у фильтра бывают
# tone  — подкраска (теней, светов) добавкой к красному, зелёному и синему;
# gain  — множители каналов; mix — веса каналов для чёрно-белого;
# pop   — насколько сочнее делать то, где уже преобладает красный, зелёный или синий.
CATEGORIES = (
    ("Кино", (
        ("Кино", {"co": 26, "sh": -6, "hi": -24, "sa": -14, "vg": 40, "split": 1}),
        ("Апельсин", {"co": 18, "sa": 6, "tone": ((-22, 4, 22), (24, 6, -20))}),
        ("Неон-ночь", {"co": 22, "sa": 18, "ex": -8, "vg": 34,
                       "tone": ((10, -14, 36), (22, -6, 12))}),
        ("Дюна", {"co": 14, "sa": -28, "te": 34, "hi": -18, "tone": ((6, 0, -6), (20, 8, -14))}),
        ("Матрица", {"co": 24, "sa": -34, "ex": -6, "vg": 32,
                     "tone": ((-14, 14, -8), (-8, 18, -6))}),
        ("Сумерки", {"co": 8, "sa": -16, "ex": -12, "te": -22, "vg": 30,
                     "tone": ((-6, -2, 24), (0, 0, 10))}),
        ("Вестерн", {"co": 32, "sa": -20, "te": 38, "ti": 6, "vg": 38, "g": 18, "gt": 0}),
        ("Драма", {"co": 40, "sa": -30, "hi": -30, "sh": -10, "vg": 52, "sp": 18}),
        ("Рассвет", {"co": -6, "sh": 16, "te": 16, "fd": 16,
                     "tone": ((12, -2, 14), (24, 8, -6))}),
    )),
    ("Плёнка", (
        ("90-е", {"fd": 46, "te": 18, "ti": -14, "sa": -8, "vg": 24, "g": 32, "gt": 0}),
        ("Лагом", {"co": -14, "sa": -18, "te": 10, "fd": 30, "hi": -10}),
        ("Мыльница", {"ex": 12, "co": 22, "sa": 10, "vg": 44, "g": 26, "gt": 0,
                      "tone": ((0, 6, 10), (6, 4, -8))}),
        ("Моменталка", {"co": -8, "fd": 38, "te": 8, "sa": -6, "vg": 18,
                        "tone": ((-6, 8, 16), (14, 8, -12))}),
        ("Выгорело", {"ex": 14, "co": -22, "sa": -26, "fd": 56, "te": 22}),
        ("Кросс", {"co": 30, "sa": 20, "tone": ((-16, 6, 34), (18, 16, -30))}),
        ("Слайд", {"co": 24, "sa": 30, "hi": -12, "sh": -8, "g": 14, "gt": 0,
                   "gain": (1.02, 1.0, 1.04)}),
        ("Архив", {"co": -6, "sa": -62, "te": 36, "fd": 34, "vg": 36, "g": 48, "gt": 1}),
        ("Лето-84", {"te": 30, "ti": 12, "fd": 24, "sa": 8, "g": 22, "gt": 2,
                     "tone": ((14, -4, 8), (14, 8, -16))}),
    )),
    ("Портрет", (
        ("Нежный", {"co": -16, "sh": 20, "hi": -8, "fd": 16, "te": 6, "sa": -4}),
        ("Персик", {"ex": 6, "co": -6, "sh": 12, "tone": ((8, 0, -2), (18, 4, -8))}),
        ("Фарфор", {"ex": 16, "co": -10, "sa": -22, "sh": 16, "te": -8,
                    "tone": ((0, 0, 6), (6, 2, 6))}),
        ("Бронза", {"co": 14, "te": 26, "sa": -6, "hi": -16, "tone": ((6, -2, -10), (14, 4, -10))}),
        ("Румянец", {"ex": 4, "ti": 14, "sh": 10, "pop": (.35, 0, 0),
                     "tone": ((6, -2, 4), (8, -2, 2))}),
        ("Мягкий свет", {"ex": 12, "co": -24, "sh": 26, "hi": 6, "fd": 12, "te": 12}),
        ("Студия", {"co": 12, "sh": 8, "hi": -6, "sa": 4, "vg": 20, "sp": 26}),
        ("Матовый", {"co": -10, "fd": 34, "sa": -12, "sh": -4}),
        ("Золотой час", {"ex": 4, "te": 40, "sa": 12, "sh": 14, "hi": -14,
                         "tone": ((10, 2, -8), (22, 10, -18))}),
    )),
    ("Природа", (
        ("Сочный", {"sa": 42, "co": 14, "sh": 18}),
        ("Север", {"te": -40, "co": 10, "sa": -10, "sh": 12}),
        ("Лес", {"co": 14, "sa": 6, "ex": -4, "pop": (0, .6, 0), "tone": ((-8, 8, -4), (4, 8, -8))}),
        ("Море", {"co": 12, "sa": 10, "te": -14, "pop": (0, .2, .55),
                  "tone": ((-10, 4, 14), (-4, 4, 8))}),
        ("Горы", {"co": 24, "sh": 14, "hi": -30, "sa": 8, "te": -12, "sp": 30}),
        ("Осень", {"co": 12, "sa": 14, "te": 28, "pop": (.5, 0, 0), "gain": (1.05, .98, .92)}),
        ("Весна", {"ex": 8, "sa": 24, "sh": 14, "ti": -6, "pop": (.1, .35, .1)}),
        ("Закат", {"co": 18, "sa": 26, "te": 34, "ti": 14, "hi": -20, "vg": 22,
                   "tone": ((8, -10, 18), (26, 2, -18))}),
        ("Туман", {"ex": 8, "co": -28, "sa": -24, "fd": 40, "te": -10}),
    )),
    ("Город", (
        ("Вечер", {"te": 42, "ti": 8, "co": 12, "sa": 14, "vg": 30}),
        ("Бетон", {"co": 18, "sa": -54, "te": -8, "sh": 8, "sp": 28}),
        ("Неон", {"co": 20, "sa": 38, "tone": ((14, -18, 30), (-14, 14, 22))}),
        ("Асфальт", {"co": 30, "ex": -10, "sa": -40, "hi": -14, "vg": 34, "sp": 34}),
        ("Метро", {"co": 10, "sa": -18, "fd": 14, "tone": ((-6, 12, 4), (6, 10, -14))}),
        ("Огни", {"co": 24, "sa": 22, "sh": -12, "te": 14, "vg": 40,
                  "tone": ((-8, -4, 18), (24, 10, -20))}),
        ("Хром", {"co": 34, "sa": -8, "hi": -8, "sh": -8, "sp": 40, "gain": (.98, 1.0, 1.06)}),
        ("Полдень", {"ex": 10, "co": 14, "hi": -26, "sh": 28, "sa": 16, "te": 6}),
        ("Дождь", {"co": 6, "ex": -8, "sa": -34, "te": -30, "fd": 18, "vg": 24}),
    )),
    ("Ч/Б", (
        ("Нуар", {"mix": (.3, .59, .11), "co": 46, "vg": 46, "g": 38, "gt": 1}),
        ("Серебро", {"mix": (.3, .59, .11), "co": 4, "fd": 24, "sh": 22}),
        ("Графит", {"mix": (.25, .6, .15), "co": 30, "ex": -10, "hi": -20, "sp": 24}),
        ("Газета", {"mix": (.3, .59, .11), "co": 40, "fd": 30, "g": 56, "gt": 0}),
        ("Красный", {"mix": (.9, .2, -.1), "co": 26, "vg": 22}),
        ("Зелёный", {"mix": (.1, .85, .05), "co": 14, "sh": 12}),
        ("Сепия", {"mix": (.3, .59, .11), "co": 6, "fd": 14, "vg": 24,
                   "tone": ((20, 6, -14), (26, 12, -18))}),
        ("Платина", {"mix": (.3, .59, .11), "co": -10, "ex": 6, "fd": 18,
                     "tone": ((-4, 0, 8), (4, 2, -2))}),
        ("Хайкей", {"mix": (.35, .55, .1), "ex": 30, "co": -8, "sh": 30}),
    )),
)
FILTERS = (("Оригинал", {}), *(item for _, group in CATEGORIES for item in group))


def category_of(index):
    """Номер раздела, где лежит фильтр; у «Оригинала» — первый."""
    return max(index - 1, 0) // 9
FRAME = 720     # длинная сторона кадра, в точках которой задана крупность зерна
STRIP = 512     # полный размер считаем полосами, чтобы не раздувать память
FULL = (0.0, 0.0, 1.0, 1.0)
GEOMETRY = ("turn", "flip", "tilt", "crop", "ratio")
# ключ, подпись, ширина к высоте (None — как угодно, 0 — как у самого фото)
RATIOS = (("free", "Свободно", None), ("orig", "Как есть", 0), ("1:1", "1:1", 1),
          ("4:5", "4:5", .8), ("3:2", "3:2", 1.5), ("2:3", "2:3", 2 / 3),
          ("16:9", "16:9", 16 / 9), ("9:16", "9:16", 9 / 16))


def neutral():
    """Настройки, при которых фото не меняется."""
    return {**{key: item[3] for key, item in CONTROLS.items()}, "gt": 0, "filter": 0,
            "turn": 0, "flip": 0, "crop": FULL, "ratio": "free"}


def changed(look):
    """Изменится ли фото хоть чем-то: кадром или цветом."""
    return framed(look) or colored(look)


def framed(look):
    return bool(look["turn"] or look["flip"] or look["tilt"] or tuple(look["crop"]) != FULL)


def colored(look):
    effect = resolve(look)
    return any(effect[k] for k in ("ex", "co", "hi", "sh", "sa", "te", "ti", "fd", "vg", "g",
                                   "sp", "split", "tone", "gain", "mix", "pop"))


def resolve(look):
    """Ручные правки плюс выбранный фильтр в заданную силу."""
    preset, share = FILTERS[look["filter"]][1], look["k"] / 100
    out = dict(look)
    for key in ("ex", "co", "hi", "sh", "sa", "te", "ti", "fd", "vg"):
        out[key] = look[key] + preset.get(key, 0) * share
    if not look["g"] and preset.get("g"):
        out["g"], out["gt"] = preset["g"] * share, preset["gt"]
    out["sp"] = min(look["sp"] + preset.get("sp", 0) * share, 100)
    out["split"] = share if preset.get("split") else 0.0
    for key in ("tone", "gain", "mix", "pop"):  # (значение, сила) или ничего
        out[key] = (preset[key], share) if share and key in preset else None
    return out


# --- кадр ------------------------------------------------------------------
def turned(look):
    """Поворот на 90° по часовой: настройки кадра после нажатия."""
    x0, y0, x1, y1 = look["crop"]
    return {"turn": (look["turn"] + 1) % 4, "crop": (1 - y1, x0, 1 - y0, x1)}


def mirrored(look):
    """Отражение того, что видно на экране, слева направо."""
    x0, y0, x1, y1 = look["crop"]
    return {"flip": 1 - look["flip"], "turn": -look["turn"] % 4, "tilt": -look["tilt"],
            "crop": (1 - x1, y0, 1 - x0, y1)}


def fit(ratio, width, height):
    """Самая большая рамка нужных пропорций по центру кадра width × height."""
    want = next(value for key, _, value in RATIOS if key == ratio)
    if not want:
        return FULL
    wide = min(1.0, want * height / width)
    high = min(1.0, width / (want * height))
    return ((1 - wide) / 2, (1 - high) / 2, (1 + wide) / 2, (1 + high) / 2)


def frame(image, look):
    """Отражение, поворот, наклон по горизонту и обрезка. Пустых углов не остаётся."""
    from PIL import Image
    if not framed(look):
        return image
    if look["flip"]:
        image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if look["turn"]:
        image = image.transpose({1: Image.Transpose.ROTATE_270, 2: Image.Transpose.ROTATE_180,
                                 3: Image.Transpose.ROTATE_90}[look["turn"]])
    if look["tilt"]:
        wide, high = image.size
        angle = math.radians(abs(look["tilt"] / 10))
        # столько кадра тех же пропорций помещается в повёрнутый без пустых углов
        share = 1 / (math.cos(angle) + math.sin(angle) * max(wide / high, high / wide))
        image = image.rotate(-look["tilt"] / 10, Image.Resampling.BICUBIC)
        new = max(int(wide * share), 1), max(int(high * share), 1)
        left, top = (wide - new[0]) // 2, (high - new[1]) // 2
        image = image.crop((left, top, left + new[0], top + new[1]))
    if tuple(look["crop"]) != FULL:
        wide, high = image.size
        x0, y0, x1, y1 = look["crop"]
        left, top = min(round(x0 * wide), wide - 1), min(round(y0 * high), high - 1)
        new_w = max(round(x1 * wide) - left, 1)
        new_h = max(round(y1 * high) - top, 1)
        want = next(value for key, _, value in RATIOS if key == look["ratio"])
        if want:  # запертые пропорции держим точно, без пары лишних точек от округления
            if new_w / new_h > want:
                new_w = max(round(new_h * want), 1)
            else:
                new_h = max(round(new_w / want), 1)
        image = image.crop((left, top, left + new_w, top + new_h))
    return image


def render(image, look, cancelled=_never):
    """Всё вместе: сначала кадр, потом цвет (виньетка ложится по новому кадру)."""
    return apply(frame(image, look), look, cancelled)


# --- цвет ------------------------------------------------------------------
def _lattice(seed, width, height, cell):
    """Опорная сетка шума с шагом cell (в точках кадра FRAME)."""
    import numpy
    cols, rows = int(width / cell) + 3, int(height / cell) + 3
    return (numpy.random.default_rng(seed).random((rows, cols), numpy.float32) - .5)


def _soft(grid, xs, ys, cell):
    """Плавный шум в точках xs × ys: сглаженная интерполяция опорной сетки."""
    import numpy
    fx, fy = xs / cell, ys / cell
    i, j = fx.astype(numpy.int32), fy.astype(numpy.int32)
    u, v = fx - i, fy - j
    u, v = u * u * (3 - 2 * u), (v * v * (3 - 2 * v))[:, None]
    upper = grid[j][:, i] * (1 - u) + grid[j][:, i + 1] * u
    lower = grid[j + 1][:, i] * (1 - u) + grid[j + 1][:, i + 1] * u
    return upper * (1 - v) + lower * v


def _grain_layers(v, width, height):
    """[(сетка, шаг, канал или None, множитель)] для выбранного вида зерна."""
    size = .6 + v["gs"] / 45
    if v["gt"] == 0:
        plan = ((1, size, None, 1.0),)
    elif v["gt"] == 1:
        plan = ((2, size * 2.6, None, 1.0), (3, size * 1.2, None, .6))
    else:
        plan = ((4, size * 1.5, 0, 1.2), (5, size * 1.5, 1, 1.0), (6, size * 1.5, 2, 1.3))
    return [(_lattice(seed, width, height, cell), cell, channel, gain)
            for seed, cell, channel, gain in plan]


def apply(image, look, cancelled=_never):
    """Картинка Pillow RGBA → новая картинка с правками. Прозрачность не меняется."""
    import numpy
    from PIL import Image
    if not colored(look):
        return image.copy()
    v = resolve(look)
    source = numpy.asarray(image.convert("RGBA"))
    high, wide = source.shape[:2]
    result = source.copy()
    scale = max(wide, high) / FRAME
    if v["sp"]:  # резкость до цвета и зерна; радиус привязан к кадру
        from PIL import ImageFilter
        soft = ImageFilter.UnsharpMask(max(scale * 1.1, .6), int(v["sp"] * 2.2), 1)
        source = source.copy()
        source[..., :3] = numpy.asarray(Image.fromarray(source[..., :3], "RGB").filter(soft))
    framed = (wide / scale, high / scale)
    layers = _grain_layers(v, *framed) if v["g"] else []
    xs = numpy.arange(wide, dtype=numpy.float32) / scale
    dx2 = ((numpy.arange(wide, dtype=numpy.float32) + .5) / wide - .5) ** 2
    luma = numpy.array([.299, .587, .114], numpy.float32)
    contrast = 1 + v["co"] / 110
    saturation = 1 + min(max(v["sa"], -100), 200) / 100
    for top in range(0, high, STRIP):
        if cancelled():
            raise Cancelled()
        rgb = source[top:top + STRIP, :, :3].astype(numpy.float32) * 2 ** (v["ex"] / 100)
        if v["sh"] or v["hi"]:
            light = numpy.clip(rgb @ luma / 255, 0, 1)
            rgb += (v["sh"] * .9 * (1 - light) ** 2.4 + v["hi"] * .9 * light ** 2.4)[..., None]
        rgb -= 128
        rgb *= contrast
        rgb += 128
        grey = (rgb @ luma)[..., None]
        rgb -= grey
        rgb *= saturation
        rgb += grey
        if v["pop"]:  # сочнее только там, где цвет и так преобладает
            amounts, share = v["pop"]
            base = (rgb @ luma)[..., None]
            for channel, amount in enumerate(amounts):
                if amount:
                    others = numpy.maximum(rgb[..., (channel + 1) % 3], rgb[..., (channel + 2) % 3])
                    mask = numpy.clip((rgb[..., channel] - others) / 48, 0, 1)[..., None]
                    rgb += (rgb - base) * (mask * amount * share)
        if v["mix"]:
            weights, share = v["mix"]
            mono = (rgb @ numpy.array(weights, numpy.float32))[..., None]
            rgb += (mono - rgb) * share
        if v["gain"]:
            factors, share = v["gain"]
            rgb *= 1 + (numpy.array(factors, numpy.float32) - 1) * share
        warm, tint = v["te"], v["ti"]
        rgb += numpy.array([warm * .45 + tint * .15, -tint * .35 + warm * .06,
                            -warm * .45 + tint * .15], numpy.float32)
        if v["split"]:  # «Кино»: тени в холод, света в тепло
            shift = (numpy.clip(rgb @ luma, 0, 255) / 255 - .5) * 44 * v["split"]
            rgb[..., 0] += shift
            rgb[..., 2] -= shift
        if v["tone"]:
            (low, up), share = v["tone"]
            light = numpy.clip(rgb @ luma / 255, 0, 1)[..., None]
            rgb += ((1 - light) ** 1.6 * numpy.array(low, numpy.float32)
                    + light ** 1.6 * numpy.array(up, numpy.float32)) * share
        if v["fd"]:
            q = v["fd"] / 100
            rgb *= 1 - .24 * q
            rgb += numpy.array([46, 42, 44], numpy.float32) * q
        rows = numpy.arange(top, top + rgb.shape[0], dtype=numpy.float32)
        if v["vg"]:
            far = dx2[None, :] + (((rows + .5) / high - .5) ** 2)[:, None]
            rgb *= (1 - v["vg"] / 100 * numpy.clip((far - .08) * 2.4, 0, 1))[..., None]
        if layers:
            ys = rows / scale
            power = v["g"] * 1.15 * (1 - .6 * numpy.abs(numpy.clip(rgb @ luma, 0, 255) / 255 - .5))
            if v["gt"] == 2:
                for grid, cell, channel, gain in layers:
                    rgb[..., channel] += _soft(grid, xs, ys, cell) * power * gain
            else:
                noise = sum(_soft(grid, xs, ys, cell) * gain for grid, cell, _, gain in layers)
                if v["gt"] == 1:  # крупное зерно контрастнее: комки, а не туман
                    noise = numpy.sign(noise) * numpy.abs(noise) ** .8 * 1.35
                rgb += (noise * power)[..., None]
        result[top:top + STRIP, :, :3] = numpy.clip(rgb, 0, 255).astype(numpy.uint8)
    return Image.fromarray(result, "RGBA")


def save(path, folder, look, cancelled=_never):
    """Сохраняет правки новым файлом: с прозрачностью в PNG, обычное фото в JPEG."""
    image, profile = load_picture(path)
    image = render(image, look, cancelled)
    clear = image.getchannel("A").getextrema()[0] < 255
    ext = "png" if clear else "jpg"
    part = draft(folder, ext)
    try:
        extra = {"icc_profile": profile} if profile else {}
        if clear:
            image.save(part, "PNG", **extra)
        else:
            image.convert("RGB").save(part, "JPEG", quality=94, subsampling=0, **extra)
        target = free_path(folder, _stem(path) + " — обработка", ext)
        os.replace(part, target)
        return target
    finally:
        if os.path.exists(part):
            os.remove(part)
