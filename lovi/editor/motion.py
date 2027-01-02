"""Движение, эффекты и раскладки клипа. Один и тот же код рисует предпросмотр и готовый файл."""
import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QRadialGradient

from . import fx

MOVES = (("", "Без движения"), ("zoom_in", "Наезд"), ("zoom_out", "Отъезд"), ("pan_left", "Влево"), ("pan_right", "Вправо"),
         ("pan_up", "Вверх"), ("pan_down", "Вниз"), ("pulse", "Пульс"), ("shake", "Тряска"), ("float", "Покачивание"))
EFFECTS = (("", "Без эффекта"), ("grain", "Зерно"), ("vignette", "Виньетка"), ("vhs", "VHS"), ("old", "Старое кино"),
           ("mono", "Чёрно-белое"), ("frame", "Фото в рамке"), ("bars", "Кинополосы"))
# раскладка: масштаб, сдвиг центра, обрезка (слева, сверху, справа, снизу)
LAYOUTS = (("full", "Весь кадр", 1.0, 0.0, 0.0, (0, 0, 0, 0)),
           ("left", "Левая половина", 1.0, -.25, 0.0, (.25, 0, .25, 0)), ("right", "Правая половина", 1.0, .25, 0.0, (.25, 0, .25, 0)),
           ("top", "Верх", 1.0, 0.0, -.25, (0, .25, 0, .25)), ("bottom", "Низ", 1.0, 0.0, .25, (0, .25, 0, .25)),
           ("corner", "В уголке", .34, .3, -.3, (0, 0, 0, 0)))


def move(painter, box, key, u, seconds):
    """Где стоит картинка в эту долю клипа (u: 0…1). Всё лишнее обрезается по рамке клипа."""
    if not key:
        return box
    painter.setClipRect(box, Qt.IntersectClip)
    u = max(0.0, min(1.0, u))
    size, dx, dy = 1.0, 0.0, 0.0
    if key == "zoom_in":
        size = 1 + .22 * u
    elif key == "zoom_out":
        size = 1.22 - .22 * u
    elif key.startswith("pan_"):
        size, way = 1.18, (u - .5) * .16
        dx = {"pan_left": -way, "pan_right": way}.get(key, 0.0)
        dy = {"pan_up": -way, "pan_down": way}.get(key, 0.0)
    elif key == "pulse":
        size = 1 + .07 * max(0.0, math.sin(seconds * math.pi * 4)) ** 3
    elif key == "shake":
        size, dx, dy = 1.08, math.sin(seconds * 47) * .016 + math.sin(seconds * 29) * .01, math.cos(seconds * 41) * .018
    elif key == "float":
        size, dx, dy = 1.1, math.sin(seconds * 1.7) * .025, math.cos(seconds * 1.3) * .025
    w, h = box.width() * size, box.height() * size
    return QRectF(box.center().x() - w / 2 + dx * box.width(), box.center().y() - h / 2 + dy * box.height(), w, h)


def work(image):
    """Копия для рисования той же глубины: 16-битную картинку в 8 бит не роняем."""
    return image.convertToFormat(QImage.Format_RGBA64_Premultiplied if image.depth() > 32 else QImage.Format_ARGB32_Premultiplied)


def inside(image, key, u, seconds):
    """Движение внутри самой картинки: размер остаётся прежним."""
    out = QImage(image.size(), QImage.Format_RGBA64_Premultiplied if image.depth() > 32 else QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    p.drawImage(move(p, QRectF(out.rect()), key, u, seconds), image)
    p.end()
    return out


def _grain(p, whole, seconds, strength):
    chance = random.Random(int(seconds * 24))
    dot = max(1.0, whole.height() / 420)
    for _ in range(int(whole.width() * whole.height() / (dot * dot) / 26)):
        tone = 255 if chance.random() < .5 else 0
        p.fillRect(QRectF(chance.random() * whole.width(), chance.random() * whole.height(), dot, dot), QColor(tone, tone, tone, strength))


def _vignette(p, whole, strength):
    shade = QRadialGradient(whole.center(), math.hypot(whole.width(), whole.height()) / 2)
    shade.setColorAt(.45, QColor(0, 0, 0, 0))
    shade.setColorAt(1, QColor(0, 0, 0, strength))
    p.fillRect(whole, shade)


def dress(image, key, seconds, power=1.0):
    """Картинка с эффектом. Исходная не меняется. power: сила стиля из раздела «Эффекты»."""
    if not key or image.isNull():
        return image
    if fx.has(key):
        return fx.look(image, key, seconds, power)
    out = work(image)
    w, h = out.width(), out.height()
    whole = QRectF(0, 0, w, h)
    if key in ("mono", "old"):
        grey = work(out.convertToFormat(QImage.Format_Grayscale16 if out.depth() > 32 else QImage.Format_Grayscale8))
        p = QPainter(out)
        p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
        p.drawImage(0, 0, grey)
        p.end()
    if key == "vhs":                     # цвета разъезжаются: копии со сдвигом поверх
        source = out.copy()
    p = QPainter(out)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    if key == "grain":
        _grain(p, whole, seconds, 60)
    elif key == "vignette":
        _vignette(p, whole, 190)
    elif key == "old":
        p.fillRect(whole, QColor(150, 105, 50, 62))
        _grain(p, whole, seconds, 55)
        chance = random.Random(int(seconds * 12))
        for _ in range(3):
            if chance.random() < .6:
                p.fillRect(QRectF(chance.random() * w, 0, max(1.0, w / 900), h), QColor(255, 240, 210, 90))
        _vignette(p, whole, 170)
    elif key == "vhs":
        shift = max(2.0, w * .006)
        p.setOpacity(.35)
        p.drawImage(QPointF(shift, 0), source)
        p.drawImage(QPointF(-shift, 0), source)
        p.setOpacity(1)
        step = max(3.0, h / 180)
        y = 0.0
        while y < h:
            p.fillRect(QRectF(0, y, w, step * .38), QColor(0, 0, 0, 52))
            y += step
        band = (seconds * .35 % 1.2 - .1) * h            # ползущая полоса помех
        p.fillRect(QRectF(0, band, w, h * .05), QColor(255, 255, 255, 34))
        p.fillRect(whole, QColor(60, 40, 120, 22))
        _grain(p, whole, seconds, 40)
    elif key == "frame":
        edge = min(w, h) * .035
        p.setPen(QPen(QColor("#FFFFFF"), edge, Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
        p.setBrush(Qt.NoBrush)
        p.drawRect(whole.adjusted(edge / 2, edge / 2, -edge / 2, -edge / 2))
    elif key == "bars":
        band = h * .11
        p.fillRect(QRectF(0, 0, w, band), QColor(0, 0, 0))
        p.fillRect(QRectF(0, h - band, w, band), QColor(0, 0, 0))
    p.end()
    return out
