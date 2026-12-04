"""Растр → вектор: чистка (по желанию нейросетью), ровная палитра и трассировка VTracer."""
import numpy as np
from PIL import Image, ImageFilter

from . import toolwork

PRESETS = {
    "logo": dict(title="Логотип", note="ровные заливки, чистые края",
                 colors=0, smooth=2, speckle=6, merge=34),
    "bw": dict(title="Чёрно-белый", note="подписи, штампы, эскизы",
               colors=2, smooth=2, speckle=6, merge=34),
    "art": dict(title="Цветной рисунок", note="иллюстрации с оттенками",
                colors=32, smooth=1, speckle=4, merge=18),
}
# сглаживание: (угол, после которого ставится излом; наименьшая длина отрезка; склейка)
SMOOTH = ((30, 3.5, 30), (60, 4.0, 45), (75, 5.0, 55), (100, 6.5, 70))
WORK = 2200      # длинная сторона, на которой идёт трассировка
CLEAN_MAX = 900  # мельче этого картинку есть смысл чистить нейросетью
AUTO_MAX = 24


def worth_cleaning(size):
    return max(size) <= CLEAN_MAX


def prepared(image, cleaned=None):
    """Картинка для трассировки: увеличенная (нейросетью или обычным способом) и сама мера."""
    if cleaned is not None:
        image = cleaned
    long = max(image.size)
    factor = 1.0
    if long > WORK:
        factor = WORK / long
    elif long < 1200:
        factor = min(4.0, 1200 / long)
    if factor != 1.0:
        size = (max(1, round(image.width * factor)), max(1, round(image.height * factor)))
        image = image.resize(size, Image.LANCZOS)
    return image.convert("RGBA")


