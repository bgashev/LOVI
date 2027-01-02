"""Хромакей и маски клипа. Одна функция на кадр: и в окне, и в готовом ролике, расходиться им негде."""
import numpy as np
from PySide6.QtGui import QColor, QImage

SHAPES = (("ellipse", "Круг"), ("rect", "Прямоугольник"))
KEY = {"color": "#00B140", "amount": .4, "soft": .35, "spill": True}
MASK = {"shape": "ellipse", "x": .5, "y": .5, "w": .6, "h": .6, "soft": .15, "invert": False}
KEY_COLOURS = ("#00B140", "#00FF00", "#0047BB", "#FFFFFF", "#000000")


def _number(value, low, high, fallback):
    return min(high, max(low, float(value))) if isinstance(value, (int, float)) and value == value else fallback


def clean_key(data):
    """Настройки из файла проекта: чужое и кривое меняем на обычное. Пустой словарь: хромакей выключен."""
    if not isinstance(data, dict) or not data:
        return {}
    colour = data.get("color")
    colour = colour.upper() if isinstance(colour, str) and QColor(colour).isValid() and len(colour) == 7 else KEY["color"]
    return {"color": colour, "amount": _number(data.get("amount"), 0, 1, KEY["amount"]), "soft": _number(data.get("soft"), 0, 1, KEY["soft"]), "spill": bool(data.get("spill", True))}


def clean_mask(data):
    if not isinstance(data, dict) or not data:
        return {}
    out = {"shape": data.get("shape") if data.get("shape") in dict(SHAPES) else MASK["shape"], "invert": bool(data.get("invert"))}
    for name, low, high in (("x", 0, 1), ("y", 0, 1), ("w", .02, 2), ("h", .02, 2), ("soft", 0, 1)):
        out[name] = _number(data.get(name), low, high, MASK[name])
    return out


def active(clip):
    return clip is not None and bool(clip.key or clip.mask)


def _chroma(r, g, b):
    return -.168736 * r - .331264 * g + .5 * b, .5 * r - .418688 * g - .081312 * b


def _keyed(pixels, key):
    """Доля непрозрачности по отличию цвета от фонового; заодно убирает цветной отсвет."""
    colour = QColor(key["color"])
    want = np.array([colour.red(), colour.green(), colour.blue()], np.float32) / 255
    top = np.iinfo(pixels.dtype).max
    r, g, b = (pixels[..., n].astype(np.float32) / top for n in (2, 1, 0))
    u, v = _chroma(r, g, b)
    wu, wv = _chroma(*want)
    grey = np.hypot(wu, wv) < .08                          # белый, чёрный, серый фон: смотрим на яркость
    if grey:
        light = .299 * r + .587 * g + .114 * b
        far = np.abs(light - float(.299 * want[0] + .587 * want[1] + .114 * want[2])) + np.hypot(u, v)
    else:
        far = np.hypot(u - wu, v - wv)
    edge = .04 + key["amount"] * .40
    alpha = np.clip((far - edge) / (.01 + key["soft"] * .25), 0, 1)
    if key["spill"] and not grey:
        main = int(np.argmax(want))                        # 0 красный, 1 зелёный, 2 синий
        if main:
            at = {1: 1, 2: 0}[main]                        # место канала в памяти: синий, зелёный, красный
            others = [n for n in (0, 1, 2) if n != at]
            limit = np.maximum(pixels[..., others[0]], pixels[..., others[1]])
            pixels[..., at] = np.minimum(pixels[..., at], limit)
    return alpha


def _shaped(high, wide, mask):
    x = (np.arange(wide, dtype=np.float32) + .5) / wide - mask["x"]
    y = (np.arange(high, dtype=np.float32) + .5) / high - mask["y"]
    x, y = np.abs(x) / (mask["w"] / 2), np.abs(y)[:, None] / (mask["h"] / 2)
    far = np.sqrt(x * x + y * y) if mask["shape"] == "ellipse" else np.maximum(x, y)
    alpha = np.clip((1 - far) / max(.006, mask["soft"]) + .5, 0, 1)
    return 1 - alpha if mask["invert"] else alpha


def apply(image, clip):
    """Картинка клипа с дырами там, где хромакей и маска. Исходную не трогает."""
    if not active(clip) or image.isNull():
        return image
    deep = image.depth() > 32                     # 16 бит на канал: в памяти красный, зелёный, синий
    shape, kind, size = (QImage.Format_RGBA64, np.uint16, 8) if deep else (QImage.Format_ARGB32, np.uint8, 4)
    image = image.convertToFormat(shape)
    wide, high = image.width(), image.height()
    out = np.frombuffer(image.constBits(), kind).reshape(high, image.bytesPerLine() // size, 4)[:, :wide].copy()
    alpha = out[..., 3].astype(np.float32)
    if clip.key:
        alpha *= _keyed(out[..., 2::-1] if deep else out, clip.key)       # ему нужен порядок синий, зелёный, красный
    if clip.mask:
        alpha *= _shaped(high, wide, clip.mask)
    out[..., 3] = alpha + .5
    return QImage(out.tobytes(), wide, high, wide * size, shape).copy()


def backdrop(image):
    """Цвет фона по краям кадра, если он похож на зелёный или синий; иначе обычный зелёный."""
    if image.isNull():
        return KEY["color"]
    wide, high = image.width() - 1, image.height() - 1
    spots = [image.pixelColor(x, y) for i in range(12) for x, y in ((wide * i // 11, 0), (0, high * i // 11), (wide, high * i // 11))]
    r, g, b = (int(np.median([getattr(c, n)() for c in spots])) for n in ("red", "green", "blue"))
    return QColor(r, g, b).name().upper() if max(g, b) - r > 50 else KEY["color"]
