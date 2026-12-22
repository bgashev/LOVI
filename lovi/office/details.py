"""Мелкие детали окон LOVI PDF и LOVI Audio Editor: пилюля состояния, масштаб «Стекло», капсула значков."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from ..parts import font
from ..showcase import glass_lens
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import glyphs
from .ribbon import RButton


class Pill(QWidget):
    """Пилюля строки состояния: значок и текст на прохладной подложке."""

    def __init__(self, glyph, parent):
        super().__init__(parent)
        self.glyph = glyph
        row = QHBoxLayout(self)
        row.setContentsMargins(34, 0, 12, 0)
        self.label = QLabel()
        self.label.setTextFormat(Qt.RichText)
        self.label.setFont(font(12, False))
        row.addWidget(self.label)
        self.setFixedHeight(30)

    def say(self, html):
        self.label.setText(f"<span style='color:{T['mu']}'>{html}</span>")
        self.adjustSize()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        glyphs.draw(p, self.glyph, QRectF(12, 8, 14, 14), QColor(T["mu"]))


class ZoomGlass(QWidget):
    """Масштаб ползунком «Стекло»: 50–200 %, двойной щелчок — вернуть 100 %."""
    changed = Signal(float)
    LOW, HIGH = .5, 2.0

    def __init__(self, parent):
        super().__init__(parent)
        self.value = 1.0
        self.down = False
        self.setFixedSize(160, 30)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("Масштаб · Ctrl + колесо мыши")

    def set_value(self, value):
        self.value = max(self.LOW, min(self.HIGH, value))
        self.update()

    def share(self):
        return (self.value - self.LOW) / (self.HIGH - self.LOW)

    def knob(self):
        return QRectF(3 + self.share() * (self.width() - 52 - 6), 3, 52, self.height() - 6)

    def pick(self, x):
        share = max(0.0, min(1.0, (x - 3 - 26) / (self.width() - 58)))
        self.set_value(self.LOW + share * (self.HIGH - self.LOW))
        self.changed.emit(self.value)

    def mousePressEvent(self, event):
        self.down = True
        self.pick(event.position().x())

    def mouseMoveEvent(self, event):
        if self.down:
            self.pick(event.position().x())

    def mouseReleaseEvent(self, _):
        self.down = False

    def mouseDoubleClickEvent(self, _):
        self.set_value(1.0)
        self.changed.emit(1.0)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        knob = self.knob()
        tone = QColor(T["ac"])
        tone.setAlpha(55)
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(3, 3, knob.right() - 3, self.height() - 6), 12, 12)
        glass_lens(p, knob, knob.height() / 2)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11, True))
        p.drawText(knob, Qt.AlignCenter, f"{round(self.value * 100)}%")


class Capsule(QWidget):
    """Группа значков на прохладной подложке (отменить, вернуть, LOVI Drop)."""

    def __init__(self, items, parent):
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        self.buttons = {}
        for glyph, tip, keys, slot in items:
            item = RButton("icon", glyph, "", tip=tip, keys=keys)
            item.setFixedSize(34, 34)
            item.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(item)
            self.buttons[glyph] = item
        self.adjustSize()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        p.drawRoundedRect(QRectF(self.rect()), self.height() / 2, self.height() / 2)
