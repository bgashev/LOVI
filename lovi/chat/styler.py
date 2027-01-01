"""Панелька над полем: появляется, когда выделил текст, и оформляет именно выделенное."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QInputMethodEvent, QTextCharFormat
from PySide6.QtWidgets import QApplication, QWidget

from ..studio import face
from ..toolparts import painter
from ..widgets import T
from . import fmt
from .draw import appear, icon, mix, square

# (вид, подпись кнопки, подсказка, сочетание)
TOOLS = (("bold", "Ж", "Жирный", "Ctrl+B"), ("italic", "К", "Курсив", "Ctrl+I"), ("under", "Ч", "Подчёркнутый", "Ctrl+U"),
         ("strike", "З", "Зачёркнутый", "Ctrl+Shift+X"), ("stress", "а\u0301", "Ударение", "Ctrl+E"),
         ("spoil", "", "Спойлер", "Ctrl+Shift+P"))
KEYS = {(Qt.Key_B, False): "bold", (Qt.Key_I, False): "italic", (Qt.Key_U, False): "under",
        (Qt.Key_X, True): "strike", (Qt.Key_E, False): "stress", (Qt.Key_P, True): "spoil"}
CELL = 34


def formats(raw):
    """Как показывать строку прямо в поле: метки спрятаны, оформление видно."""
    found = []
    plain, spans = fmt.parse(raw)
    hidden = QTextCharFormat()
    hidden.setForeground(QColor(0, 0, 0, 0))
    hidden.setFontPointSize(.1)
    real = [n for n, char in enumerate(raw) if not fmt.MARKS.match(char)]
    for n, char in enumerate(raw):
        if fmt.MARKS.match(char):
            found.append((fmt.utf16(raw, n), 1, hidden))
    if len(real) != len(plain):               # набранные руками ||…||: показываем как есть
        return found
    for kind, ranges in spans.items():
        for a, b in ranges:
            look = QTextCharFormat()
            if kind == "bold":
                look.setFontWeight(QFont.ExtraBold)
            elif kind == "italic":
                look.setFontItalic(True)
            elif kind == "under":
                look.setFontUnderline(True)
            elif kind == "strike":
                look.setFontStrikeOut(True)
            else:
                shade = QColor(T["mu"])
                shade.setAlphaF(.30)
                look.setBackground(shade)
            start, end = real[a], real[b - 1] + 1
            found.append((fmt.utf16(raw, start), fmt.utf16(raw, end) - fmt.utf16(raw, start), look))
    return found


class Styler(QWidget):
    def showEvent(self, event):
        appear(self, 8, 150)
        super().showEvent(event)

    def __init__(self, page, field, changed):
        super().__init__(page)
        self.page, self.field, self.changed = page, field, changed
        self.hot, self.busy, self.kept = -1, False, (0, 0)
        self.setFixedSize(len(TOOLS) * CELL + 12, 42)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)              # выделение в поле не должно слетать
        self.hide()
        field.selectionChanged.connect(self.follow)
        field.cursorPositionChanged.connect(lambda *_: self.dress())
        field.textChanged.connect(lambda _: self.dress())

    # --- выделение: у Qt позиции в UTF-16, у нас — в символах ---
    def selection(self):
        words = self.field.text()
        raw = words.encode("utf-16-le")
        start = self.field.selectionStart()
        if start < 0:
            return None
        end = self.field.selectionEnd()
        return len(raw[:start * 2].decode("utf-16-le", "ignore")), len(raw[:end * 2].decode("utf-16-le", "ignore"))

    def follow(self):
        picked = self.selection()
        if not picked or not self.field.isVisible() or self.field.isReadOnly():
            return self.hide()
        box = self.field.geometry()
        self.move(box.x() + 8, box.y() - self.height() - 6)
        self.show()
        self.raise_()
        self.update()

    def apply(self, kind):
        picked = self.selection()
        if not picked:
            return False
        words = self.field.text()
        if kind == "stress":
            new, start, end = fmt.stress(words, *picked)
        else:
            new, start, end = fmt.toggle(words, *picked, kind)
        if new != words:
            self.field.setText(new)
            a, b = fmt.utf16(new, start), fmt.utf16(new, end)
            self.field.setSelection(a, b - a)
            self.changed(new)
        self.follow()
        return True

    def dress(self):
        """Оформление видно прямо при наборе."""
        if self.busy:
            return
        self.busy = True
        cursor = self.field.cursorPosition()
        runs = [QInputMethodEvent.Attribute(QInputMethodEvent.TextFormat, start - cursor, size, look)
                for start, size, look in formats(self.field.text())]
        QApplication.sendEvent(self.field, QInputMethodEvent("", runs))
        self.busy = False

    # --- кнопки ---
    def cell(self, n):
        return QRectF(6 + n * CELL, 4, CELL, CELL)

    def at(self, point):
        return next((n for n in range(len(TOOLS)) if self.cell(n).contains(point)), -1)

    def mouseMoveEvent(self, event):
        n = self.at(event.position())
        if n != self.hot:
            self.hot = n
            self.setToolTip(f"{TOOLS[n][2]} · {TOOLS[n][3]}" if n >= 0 else "")
            self.update()

    def leaveEvent(self, _):
        self.hot = -1
        self.update()

    def mousePressEvent(self, event):
        n = self.at(event.position())
        if n >= 0:
            self.apply(TOOLS[n][0])

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        picked = self.selection()
        for n, (kind, label, _, _) in enumerate(TOOLS):
            box = self.cell(n)
            on = bool(picked) and kind != "stress" and fmt.covered(self.field.text(), *picked, kind)
            if on or n == self.hot:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(T["ac"]) if on else mix(T["fg"], T["card"], .18))
                p.drawRoundedRect(box.adjusted(2, 2, -2, -2), 10, 10)
            ink = "#FFFFFF" if on else T["card"]
            if kind == "spoil":
                icon(p, "eyeoff", square(box.center().x(), box.center().y(), 18), ink, 2.1)
                continue
            font = face(15, 900 if kind == "bold" else 700)
            font.setItalic(kind == "italic")
            font.setUnderline(kind == "under")
            font.setStrikeOut(kind == "strike")
            p.setFont(font)
            p.setPen(QColor(ink))
            p.drawText(box, Qt.AlignCenter, label)
