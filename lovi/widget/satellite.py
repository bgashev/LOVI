"""Спутник: пока человек в чате ИИ, слева набросок того, кто появится, и одна подсказка, что сделать сейчас."""
import math
import re
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QRadialGradient, QTransform

from ..hotkey import art
from ..studio import text
from ..voiceparts import cool
from ..widgets import T

# цвет наброска берём из описания: «красный глаз» — красный
HUES = ((r"красн|алый|огн", "#F0503C"), (r"син|голуб|мор|вод", "#3E8EF7"), (r"зел|трав|лес", "#46A758"), (r"фиол|сирен|ночь|сова", "#8E6FD8"),
        (r"ж[её]лт|золот|солн", "#E9A916"), (r"роз", "#F27BAA"), (r"ч[её]рн|т[её]мн|ниндз", "#6B5FA8"))
PASTE = "⌘" if sys.platform == "darwin" else "Ctrl"


def tint(words):
    return QColor(next((colour for pattern, colour in HUES if re.search(pattern, words, re.I)), T["ac"]))


def outline(kind):
    """Набросок в клетке 80×90: персонаж или виджет."""
    path = QPainterPath()
    if kind == "widget":
        path.addRoundedRect(QRectF(4, 24, 72, 46), 12, 12)
        for a, b, c in ((16, 40, 50), (16, 54, 64)):
            path.moveTo(a, b)
            path.lineTo(c, b)
        return path
    path.moveTo(40, 7)
    path.cubicTo(22, 7, 9, 20, 9, 36)
    path.cubicTo(9, 47, 15, 55, 24, 60)
    path.cubicTo(18, 64, 15, 71, 15, 80)
    path.lineTo(15, 87)
    for x, y in ((26, 87), (26, 79), (54, 79), (54, 87), (65, 87), (65, 80)):
        path.lineTo(x, y)
    path.cubicTo(65, 71, 62, 64, 56, 60)
    path.cubicTo(65, 55, 71, 47, 71, 36)
    path.cubicTo(71, 20, 58, 7, 40, 7)
    for a, b, c in (((20, 14), (17, 2), (30, 10)), ((60, 14), (63, 2), (50, 10))):
        path.moveTo(*a)
        path.lineTo(*b)
        path.lineTo(*c)
    return path


def sketch(p, centre, r, kind, share, colour, t=0.0, busy=False):
    """Круг с наброском: share 0…1 — сколько дорисовано и заполнено кольцо."""
    p.save()
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(0, 0, 0, 18))
    p.drawEllipse(centre + QPointF(0, r * .08), r * 1.02, r * 1.02)
    p.setBrush(QColor(T["card"]))
    p.drawEllipse(centre, r, r)
    ring = QRectF(centre.x() - r, centre.y() - r, 2 * r, 2 * r)
    if share > 0:
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), r * .06, Qt.SolidLine, Qt.RoundCap))
        p.drawArc(ring, 90 * 16, -round(360 * 16 * min(1.0, share)))
    if busy:                                               # точка бежит по кругу, пока ждём ответ
        a = t * 3.2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(centre + QPointF(math.sin(a) * r, -math.cos(a) * r), r * .075, r * .075)
    k = r / 62
    p.translate(centre.x() - 40 * k, centre.y() - 46 * k)
    p.scale(k, k)
    path = outline(kind)
    p.setBrush(Qt.NoBrush)
    ghost = QPen(QColor(T["line"]), 1.8, Qt.CustomDashLine, Qt.RoundCap)
    ghost.setDashPattern([2, 2.4])
    p.setPen(ghost)
    p.drawPath(path)
    if share >= 1:
        fill = QColor(colour)
        fill.setAlphaF(.22)
        p.fillPath(path, fill)
    if share > 0:
        pen = QPen(colour, 2.4, Qt.CustomDashLine, Qt.RoundCap, Qt.RoundJoin)
        long = path.length()
        pen.setDashPattern([max(.01, long * min(1.0, share) / 2.4), long])
        p.strokePath(path, pen)
    if share >= 1 and kind != "widget":
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#241714"))
        for x in (30, 50):
            p.drawEllipse(QPointF(x, 34), 3.4, 4.6)
    p.restore()


