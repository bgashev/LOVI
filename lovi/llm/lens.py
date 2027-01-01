"""Вид «Линза» для LOVI AI: фон, значки, переезжающая подсветка, чипы вложений и шторка моделей.

Стекло здесь — полупрозрачные слои поверх ровного градиента: на таком фоне оно выглядит так же,
как с размытием, и ничего не стоит видеокарте."""
import math
import random
import re
import time

from PySide6.QtCore import (QEasingCurve, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation, Signal)
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetrics, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient, QRegion)
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel, QProgressBar,
                               QScrollArea, QVBoxLayout, QWidget)

from ..parts import font
from .. import pace, tips
from ..accent import shades
from ..widgets import corner, T, groove, thumb, window_shape
from . import guides

KIND_TITLES = {"text": "Модель", "image": "Картинки", "video": "Видео", "voice": "Голос",
               "music": "Музыка"}
SHEET_TABS = {"text": "Модель"}   # вкладки шторки моделей (рисования больше нет)


def dark():
    return QColor(T["bg"]).lightness() < 128


def tint(name, alpha):
    colour = QColor(T[name] if name in T else name)
    colour.setAlphaF(alpha)
    return colour


def rgba(name, alpha):
    """Цвет с прозрачностью для таблицы стилей."""
    c = QColor(T[name] if name in T else name)
    return f"rgba({c.red()},{c.green()},{c.blue()},{int(alpha * 255)})"


def glass():
    """(заливка, кромка) стеклянной плиты."""
    return (QColor(255, 255, 255, 13), QColor(255, 255, 255, 24)) if dark() \
        else (QColor(255, 255, 255, 140), QColor(255, 255, 255, 230))


def css(colour):
    return f"rgba({colour.red()},{colour.green()},{colour.blue()},{colour.alpha()})"


def slab(p, rect, radius, fill=None):
    """«Молочное стекло»: плотная светлая заливка, блик по диагонали, двойная кромка и мягкая
    тень у нижнего края — вместо плоской полупрозрачной плашки."""
    night = dark()
    box = QRectF(rect).adjusted(.5, .5, -.5, -.5)
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(fill or (QColor(40, 35, 32, 150) if night else QColor(255, 251, 247, 158)))
    p.drawRoundedRect(box, radius, radius)
    if fill is None:
        shade = QLinearGradient(box.bottomLeft(), box.topLeft())   # внутренняя тень снизу
        shade.setColorAt(0, QColor(0, 0, 0, 46 if night else 20))
        shade.setColorAt(.32, QColor(0, 0, 0, 0))
        p.setBrush(shade)
        p.drawRoundedRect(box, radius, radius)
        shine = QLinearGradient(box.topLeft(), QPointF(box.left() + box.width() * .55,
                                                       box.top() + box.height() * 1.1))
        shine.setColorAt(0, QColor(255, 255, 255, 34 if night else 80))   # блик по диагонали
        shine.setColorAt(.4, QColor(255, 255, 255, 0))
        p.setBrush(shine)
        p.drawRoundedRect(box, radius, radius)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(255, 255, 255, 40 if night else 215), 1))
    p.drawRoundedRect(box, radius, radius)
    p.setPen(QPen(QColor(255, 255, 255, 14 if night else 70), 1))   # вторая, внутренняя кромка
    p.drawRoundedRect(box.adjusted(1.2, 1.2, -1.2, -1.2), max(1, radius - 1.2), max(1, radius - 1.2))
    p.restore()
    matte(p, rect, radius)


_frost = {}


def frost(night):
    """Плитка матового зерна: светлые и тёмные крупинки, едва заметные."""
    if night not in _frost:
        noise = random.Random(11)
        side, strength = 96, .035 if night else .05
        tile = QImage(side, side, QImage.Format_ARGB32)
        for y in range(side):
            for x in range(side):
                shift = noise.randrange(-127, 128)
                tone = 255 if shift > 0 else 0
                tile.setPixelColor(x, y, QColor(tone, tone, tone, int(abs(shift) * strength)))
        _frost[night] = tile
    return _frost[night]


