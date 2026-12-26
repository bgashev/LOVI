"""Мягкий набор: буквы проступают, а курсор плавно скользит и дышит вместо мигания."""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit

from .. import pace
from ..widgets import T

FADE = .22     # с: за столько буква проступает
GLIDE = 28.0   # чем больше, тем быстрее курсор догоняет место
REST = .55     # с после нажатия курсор горит ровно, потом «дышит»
BURST = 40     # вставку крупнее показываем сразу


class SmoothInput(QPlainTextEdit):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.take = None        # своя обработка вставки: картинки и файлы из буфера
        self.setCursorWidth(0)  # свой курсор рисуем сами
        self.fading = []        # (выделение буквы, когда появилась)
        self.spot = None        # где курсор нарисован сейчас
        self.touched = self.stamp = time.monotonic()
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)
        self.document().contentsChange.connect(self.arrived)
        self.cursorPositionChanged.connect(self.wake)

    # --- вставка ---------------------------------------------------------------------
    def canInsertFromMimeData(self, source):
        if self.take and (source.hasImage() or source.hasUrls()):
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source):
        if not (self.take and self.take(source)):
            super().insertFromMimeData(source)

    # --- буквы -------------------------------------------------------------------------
    def arrived(self, at, removed, added):
        self.wake()
        return  # буквы появляются сразу; плавно ходит только курсор
        grew = added - removed
        if not 0 < grew <= BURST:
            return
        start = at + removed
        cursor = QTextCursor(self.document())
        end = self.document().characterCount() - 1
        cursor.setPosition(min(start, end))
        cursor.setPosition(min(start + grew, end), QTextCursor.KeepAnchor)
        if cursor.hasSelection():
            self.fading.append((cursor, time.monotonic()))
            self.paint_letters(time.monotonic())

    def paint_letters(self, now):
        self.fading = [(c, born) for c, born in self.fading if now - born < FADE and c.hasSelection()]
        marks = []
        for cursor, born in self.fading:
            share = min(1.0, (now - born) / FADE)
            ink = QColor(T["fg"])
            ink.setAlphaF(.08 + .92 * share * (2 - share))
            mark = QTextEdit.ExtraSelection()
            look = QTextCharFormat()
            look.setForeground(ink)
            mark.format, mark.cursor = look, cursor
            marks.append(mark)
        self.setExtraSelections(marks)

    def mark(self, words):
        """Понятые слова — цветом программы."""
        marks = []
        for said in words:
            cursor = self.document().find(said)
            if cursor.isNull():
                continue
            one = QTextEdit.ExtraSelection()
            look = QTextCharFormat()
            look.setForeground(QColor(T["ac"]))
            one.format, one.cursor = look, cursor
            marks.append(one)
        self.setExtraSelections(marks)

    # --- курсор ------------------------------------------------------------------------
    def wake(self):
        self.touched = time.monotonic()
        if self.isVisible():
            if not self.clock.isActive():
                self.stamp = self.touched
            pace.tune(self.clock).start()

    def goal(self):
        return QRectF(self.cursorRect()).adjusted(0, 1, 0, -1)

    def step(self):
        now = time.monotonic()
        passed, self.stamp = min(.05, now - self.stamp), now
        if self.fading:
            self.paint_letters(now)
        goal = self.goal()
        if self.spot is None or abs(goal.y() - self.spot.y()) > goal.height() * 1.5:
            self.spot = QRectF(goal)  # далёкий прыжок — без полёта через весь текст
        else:
            share = 1 - math.exp(-GLIDE * passed)
            self.spot.translate((goal.x() - self.spot.x()) * share, (goal.y() - self.spot.y()) * share)
            self.spot.setHeight(goal.height())
        still = abs(goal.x() - self.spot.x()) < .3 and abs(goal.y() - self.spot.y()) < .3
        # когда всё доехало, дыхание можно рисовать реже
        self.clock.setInterval(16 if self.fading or not still else 40)
        if not self.hasFocus() and not self.fading:
            self.clock.stop()
        self.viewport().update()

    def glow(self, now=None):
        """Яркость курсора: ровная при наборе, потом плавно тает и возвращается."""
        idle = (time.monotonic() if now is None else now) - self.touched - REST
        return 1.0 if idle <= 0 else .58 + .42 * math.cos(idle * math.pi * 1.7)

    hint = None  # живая подсказка (hints.Hint); есть только там, где её поставили

    def showEvent(self, event):
        super().showEvent(event)
        if self.hint:
            self.hint.show()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.hint:
            self.hint.paint()
        if not self.hasFocus() or self.isReadOnly():
            return
        spot = self.spot or self.goal()
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        colour = QColor(T["ac"])
        colour.setAlphaF(max(.0, min(1.0, self.glow())))
        p.setPen(Qt.NoPen)
        p.setBrush(colour)
        p.drawRoundedRect(QRectF(spot.x(), spot.y(), 2.2, spot.height()), 1.1, 1.1)
        p.end()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.spot = None
        self.wake()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.viewport().update()

    def hideEvent(self, event):
        self.clock.stop()
        if self.hint:
            self.hint.hide()
        self.fading = []
        self.setExtraSelections([])
        super().hideEvent(event)


class SmoothLine(SmoothInput):
    """Однострочное поле с тем же плавным курсором. Зовётся как QLineEdit: text(), setText(), returnPressed."""
    returnPressed = Signal()
    typed = Signal(str)

    def __init__(self, parent=None, limit=400):
        super().__init__(parent)
        self.limit = limit
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(0)
        self.textChanged.connect(lambda: self.typed.emit(self.text()))

    def text(self):
        return self.toPlainText()

    def setText(self, words):
        """Одной правкой, чтобы работала отмена."""
        cursor = QTextCursor(self.document())
        cursor.select(QTextCursor.Document)
        cursor.insertText(" ".join(str(words).split())[:self.limit])
        self.home()

    def home(self):
        cursor = self.textCursor()
        cursor.movePosition(QTextCursor.Start)
        self.setTextCursor(cursor)

    def insertFromMimeData(self, source):
        room = self.limit - len(self.text()) + len(self.textCursor().selectedText())
        self.textCursor().insertText(" ".join(source.text().split())[:max(0, room)])
        self.ensureCursorVisible()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            return self.returnPressed.emit()
        if event.text().isprintable() and event.text() and not self.textCursor().hasSelection() and len(self.text()) >= self.limit:
            return None
        super().keyPressEvent(event)

    def wheelEvent(self, event):
        event.ignore()

    def resizeEvent(self, event):
        """Строка ровно посередине поля по высоте."""
        super().resizeEvent(event)
        spare = self.height() - 2 * self.frameWidth() - self.fontMetrics().height()
        high = max(0, spare // 2)
        if self.viewportMargins().top() != high:
            self.setViewportMargins(14, high, 14, 0)
