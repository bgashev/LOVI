"""Ползунок на своей плашке. Отдельным файлом: его берут экраны, которые грузятся раньше toolbox."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter

from .editor.controls import Ticks
from .parts import font
from .showcase import glass_lens
from .toolparts import heading, painter
from .voiceparts import badge, fill, flat
from .widgets import T


LONG = 240


class Glide(Ticks):
    """Настройка на своей плашке: стеклянный значок, число и ползунок «Стекло»."""

    KNOB = 46                   # ширина линзы

    def __init__(self, glyph, *args):
        super().__init__(*args)
        self.glyph = glyph
        self.setFixedHeight(62)
        self.setCursor(Qt.PointingHandCursor)

    def track(self):
        long = min(LONG, max(self.width() - 182, 60))          # на широкой плашке ползунок короткий и стоит справа
        return QRectF(self.width() - 16 - long, 14, long, 34)

    def at(self, x):
        area = self.track()
        share = (x - area.x() - self.KNOB / 2) / (area.width() - self.KNOB)
        return self.low + min(max(share, 0.0), 1.0) * (self.high - self.low)

    def mousePressEvent(self, event):
        x = event.position().x()
        if event.button() != Qt.LeftButton or x < self.track().x() - 6:
            return
        if not event.modifiers() & Qt.ShiftModifier:
            self.set(self.at(x))
        self.grab = (x, self.value)

    def mouseMoveEvent(self, event):
        if self.grab is None:
            return
        x = event.position().x()
        fine = .1 if event.modifiers() & Qt.ShiftModifier else 1.0
        last, value = self.grab
        value += (x - last) / (self.track().width() - self.KNOB) * (self.high - self.low) * fine
        value = min(max(value, self.low), self.high)
        self.grab = (x, value)
        self.set(value)

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        flat(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 22)
        p.drawImage(QRectF(10, 9, 43, 43), badge(self.glyph))
        p.setFont(heading(14))
        p.setPen(QColor(T["ac" if self.hasFocus() else "fg"]))
        p.drawText(QRectF(64, 12, 100, 20), Qt.AlignLeft | Qt.AlignVCenter,
                   self.show_value(self.value))
        p.setFont(plain(11))
        p.setPen(QColor(T["mu"]))
        name, _, limit = self.name.partition(" · ")
        p.drawText(QRectF(64, 33, 100, 18), Qt.AlignLeft | Qt.AlignVCenter, name)
        area = self.track()
        p.setPen(Qt.NoPen)
        p.setBrush(fill())
        p.drawRoundedRect(area, 17, 17)
        share = (self.value - self.low) / max(self.high - self.low, 1e-6)
        x = area.x() + 23 + share * (area.width() - 46)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(area.x() + 17, area.center().y() - 2,
                                 max(x - area.x() - 17, 4), 4), 2, 2)
        glass_lens(p, QRectF(x - 23, area.y() + 3, 46, area.height() - 6), 14)


def plain(size):
    face = font(size, False)
    face.setWeight(QFont.Medium)
    return face
