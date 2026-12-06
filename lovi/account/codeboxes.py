"""Шесть круглых клеток для кода из письма: набирать и вставлять можно как в обычное поле."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .. import typeface
from ..widgets import T
from . import CODE

CELL, GAP, LIFT = 46, 8, 5


class CodeBoxes(QWidget):
    takes_keys = True   # глобальный перехватчик набора из LOVI AI не трогает эти клавиши
    filled = Signal(str)
    changed = Signal(str)

    def __init__(self, cell=CELL, gap=GAP):
        super().__init__()
        self.code = ""
        self.cell, self.gap = cell, gap
        self.setFixedSize(CODE * (cell + gap) - gap + 8, cell + LIFT + 8)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.IBeamCursor)
        self.setAccessibleName("Код из письма")

    def set(self, text):
        code = "".join(c for c in text if c in "0123456789")[:CODE]
        if code == self.code:
            return
        self.code = code
        self.update()
        self.changed.emit(code)
        if len(code) == CODE:
            self.filled.emit(code)

    def keyPressEvent(self, event):
        if event.matches(QKeySequence.StandardKey.Paste):
            self.set(QApplication.clipboard().text())
        elif event.key() == Qt.Key_Backspace:
            self.set(self.code[:-1])
        elif event.text() and event.text() in "0123456789":
            self.set(self.code + event.text())
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        self.setFocus(Qt.MouseFocusReason)  # щелчок по клеткам возвращает набор
        event.accept()

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Вставить код", lambda: self.set(QApplication.clipboard().text()))
        menu.exec(event.globalPos())

    def focusInEvent(self, event):
        self.update()
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.update()
        super().focusOutEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(typeface.display(round(self.cell * .44)))
        for i in range(CODE):
            full = i < len(self.code)
            rect = QRectF(4 + i * (self.cell + self.gap), 4 if full else 4 + LIFT,
                          self.cell, self.cell)
            now = i == len(self.code) and self.hasFocus()
            if now:
                halo = QColor(T["ac"])
                halo.setAlpha(45)
                p.setPen(Qt.NoPen)
                p.setBrush(halo)
                p.drawEllipse(rect.adjusted(-4, -4, 4, 4))
            p.setPen(QPen(QColor(T["ac" if full or now else "line"]), 1.5))
            p.setBrush(QColor(T["ac" if full else "card"]))
            p.drawEllipse(rect)
            if full:
                p.setPen(QColor("#FFFFFF"))
                p.drawText(rect, Qt.AlignCenter, self.code[i])