def matte(p, rect, radius):
    """Лёгкая матовость поверх подложки."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QBrush(frost(dark())))
    p.drawRoundedRect(QRectF(rect).adjusted(1, 1, -1, -1), radius, radius)
    p.restore()


# --- фон -------------------------------------------------------------------------------
_grain = None


def grain():
    global _grain
    if _grain is None:
        noise = random.Random(5)
        data = bytes(noise.randrange(256) for _ in range(128 * 128))
        _grain = QImage(data, 128, 128, 128, QImage.Format_Grayscale8).copy()
    return _grain


def outline(widget):
    """Контур всего окна в координатах виджета: за скруглённые углы рисовать нельзя."""
    window = widget.window()
    radius = corner(window)
    return window_shape(QRect(-widget.mapTo(window, QPoint(0, 0)), window.size()), radius)


def backdrop(p, rect):
    """Ровный фон, одно тёплое свечение снизу и лёгкое зерно. Верх совпадает с окном.

    Рисуется один раз на размер и тему: свечение и зерно во всё окно на каждый кадр прокрутки
    обходились дороже самой переписки."""
    rect = QRectF(rect)
    ratio = p.device().devicePixelRatioF()
    key = (round(rect.width()), round(rect.height()), ratio, T["bg"], T["ac"], dark())
    made = _backdrops.get(key)
    if made is None and pace.stretching():   # размер меняется каждый кадр: без зерна и без запаса
        p.save()
        p.fillRect(rect, QColor(T["bg"]))
        _glow(p, rect)
        p.restore()
        return
    if made is None:
        if len(_backdrops) >= 4:
            _backdrops.pop(next(iter(_backdrops)))
        made = _backdrops[key] = QPixmap(max(1, round(rect.width() * ratio)),
                                         max(1, round(rect.height() * ratio)))
        made.setDevicePixelRatio(ratio)
        made.fill(QColor(T["bg"]))
        own = QPainter(made)
        own.setRenderHint(QPainter.Antialiasing)
        _backdrop(own, QRectF(0, 0, rect.width(), rect.height()))
        own.end()
    p.drawPixmap(rect.topLeft(), made)


_backdrops = {}


def _glow(p, rect):
    p.save()
    p.setClipRect(rect, Qt.IntersectClip)
    p.translate(rect.center().x(), rect.bottom() + rect.height() * .06)
    wide, high = rect.width() * .72, rect.height() * .52
    p.scale(wide / 100, high / 100)
    glow = QRadialGradient(QPointF(0, 0), 100)
    strength = .27 if dark() else .34
    glow.setColorAt(0, tint("ac", strength))
    glow.setColorAt(.55, tint("ac", strength * .36))
    glow.setColorAt(1, tint("ac", 0))
    p.fillRect(QRectF(-100, -100, 200, 200), glow)
    p.restore()


def _backdrop(p, rect):
    _glow(p, rect)
    p.save()
    p.setCompositionMode(QPainter.CompositionMode_Overlay)
    p.setOpacity(.02)
    tile = QPixmap.fromImage(grain())
    p.drawTiledPixmap(rect.toRect(), tile)
    p.restore()


# --- значки ----------------------------------------------------------------------------
def _teardrop(x=12.0, y=14.4, r=6.6, tip=3.0, steps=36):
    """Ровная капля: дуга окружности и два бока, плавно сходящиеся к острию (восемь точек были угловаты)."""
    top = (x, tip)
    lean = math.radians(-32)   # где бок касается круга
    right = (x + r * math.cos(lean), y + r * math.sin(lean))

    def side(a, b, c, n=10):
        return [tuple((1 - t) ** 2 * a[i] + 2 * (1 - t) * t * b[i] + t * t * c[i] for i in (0, 1))
                for t in (j / n for j in range(n + 1))]

    pull = (right[0] - r * .42 * -math.sin(lean), right[1] - r * .42 * math.cos(lean))
    edge = side(top, pull, right)
    arc = [(x + r * math.cos(a), y + r * math.sin(a))
           for a in (lean + (math.pi - 2 * lean) * j / steps for j in range(1, steps))]
    back = [(2 * x - px, py) for px, py in reversed(edge)]
    return tuple(edge + arc + back)


# ломаные в клетке 24×24
ICONS = {
    "plus": (((12, 5), (12, 19)), ((5, 12), (19, 12))),
    # шапка LOVI AI, набор «B · Облачка» (12 дек 2026)
    "talks": (((8.3, 8), (8.3, 6), (8.4, 5.22), (8.7, 4.5), (9.18, 3.88), (9.8, 3.4), (10.52, 3.1), (11.3, 3), (17.7, 3), (18.48, 3.1), (19.2, 3.4), (19.82, 3.88), (20.3, 4.5), (20.6, 5.22), (20.7, 6), (20.7, 9), (20.6, 9.78), (20.3, 10.5), (19.82, 11.12), (19.2, 11.6), (18.48, 11.9), (17.7, 12), (16.4, 12)),   # «Разговоры»: стопка облачков
              ((6, 8), (13, 8), (13.78, 8.1), (14.5, 8.4), (15.12, 8.88), (15.6, 9.5), (15.9, 10.22), (16, 11), (16, 15), (15.9, 15.78), (15.6, 16.5), (15.12, 17.12), (14.5, 17.6), (13.78, 17.9), (13, 18), (9.5, 18), (5.6, 21.4), (6.2, 18), (6, 18), (5.22, 17.9), (4.5, 17.6), (3.88, 17.12), (3.4, 16.5), (3.1, 15.78), (3, 15), (3, 11), (3.1, 10.22), (3.4, 9.5), (3.88, 8.88), (4.5, 8.4), (5.22, 8.1), (6, 8), (6, 8))),
    "compose": (((12, 4), (7.5, 4), (6.59, 4.12), (5.75, 4.47), (5.03, 5.03), (4.47, 5.75), (4.12, 6.59), (4, 7.5), (4, 16.5), (4.12, 17.41), (4.47, 18.25), (5.03, 18.97), (5.75, 19.53), (6.59, 19.88), (7.5, 20), (16.5, 20), (17.41, 19.88), (18.25, 19.53), (18.97, 18.97), (19.53, 18.25), (19.88, 17.41), (20, 16.5), (20, 12)),   # «Новый разговор»: листок с ручкой
                ((9.6, 14.4), (10.4, 11.4), (18, 3.8), (20.2, 6), (12.6, 13.6), (9.6, 14.4))),
    "typesize": (((3, 6), (13.4, 6)), ((8.2, 6), (8.2, 19)), ((14.6, 11), (20.8, 11)),   # «Tt»: масштаб и шрифт
                 ((17.6, 8), (17.6, 17.2), (18.2, 18.6), (19.6, 19), (20.8, 18.5))),
    "letters": (((3, 19), (8.5, 5), (14, 19)), ((5, 14), (12, 14)),   # «Аа»: масштаб и шрифт чата
                ((21, 11), (21, 19)), ((21, 13), (19, 11), (17, 11.3), (15.8, 13), (15.8, 17),
                 (17, 18.7), (19, 19), (21, 17))),
    "tiles": (((5, 5), (10.5, 5), (10.5, 10.5), (5, 10.5), (5, 5)),
              ((13.5, 5), (19, 5), (19, 10.5), (13.5, 10.5), (13.5, 5)),
              ((5, 13.5), (10.5, 13.5), (10.5, 19), (5, 19), (5, 13.5)),
              ((13.5, 13.5), (19, 13.5), (19, 19), (13.5, 19), (13.5, 13.5))),   # «Инструменты»
    "auto": (((12, 3), (14, 10), (21, 12), (14, 14), (12, 21), (10, 14), (3, 12), (10, 10),
              (12, 3)),),
    "text": (((5, 6), (19, 6)), ((5, 12), (19, 12)), ((5, 18), (14, 18))),
    "image": (((4, 5), (20, 5), (20, 19), (4, 19), (4, 5)), ((5, 17), (10, 12), (14, 16),
              (16, 14), (19, 17)), ((9, 9.5), (9.1, 9.5))),
    "video": (((4, 6), (16, 6), (16, 18), (4, 18), (4, 6)), ((16, 10), (21, 7), (21, 17),
              (16, 14))),
    "voice": (((5, 10), (5, 14)), ((9, 6), (9, 18)), ((13, 4), (13, 20)), ((17, 8), (17, 16)),
              ((21, 11), (21, 13))),
    "send": (((12, 19), (12, 5)), ((6, 11), (12, 5), (18, 11))),
    "call": (((4, 10), (4, 14)), ((8, 6.5), (8, 17.5)), ((12, 3.5), (12, 20.5)), ((16, 8), (16, 16)),
             ((20, 11), (20, 13))),
    "mic": (((12, 3), (14.2, 3.9), (15, 6), (15, 11), (14.2, 13.1), (12, 14), (9.8, 13.1),
             (9, 11), (9, 6), (9.8, 3.9), (12, 3)),
            ((5.5, 11), (6.4, 14.4), (8.8, 16.7), (12, 17.5), (15.2, 16.7), (17.6, 14.4),
             (18.5, 11)),
            ((12, 17.5), (12, 21)), ((8.5, 21), (15.5, 21))),
    "stop": (((8, 8), (16, 8), (16, 16), (8, 16), (8, 8)),),
    "clock": (((12, 7), (12, 12), (15, 14)),),
    "panel": (((6.5, 4), (17.5, 4), (20, 6.5), (20, 17.5), (17.5, 20), (6.5, 20), (4, 17.5), (4, 6.5), (6.5, 4)),
              ((9.5, 4), (9.5, 20))),
    "think": (((8.6, 13.9), (7.0, 12.4), (6.2, 10.4), (6.0, 8.3), (6.7, 6.2), (8.0, 4.5), (9.9, 3.4), (12.0, 3.0), (14.1, 3.4), (16.0, 4.5), (17.3, 6.2), (18.0, 8.3), (17.8, 10.4), (17.0, 12.4), (15.4, 13.9), (14.9, 16), (9.1, 16), (8.6, 13.9)), ((9,18.5),(15,18.5)), ((10,21),(14,21))),
    "models": (((12, 3), (21, 8), (12, 13), (3, 8), (12, 3)), ((3, 13), (12, 18), (21, 13))),
    "close": (((6, 6), (18, 18)), ((18, 6), (6, 18))),
    "file": (((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), (6, 3)), ((14, 3), (14, 8), (19, 8))),
    "pack": (((4, 8), (12, 4), (20, 8), (20, 16), (12, 20), (4, 16), (4, 8)), ((4, 8), (12, 12), (20, 8)), ((12, 12), (12, 20))),
    "left": (((14, 7), (9, 12), (14, 17)),),
    "right": (((10, 7), (15, 12), (10, 17)),),
    "up": (((7, 14), (12, 9), (17, 14)),),
    "globe": (((21.0, 12.0), (20.86, 13.56), (20.46, 15.08), (19.79, 16.5), (18.89, 17.79), (17.79, 18.89), (16.5, 19.79), (15.08, 20.46), (13.56, 20.86), (12.0, 21.0), (10.44, 20.86), (8.92, 20.46), (7.5, 19.79), (6.21, 18.89), (5.11, 17.79), (4.21, 16.5), (3.54, 15.08), (3.14, 13.56), (3.0, 12.0), (3.14, 10.44), (3.54, 8.92), (4.21, 7.5), (5.11, 6.21), (6.21, 5.11), (7.5, 4.21), (8.92, 3.54), (10.44, 3.14), (12.0, 3.0), (13.56, 3.14), (15.08, 3.54), (16.5, 4.21), (17.79, 5.11), (18.89, 6.21), (19.79, 7.5), (20.46, 8.92), (20.86, 10.44), (21.0, 12.0)), ((16.2, 12.0), (16.09, 14.0), (15.78, 15.9), (15.28, 17.61), (14.62, 19.04), (13.82, 20.11), (12.93, 20.77), (12.0, 21.0), (11.07, 20.77), (10.18, 20.11), (9.38, 19.04), (8.72, 17.61), (8.22, 15.9), (7.91, 14.0), (7.8, 12.0), (7.91, 10.0), (8.22, 8.1), (8.72, 6.39), (9.38, 4.96), (10.18, 3.89), (11.07, 3.23), (12.0, 3.0), (12.93, 3.23), (13.82, 3.89), (14.62, 4.96), (15.28, 6.39), (15.78, 8.1), (16.09, 10.0), (16.2, 12.0)), ((3, 12), (21, 12)),),
    "down": (((7, 10), (12, 15), (17, 10)),),
    "fold": (((7, 14), (12, 9), (17, 14)),),
    "load": (((12, 4), (12, 15)), ((7, 10), (12, 15), (17, 10)), ((5, 20), (19, 20))),
    "skip": (((6, 6), (14, 12), (6, 18), (6, 6)), ((18, 6), (18, 18))),
    "speaker": (((4, 9.5), (7.5, 9.5), (12, 5.5), (12, 18.5), (7.5, 14.5), (4, 14.5), (4, 9.5)),
                ((15.5, 9), (16.6, 10.4), (17, 12), (16.6, 13.6), (15.5, 15)),
                ((18, 6.5), (19.7, 9), (20.4, 12), (19.7, 15), (18, 17.5))),
    "pencil": (((5, 19), (6, 14.8), (15.8, 5), (19, 8.2), (9.2, 18), (5, 19)),
               ((13.8, 7), (17, 10.2))),
    "thumb": (((8, 5), (17, 5), (19, 12), (18.4, 13.6), (13.5, 13.6), (14, 18), (12.2, 19.6), (8, 13), (8, 5)),
              ((4.5, 5), (4.5, 13))),                        # палец вниз: «не то»
    "retry": (((18.5, 9), (16.6, 6.5), (13.8, 5.2), (10.6, 5.2), (7.8, 6.6), (5.8, 9.2),
               (5.1, 12.2), (5.9, 15.4), (7.9, 17.7), (10.7, 18.9), (13.9, 18.8), (16.7, 17.3),
               (18.4, 15)), ((18.8, 4.6), (18.8, 9.3), (14.2, 9.3))),
    "shape": (((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), (12, 3)),
              ((4, 7.5), (12, 12), (20, 7.5)), ((12, 12), (12, 21))),
    "music": (((9, 17), (9, 5), (19, 3), (19, 15)), ((9, 17), (8.2, 18.8), (6.4, 19.4), (4.8, 18.6),
              (4.6, 17), (5.6, 15.6), (7.4, 15.2), (9, 16)), ((19, 15), (18.2, 16.8),
              (16.4, 17.4), (14.8, 16.6), (14.6, 15), (15.6, 13.6), (17.4, 13.2), (19, 14))),
    "link": (((10, 14), (14, 10)), ((11, 7), (13.5, 4.8), (16.5, 4.6), (19, 6.5), (19.6, 9.6),
             (18, 12), (16, 13.6)), ((13, 17), (10.5, 19.2), (7.5, 19.4), (5, 17.5),
             (4.4, 14.4), (6, 12), (8, 10.4))),
    "sheet": (((4, 5), (20, 5), (20, 19), (4, 19), (4, 5)), ((4, 10), (20, 10)),
              ((4, 14.5), (20, 14.5)), ((10, 10), (10, 19))),
    "slides": (((4, 5), (20, 5), (20, 16), (4, 16), (4, 5)), ((12, 16), (12, 19)),
               ((8, 20), (16, 20)), ((8, 12), (11, 9), (13, 11), (16, 8))),
    "subs": (((4, 5), (20, 5), (20, 19), (4, 19), (4, 5)), ((7, 12), (11, 12)),
             ((13.5, 12), (17, 12)), ((7, 15.5), (14, 15.5))),
    "check": (((6, 12.5), (10.5, 17), (18.5, 8)),),
    "folder": (((3, 6), (9, 6), (11, 8.5), (21, 8.5), (21, 19), (3, 19), (3, 6)),),
    "open": (((14, 4), (20, 4), (20, 10)), ((20, 4), (11, 13)),
             ((18, 14), (18, 20), (4, 20), (4, 6), (10, 6))),
    "play": (((8, 5.5), (18.5, 12), (8, 18.5), (8, 5.5)),),
    "pause": (((8.5, 6), (8.5, 18)), ((15.5, 6), (15.5, 18))),
    "prev": (((18, 6), (9.5, 12), (18, 18), (18, 6)), ((6, 6), (6, 18))),
    "next": (((6, 6), (14.5, 12), (6, 18), (6, 6)), ((18, 6), (18, 18))),
    "repeat": (((17, 3), (20, 6), (17, 9)), ((4, 11), (4, 8), (6, 6), (20, 6)),
               ((7, 21), (4, 18), (7, 15)), ((20, 13), (20, 16), (18, 18), (4, 18))),
    "shuffle": (((4, 7), (7, 7), (9.5, 8.5), (14.5, 15.5), (17, 17), (20, 17)),
                ((4, 17), (7, 17), (9.5, 15.5), (14.5, 8.5), (17, 7), (20, 7)),
                ((17.5, 4.5), (20, 7), (17.5, 9.5)), ((17.5, 14.5), (20, 17), (17.5, 19.5))),
    "list": (((9, 6), (20, 6)), ((9, 12), (20, 12)), ((9, 18), (20, 18)), ((4, 6), (4.1, 6)),
             ((4, 12), (4.1, 12)), ((4, 18), (4.1, 18))),
    "magnet": (((6, 4), (6, 12), (7.8, 16.2), (12, 18), (16.2, 16.2), (18, 12), (18, 4), (14, 4), (14, 12),
                (13.4, 13.4), (12, 14), (10.6, 13.4), (10, 12), (10, 4), (6, 4)), ((6, 8), (10, 8)), ((14, 8), (18, 8))),
    "screen": (((3, 5), (21, 5), (21, 16), (3, 16), (3, 5)), ((9, 20), (15, 20)), ((12, 16), (12, 20))),
    "window": (((3, 5), (21, 5), (21, 19), (3, 19), (3, 5)), ((3, 9.5), (21, 9.5)), ((6, 7.2), (6.1, 7.2))),
    "region": (((4, 8), (4, 4), (8, 4)), ((16, 4), (20, 4), (20, 8)), ((20, 16), (20, 20), (16, 20)),
               ((8, 20), (4, 20), (4, 16))),
    "phone": (((7, 3), (17, 3), (17, 21), (7, 21), (7, 3)), ((11, 18), (13, 18))),
    "camera": (((4, 8), (7, 8), (9, 5), (15, 5), (17, 8), (20, 8), (20, 19), (4, 19), (4, 8)),
               ((12, 10), (14.5, 11), (15.5, 13.5), (14.5, 16), (12, 17), (9.5, 16), (8.5, 13.5), (9.5, 11), (12, 10))),
    "touch": (((9, 12), (9, 5.5), (10.5, 4), (12, 5.5), (12, 11), (17, 12.2), (18.5, 14.5), (17.5, 21), (11, 21),
               (6, 14.5), (7, 13), (9, 14)),),
    "flip": (((12, 3), (12, 21)), ((8, 7), (3, 12), (8, 17), (8, 7)), ((16, 7), (21, 12), (16, 17), (16, 7))),
    "scissors": (((6, 4.5), (8.5, 7), (6, 9.5), (3.5, 7), (6, 4.5)), ((6, 14.5), (8.5, 17), (6, 19.5), (3.5, 17), (6, 14.5)),
                 ((8.2, 8.6), (20, 17)), ((8.2, 15.4), (20, 7))),
    "crop": (((7, 2), (7, 17), (22, 17)), ((2, 7), (17, 7), (17, 22))),
    "rotate": (((20, 12), (17.7, 17.7), (12, 20), (6.3, 17.7), (4, 12), (6.3, 6.3), (12, 4), (17, 6), (20, 9)),
               ((20, 3.5), (20, 9), (14.5, 9))),
    "sun": (((12, 8), (15, 9), (16, 12), (15, 15), (12, 16), (9, 15), (8, 12), (9, 9), (12, 8)), ((12, 2), (12, 4.5)),
            ((12, 19.5), (12, 22)), ((2, 12), (4.5, 12)), ((19.5, 12), (22, 12)), ((5, 5), (6.7, 6.7)),
            ((17.3, 17.3), (19, 19)), ((19, 5), (17.3, 6.7)), ((6.7, 17.3), (5, 19))),
    "contrast": (((12, 4), (17.7, 6.3), (20, 12), (17.7, 17.7), (12, 20), (6.3, 17.7), (4, 12), (6.3, 6.3), (12, 4),
                  (12, 20)), ((12, 8), (18.5, 8)), ((12, 12), (20, 12)), ((12, 16), (18.5, 16))),
    "temp": (((10, 13.5), (10, 5), (11, 3.5), (13, 3.5), (14, 5), (14, 13.5), (16, 17), (14.5, 20.5), (12, 21.5),
              (9.5, 20.5), (8, 17), (10, 13.5)), ((12, 9), (12, 17))),
    "drop": (_teardrop(),),
    "metro": (((8.5, 3), (15.5, 3), (18.5, 21), (5.5, 21), (8.5, 3)), ((12, 15), (17, 6)), ((8, 17), (16, 17))),
    "pin": (((8.5, 3.5), (15.5, 3.5)), ((9.5, 3.5), (9.5, 10), (6.5, 13.5), (6.5, 15), (17.5, 15), (17.5, 13.5), (14.5, 10), (14.5, 3.5)),
            ((12, 15), (12, 21))),
    "cap": (((2.5, 9), (12, 4.5), (21.5, 9), (12, 13.5), (2.5, 9)),      # шапочка выпускника: «самая умная»
            ((6.5, 11.2), (6.5, 16.5), (9, 18.4), (12, 19), (15, 18.4), (17.5, 16.5), (17.5, 11.2)), ((21.5, 9), (21.5, 15))),
    "trash": (((4, 7), (20, 7)), ((9, 7), (9, 4), (15, 4), (15, 7)),
              ((6.5, 7), (7.5, 20), (16.5, 20), (17.5, 7)), ((10, 11), (10, 16)), ((14, 11), (14, 16))),
    "copy": (((9, 9), (20, 9), (20, 20), (9, 20), (9, 9)), ((15, 9), (15, 4), (4, 4), (4, 15),
             (9, 15))),
    "minus": (((5, 12), (19, 12)),),
    "undo": (((8.5, 5), (4, 9.5), (8.5, 14)), ((4, 9.5), (14.5, 9.5), (18, 10.6), (19.7, 13.6),
             (18.9, 17.2), (16, 19), (10, 19))),
    "redo": (((15.5, 5), (20, 9.5), (15.5, 14)), ((20, 9.5), (9.5, 9.5), (6, 10.6), (4.3, 13.6),
             (5.1, 17.2), (8, 19), (14, 19))),
    "curve": (((4, 4), (4, 20), (20, 20)), ((4, 20), (9, 18.6), (12, 12), (15, 5.4), (20, 4))),
    "hsl": (((9, 4.6), (13.6, 9.4), (9, 14.2), (4.4, 9.4), (9, 4.6)), ((15, 4.6), (19.6, 9.4), (15, 14.2), (10.4, 9.4), (15, 4.6)),
            ((12, 10), (16.6, 14.8), (12, 19.6), (7.4, 14.8), (12, 10))),
    "grain": (((12, 4), (20, 18.5), (4, 18.5), (12, 4)), ((12, 10), (12, 10.4)), ((9.2, 15), (9.2, 15.4)), ((14.6, 15), (14.6, 15.4))),
    "filters": (((4, 8.5), (4, 18), (6, 20), (15.5, 20), (17.5, 18), (17.5, 8.5), (15.5, 6.5), (6, 6.5), (4, 8.5)),
                ((8.5, 3.6), (18, 3.6), (20.4, 6), (20.4, 15.5))),
    "pipette": (((13, 7), (17, 11)), ((14.8, 8.8), (17.6, 4.6), (19.4, 4.6), (19.4, 6.4), (15.2, 9.2)),
                ((14, 8), (5.5, 16.5), (4.5, 19.5), (7.5, 18.5), (16, 10))),
    "lasso": (((20.5, 10.0), (19.4, 12.8), (16.2, 14.8), (12.0, 15.5), (7.8, 14.8), (4.6, 12.8), (3.5, 10.0), (4.6, 7.2), (7.7, 5.2), (12.0, 4.5), (16.2, 5.2), (19.4, 7.2), (20.5, 10.0)), ((8.5, 14.5), (7.5, 17.5), (9.5, 20))),
    "marquee": (((4, 9), (4, 5), (8, 5)), ((16, 5), (20, 5), (20, 9)), ((20, 15), (20, 19), (16, 19)),
                ((8, 19), (4, 19), (4, 15))),
    "brush": (((6, 19), (7, 15), (15, 7), (18, 10), (10, 18), (6, 19)), ((13.5, 8.5), (16.5, 11.5))),
    "swap": (((5, 8), (17, 8), (14, 5)), ((19, 16), (7, 16), (10, 19))),
    "left": (((14.5, 5.5), (8, 12), (14.5, 18.5)),),
    "right": (((9.5, 5.5), (16, 12), (9.5, 18.5)),),
    "arrowl": (((20, 12), (4.5, 12)), ((10.5, 5.5), (4.5, 12), (10.5, 18.5))),
    "arrowr": (((4, 12), (19.5, 12)), ((13.5, 5.5), (19.5, 12), (13.5, 18.5))),
    "eye": (((2, 12), (5.5, 8), (12, 5.5), (18.5, 8), (22, 12), (18.5, 16), (12, 18.5), (5.5, 16),
             (2, 12)), ((9.5, 12), (10.5, 10.2), (12, 9.5), (13.5, 10.2), (14.5, 12), (13.5, 13.8),
                        (12, 14.5), (10.5, 13.8), (9.5, 12))),
    "fit": (((4, 9), (4, 4), (9, 4)), ((15, 4), (20, 4), (20, 9)), ((20, 15), (20, 20), (15, 20)),
            ((9, 20), (4, 20), (4, 15)), ((9, 12), (15, 12))),
    "rubber": (((9, 19), (4, 14), (14, 4), (20, 10), (11, 19), (9, 19)), ((9, 9), (15, 15)),
               ((11, 19), (20, 19))),
}


def draw(p, name, centre, size, colour, width=1.7):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(centre.x() - size / 2, centre.y() - size / 2)
    p.scale(size / 24, size / 24)
    if name == "stop":  # плотный скруглённый квадрат: контур в кружке читался как мусор
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(4.5, 4.5, 15, 15), 4.5, 4.5)
        return p.restore()
    pen = QPen(QColor(colour), width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(QColor(colour) if name == "play" else Qt.NoBrush)
    for line in ICONS.get(name, ()):   # незнакомый значок не роняет отрисовку всей карточки
        path = QPainterPath(QPointF(*line[0]))
        for point in line[1:]:
            path.lineTo(QPointF(*point))
        p.drawPath(path)
    if name == "clock":
        p.drawEllipse(QRectF(3, 3, 18, 18))
    p.restore()


class Round(QAbstractButton):
    """Круглая кнопка со значком. kind: "" прозрачная, "glass", "go" — отправить."""

    def __init__(self, icon, tip, slot=None, size=38, kind=""):
        super().__init__()
        self.icon_name, self.kind, self.on = icon, kind, False
        self.ring = None   # 0..1: прогресс по контуру кнопки; None — нет
        self.halo = 0      # «go»: поле вокруг круга под мягкое свечение
        self.lit = self.goal = 1.0   # «go»: 1 — горит, 0 — тихая (нечего отправлять)
        self.slash = 1.0 if icon == "globe" else 0.0   # штрих «сеть выключена»
        self.setFixedSize(size, size)
        self.setToolTip(tip)
        tips.own(self)   # подсказка — капсула, как во всей программе, а не системный прямоугольник
        self.setAccessibleName(tip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def set(self, icon=None, on=None):
        self.icon_name = icon or self.icon_name
        was = self.on
        self.on = self.on if on is None else on
        if self.icon_name == "globe" and was != self.on:   # штрих стирается или рисуется плавно
            self.fade = QVariantAnimation(self)
            self.fade.setDuration(420)
            self.fade.setEasingCurve(QEasingCurve.OutCubic)
            self.fade.setStartValue(float(self.slash))
            self.fade.setEndValue(0.0 if self.on else 1.0)
            self.fade.valueChanged.connect(self.slashed)
            self.fade.start()
        self.update()

    def light(self, on):
        """Отправка загорается, когда есть что отправить."""
        goal = 1.0 if on else 0.0
        if goal == self.goal:
            return
        self.goal = goal
        if getattr(self, "warm", None) is not None:
            self.warm.stop()
        if not self.isVisible():
            self.lit = goal
            return self.update()
        self.warm = QVariantAnimation(self)
        self.warm.setDuration(300)
        self.warm.setEasingCurve(QEasingCurve.OutCubic)
        self.warm.setStartValue(float(self.lit))
        self.warm.setEndValue(goal)
        self.warm.valueChanged.connect(self.warmed)
        self.warm.start()

    def warmed(self, value):
        self.lit = float(value)
        self.update()

    def slashed(self, value):
        self.slash = float(value)
        self.update()

    def progress(self, share):
        """Ход по контуру: share 0..1, None убирает кольцо."""
        self.ring = None if share is None else max(0.0, min(1.0, share))
        self.setCursor(Qt.ArrowCursor if self.ring is not None else Qt.PointingHandCursor)
        self.update()

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        edge = self.halo or 1
        box = QRectF(self.rect()).adjusted(edge, edge, -edge, -edge)
        if self.ring is not None:
            p.setOpacity(.55)
        if self.isDown():
            box = box.adjusted(1.5, 1.5, -1.5, -1.5)
        ink = QColor(T["fg"])
        p.setPen(Qt.NoPen)
        if self.kind == "ink":  # значок на тёмной капсуле своего сообщения
            ink = QColor(T["bg"])
            if self.underMouse() or self.hasFocus():
                p.setBrush(tint("bg", .18))
                p.drawEllipse(box)
            ink.setAlphaF(1.0 if self.underMouse() else .6)
        elif self.kind == "go":
            from . import swarm
            main = swarm.accent()
            for grow, alpha in ((self.halo, .10), (self.halo / 2, .18)):
                glow = QColor(main)
                glow.setAlphaF(alpha * self.lit)
                p.setBrush(glow)
                p.drawEllipse(box.adjusted(-grow, -grow, grow, grow))
            face = QColor(main.lighter(112) if self.underMouse() else main)
            quiet = .28 if self.underMouse() else .16
            face.setAlphaF(quiet + (1 - quiet) * self.lit)
            p.setBrush(face)
            p.drawEllipse(box)
            white = QColor("#ffffff")   # на тихой кнопке стрелка цвета программы, на горящей белая
            ink = QColor(*(round(a + (b - a) * self.lit) for a, b in
                           zip(main.getRgb()[:3], white.getRgb()[:3])))
        elif self.on:
            if self.icon_name in ("think", "globe"):   # включённый режим светится акцентным ореолом
                p.setBrush(tint("ac", .24))
                p.drawEllipse(box)
                box = box.adjusted(3.5, 3.5, -3.5, -3.5)
            p.setBrush(QColor(T["fg"]))
            p.drawEllipse(box)
            ink = QColor(T["bg"])
        else:
            if self.kind == "glass":
                p.setPen(QPen(glass()[1], 1))
                p.setBrush(glass()[0])
                p.drawEllipse(box)
            if self.underMouse() or self.hasFocus():
                p.setPen(Qt.NoPen)
                p.setBrush(tint("fg", .08))
                p.drawEllipse(box)
        draw(p, self.icon_name, box.center(), 18, ink)
        if self.icon_name == "globe" and self.slash > .01:   # сеть выключена: штрих поверх
            c = box.center()
            a, b = QPointF(c.x() - 6.4, c.y() - 6.4), QPointF(c.x() + 6.4, c.y() + 6.4)
            end = QPointF(a.x() + (b.x() - a.x()) * self.slash, a.y() + (b.y() - a.y()) * self.slash)
            p.setPen(QPen(QColor(T["bg"]), 4.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, end)
            p.setPen(QPen(ink, 1.8, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(a, end)
        if self.ring is not None:
            p.setOpacity(1)
            edge = box.adjusted(1, 1, -1, -1)
            track = QColor(T["fg"])
            track.setAlphaF(.14)
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(track, 2.4))
            p.drawEllipse(edge)
            p.setPen(QPen(QColor(T["ac"]), 2.6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(edge, 90 * 16, -int(self.ring * 360 * 16))
        p.end()


class Capsule(QAbstractButton):
    """Кнопка-капсула разговора. ink — «Чернила» (главное действие), "" — матовое стекло."""

    def __init__(self, text, slot=None, kind="", icon="", height=30, trail="", wide=0):
        super().__init__()
        self.kind, self.icon_name, self.trail, self.least = kind, icon, trail, wide
        self.setFixedHeight(height)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(text)
        self.setText(text)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def sizeHint(self):
        wide = QFontMetrics(font(12, True)).horizontalAdvance(self.text())
        wide += (46 if self.icon_name else 28) + (16 if self.trail else 0)
        return QSize(max(wide, self.least), self.height())

    def setText(self, text):
        super().setText(text)
        self.setAccessibleName(text)
        self.setFixedWidth(self.sizeHint().width())

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.isDown():
            box = box.adjusted(1.5, 1, -1.5, -1)
        hot = self.underMouse() or self.hasFocus()
        if self.kind == "done":        # дело сделано: зелёная, чтобы не нажимали ещё раз
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]).lighter(110) if hot else QColor(T["ok"]))
            ink = QColor("#ffffff")
        elif self.kind == "bare" and not self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(tint("fg", .07) if hot else Qt.NoBrush)
            ink = QColor(T["fg"] if hot else T["mu"])
        elif self.kind == "ink" or self.isChecked():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"] if hot else T["fg"]))
            ink = QColor("#ffffff" if hot else T["bg"])
        else:
            p.setPen(QPen(QColor(T["ac"]) if hot else glass()[1], 1))
            p.setBrush(glass()[0])
            ink = QColor(T["ac"] if hot else T["fg"])
        if not self.isEnabled():
            p.setOpacity(.4)
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        words = box
        if self.icon_name:
            draw(p, self.icon_name, QPointF(box.left() + 18, box.center().y()), 14, ink, 2)
            words = box.adjusted(18, 0, 0, 0)
        if self.trail:
            draw(p, self.trail, QPointF(box.right() - 15, box.center().y()), 13, ink, 2.2)
            words = words.adjusted(0, 0, -14, 0)
        p.setPen(ink)
        p.setFont(font(12, True))
        p.drawText(words, Qt.AlignCenter, self.text())
        p.end()


def capsule(text, kind="", slot=None, wide=0):
    """Вместо общей кнопки программы: go — «Чернила», soft — стекло, остальное без рамки."""
    look = {"go": "ink", "soft": ""}.get(kind, "bare")
    return Capsule(text, slot, look, height=34 if look == "ink" else 30, wide=wide)


class _Choice(QAbstractButton):
    """Строка выпадающего списка; выбранная лежит в чернильной капсуле."""

    def __init__(self, text, current, icon=""):
        super().__init__()
        self.current, self.icon_name = current, icon
        self.setText(text)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFixedHeight(34)
        self.setMinimumWidth(QFontMetrics(font(13, True)).horizontalAdvance(text) + (70 if icon else 44))

    def enterEvent(self, _):
        self.update()

    def leaveEvent(self, _):
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        hot = self.underMouse() or self.hasFocus()
        p.setPen(Qt.NoPen)
        if self.current:
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(box, 16, 16)
        elif hot:
            p.setPen(QPen(QColor(T["ac"]), 1))
            p.drawRoundedRect(box.adjusted(.5, 0, -.5, 0), 16, 16)
        p.setPen(QColor(T["bg"] if self.current else T["fg"]))
        p.setFont(font(13, True))
        left = 16
        if self.icon_name:
            draw(p, self.icon_name, QPointF(box.left() + 22, box.center().y()), 16, T["bg"] if self.current else T["fg"])
            left = 40
        p.drawText(box.adjusted(left, 0, -12, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        p.end()


class Menu(QFrame):
    """Выпадающий список LOVI AI: items — [(подпись, действие[, выбрано[, значок]])]."""

    def __init__(self, parent, items):
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        box = QVBoxLayout(self)
        box.setContentsMargins(6, 6, 6, 6)
        box.setSpacing(1)
        self.rows = []
        for text, slot, *more in items:
            row = _Choice(text, bool(more and more[0]), more[1] if len(more) > 1 else "")
            row.clicked.connect(lambda _=False, slot=slot: (self.close(), slot()))
            box.addWidget(row)
            self.rows.append(row)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 20, 20)
        p.end()

    def keyPressEvent(self, event):
        step = {Qt.Key_Down: 1, Qt.Key_Up: -1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        now = self.focusWidget()
        at = self.rows.index(now) if now in self.rows else (-1 if step > 0 else 0)
        self.rows[(at + step) % len(self.rows)].setFocus()

    def popup(self, at):
        self.adjustSize()
        self.move(at)
        self.show()


def drop(anchor, items):
    """Список под кнопкой (или над ней, если внизу не помещается)."""
    box = Menu(anchor.window(), items)
    size = box.sizeHint()
    at = anchor.mapToGlobal(QPoint(anchor.width() - size.width(), anchor.height() + 6))
    if at.y() + size.height() > anchor.screen().availableGeometry().bottom():
        at.setY(anchor.mapToGlobal(QPoint(0, 0)).y() - size.height() - 6)
    box.popup(at)
    return box


class Pills(QWidget):
    """Ряд кнопок, где подсветка плавно переезжает на выбранную."""
    picked = Signal(str)
    ROOM = 14  # поле по бокам: подсветка с разгона заезжает за крайнюю кнопку

    def __init__(self, items, current, icons=True, ink=False, bare=False, frost=False):
        """items — [(ключ, подпись)]; значок берётся по ключу.
        ink — без дорожки: выбранный лежит в чернильной капсуле.
        bare — только значки, подпись всплывает подсказкой."""
        super().__init__()
        self.items, self.current, self.icons, self.ink = list(items), current, icons, ink
        self.bare, self.frost = bare, frost   # frost — стеклянная капсула с тёмным бегунком
        self.spot = None      # где сейчас подсветка
        self.hover = -1
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(34)
        if bare:
            self.setToolTip(self.items[0][1])  # чтобы подсказки заметили виджет заранее
            tips.own(self)
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(460)
        curve = QEasingCurve(QEasingCurve.OutBack)
        curve.setOvershoot(1.15)
        self.slide.setEasingCurve(curve)
        self.slide.valueChanged.connect(self.moved)
        self.setFixedWidth(sum(self.widths()) + 4 * (len(self.items) - 1) + 2 * self.ROOM)

    def tip_rect(self):
        """Под каким пунктом показывать подсказку."""
        if self.hover < 0:
            return self.rect()
        return self.rect_of(self.items[self.hover][0]).toRect()

    def widths(self):
        if self.bare:
            return [44] * len(self.items)
        metrics = QFontMetrics(font(13))
        extra = 45 if self.icons else 30
        return [metrics.horizontalAdvance(name) + extra for _, name in self.items]

    def rect_of(self, key):
        x = self.ROOM
        for (item, _), wide in zip(self.items, self.widths()):
            if item == key:
                return QRectF(x, 0, wide, self.height())
            x += wide + 4
        return QRectF()

    def moved(self, value):
        self.spot = value
        self.update()

    def select(self, key, animate=True):
        if key == self.current and self.spot is not None:
            return
        start = self.spot or self.rect_of(self.current)
        self.current = key
        self.slide.stop()
        if animate and self.isVisible():
            self.slide.setStartValue(QRectF(start))
            self.slide.setEndValue(self.rect_of(key))
            self.slide.start()
        else:
            self.spot = self.rect_of(key)
        self.update()

    def at(self, pos):
        return next((i for i, (key, _) in enumerate(self.items)
                     if self.rect_of(key).contains(pos)), -1)

    def mouseMoveEvent(self, event):
        self.hover = self.at(event.position())
        if self.bare and self.hover >= 0:
            self.setToolTip(self.items[self.hover][1])
        self.update()

    def leaveEvent(self, _):
        self.hover = -1
        self.update()

    def mouseReleaseEvent(self, event):
        index = self.at(event.position())
        if index >= 0:
            self.picked.emit(self.items[index][0])

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        keys = [k for k, _ in self.items]
        self.picked.emit(keys[(keys.index(self.current) + step) % len(keys)])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        spot = self.spot if self.spot is not None else self.rect_of(self.current)
        # дорожка под всеми кнопками, поверх неё бегунок
        whole = self.rect_of(self.items[0][0]).united(self.rect_of(self.items[-1][0]))
        # дальний прыжок: у края подсветка чуть сжимается, а не обрезается
        runner = spot.intersected(QRectF(self.rect()))
        if self.frost:
            track = whole.adjusted(-5, 1, 5, -1)
            round_ = track.height() / 2
            p.setPen(QPen(tint("fg", .30 if dark() else .20), 1))   # заметный контур
            p.setBrush(QColor(255, 255, 255, 18 if dark() else 105))
            p.drawRoundedRect(track, round_, round_)
            line = QColor(255, 255, 255, 40 if dark() else 210)   # блик по верхней кромке
            p.setPen(QPen(line, 1))
            p.drawLine(QPointF(track.left() + round_, track.top() + 1.5),
                       QPointF(track.right() - round_, track.top() + 1.5))
            runner = runner.adjusted(0, 3, 0, -3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0, 36))
            p.drawRoundedRect(runner.translated(0, 1.5), runner.height() / 2, runner.height() / 2)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(runner, runner.height() / 2, runner.height() / 2)
        elif self.ink:
            runner = runner.adjusted(0, 0, 0, -2)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(29, 27, 24, 34))  # мягкая тень
            p.drawRoundedRect(runner.translated(0, 2), runner.height() / 2, runner.height() / 2)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(runner, runner.height() / 2, runner.height() / 2)
        else:
            groove(p, whole.adjusted(-3, 0, 3, 0))
            thumb(p, runner.adjusted(0, 3, 0, -4))
        p.setFont(font(13))
        for index, (key, name) in enumerate(self.items):
            box = self.rect_of(key)
            # цвет подписи меняется по мере того, как подсветка наезжает на неё
            cover = max(0.0, min(box.right(), spot.right()) - max(box.left(), spot.left()))
            share = min(1.0, cover / max(1.0, box.width()))
            idle = QColor(T["fg"] if index == self.hover or self.frost else T["mu"])
            over = QColor(T["bg" if self.ink or self.frost else "fg"])
            ink = QColor.fromRgbF(*(a + (b - a) * share for a, b in
                                    zip(idle.getRgbF()[:3], over.getRgbF()[:3])))
            p.setPen(ink)
            if self.bare:
                draw(p, key, box.center() - QPointF(0, 1 if self.ink else 0), 17, ink, 1.8)
            elif self.icons:
                draw(p, key, QPointF(box.x() + 20, box.center().y()), 15, ink, 1.8)
                p.setPen(ink)
                p.drawText(box.adjusted(33, 0, -8, 0), Qt.AlignVCenter | Qt.AlignLeft, name)
            else:
                p.drawText(box, Qt.AlignCenter, name)
        p.end()


class Glass(QFrame):
    def __init__(self, radius=28, parent=None):
        super().__init__(parent)
        self.radius, self.accent = radius, False
        self.solid = False  # плотная плита: под ней текст
        self.black = False  # чисто чёрная плита без стекла, бликов и зерна (ночью)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.black:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(0, 0, 0) if dark() else QColor(T["card"]))
            p.drawRoundedRect(QRectF(self.rect()), self.radius, self.radius)
            p.end()
            return
        if self.solid:
            under = QColor(T["card"])
            under.setAlphaF(.97)
            slab(p, self.rect(), self.radius, under)
        else:
            slab(p, self.rect(), self.radius)
        if self.accent:
            p.setPen(QPen(tint("ac", .85), 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.7, .7, -.7, -.7), self.radius,
                              self.radius)
        p.end()


class FileChip(QWidget):
    """Приложенный файл: значок, имя, сколько взято и крестик."""

    def __init__(self, name, size, remove):
        super().__init__()
        self.name, self.bare = name, False      # bare: вместо значка стоит картинка файла
        self.note = size if isinstance(size, str) else f"{size:,} знаков".replace(",", " ")
        metrics = QFontMetrics(font(12))
        self.shown = metrics.elidedText(name, Qt.ElideMiddle, 190)
        small = QFontMetrics(font(11, False)).horizontalAdvance(self.note)
        self.setFixedSize(max(metrics.horizontalAdvance(self.shown), small) + 81, 42)
        self.setToolTip(name)
        self.setAccessibleName(f"Приложен файл {name}")
        self.cross = Round("close", "Убрать файл", remove, 28)
        self.cross.setParent(self)
        self.cross.move(self.width() - 32, 7)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(tint("ac", .55), 1))
        p.setBrush(tint("ac", .13))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 14, 14)
        if not self.bare:
            draw(p, "file", QPointF(20, 21), 18, T["ac"])
        p.setFont(font(12))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(43 if self.bare else 36, 5, self.width() - 68, 17), Qt.AlignLeft | Qt.AlignVCenter,
                   self.shown)
        p.setFont(font(11, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(43 if self.bare else 36, 21, self.width() - 68, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   self.note)
        p.end()


class Chip(QAbstractButton):
    """Капсула с моделью над разговором."""

    def __init__(self, slot):
        super().__init__()
        self.name, self.note = "Выбери модель", "на этом компьютере"
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setFixedHeight(36)
        self.clicked.connect(lambda _=False: slot())
        self.set(self.name)

    def set(self, name):
        self.name = QFontMetrics(font(13)).elidedText(name, Qt.ElideRight, 260)
        self.setAccessibleName("Модель: " + name)
        self.setFixedWidth(QFontMetrics(font(13)).horizontalAdvance(self.name)
                           + QFontMetrics(font(12, False)).horizontalAdvance(self.note) + 80)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        slab(p, self.rect(), 18)
        if self.underMouse():
            slab(p, self.rect(), 18)
        dot = QRadialGradient(QPointF(19, 18), 9, QPointF(16, 15))
        dot.setColorAt(0, QColor("#ffffff"))
        dot.setColorAt(.7, QColor(shades()[0]))
        p.setPen(Qt.NoPen)
        p.setBrush(dot)
        p.drawEllipse(QPointF(19, 18), 9, 9)
        p.setFont(font(13))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(36, 0, self.width(), 36), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        x = 44 + QFontMetrics(font(13)).horizontalAdvance(self.name)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(x, 0, self.width(), 36), Qt.AlignLeft | Qt.AlignVCenter, self.note)
        draw(p, "down", QPointF(self.width() - 18, 18), 15, T["mu"])
        p.end()


def mark_18(p, box, colour):
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(QColor(colour), 1.2))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(box.adjusted(.6, .6, -.6, -.6), 6, 6)
    p.setFont(font(10))
    p.drawText(box, Qt.AlignCenter, "18+")
    p.restore()


# --- шторка сравнения моделей -----------------------------------------------------------
class Facts(QWidget):
    """Справка о модели: значок вида, что умеет (с иконками), оценки точками, вес и память плитками."""
    W = 350
    PAD = 18
    WORK_ICONS = {"Текст": "text", "Код": "file", "Картинки": "image", "Видео": "video",
                  "Голос": "voice", "Музыка": "music", "3D": "shape"}
    DONE = []   # открытая справка одна на всё окно: новая закрывает прежнюю

    def __init__(self, row, parent):
        super().__init__(parent, Qt.ToolTip | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.row = row
        self.tiles = self.sizes(row)
        self.setFixedSize(self.W, self.render(None))
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(180)
        self.fade.setStartValue(0.0)
        self.fade.setEndValue(1.0)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(lambda v: self.setWindowOpacity(float(v)))

    @staticmethod
    def sizes(row):
        """Плитки «вес / память / лицензия»: число крупно, пояснение мелко."""
        out = []
        for text in tuple(row.get("facts") or ()):
            found = re.search(r"(\d[\d.,]*\s*(?:МБ|ГБ))", text)
            if found:
                label = text.replace(found.group(1), "").strip(" ≈").strip()
                out.append((found.group(1), label or "Размер"))
            else:
                out.append((text, ""))
        out.append((str(row.get("license") or "—"), "Лицензия"))
        return out[:3]

    def popup(self, anchor):
        """Показать справа от карточки (или слева, если не влезает)."""
        for old in list(Facts.DONE):
            old.dismiss()
        Facts.DONE.append(self)
        screen = anchor.screen().availableGeometry()
        spot = anchor.mapToGlobal(QPoint(anchor.width() + 10, 0))
        if spot.x() + self.W > screen.right():
            spot = anchor.mapToGlobal(QPoint(-self.W - 10, 0))
        self.move(spot.x(), max(screen.top() + 8, min(spot.y(), screen.bottom() - self.height() - 8)))
        self.setWindowOpacity(0.0)
        self.show()
        self.fade.start()

    def dismiss(self):
        if self in Facts.DONE:
            Facts.DONE.remove(self)
        self.fade.stop()
        self.close()
        self.deleteLater()

    def render(self, p):
        """Рисует справку и отдаёт её высоту; p=None — только посчитать."""
        row, pad, inner = self.row, self.PAD, self.W - 2 * self.PAD
        small, plain = QFontMetrics(font(12, False)), QFontMetrics(font(12))
        if p:
            p.setRenderHint(QPainter.Antialiasing)
            box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
            p.setPen(QPen(tint("fg", .14), 1))
            p.setBrush(QColor(T["bg"]))
            p.drawRoundedRect(box, 22, 22)
            wash = QLinearGradient(box.topLeft(), QPointF(box.left(), box.top() + 110))
            wash.setColorAt(0, tint("ac", .13))
            wash.setColorAt(1, tint("ac", 0))
            p.setPen(Qt.NoPen)
            p.setBrush(wash)
            p.drawRoundedRect(box, 22, 22)
        y = pad
        works = tuple(row.get("works") or ())
        if p:   # плитка-иллюстрация: значок вида в тёплом круге с бликом
            tile = QRectF(pad, y, 54, 54)
            glow = QRadialGradient(tile.center(), 40)
            glow.setColorAt(0, tint("ac", .34))
            glow.setColorAt(1, tint("ac", .08))
            p.setPen(QPen(tint("ac", .35), 1))
            p.setBrush(glow)
            p.drawRoundedRect(tile, 18, 18)
            draw(p, self.WORK_ICONS.get(works[0] if works else "", "auto"), tile.center(), 28,
                 T["fg"], 1.6)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(17))
            p.drawText(QRectF(pad + 68, y + 4, inner - 68, 24), Qt.AlignLeft | Qt.AlignVCenter,
                       QFontMetrics(font(17)).elidedText(row["name"], Qt.ElideRight, inner - 68))
            p.setPen(tint("fg", .6))
            p.setFont(font(12, False))
            p.drawText(QRectF(pad + 68, y + 29, inner - 68, 20), Qt.AlignLeft | Qt.AlignVCenter,
                       plain.elidedText(row.get("tag", ""), Qt.ElideRight, inner - 68))
        y += 54 + 18

        def title(text):
            nonlocal y
            if p:
                p.setPen(QColor(T["ac"]))
                p.setFont(font(10))
                p.drawText(QRectF(pad, y, inner, 14), Qt.AlignLeft | Qt.AlignVCenter, text.upper())
            y += 14 + 8

        title("Что умеет")
        x = pad
        for work in works or ("—",):
            wide = plain.horizontalAdvance(work) + 44
            if x + wide > pad + inner:
                x, y = pad, y + 32
            if p:
                chip = QRectF(x, y, wide, 26)
                p.setPen(QPen(tint("fg", .14), 1))
                p.setBrush(tint("fg", .05))
                p.drawRoundedRect(chip, 13, 13)
                draw(p, self.WORK_ICONS.get(work, "auto"), QPointF(x + 16, y + 13), 15, T["fg"], 1.5)
                p.setPen(QColor(T["fg"]))
                p.setFont(font(12))
                p.drawText(QRectF(x + 30, y, wide - 34, 26), Qt.AlignLeft | Qt.AlignVCenter, work)
            x += wide + 6
        y += 26 + 10
        tip = row.get("tip", "")
        if tip:
            high = small.boundingRect(QRect(0, 0, inner, 400), Qt.TextWordWrap, tip).height()
            if p:
                p.setPen(tint("fg", .75))
                p.setFont(font(12, False))
                p.drawText(QRectF(pad, y, inner, high), Qt.TextWordWrap, tip)
            y += high + 4
        y += 12
        rate = tuple(row.get("rate") or ())
        if rate:
            title("Оценки")
            for name, value in rate:
                if p:
                    p.setPen(QColor(T["fg"]))
                    p.setFont(font(12, False))
                    p.drawText(QRectF(pad, y, 150, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
                    for n in range(5):
                        p.setPen(Qt.NoPen)
                        p.setBrush(tint("ac", 1) if n < value else tint("fg", .12))
                        p.drawEllipse(QRectF(pad + inner - 5 * 14 + n * 14 + 2, y + 5, 8, 8))
                    if value >= 4 or value <= 1:
                        p.setPen(tint("ac", 1) if value >= 4 else tint("fg", .5))
                        p.setFont(font(10))
                        p.drawText(QRectF(pad + 150, y, inner - 150 - 76, 18),
                                   Qt.AlignRight | Qt.AlignVCenter,
                                   "сильная сторона" if value >= 4 else "слабое место")
                y += 22
            y += 10
        title("Размер и память")
        count = max(1, len(self.tiles))
        wide = (inner - 8 * (count - 1)) / count
        for n, (value, label) in enumerate(self.tiles):
            if p:
                cell = QRectF(pad + n * (wide + 8), y, wide, 56)
                p.setPen(QPen(tint("fg", .12), 1))
                p.setBrush(tint("fg", .045))
                p.drawRoundedRect(cell, 14, 14)
                p.setPen(QColor(T["fg"]))
                p.setFont(font(14))
                p.drawText(cell.adjusted(10, 8, -6, -26), Qt.AlignLeft | Qt.AlignVCenter,
                           QFontMetrics(font(14)).elidedText(value, Qt.ElideRight, int(wide - 16)))
                p.setPen(tint("fg", .55))
                p.setFont(font(10, False))
                p.drawText(cell.adjusted(10, 30, -6, -6), Qt.AlignLeft | Qt.AlignVCenter,
                           QFontMetrics(font(10, False)).elidedText(label, Qt.ElideRight, int(wide - 16)))
        y += 56 + pad
        return y

    def paintEvent(self, _):
        p = QPainter(self)
        self.render(p)
        p.end()


class Card(QAbstractButton):
    W = 214

    def __init__(self, row, state, shown, slot):
        super().__init__()
        self.row, self.state, self.shown = row, state, shown
        self.setFixedWidth(self.W)
        self.setMinimumHeight(300)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(row["name"])
        self.setToolTip(row.get("tip", "") +
                        ("\n18+: может рисовать эротику." if row.get("adult") else ""))
        self.clicked.connect(lambda _=False: slot())
        self.setMouseTracking(True)
        self.facts, self.pinned, self.over = None, False, False
        self.mix = 1.0 if shown else 0.0   # 1 — карточка выбрана (тёмная), плавно меняется
        self.glide_to = QVariantAnimation(self)
        self.glide_to.setDuration(340)
        self.glide_to.setEasingCurve(QEasingCurve.InOutCubic)
        self.glide_to.valueChanged.connect(self.stirred)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.timeout.connect(self.settle)

    def sizeHint(self):
        return QSize(self.W, 312)

    def stirred(self, value):
        self.mix = float(value)
        self.update()

    def glide(self, shown):
        """Выбрать или снять выбор без перестройки карточки: цвет перетекает."""
        if shown == self.shown:
            return
        self.shown = shown
        self.glide_to.stop()
        self.glide_to.setStartValue(self.mix)
        self.glide_to.setEndValue(1.0 if shown else 0.0)
        self.glide_to.start()

    def dot(self):
        """Круглая кнопка «i» в правом верхнем углу."""
        return QRectF(self.width() - 38, 11, 22, 22)

    def settle(self):
        want = self.over
        if want and self.facts is None:
            self.facts = Facts(self.row, self.window())
            self.facts.popup(self)
            # карточку пересобрали или убрали — справка не должна остаться висеть
            self.destroyed.connect(self.facts.dismiss)
        elif not want and self.facts is not None:
            self.facts.dismiss()
            self.facts = None

    def mouseMoveEvent(self, event):
        over = self.dot().contains(event.position())
        if over != self.over:
            self.over = over
            self.setCursor(Qt.WhatsThisCursor if over else Qt.PointingHandCursor)
            self.later.start(140 if over else 260)
            self.update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        if self.over:
            self.over = False
            self.later.start(260)
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if self.dot().contains(event.position()):
            return event.accept()   # «i» только показывает справку при наведении
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if self.dot().contains(event.position()):
            return event.accept()
        super().mouseReleaseEvent(event)

    def hideEvent(self, event):
        self.pinned = self.over = False
        self.settle()
        super().hideEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        row = self.row
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        m = self.mix
        if m < 1.0:
            p.setOpacity(1.0 - m)
            slab(p, self.rect(), 22)
            if self.underMouse():
                slab(p, self.rect(), 22)
            p.setPen(QPen(tint("fg", .28 if self.underMouse() else .13), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 22, 22)
        if m > 0.0:
            p.setOpacity(m)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(box, 22, 22)
        p.setOpacity(1.0)

        def blend(a, b):
            a, b = QColor(a), QColor(b)
            return QColor(round(a.red() + (b.red() - a.red()) * m),
                          round(a.green() + (b.green() - a.green()) * m),
                          round(a.blue() + (b.blue() - a.blue()) * m))

        ink = blend(T["fg"], T["bg"])
        soft = blend(T["mu"], T["bg"])
        soft.setAlphaF(.66 + .34 * (1 - m) if m < 1 else .66)
        wide = self.width() - 32
        left = Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap
        mark = self.state.get("mark")
        badge = "НЕ СКАЧАТЬ" if mark == "gone" else "ОБНОВЛЕНИЕ" if mark == "update" else \
            "ВЫБРАНА" if self.state["have"] and self.state["chosen"] else \
            "СКАЧАНА" if self.state["have"] else "НОВАЯ" if row.get("new") else ""
        if badge:
            p.setFont(font(10))
            long = QFontMetrics(font(10)).horizontalAdvance(badge) + 18
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if badge != "СКАЧАНА" else tint("ac", .28))
            p.drawRoundedRect(QRectF(16, 14, long, 18), 9, 9)
            p.setPen(QColor("#ffffff") if badge != "СКАЧАНА" else ink)
            p.drawText(QRectF(16, 14, long, 18), Qt.AlignCenter, badge)
        if row.get("adult"):  # модель не отказывается от эротики: тонкая контурная метка
            mark_18(p, QRectF(self.width() - 76, 14, 32, 18), soft)
        dot = self.dot()   # «i»: справка о модели
        lit = self.over
        p.setPen(QPen(soft if not lit else QColor(T["ac"]), 1.2))
        p.setBrush(tint("ac", .16) if lit else Qt.NoBrush)
        p.drawEllipse(dot)
        p.setFont(font(12))
        p.setPen(QColor(T["ac"]) if lit else soft)
        p.drawText(dot, Qt.AlignCenter, "i")
        p.setFont(font(15))
        p.setPen(ink)
        p.drawText(QRectF(16, 40, wide, 40), left, row["name"])
        p.setFont(font(12, False))
        p.setPen(soft)
        p.drawText(QRectF(16, 82, wide, 18), left, row["tag"])
        p.setPen(ink)
        p.drawText(QRectF(16, 106, wide, 52), left, row["about"])
        y = 166
        p.setFont(font(11, False))
        for title, value in row["rate"]:
            p.setPen(soft)
            p.drawText(QRectF(16, y, 90, 16), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setPen(Qt.NoPen)
            track = QRectF(110, y + 6, self.width() - 126, 4)
            p.setBrush(QColor(128, 128, 128, 60))
            p.drawRoundedRect(track, 2, 2)
            fill = QLinearGradient(track.topLeft(), track.topRight())
            fill.setColorAt(0, QColor(shades()[1]))
            fill.setColorAt(1, QColor(shades()[0]))
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(track.x(), track.y(), track.width() * value / 5, 4), 2, 2)
            y += 19
        if self.state["busy"]:
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(16, self.height() - 48,
                                     (self.width() - 32) * self.state["share"], 3), 1.5, 1.5)
        p.setFont(font(21, False))
        p.setPen(ink)
        p.drawText(QRectF(16, self.height() - 42, wide, 30), Qt.AlignLeft | Qt.AlignBottom,
                   row["weight"])
        p.setFont(font(10, False))
        p.setPen(soft)
        p.drawText(QRectF(100, self.height() - 38, self.width() - 116, 24),
                   Qt.AlignRight | Qt.AlignBottom, row["license"][:20])
        p.end()


class Divider(QWidget):
    """Тонкая черта с подписью между группами карточек."""

    def __init__(self, label):
        super().__init__()
        self.label = label
        self.setFixedWidth(34)
        self.setMinimumHeight(300)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        x = self.width() / 2
        p.setPen(QPen(tint("fg", .16), 1))
        p.drawLine(QPointF(x, 10), QPointF(x, self.height() - 10))
        font = p.font()
        font.setPixelSize(11)
        font.setLetterSpacing(QFont.AbsoluteSpacing, 1.2)
        p.setFont(font)
        p.setPen(tint("fg", .55))
        p.translate(x, self.height() / 2)
        p.rotate(-90)
        width = p.fontMetrics().horizontalAdvance(self.label)
        # подложка под надпись, чтобы черта её не пересекала
        p.fillRect(QRectF(-width / 2 - 8, -10, width + 16, 20), QColor(T["bg"]))
        p.drawText(QRectF(-width / 2 - 8, -10, width + 16, 20), Qt.AlignCenter, self.label)


class Cards(QScrollArea):
    """Карточки в один ряд; колесо крутит вбок."""

    def wheelEvent(self, event):
        if self.coast is None:
            from ..coast import for_bar
            self.coast = for_bar(self, self.horizontalScrollBar())
        turn = event.angleDelta()
        self.coast.wheel(event, 120, turn.y() or turn.x())
        event.accept()

    coast = None


class ModelSheet(QWidget):
    """Шторка снизу: модели одного вида карточками, действия — для выбранной.

    rows(kind) и state(key) берутся у страницы."""

    def __init__(self, page):
        super().__init__(page)
        self.page, self.kind, self.peek = page, "text", ""
        self.cards = {}
        self.main = None
        self.snap = QPixmap()
        self.body = Glass(30, self)
        self.body.setObjectName("sheet")
        column = QVBoxLayout(self.body)
        column.setContentsMargins(22, 16, 22, 14)
        column.setSpacing(10)
        head = QHBoxLayout()
        title = QLabel("Модели")
        title.setObjectName("head")
        title.setFixedWidth(110)
        head.addWidget(title)
        head.addStretch()
        self.tabs = Pills(SHEET_TABS.items(), "text", icons=False, frost=True)
        self.tabs.picked.connect(self.page.open_models)
        head.addWidget(self.tabs)
        head.addStretch()
        close = QHBoxLayout()
        close.addStretch()
        close.addWidget(Round("close", "Закрыть", self.hide, 34))
        holder = QWidget()
        holder.setFixedWidth(110)
        holder.setLayout(close)
        close.setContentsMargins(0, 0, 0, 0)
        head.addWidget(holder)
        column.addLayout(head)
        self.area = Cards()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QFrame.NoFrame)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.addWidget(self.area, 1)
        self.reading = False  # вместо карточек — памятка о выбранной модели
        self.memo = QLabel()
        self.memo.setWordWrap(True)
        self.memo.setTextFormat(Qt.RichText)
        self.memo.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        self.memo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.memo_area = QScrollArea()
        self.memo_area.setWidgetResizable(True)
        self.memo_area.setFrameShape(QFrame.NoFrame)
        self.memo_area.setWidget(self.memo)
        self.memo_area.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget {background: transparent;}")
        self.memo_area.hide()
        column.addWidget(self.memo_area, 1)
        self.tip = QLabel()
        self.tip.setObjectName("muted")
        column.addWidget(self.tip)
        self.bar = QProgressBar()
        self.bar.setRange(0, 1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedSize(260, 5)   # компактная полоска, а не на всю ширину шторки
        column.addWidget(self.bar, 0, Qt.AlignLeft)
        self.foot = QHBoxLayout()
        self.foot.setSpacing(8)
        column.addLayout(self.foot)
        # всплытие считаем своим точным таймером и двигаем готовый снимок шторки: стеклу с зерном
        # и карточкам не приходится перерисовываться на каждом кадре
        self.rise = QTimer(self)
        pace.tune(self.rise)
        self.rise.setTimerType(Qt.PreciseTimer)
        self.rise.timeout.connect(self.rise_tick)
        self.rise_began = 0.0
        self.still = None   # (снимок, где лежит шторка), пока она всплывает
        self.shown_share = 1.0
        self.hide()

    # --- показать и спрятать ---
    def open_for(self, kind):
        rows = self.page.rows(kind)
        if kind != self.kind or not any(r["key"] == self.peek for r in rows):
            self.peek = self.page.chosen(kind) or (rows[0]["key"] if rows else "")
        if kind != self.kind or not self.isVisible():
            self.reading = False
        self.kind = kind
        fresh = not self.isVisible()
        if fresh:
            self.shown_share = 0.0
        self.show()
        self.raise_()
        self.behind(False)  # без подложки края рельсы и поля торчали бы из-за шторки
        self.tabs.select(kind, animate=not fresh)
        self.build()
        if fresh:
            self.start_rise()

    def start_rise(self):
        self.shown_share = 1.0
        self.place()
        self.body.layout().activate()
        rect = self.body.geometry()
        ratio = self.devicePixelRatioF()
        pix = QPixmap((rect.size() * ratio))
        pix.setDevicePixelRatio(ratio)
        pix.fill(Qt.transparent)
        self.render(pix, QPoint(), QRegion(rect))
        self.still = (pix, rect)
        self.body.hide()
        self.shown_share = 0.0
        self.rise_began = time.monotonic()
        self.rise.start()
        self.update()

    def rise_tick(self):
        t = min(1.0, (time.monotonic() - self.rise_began) / .56)
        self.lift(1 - (1 - t) ** 4)
        if t >= 1.0:
            self.rise.stop()
            self.still = None
            self.body.show()
            self.place()
            self.update()

    def behind(self, visible):
        for item in (self.page.rail, self.page.dock):
            item.setVisible(visible)

    def hideEvent(self, event):
        if not event.spontaneous():  # свернули окно — не в счёт
            self.rise.stop()
            if self.still:
                self.still = None
                self.body.show()
            self.behind(True)
        super().hideEvent(event)

    def lift(self, share):
        self.shown_share = share
        if not self.still:
            self.place()
        self.update()

    def place(self):
        high = min(496, self.height() - 12)
        down = (1 - self.shown_share) * (high + 20)
        self.body.setGeometry(6, int(self.height() - high - 6 + down), self.width() - 12, high)

    def resizeEvent(self, _):
        self.place()

    def paintEvent(self, _):
        p = QPainter(self)
        if self.still:
            pix, rect = self.still
            down = (1 - self.shown_share) * (rect.height() + 20)
            p.setOpacity(min(1.0, self.shown_share * 1.7))
            p.drawPixmap(QPoint(rect.x(), int(rect.y() + down)), pix)
            return
        p.setOpacity(self.shown_share)
        p.setRenderHint(QPainter.Antialiasing)
        # без подложки: только сама шторка с тонким краем
        p.setPen(QPen(tint("fg", .12), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.body.geometry()).adjusted(.5, .5, -.5, -.5), 30, 30)
        p.end()

    def mousePressEvent(self, event):
        if not self.body.geometry().contains(event.position().toPoint()):
            self.hide()

    # --- содержимое ---
    def read(self):
        self.reading = not self.reading
        self.build()

    def look(self, key):
        """Выбор карточки: если ряд уже построен, цвета перетекают, а не пересобираются."""
        self.peek = key
        if self.cards and not self.reading and all(k in self.cards for k in
                                                    (r["key"] for r in self.page.rows(self.kind))):
            for k, card in self.cards.items():
                card.glide(k == key)
            if key in self.cards:
                self.area.ensureWidgetVisible(self.cards[key], 20, 0)
            return self.fill_foot(self.page.rows(self.kind))
        self.build()

    def build(self):
        rows = self.page.rows(self.kind)
        position = self.area.horizontalScrollBar().value()
        holder = QWidget()
        line = QHBoxLayout(holder)
        line.setContentsMargins(0, 2, 0, 6)
        line.setSpacing(12)
        line.setAlignment(Qt.AlignLeft)
        self.cards = {}
        grouped = False
        for row in rows:
            if row.get("group") == "ocr" and not grouped:
                grouped = True
                line.addWidget(Divider("РАСПОЗНАВАНИЕ ТЕКСТА С КАРТИНОК"))
            card = Card(row, self.page.state(row["key"]), row["key"] == self.peek,
                        lambda key=row["key"]: self.look(key))
            self.cards[row["key"]] = card
            line.addWidget(card)
        self.area.setWidget(holder)
        QTimer.singleShot(0, lambda: self.settle(position))
        self.fill_foot(rows)

    def fill_foot(self, rows):
        while self.foot.count():
            widget = self.foot.takeAt(0).widget()
            if widget:
                widget.hide()
                widget.deleteLater()
        self.main = None
        row = next((r for r in rows if r["key"] == self.peek), None)
        text = guides.page(self.peek) if row and self.reading else ""
        self.memo.setText(f"<h3>{row['name']}</h3>{text}" if text else "")
        self.area.setVisible(not text)
        self.memo_area.setVisible(bool(text))
        if row:
            self.foot.addWidget(capsule("К карточкам" if self.reading else "Памятка", "soft",
                                        self.read))
        if self.kind == "text":
            self.foot.addWidget(capsule("Своя .gguf…", "", self.page.own_model))
        if self.kind == "voice" and hasattr(self.page, "pick_sample"):
            self.foot.addWidget(capsule(self.page.sample_title(), "", self.page.pick_sample))
        self.foot.addWidget(capsule("Папка…", "", self.page.choose_folder))
        check = capsule("Проверить", "", lambda: self.page.check_models(True))
        check.setToolTip("Проверить обновления моделей. " + self.page.checked_line())
        self.foot.addWidget(check)
        self.checked = QLabel(self.page.checked_line())
        self.checked.setObjectName("muted")
        self.checked.setVisible(False)   # места в ряду мало: строка уходит во всплывающую подсказку
        self.foot.addWidget(self.checked)
        self.foot.addStretch()
        if not row:
            self.tip.setText("")
            return
        state = self.page.state(row["key"])
        if (state["have"] or state["partial"]) and not state["busy"]:
            self.foot.addWidget(capsule("Удалить", "soft",
                                       lambda key=row["key"]: self.page.remove_model(key)))
        if state["mark"] == "update" and not state["busy"]:
            self.foot.addWidget(capsule("Обновить", "soft",
                                       lambda key=row["key"]: self.page.update_model(key)))
        self.main = capsule("", "go", lambda key=row["key"]: self.page.act(key), 190)
        self.foot.addWidget(self.main)
        self.sync()

    def settle(self, position):
        bar = self.area.horizontalScrollBar()
        bar.setValue(position)
        card = self.cards.get(self.peek)
        if card:
            self.area.ensureWidgetVisible(card, 20, 0)

    def sync(self):
        if not self.isVisible() or not self.main:
            return
        rows = self.page.rows(self.kind)
        row = next((r for r in rows if r["key"] == self.peek), None)
        if not row:
            return
        state = self.page.state(self.peek)
        card = self.cards.get(self.peek)
        if card:
            card.state = state
            card.update()
        self.bar.setVisible(state["busy"])
        self.bar.setValue(int(state["share"] * 1000))
        note = state["caption"] if state["busy"] else \
            state["news"] or " ".join(t for t in (row.get("tip", ""), state["fit"]) if t)
        self.checked.setText(self.page.checked_line())
        self.tip.setText(note)
        self.tip.setToolTip(note + "\nОценки на карточках примерные.")
        self.main.setEnabled(state["busy"] or state["have"] or state["mark"] != "gone")
        self.main.setText("Остановить загрузку" if state["busy"] else
                          "Больше не скачать" if state["mark"] == "gone" and not state["have"] else
                          "Выбрана" if state["have"] and state["chosen"] else
                          "Выбрать" if state["have"] else
                          "Продолжить" if state["partial"] else "Скачать и выбрать")


class RoleRow(QAbstractButton):
    """Строка в карточке ролей: название, что делает и галочка у выбранной."""

    def __init__(self, title, note, on, slot):
        super().__init__()
        self.title, self.note, self.on = title, note, on
        self.setFixedSize(288, 50)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setAccessibleName(f"{title}. {note}" + (". Выбрано" if on else ""))
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(0, 1, 0, -1)
        p.setPen(Qt.NoPen)
        if self.on or self.underMouse() or self.hasFocus():
            p.setBrush(tint("ac", .16) if self.on else tint("fg", .07))
            p.drawRoundedRect(box, 14, 14)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QRectF(14, 7, 240, 18), Qt.AlignLeft | Qt.AlignVCenter, self.title)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(11, False))
        note = p.fontMetrics().elidedText(self.note, Qt.ElideRight, 240)
        p.drawText(QRectF(14, 27, 240, 16), Qt.AlignLeft | Qt.AlignVCenter, note)
        if self.on:
            p.setPen(QPen(QColor(T["ac"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            middle = QPointF(box.right() - 20, box.center().y())
            p.drawLine(middle + QPointF(-5, 0), middle + QPointF(-1, 4))
            p.drawLine(middle + QPointF(-1, 4), middle + QPointF(6, -4))


class RolePop(QFrame):
    """Всплывающая карточка «как отвечать»; открывается над своей кнопкой."""

    def __init__(self, parent, rows):
        """rows: (название, пояснение, выбрана ли, действие)."""
        super().__init__(parent, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        column = QVBoxLayout(self)
        column.setContentsMargins(8, 10, 8, 8)
        column.setSpacing(2)
        head = QLabel("КАК ОТВЕЧАТЬ")
        head.setStyleSheet(f"color: {T['mu']}; font-size: 10px; font-weight: 800; "
                           "padding: 0 14px 4px; background: transparent;")
        column.addWidget(head)
        self.rows = []
        for title, note, on, slot in rows:
            row = RoleRow(title, note, on, lambda slot=slot: (self.close(), slot()))
            self.rows.append(row)
            column.addWidget(row)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(tint("fg", .12), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22, 22)

    def over(self, anchor):
        self.adjustSize()
        spot = anchor.mapToGlobal(QPoint(anchor.width() - self.width(), -self.height() - 8))
        self.move(spot)
        self.show()
