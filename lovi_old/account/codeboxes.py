"""Шесть клеток для кода из письма: набирать и вставлять можно как в обычное поле."""
import re

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QPen
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .. import typeface
from ..widgets import T
from . import CODE

CELL, GAP, SPLIT = 46, 8, 12   # SPLIT — просвет между тройками цифр
WHOLE = re.compile(r"(?<!\d)\d{%d}(?!\d)" % CODE)
HALVES = re.compile(r"(?<!\d)(\d{%d})[ \u00a0\u2009\u202f-](\d{%d})(?!\d)" % (CODE // 2, CODE // 2))


def find(text) -> str:
    """Код из скопированного: целиком письмо, «654 321» или одни цифры."""
    whole = WHOLE.search(text) or HALVES.search(text)
    if whole:
        return "".join(whole.groups()) or whole.group()
    return "".join(c for c in text if c in "0123456789")[:CODE]


class CodeBoxes(QWidget):
    takes_keys = True   # глобальный перехватчик набора из LOVI AI не трогает эти клавиши
    locked = False      # код проверяется: набор ждёт
    filled = Signal(str)
    changed = Signal(str)

    def __init__(self, cell=CELL, gap=GAP):
        super().__init__()
        self.code = ""
        self.cell, self.gap = cell, gap
        self.wrong = False
        self.setFixedSize(CODE * (cell + gap) - gap + SPLIT + 4, round(cell * 1.2) + 4)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.IBeamCursor)
        self.setAccessibleName("Код из письма")

    def set(self, text):
        code = "".join(c for c in text if c in "0123456789")[:CODE]
        if code == self.code:
            return
        self.code = code
        self.wrong = False
        self.update()
        self.changed.emit(code)
        if len(code) == CODE:
            self.filled.emit(code)

    def paste(self):
        code = find(QApplication.clipboard().text())
        self.set(code)
        return len(code) == CODE

    def refuse(self):
        """Код не подошёл: клетки пустеют и краснеют."""
        self.set("")
        self.wrong = True
        self.update()

    def keyPressEvent(self, event):
        if self.locked:
            return event.accept()
        if event.matches(QKeySequence.StandardKey.Paste):
            self.paste()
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
        menu.addAction("Вставить код", self.paste)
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
        p.setFont(typeface.display(round(self.cell * .5)))
        for i in range(CODE):
            full = i < len(self.code)
            rect = QRectF(2 + i * (self.cell + self.gap) + (SPLIT if i >= CODE // 2 else 0), 2,
                          self.cell, round(self.cell * 1.2))
            now = i == len(self.code) and self.hasFocus()
            p.setPen(QPen(QColor(T["bad" if self.wrong else "ac" if now else "soft"]), 1.8))
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(rect, self.cell * .34, self.cell * .34)
            if full:
                p.setPen(QColor(T["fg"]))
                p.drawText(rect, Qt.AlignCenter, self.code[i])
