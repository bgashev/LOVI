"""Глаз Clicker: снимок экрана и поиск на нём запомненной картинки. Свои формулы, без чужих библиотек зрения."""
import sys

import numpy as np

WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
fake = None            # для проверок: функция, которая возвращает картинку «экрана»


def screen(box=None):
    """(картинка RGB, (x, y) её левого верхнего угла). Координаты настоящие, в точках экрана."""
    if fake is not None:
        image, corner = fake(), (0, 0)
    else:
        from PIL import ImageGrab
        if WINDOWS:
            import ctypes
            user = ctypes.windll.user32
            corner = user.GetSystemMetrics(76), user.GetSystemMetrics(77)      # все мониторы сразу
            image = ImageGrab.grab(all_screens=True).convert("RGB")
        else:
            image, corner = ImageGrab.grab().convert("RGB"), (0, 0)
    if box is None:
        return image, corner
    x0, y0 = max(0, box[0] - corner[0]), max(0, box[1] - corner[1])
    x1, y1 = min(image.width, box[2] - corner[0]), min(image.height, box[3] - corner[1])
    return image.crop((x0, y0, max(x0 + 1, x1), max(y0 + 1, y1))), (x0 + corner[0], y0 + corner[1])


def density():
    """Во сколько раз снимок крупнее координат мыши: на Mac с Retina — в два."""
    if not MAC or fake is not None:
        return 1.0
    from PySide6.QtGui import QGuiApplication
    main = QGuiApplication.primaryScreen()
    return main.devicePixelRatio() if main else 1.0


def grey(image):
    return np.asarray(image.convert("L"), np.float32)


def half(a):
    h, w = a.shape[0] // 2 * 2, a.shape[1] // 2 * 2
    a = a[:h, :w]
    return (a[::2, ::2] + a[1::2, ::2] + a[::2, 1::2] + a[1::2, 1::2]) / 4


def agree(page, one):
    """Карта сходства рисунка (−1…1) для каждого места листа."""
    from scipy.signal import fftconvolve
    h, w = one.shape
    n = h * w
    flat = one - one.mean()
    power = float((flat ** 2).sum())
    cross = fftconvolve(page, flat[::-1, ::-1], "valid")
    sums = np.pad(page.astype(np.float64), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    squares = np.pad(page.astype(np.float64) ** 2, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    window = lambda s: s[h:, w:] - s[:-h, w:] - s[h:, :-w] + s[:-h, :-w]
    spread = np.maximum(window(squares) - window(sums) ** 2 / n, 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = cross / np.sqrt(spread * power)
    out[~np.isfinite(out) | (spread < n * 1.0)] = 0
    return out


def spoiled(seen, one):
    """Самое непохожее пятнышко: рамка та же, а слово на кнопке другое."""
    from scipy.ndimage import uniform_filter
    return float(uniform_filter(np.abs(seen - one), 9).max())


def look(image, want):
    """Лучшее место картинки want на image: (x, y, сходство 0…1). Сходство учитывает и рисунок, и цвет."""
    return max(spots(image, want), key=lambda one: one[2], default=(0, 0, 0.0))


def spots(image, want):
    """До пяти самых похожих мест: [(x, y, сходство)]."""
    if want.width > image.width or want.height > image.height or min(want.size) < 4:
        return []
    page, one = grey(image), grey(want)
    colour_page, colour = np.asarray(image, np.float32), np.asarray(want, np.float32)
    plain = float(one.std()) < 3                 # ровный цвет: рисунка нет, сравниваем только цвет
    step, small_page, small = 1, page, one
    while min(small.shape) >= 16 and small_page.size > 300_000 and step < 4 and not plain:
        small_page, small, step = half(small_page), half(small), step * 2
    if plain:
        from scipy.ndimage import uniform_filter
        far = np.abs(colour_page - colour.mean(axis=(0, 1))).mean(axis=2)
        way = 1 - uniform_filter(far, one.shape)[one.shape[0] // 2:page.shape[0] - (one.shape[0] - 1) // 2,
                                                 one.shape[1] // 2:page.shape[1] - (one.shape[1] - 1) // 2] / 64
        y, x = np.unravel_index(int(way.argmax()), way.shape)
        return [(int(x), int(y), max(0.0, float(way[y, x])))]
    field = agree(small_page, small)
    out = []
    for _ in range(5):                           # пять лучших кандидатов проверяем в полном размере
        y, x = np.unravel_index(int(field.argmax()), field.shape)
        if field[y, x] < .35:
            break
        x0, y0 = max(0, x * step - 2 * step), max(0, y * step - 2 * step)
        part = page[y0:y0 + one.shape[0] + 5 * step, x0:x0 + one.shape[1] + 5 * step]
        if part.shape[0] >= one.shape[0] and part.shape[1] >= one.shape[1]:
            near = agree(part, one)
            dy, dx = np.unravel_index(int(near.argmax()), near.shape)
            px, py = x0 + int(dx), y0 + int(dy)
            seen = colour_page[py:py + one.shape[0], px:px + one.shape[1]]
            tone = float(np.abs(seen - colour).mean())       # тот же рисунок другого цвета — другая кнопка
            score = max(0.0, float(near[dy, dx])) * (1 - min(1.0, tone / 90)) * (1 - min(1.0, spoiled(page[py:py + one.shape[0], px:px + one.shape[1]], one) / 200))
            out.append((px, py, score))
        a, b = max(1, small.shape[0] // 2), max(1, small.shape[1] // 2)
        field[max(0, y - a):y + a + 1, max(0, x - b):x + b + 1] = -1
    return out


def find(want, like=.9, box=None, near=None):
    """Место картинки на экране: (x, y, сходство) левого верхнего угла в координатах мыши, или None.

    near — где место было при записи (угол картинки): из одинаковых кнопок берём ту, что ближе к нему."""
    image, corner = screen(box)
    k, fit = density(), [one for one in spots(image, want) if one[2] >= like]
    if not fit:
        return None
    most = max(one[2] for one in fit)
    if near is not None:
        fit = [one for one in fit if one[2] > most - .03]
        x, y, score = min(fit, key=lambda one: abs(corner[0] + one[0] / k - near[0]) + abs(corner[1] + one[1] / k - near[1]))
    else:
        x, y, score = max(fit, key=lambda one: one[2])
    return corner[0] + x / k, corner[1] + y / k, score


def still(before=None):
    """(мелкий снимок экрана, замерло ли всё с прошлого снимка before)"""
    now = grey(screen()[0].resize((240, 135)))
    return now, before is not None and float((np.abs(now - before) > 10).mean()) < .004
