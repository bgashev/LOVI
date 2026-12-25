"""Детали пульта, общие для аудиоредактора и быстрой обрезки видео: значок в капсуле, кнопка «Сохранить»."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QIcon, QPainter, QPen, QPixmap

from .analysis.icons import IconButton, draw
from .parts import ActButton
from .showcase import glass_lens
from .toolparts import heading, painter
from .voiceparts import fill
from .widgets import T

SIDE, PAD = 22, 18
RULER = (1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 1800)


def icon_of(kind, color="fg"):
    pix = QPixmap(36, 36)
    pix.fill(Qt.transparent)
    pix.setDevicePixelRatio(2)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    draw(p, kind, QRectF(0, 0, 18, 18), T[color])
    p.end()
    return QIcon(pix)


def iconize(segmented, kinds):
    for item, kind in zip(segmented.buttons, kinds):
        item.setIcon(icon_of(kind))
        item.setIconSize(QSize(16, 16))
        item.setText(" " + item.text().strip())


def number(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


class Chip(IconButton):
    """Значок в общей капсуле: включённый лежит на матовой линзе."""

    def __init__(self, icon, tip, slot, parent=None):
        super().__init__(icon, "", slot, "ghost", parent)
        self.setFixedSize(32, 32)
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def paintEvent(self, _):
        p = painter(self)
        rect = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        if self.on:
            glass_lens(p, rect, rect.height() / 2)
        elif self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            p.setBrush(fill())
            p.drawEllipse(rect)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.drawEllipse(rect)
        ink = QColor(T["fg" if self.on or (self.underMouse() and self.isEnabled()) else "mu"])
        if not self.isEnabled():
            ink.setAlpha(110)
        draw(p, self.icon_name, QRectF(7, 7, 18, 18), ink.name(QColor.HexArgb))


class SaveButton(ActButton):
    """Главная кнопка: значок и подпись по центру."""
    kind = "export"

    def __init__(self):
        super().__init__()
        self.setFixedHeight(48)

    def paintEvent(self, event):
        if self.mode != "ready":
            return super().paintEvent(event)
        p = painter(self)
        on = self.isEnabled()
        p.setPen(QPen(QColor(T["fg"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac2" if on and self.underMouse() else "ac" if on else "soft"]))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 23, 23)
        p.setFont(heading(14))
        wide = QFontMetricsF(p.font()).horizontalAdvance(self.text())
        x = (self.width() - wide - 27) / 2
        ink = T["on" if on else "mu"]
        draw(p, self.kind, QRectF(x, 15, 18, 18), ink)
        p.setPen(QColor(ink))
        p.drawText(QRectF(x + 27, 0, wide + 4, self.height()), Qt.AlignLeft | Qt.AlignVCenter,
                   self.text())
