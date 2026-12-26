"""Карточка «Уже ловили» под названием в окне действий."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QWidget

from . import caught
from .parts import font
from .widgets import T, button


class CaughtCard(QWidget):
    def __init__(self, entries, open_file, open_folder):
        super().__init__()
        self.entry = entries[0]
        more = len(entries) - 1
        self.note = f"{caught.when(self.entry['at'])} · {self.entry['label']}" \
            + (f" и ещё {more}" if more else "")
        self.setFixedHeight(86)
        self.setToolTip("\n".join(f"{caught.when(e['at'])} · {e['label']}" for e in entries[:8]))
        row = QHBoxLayout(self)
        row.setContentsMargins(36, 46, 10, 6)
        row.setSpacing(4)
        self.open_btn = button("Открыть", "soft", lambda: open_file(self.entry["files"][0]))
        self.dir_btn = button("В папке", "", lambda: open_folder(self.entry["files"][0]))
        for item in (self.open_btn, self.dir_btn):
            item.setStyleSheet("padding: 4px 14px; min-height: 18px; font-size: 12px; border-radius: 13px;")
            row.addWidget(item)
        row.addStretch()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 22, 22)
        # поплавок: кольцо с точкой, как на значке программы
        centre = QPointF(21, 19)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(centre, 6.5, 6.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"]))
        p.drawEllipse(centre, 2.5, 2.5)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(13))
        p.drawText(QPointF(36, 24), "Уже ловили")
        p.setPen(QColor(T["mu"]))
        p.setFont(font(12, False))
        p.drawText(QPointF(36, 41), QFontMetricsF(p.font()).elidedText(
            self.note, Qt.ElideRight, self.width() - 48))