def keys(p, centre_x, y, names, t):
    """Клавиши, которые нажимаются по очереди."""
    widths = [30 + 11 * len(name) for name in names]
    x = centre_x - (sum(widths) + 8 * (len(names) - 1)) / 2
    for n, (name, wide) in enumerate(zip(names, widths)):
        down = 3 if (t * 1.4 - n * .22) % 1.6 < .28 else 0
        main = name == "⏎"
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(QRectF(x, y + 5, wide, 40), 11, 11)
        p.setBrush(QColor(T["ac"]) if main else cool())
        p.drawRoundedRect(QRectF(x, y + down, wide, 40), 11, 11)
        text(p, QRectF(x, y + down, wide, 40), name, 15, T["on"] if main else T["fg"], 800)
        x += wide + 8


def bubble(p, box, phase, note, t):
    """Одна подсказка под наброском: что нажать сейчас."""
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(T["card"]))
    p.drawRoundedRect(box, 24, 24)
    nose = QPainterPath(QPointF(box.center().x() - 10, box.top() + 1))
    nose.lineTo(box.center().x(), box.top() - 9)
    nose.lineTo(box.center().x() + 10, box.top() + 1)
    p.drawPath(nose)
    cx, top = box.center().x(), box.top() + 16
    if phase == "paste":
        keys(p, cx, top, (PASTE, "V", "⏎"), t)
        rows = ["Вставь в чат и отправь", note]
    else:
        pill = QRectF(cx - 74, top, 148, 40)
        grow = 2 * math.sin(t * 5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#121015"))
        p.drawRoundedRect(pill.adjusted(-grow, -grow / 2, grow, grow / 2), 20, 20)
        art.sign(p, "copy", QRectF(pill.left() + 17, pill.center().y() - 8, 16, 16), "#FFFFFF", 2)
        text(p, pill.adjusted(28, 0, 0, 0), "Копировать", 13.5, "#FFFFFF", 700)
        rows = ["Когда ИИ ответит, нажми у ответа", "Дальше я сам"]
    for n, words in enumerate(rows):
        text(p, QRectF(box.left() + 10, top + 52 + n * 19, box.width() - 20, 18), words, 12.5, T["mu"], 600, elide=True)


def grid(p, box, drift=0.0):
    """Едва заметная сетка под левой колонкой: к краям плавно тает и очень медленно плывёт. drift — сколько секунд она уже плывёт."""
    fade = QRadialGradient(QPointF(0, 0), 1.0)                  # овал по размеру колонки: у всех четырёх краёв ровно ноль
    for at, alpha in ((0, .085), (.3, .078), (.55, .048), (.75, .018), (.9, .004), (1, 0)):
        ink = QColor(T["fg"])
        ink.setAlphaF(alpha)
        fade.setColorAt(at, ink)
    brush = QBrush(fade)
    brush.setTransform(QTransform().translate(box.center().x(), box.center().y()).scale(box.width() / 2, box.height() / 2))
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(QPen(brush, 1))
    cell = 28
    x = box.left() + (box.width() / 2 + drift * 4.0) % cell + .5        # 4 точки в секунду вбок и 2,5 вниз
    while x < box.right():
        p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom()))
        x += cell
    y = box.top() + (box.height() / 2 + drift * 2.5) % cell + .5
    while y < box.bottom():
        p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
        y += cell
    p.restore()


def stage(p, box, kind, words):
    """Пока никого нет: мягкий свет и круг с пунктирным наброском.

    Рисуется прямо на панели, без обоев под собой и без обрезки: обрезка не сглаживается, и по краям проступал нижний слой."""
    p.save()
    round_ = QPainterPath()
    round_.addRoundedRect(box, 22, 22)
    p.fillPath(round_, QColor(T["card"]))
    for x, y, colour in ((.18, .12, QColor(T["ac"])), (.88, .42, QColor("#8E6FD8"))):
        glow = QRadialGradient(QPointF(box.left() + box.width() * x, box.top() + box.height() * y), box.width() * .6)
        colour.setAlphaF(.17)
        glow.setColorAt(0, colour)
        colour.setAlphaF(0)
        glow.setColorAt(1, colour)
        p.fillPath(round_, glow)
    sketch(p, box.center(), max(40.0, min(96.0, box.height() * .24)), kind, 0.0, tint(words))
    p.restore()


def caught(p, box, v):
    """«Поймал!»: вырастает и тает, пока персонаж собирается."""
    p.save()
    p.setOpacity(math.sin(min(1.0, max(0.0, v)) * math.pi))
    p.translate(box.center().x(), box.top() + box.height() * .2)
    k = .7 + .4 * v
    p.scale(k, k)
    text(p, QRectF(-200, -34, 400, 68), "Поймал!", 44, T["ac"], 900, True)
    p.restore()
