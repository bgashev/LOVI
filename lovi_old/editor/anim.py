"""Анимации появления и исчезания. Один и тот же код рисует предпросмотр и готовый файл.

p: насколько клип «уже здесь»: 0 нет совсем, 1 стоит как обычно. Исчезание это то же
движение, прокрученное назад."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath

# ключ, название появления, название исчезания
KINDS = (
    ("fade", "Проявление", "Растворение"),
    ("flash", "Вспышка", "В белое"),
    ("left", "Слева", "Влево"),
    ("right", "Справа", "Вправо"),
    ("up", "Снизу", "Вниз"),
    ("down", "Сверху", "Вверх"),
    ("grow", "Приближение", "Сжатие"),
    ("shrink", "Отдаление", "Наплыв"),
    ("pop", "Пружина", "Хлопок"),
    ("spin", "Вращение", "Улёт"),
    ("blur", "Из размытия", "В размытие"),
    ("pixel", "Из пикселей", "В пиксели"),
    ("wipe", "Шторка", "Стирание"),
    ("circle", "Круг", "В точку"),
    ("glitch", "Глитч", "Сбой"),
)
KEYS = tuple(k for k, _, _ in KINDS)


def clamp(value):
    return max(0.0, min(1.0, value))


def progress(clip, t):
    """(p появления, p исчезания) клипа в момент t."""
    came = clamp((t - clip.start) / min(clip.anim_in_dur, clip.dur)) if clip.anim_in else 1.0
    stays = clamp((clip.end - t) / min(clip.anim_out_dur, clip.dur)) if clip.anim_out else 1.0
    return came, stays


# переходы между клипами главной дорожки: то же движение, но под новым клипом ещё виден прошлый
JOINS = (("", "Без перехода"), ("fade", "Растворение"), ("right", "Сдвиг"), ("up", "Снизу"), ("shrink", "Наезд"), ("blur", "Размытие"), ("wipe", "Шторка"), ("circle", "Круг"), ("flash", "Вспышка"), ("glitch", "Глитч"),
         ("spin", "Вихрь"), ("pixel", "Пиксели"))


def joined(clip, t):
    """Насколько прошёл переход в клип: 1 — закончился."""
    return clamp((t - clip.start) / min(clip.join_dur, clip.dur)) if clip.join and clip.track == "main" else 1.0


def enter(painter, canvas, box, image, clip, came, stays, passed):
    """Клип на кадре: сначала переход, потом своё появление и исчезание."""
    if passed < 1:
        return draw(painter, canvas, box, image, clip.join, passed, clip.anim_out, stays)
    draw(painter, canvas, box, image, clip.anim_in, came, clip.anim_out, stays)


def _soften(image, p, mode):
    """Размытие и пиксели: уменьшаем картинку и растягиваем обратно."""
    full = max(1, image.width())
    low = min(full, 14 if mode == Qt.FastTransformation else 18)
    wide = max(1, int(full * (low / full) ** (1 - p)))
    if wide >= full:
        return image
    small = image.scaledToWidth(wide, Qt.SmoothTransformation)
    return small.scaled(image.size(), Qt.IgnoreAspectRatio, mode)


def _white(image, amount):
    """Залить белым только то, что в картинке непрозрачно."""
    out = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    colour = QColor(255, 255, 255)
    colour.setAlphaF(clamp(amount))
    p.fillRect(out.rect(), colour)
    p.end()
    return out


def draw(painter, canvas, box, image, kind_in="", p_in=1.0, kind_out="", p_out=1.0):
    """Нарисовать image в прямоугольнике box на кадре canvas с учётом обеих анимаций."""
    active = [(k, p) for k, p in ((kind_in, p_in), (kind_out, p_out)) if k and p < 1.0]
    painter.save()
    painter.setClipRect(canvas, Qt.IntersectClip)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    painter.setRenderHint(QPainter.Antialiasing)
    opacity, dx, dy, sx, sy, angle = painter.opacity(), 0.0, 0.0, 1.0, 1.0, 0.0
    glitch = None
    for kind, p in active:
        p = clamp(p)
        away = (1 - p) ** 3          # движение тормозит у цели
        soon = clamp(p * 3)          # прозрачность набирается быстро
        if kind == "fade":
            opacity *= p
        elif kind == "flash":
            image = _white(image, 1 - p)
            opacity *= clamp(p * 4)
        elif kind == "left":
            dx -= away * (box.right() - canvas.left())
        elif kind == "right":
            dx += away * (canvas.right() - box.left())
        elif kind == "up":
            dy += away * (canvas.bottom() - box.top())
        elif kind == "down":
            dy -= away * (box.bottom() - canvas.top())
        elif kind == "grow":
            sx = sy = sx * (1 - .65 * away)
            opacity *= soon
        elif kind == "shrink":
            sx = sy = sx * (1 + .7 * away)
            opacity *= soon
        elif kind == "pop":
            s = p - 1
            size = max(.001, 1 + 2.7 * s ** 3 + 1.7 * s ** 2)  # перелёт и возврат
            sx, sy = sx * size, sy * size
            opacity *= soon
        elif kind == "spin":
            angle -= away * 270
            sx = sy = sx * max(.001, 1 - away)
            opacity *= soon
        elif kind == "blur":
            image = _soften(image, p, Qt.SmoothTransformation)
            opacity *= clamp(p * 1.6)
        elif kind == "pixel":
            image = _soften(image, p, Qt.FastTransformation)
            opacity *= soon
        elif kind == "wipe":
            e = p * p * (3 - 2 * p)
            painter.setClipRect(QRectF(box.left(), box.top(), box.width() * e, box.height()),
                                Qt.IntersectClip)
        elif kind == "circle":
            e = p * p * (3 - 2 * p)
            reach = math.hypot(min(box.width(), canvas.width()),
                               min(box.height(), canvas.height())) / 2 + 2
            seen = box.intersected(canvas)
            hole = QPainterPath()
            hole.addEllipse(seen.center(), reach * e, reach * e)
            painter.setClipPath(hole, Qt.IntersectClip)
        elif kind == "glitch":
            glitch = p
            opacity *= clamp(p * 2.5)
    middle = box.center()
    painter.translate(middle + QPointF(dx, dy))
    painter.rotate(angle)
    painter.scale(sx, sy)
    painter.translate(-middle)
    painter.setOpacity(clamp(opacity))
    if glitch is None:
        painter.drawImage(box, image)
    else:  # полосы разъезжаются вбок; случайность привязана к кадру, а не к запуску
        chance = random.Random(int(glitch * 14))
        bands = 14
        for i in range(bands):
            shift = (chance.random() - .5) * box.width() * .35 * (1 - glitch)
            if chance.random() < .35:
                shift = 0
            part = QRectF(box.left() + shift, box.top() + box.height() * i / bands,
                          box.width(), box.height() / bands + .6)
            source = QRectF(0, image.height() * i / bands, image.width(), image.height() / bands)
            painter.drawImage(part, image, source)
    painter.restore()
