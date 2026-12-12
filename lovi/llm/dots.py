"""Ожидание картинки, видео и звука: сетка точек и два облака «Роя» в цвете программы."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPen

from ..widgets import T

STEP, FOOT = 13, 28  # шаг сетки и полоса под подпись


def clouds(wide, high, t):
    """[(x, y, радиус)] двух облаков в этот миг."""
    radius = min(wide, high) * (.46 if high < wide * .5 else .3)
    return [(wide * (.36 + .2 * math.sin(t * .53)), high * (.38 + .2 * math.sin(t * .71 + 1)),
             radius * (1 + .14 * math.sin(t * 1.3))),
            (wide * (.64 + .2 * math.sin(t * .47 + 2.4)), high * (.62 + .2 * math.sin(t * .62 + 4)),
             radius * (.92 + .14 * math.sin(t * 1.1 + 2)))]


def warm(level, dark):
    """Точка облака в цвете программы: чем гуще, тем плотнее (на тёмной ещё и светлее)."""
    tone = QColor(T["ac"])
    lift = level ** 3 * .55 if dark else .08 * (1 - level)
    return QColor(int(tone.red() + (255 - tone.red()) * lift),
                  int(tone.green() + (255 - tone.green()) * lift),
                  int(tone.blue() + (255 - tone.blue()) * lift),
                  int(255 * (.22 + .78 * level)))


def paint(p, rect, share, t, caption="", corner=16):
    """Цвета берутся из темы: на светлой сетка светлая, на тёмной — тёмная."""
    card = QColor(T["card"])
    dark = card.lightness() < 128
    p.save()
    p.setPen(QPen(QColor(T["line"]), 1))
    p.setBrush(card)
    p.drawRoundedRect(rect.adjusted(.5, .5, -.5, -.5), corner, corner)
    foot = FOOT if caption else 0
    wide, high = rect.width(), rect.height() - foot
    columns, rows = int((wide - 14) // STEP), int((high - 10) // STEP)
    left = rect.left() + (wide - (columns - 1) * STEP) / 2
    top = rect.top() + (high - (rows - 1) * STEP) / 2 + 2
    blobs = [(x + rect.left(), y + rect.top(), r * r * .62) for x, y, r in clouds(wide, high, t)]
    calm = 1 - .85 * max(0.0, min(1.0, (share - .9) / .1))  # под конец облака гаснут
    idle = QColor(T["fg"])
    idle.setAlpha(28 if dark else 33)
    p.setPen(Qt.NoPen)
    for i in range(columns):
        for j in range(rows):
            x, y = left + i * STEP, top + j * STEP
            level = sum(math.exp(-((bx - x) ** 2 + (by - y) ** 2) / spread)
                        for bx, by, spread in blobs)
            level = min(1.0, level) * calm
            if level < .07:
                p.setBrush(idle)
            else:  # цвет программы; на тёмной в гуще облака точки светлеют добела
                p.setBrush(warm(level, dark))
            radius = .75 + level * 2.05
            p.drawEllipse(QPointF(x, y), radius, radius)
    if caption:
        font = QFont(p.font())
        font.setPixelSize(12)
        font.setBold(True)
        p.setFont(font)
        line = QRectF(rect.left() + 14, rect.bottom() - FOOT - 1, wide - 28, FOOT - 4)
        p.setPen(QColor(T["fg"]))
        p.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, caption)
        p.setPen(QColor(T["ac"]))
        p.drawText(line, Qt.AlignRight | Qt.AlignVCenter, f"{int(share * 100)}%")
    p.restore()
