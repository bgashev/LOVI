"""Капсула действий на пустом Конвертере и Компрессоре: файлы, папка, буфер."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QWidget

from .depth import IconButton
from .widgets import T


class ActionCapsule(QWidget):
    def __init__(self, main, folder, paste):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(6, 6, 6, 6)
        row.setSpacing(4)
        main.setFixedHeight(44)
        row.addWidget(main)
        for name, tip, slot in (("folder", "Взять всё из папки", folder), ("paste", "Вставить из буфера", paste)):
            key = IconButton(name, tip, 44)
            key.clicked.connect(lambda _=False, slot=slot: slot())
            row.addWidget(key)
        self.setFixedHeight(56)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 28, 28)
