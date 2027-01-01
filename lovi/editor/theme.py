"""Строгий вид Cut, тот же, что в цветовой студии: всегда тёмный и серый, без цвета вокруг кадра, углы почти прямые.

Общие цвета программы не меняем: на время рисования Cut подставляем свои и тут же возвращаем."""
import functools
from contextlib import contextmanager

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen

from ..hotkey import art, panel
from ..hotkey.board import blend
from ..studio import face, text
from ..widgets import T

DARK = dict(bg="#101011", fg="#E8E8EA", mu="#85858C", card="#18181A", soft="#242427", line="#2A2A2E",
            ac="#E8E8EA", ac2="#FFFFFF", on="#101011", ok="#6AC48A", bad="#E06A6A")
CORNER = 8


def radius(value):
    return min(value, CORNER)


@contextmanager
def dark():
    before = dict(T)
    T.update(DARK)
    try:
        yield
    finally:
        T.clear()
        T.update(before)


def darkened(method):
    @functools.wraps(method)
    def run(*args, **kwargs):
        with dark():
            return method(*args, **kwargs)
    return run


def strict(*classes, also=()):
    """Классы Cut рисуются (и раскрашивают свои поля) тёмными. also: ещё методы, где задаются цвета."""
    for cls in classes:
        for name in ("__init__", "paintEvent", *also):
            method = getattr(cls, name, None)
            if callable(method) and name in dir(cls) and (name != "paintEvent" or hasattr(cls, name)):
                setattr(cls, name, darkened(method))


class Flat(panel.Flat):
    """Кнопка Cut: рамка по размеру слова, прямые углы; главная — светлая."""

    def paintEvent(self, _):
        with dark():
            p = QPainter(self)
            p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
            box, hot = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), self.underMouse() or self.hasFocus()
            if not self.isEnabled():
                p.setOpacity(.4)
            p.setPen(Qt.NoPen if self.main else QPen(QColor(T["mu"] if hot else T["line"]), 1))
            p.setBrush(blend(T["fg"], T["bg"], .12 if hot else 0) if self.main else QColor(T["soft" if hot else "card"]))
            p.drawRoundedRect(box, CORNER, CORNER)
            ink = QColor(T["on" if self.main else "fg"])
            side, words = 16, self.text()
            wide = QFontMetricsF(face(12.5, 600)).horizontalAdvance(words) if words else 0
            group = wide + (side + 8 if words else side) if self.icon_name else wide
            x = max(8.0, (self.width() - group) / 2)                   # значок и слово вместе по центру
            if self.icon_name:
                art.sign(p, self.icon_name, QRectF(x, (self.height() - side) / 2, side, side), ink)
                x += side + 8
            if words:
                text(p, QRectF(x, 0, self.width() - x - 6, self.height()), words, 12.5, ink, 600, align=panel.LEFT, elide=True)


class Flip(panel.Flip):
    pass


strict(Flip)


def scroller(*args, **kwargs):
    with dark():
        area = panel.scroller(*args, **kwargs)
        area.verticalScrollBar().setStyleSheet(
            f"QScrollBar:vertical {{ background: transparent; width: 6px; margin: 2px 0; }}"
            f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 3px; min-height: 28px; }}"
            f"QScrollBar::handle:vertical:hover {{ background: {T['mu']}; }}"
            "QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page { height: 0; background: none; }")
        return area
