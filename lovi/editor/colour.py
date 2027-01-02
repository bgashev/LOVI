"""Цвет клипа: яркость, контраст, насыщенность, теплота. Одна формула и в окне, и в готовом ролике."""
import numpy as np
from PySide6.QtGui import QImage

from . import grade

# готовые настроения: ключ, название, (яркость, контраст, насыщенность, теплота)
MOODS = (("", "Как снято", (1.0, 1.0, 1.0, 0.0)), ("clean", "Чистый", (1.08, 1.06, 1.05, 0.0)), ("warm", "Тёплый", (1.04, 1.0, 1.15, .45)), ("cold", "Холодный", (1.0, 1.05, .95, -.45)),
         ("film", "Кино", (.94, 1.18, .82, .14)), ("juicy", "Сочный", (1.03, 1.12, 1.42, .06)), ("faded", "Выцветший", (1.1, .82, .72, .12)), ("mono", "Чёрно-белый", (1.02, 1.12, 0.0, 0.0)))


def matrix(clip):
    """Насыщенность и теплота разом: 3×3 над красным, зелёным и синим."""
    s, w = clip.sat, clip.warm
    r, g, b = .2126, .7152, .0722
    base = np.array([[r + (1 - r) * s, g - g * s, b - b * s], [r - r * s, g + (1 - g) * s, b - b * s], [r - r * s, g - g * s, b + (1 - b) * s]])
    return np.diag([1 + .16 * w, 1 + .02 * w, 1 - .20 * w]) @ base


def table(clip):
    """Контраст вокруг середины и яркость: 256 значений."""
    return np.clip((((np.arange(256) - 128) * clip.contrast) + 128) * clip.bright, 0, 255)


def plain(clip):
    return (clip.bright, clip.contrast, clip.sat, clip.warm) == (1.0, 1.0, 1.0, 0.0)


def apply(image, clip):
    """Готовый QImage в красках клипа. Прозрачность не трогаем."""
    if not clip.tinted or image.isNull():
        return image
    image = grade.apply(image, getattr(clip, "grade", None))
    if plain(clip):
        return image
    image = image.convertToFormat(QImage.Format_ARGB32)
    wide, high = image.width(), image.height()
    data = np.frombuffer(image.constBits(), np.uint8).reshape(high, image.bytesPerLine() // 4, 4)[:, :wide]
    out = data.copy()
    turn, line = matrix(clip).astype(np.float32), table(clip).astype(np.float32)
    colour = data[..., :3].astype(np.float32) @ turn[::-1, ::-1].T            # в памяти порядок синий, зелёный, красный
    out[..., :3] = line[np.clip(colour + .5, 0, 255).astype(np.uint8)] + .5
    return QImage(out.tobytes(), wide, high, wide * 4, QImage.Format_ARGB32).copy()


def filters(clip, deep=False):
    """То же самое для FFmpeg, с запятой на конце. deep: считать в 10 битах."""
    if plain(clip):
        return ""
    m = matrix(clip)
    names = [f"{a}{b}" for a in "rgb" for b in "rgb"]
    mix = ":".join(f"{n}={max(-2.0, min(2.0, v)):.4f}" for n, v in zip(names, m.flatten()))
    mid, top, space = ("512", "1023", "gbrap10le") if deep else ("128", "255", "gbrap")
    curve = f"'clip(((val-{mid})*{clip.contrast:.4f}+{mid})*{clip.bright:.4f},0,{top})'"
    return f"format={space},colorchannelmixer={mix},lutrgb=r={curve}:g={curve}:b={curve},"