def palette(rgb, mask, colors=0, merge=34):
    """Главные цвета по ровным местам: переходные пиксели на краях не в счёт."""
    flat = rgb.astype(np.int16)
    edge = np.zeros(rgb.shape[:2], bool)
    for axis in (0, 1):
        for shift in (2, -2):
            edge |= np.abs(flat - np.roll(flat, shift, axis)).sum(axis=2) > 36
    keep = mask & ~edge
    if keep.sum() < max(64, mask.sum() * .05):
        keep = mask
    pixels = rgb[keep]
    if not len(pixels):
        return np.array([[0, 0, 0]], np.float32)
    pixels = pixels[::max(1, len(pixels) // 200_000)].astype(np.float32)
    bins = (pixels // 12).astype(np.int32)
    codes = bins[:, 0] * 484 + bins[:, 1] * 22 + bins[:, 2]
    values, inverse, counts = np.unique(codes, return_inverse=True, return_counts=True)
    means = np.stack([np.bincount(inverse, pixels[:, c]) / counts for c in range(3)], axis=1)
    limit = colors or AUTO_MAX
    chosen, smallest = [], len(pixels) * (.001 if not colors else .0002)
    for i in np.argsort(-counts):
        if len(chosen) >= limit or (counts[i] < smallest and len(chosen) >= 2):
            break
        if all(np.linalg.norm(means[i] - c) > merge for c in chosen):
            chosen.append(means[i])
    if colors and len(chosen) < min(colors, len(values)):  # просили больше: берём ближе по тону
        for i in np.argsort(-counts):
            if len(chosen) >= min(colors, len(values)):
                break
            if all(np.linalg.norm(means[i] - c) > 12 for c in chosen):
                chosen.append(means[i])
    centers = np.array(chosen, np.float32)
    for _ in range(3):  # подвинуть цвета в середину своих пикселей
        near = nearest(pixels, centers)
        for k in range(len(centers)):
            own = pixels[near == k]
            if len(own):
                centers[k] = np.median(own, axis=0)
    # после подвижки близнецы (две почти одинаковые краски) сливаются в одну
    unique = []
    for center in centers:
        if all(np.linalg.norm(center - other) > (12 if colors else merge * .85) for other in unique):
            unique.append(center)
    return np.array(unique, np.float32)


def nearest(pixels, centers):
    out = np.empty(len(pixels), np.uint8)
    for start in range(0, len(pixels), 100_000):
        part = pixels[start:start + 100_000]
        gap = ((part[:, None, :] - centers[None]) ** 2).sum(axis=2)
        out[start:start + 100_000] = gap.argmin(axis=1)
    return out


def flatten(image, preset, colors=0, threshold=0):
    """RGBA → та же картинка только из цветов палитры; прозрачность — да или нет."""
    data = np.asarray(image)
    rgb, alpha = data[..., :3], data[..., 3]
    solid = alpha > 127
    if preset == "bw":
        gray = (rgb @ np.array([.299, .587, .114])).astype(np.float32)
        # сдвиг порога: плюс — больше чёрного, минус — больше белого
        level = (otsu(gray[solid]) if solid.any() else 128) + threshold
        index = (gray > level).astype(np.uint8)
        centers = np.array([[16, 14, 12], [255, 255, 255]], np.float32)
    else:
        options = PRESETS[preset]
        centers = palette(rgb, solid, colors or options["colors"], options["merge"])
        index = nearest(rgb.reshape(-1, 3).astype(np.float32), centers).reshape(alpha.shape)
    tidy = Image.fromarray(index, "L").filter(ImageFilter.ModeFilter(5))
    index = np.asarray(tidy)
    out = np.empty_like(data)
    out[..., :3] = (centers[index] + .5).astype(np.uint8)
    out[..., 3] = np.where(solid, 255, 0)
    out[~solid] = 0
    used = np.unique(index[solid]) if solid.any() else []
    return Image.fromarray(out, "RGBA"), ["#%02x%02x%02x" % tuple((centers[k] + .5).astype(int))
                                          for k in used]


def otsu(values):
    counts = np.bincount(values.astype(np.int32).clip(0, 255), minlength=256).astype(np.float64)
    total = counts.sum()
    weight = np.cumsum(counts)
    mean = np.cumsum(counts * np.arange(256))
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mean[-1] * weight / total - mean) ** 2 / (weight * (total - weight))
    return float(np.nanargmax(between))


def drop_backdrop(image, tolerance=30):
    """Однотонный фон от краёв становится прозрачным (внутренние белые пятна остаются)."""
    from PIL import ImageDraw
    data = np.asarray(image.convert("RGBA"))
    rim = np.concatenate([data[0], data[-1], data[:, 0], data[:, -1]])[:, :3].astype(np.float32)
    back = np.median(rim, axis=0)
    close = np.sqrt(((data[..., :3].astype(np.float32) - back) ** 2).sum(axis=2)) <= tolerance
    # заливка от краёв по маске «похоже на фон»
    field = Image.fromarray(np.where(close, 255, 0).astype(np.uint8), "L")
    framed = Image.new("L", (field.width + 2, field.height + 2), 255)
    framed.paste(field, (1, 1))
    ImageDraw.floodfill(framed, (0, 0), 128)
    outside = np.asarray(framed)[1:-1, 1:-1] == 128
    out = data.copy()
    out[outside] = 0
    return Image.fromarray(out, "RGBA")


def trace(flat, preset, smooth, size, speckle=None):
    """Сведённая картинка → SVG в размерах оригинала."""
    try:
        import vtracer
    except ImportError:
        raise toolwork.Failed("модуль трассировки не загрузился") from None
    corner, length, splice = SMOOTH[smooth]
    scale = max(flat.size) / max(size)
    if speckle is None:
        speckle = PRESETS[preset]["speckle"]
    config = vtracer.Config(
        mode="polygon" if smooth == 0 else "spline", hierarchical="stacked",
        filter_speckle=max(0, int(round(speckle * max(1.0, scale)))), color_precision=8,
        layer_difference=1, corner_threshold=corner, length_threshold=length,
        splice_threshold=splice, path_precision=2)
    svg = vtracer.convert_pixels(flat.tobytes(), flat.width, flat.height, config)
    return resize_svg(svg, flat.size, size)


def resize_svg(svg, traced, size):
    """Размер документа — как у оригинала, координаты остаются точными через viewBox."""
    old = f'width="{traced[0]}" height="{traced[1]}"'
    new = f'width="{size[0]}" height="{size[1]}" viewBox="0 0 {traced[0]} {traced[1]}"'
    return svg.replace(old, new, 1)


def count_paths(svg):
    return svg.count("<path")


def write_pdf(svg, path):
    """Тот же рисунок кривыми в PDF: страница по размеру картинки (96 точек на дюйм)."""
    from PySide6.QtCore import QByteArray, QMarginsF, QSizeF, Qt
    from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
    from PySide6.QtSvg import QSvgRenderer
    drawing = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    if not drawing.isValid():
        raise toolwork.Failed("не получилось собрать PDF")
    size = drawing.defaultSize()
    writer = QPdfWriter(path)
    writer.setResolution(1200)
    writer.setPageSize(QPageSize(QSizeF(size.width() * .75, size.height() * .75), QPageSize.Point,
                                 "LOVI", QPageSize.ExactMatch))
    writer.setPageMargins(QMarginsF(0, 0, 0, 0), QPageLayout.Point)
    p = QPainter()
    if not p.begin(writer):
        raise toolwork.Failed("не получилось записать PDF")
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    drawing.render(p)
    p.end()
