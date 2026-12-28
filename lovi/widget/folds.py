"""Разделы «Мои» и «Встроенные» в галереях Widget: заголовок с кнопкой «Скрыть» и память о том, что скрыто."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPen

from ..hotkey import art
from ..hotkey.board import blend
from ..studio import face, text
from ..widgets import T
from . import shelf

HEAD, LEFT = 42, Qt.AlignLeft | Qt.AlignVCenter
NAMES = {"mine": "Мои", "built": "Встроенные"}


def shown(state, tab, group):
    return group not in state.get("hide", {}).get(tab, ())


def set_shown(state, tab, group, on):
    """Показать или спрятать раздел; выбор отдельный для виджетов (wid) и персонажей (pet)."""
    if shown(state, tab, group) == on:
        return
    hide = state.setdefault("hide", {})
    hide[tab] = sorted(set(hide.get(tab, ())) ^ {group})
    shelf.save(state)


def word(on):
    return "Скрыть" if on else "Показать"


def button(row, on):
    """Где кнопка в строке заголовка."""
    wide = QFontMetricsF(face(12, 700)).horizontalAdvance(word(on)) + 46
    return QRectF(row.right() - wide, row.center().y() - 16, wide, 28)


def paint(p, row, group, count, on, hot):
    """Заголовок раздела: название, сколько в нём, тонкая черта и кнопка (если есть что прятать)."""
    title, mid = NAMES[group], row.center().y() - 2
    said = str(count) if on else f"{count} скрыто"
    x = row.left() + 2
    wide = QFontMetricsF(face(14, 800)).horizontalAdvance(title)
    text(p, QRectF(x, mid - 12, wide + 4, 24), title, 14, T["fg"], 800, align=LEFT)
    x += wide + 9
    wide = QFontMetricsF(face(12.5, 500)).horizontalAdvance(said)
    text(p, QRectF(x, mid - 12, wide + 4, 24), said, 12.5, T["mu"], 500, align=LEFT)
    x += wide + 12
    end = row.right()
    if count:
        spot = button(row, on)
        end = spot.left() - 10
        p.setPen(Qt.NoPen)
        p.setBrush(blend(T["card"], T["fg"], .08 * hot))
        p.drawRoundedRect(spot, 14, 14)
        ink = QColor(T["fg"]) if hot else QColor(T["mu"])
        art.sign(p, "eye" if on else "eyeon", QRectF(spot.left() + 12, spot.center().y() - 8, 16, 16), ink, 1.8)
        text(p, QRectF(spot.left() + 34, spot.top(), spot.width() - 40, spot.height()), word(on), 12, ink, 700, align=LEFT)
    p.setPen(QPen(QColor(T["line"]), 1))
    if end > x:
        p.drawLine(int(x), int(mid), int(end), int(mid))
