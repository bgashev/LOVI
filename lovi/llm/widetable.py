"""Широкая таблица в ответе: не сжимаем в кашу, а прокручиваем слайдером под ней."""
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QFrame, QScrollArea

from ..parts import font
from ..widgets import T

TIGHT, ROOMY = 170, 260   # колонку можно ужать до TIGHT; в прокрутке она не шире ROOMY
MARK = "⁣table"      # место под таблицу в основном тексте
RULE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
BAR = 14


def cells(line):
    return [c.strip() for c in re.split(r"(?<!\\)\|", line.strip().strip("|"))]


def split(text):
    """Куски ответа: [(это_таблица, markdown)]."""
    lines, parts, plain, i, code = text.split("\n"), [], [], 0, False
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```"):
            code = not code
        if not code and line.lstrip().startswith("|") and i + 1 < len(lines) \
                and RULE.match(lines[i + 1]):
            table = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                table.append(lines[i])
                i += 1
            if plain:
                parts.append((False, "\n".join(plain)))
                plain = []
            parts.append((True, "\n".join(table)))
            continue
        plain.append(line)
        i += 1
    if plain:
        parts.append((False, "\n".join(plain)))
    return parts


def widths(table, pad):
    """(ширина, до которой таблицу ещё можно ужать; удобная ширина для прокрутки)."""
    metrics = QFontMetrics(font(14, True))
    rows = [cells(line) for line in table.split("\n") if not RULE.match(line)]
    longest = [0] * max(map(len, rows))
    for row in rows:
        for at, cell in enumerate(row):
            plain = re.sub(r"[*_`]", "", cell)
            longest[at] = max(longest[at], metrics.horizontalAdvance(plain) + 2 * pad + 6)
    return (sum(min(w, TIGHT) for w in longest), sum(min(w, ROOMY) for w in longest))


class Strip(QScrollArea):
    """Окошко с одной широкой таблицей и тонким слайдером снизу."""

    def __init__(self, view, parent):
        super().__init__(parent)
        self.setWidget(view)
        self.setFrameShape(QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setStyleSheet(
            "QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }"
            f"QScrollBar:horizontal {{ background: {T['soft']}; height: 6px; border: none;"
            f" border-radius: 3px; margin: 0px 40px; }}"
            f"QScrollBar::handle:horizontal {{ background: {T['fg']}; border-radius: 3px;"
            " min-width: 44px; }"
            f"QScrollBar::handle:horizontal:hover, QScrollBar::handle:horizontal:pressed "
            f"{{ background: {T['ac']}; }}"
            "QScrollBar::add-line, QScrollBar::sub-line { width: 0px; height: 0px; }"
            "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")

    def height_needed(self):
        return self.widget().height() + BAR

    def wheelEvent(self, event):
        delta = event.angleDelta()
        side = delta.x() or (delta.y() if event.modifiers() & Qt.ShiftModifier else 0)
        if not side:
            return event.ignore()  # колесо крутит переписку, а не таблицу
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - side // 2)
        event.accept()
