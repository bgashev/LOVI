"""«Статья»: длинный текст с оформлением. Редактор и читалка поверх переписки."""
import re

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QTextBlockFormat, QTextCharFormat, QTextCursor,
                           QTextDocument, QTextFormat, QTextListFormat)
from PySide6.QtWidgets import QTextBrowser, QTextEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import icon, square, Round

LONG = 600          # длиннее — это уже статья, а не сообщение
MOST = 40000
PLAIN = QTextDocument.MarkdownDialectGitHub | QTextDocument.MarkdownNoHTML


def plain(markdown):
    """Текст без разметки: для карточки, списка и начитки."""
    words = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", markdown)
    words = re.sub(r"(?m)^\s{0,3}(#{1,6}|>|[-*+]|\d+\.)\s+", "", words)
    return re.sub(r"(\*\*|__|~~|`|(?<!\w)[*_]|[*_](?!\w))", "", words).strip()


def parts(markdown):
    """(заголовок, начало, минут читать)."""
    rows = [row.strip() for row in plain(markdown).split("\n") if row.strip()] or ["Статья"]
    title, rest = rows[0], " ".join(rows[1:])
    if len(title) > 70:
        rest, title = " ".join(rows), title[:60].rsplit(" ", 1)[0] + "…"
    return title, rest[:150], max(1, round(len(markdown) / 1100))


def titled(markdown):
    """Первая строка — заголовок, как обещано в редакторе."""
    first, _, rest = markdown.strip().partition("\n")
    if first.startswith(("#", "-", "*  ", ">", "`")) or len(first) > 90:
        return markdown
    return f"## {first.strip('*')}\n{rest}"


class Page(QTextBrowser):
    """Читалка: чужой текст не открывает ссылки и не тянет картинки ни из сети, ни с диска."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setOpenLinks(False)

    def loadResource(self, kind, url):
        return None


class Sheet(QWidget):
    def __init__(self, parent):
        super().__init__(parent)
        self.tools = []
        self.shut = Round(self, "x", "Закрыть", self.hide, 30)
        self.hide()

    def open(self):
        self.setGeometry(self.parentWidget().rect())
        self.style()
        self.corner()
        self.arrange()
        self.show()
        self.raise_()

    def dress(self, box):
        box.setFrameShape(QTextEdit.NoFrame)
        box.setFont(face(14, 400))      # 500 в разметке уже считается жирным
        box.setStyleSheet(
            f"QTextEdit {{ background: {T['bg']}; color: {T['fg']}; border-radius: 16px; padding: 12px 16px; "
            f"selection-background-color: {T['ac']}; selection-color: {T['on']}; }}"
            "QScrollBar:vertical { width: 5px; background: transparent; margin: 8px 0; }"
            f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 2px; min-height: 30px; }}"
            "QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }")

    def button(self, words, slot, main=False, glyph=""):
        return Round(self, glyph, words, slot, 32, "ac" if main else "soft", "on" if main else "fg", words)

    def card(self):
        wide, high = min(620, self.width() - 60), min(560, self.height() - 50)
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def resizeEvent(self, _):
        self.corner()
        self.arrange()

    def corner(self):
        card = self.card()
        self.shut.move(int(card.right()) - 44, int(card.y()) + 12)

    def mousePressEvent(self, _):
        pass

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.hide()
        super().keyPressEvent(event)

    def back(self, title, note=""):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 160))
        card = self.card()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 24, 24)
        icon(p, "doc", square(card.x() + 30, card.y() + 27, 18), T["ac"])
        text(p, QRectF(card.x() + 48, card.y() + 16, 200, 22), title, 15, T["fg"], 800, align=Qt.AlignLeft | Qt.AlignVCenter)
        if note:
            text(p, QRectF(self.ok.x() - 132, self.ok.y(), 120, self.ok.height()), note, 11, T["mu"], 500,
                 align=Qt.AlignRight | Qt.AlignVCenter)


class Composer(Sheet):
    send = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.edit = QTextEdit(self)
        self.edit.setAcceptRichText(False)
        self.edit.setPlaceholderText("Первая строка станет заголовком")
        self.edit.textChanged.connect(self.update)
        marks = (("H", "Подзаголовок", self.heading), ("Ж", "Жирный", self.bold), ("К", "Курсив", self.italic),
                 ("З̶", "Зачёркнутый", self.strike), ("• —", "Список", lambda: self.listed(QTextListFormat.ListDisc)),
                 ("1.", "Нумерация", lambda: self.listed(QTextListFormat.ListDecimal)), ("❝", "Цитата", self.quote))
        for sign, name, slot in marks:
            button = self.button(sign, slot)
            button.setToolTip(name)
            button.setAccessibleName(name)
            self.tools.append(button)
        self.ok = self.button("Отправить", self.finish, True, "up")
        self.no = self.button("Отмена", self.hide, glyph="x")

    def present(self, words=""):
        self.edit.setPlainText(words)
        self.edit.moveCursor(QTextCursor.End)
        self.open()
        self.edit.setFocus()

    def style(self):
        self.dress(self.edit)

    def arrange(self):
        card = self.card()
        x = card.x() + 16
        for button in self.tools:
            button.move(int(x), int(card.y()) + 48)
            x += button.width() + 6
        self.edit.setGeometry(int(card.x()) + 16, int(card.y()) + 90, int(card.width()) - 32, int(card.height()) - 148)
        self.ok.move(int(card.right()) - 16 - self.ok.width(), int(card.bottom()) - 46)
        self.no.move(int(card.x()) + 16, int(card.bottom()) - 46)

    def markdown(self):
        return self.edit.document().toMarkdown().strip()

    def finish(self):
        words = self.markdown()
        if self.edit.toPlainText().strip():
            self.hide()
            self.send.emit(words[:MOST])

    def chars(self, style):
        cursor = self.edit.textCursor()
        if not cursor.hasSelection():
            cursor.select(QTextCursor.WordUnderCursor)
        cursor.mergeCharFormat(style)
        self.edit.mergeCurrentCharFormat(style)
        self.edit.setFocus()

    def bold(self):
        style = QTextCharFormat()
        style.setFontWeight(QFont.Normal if self.edit.fontWeight() >= QFont.Bold else QFont.Bold)
        self.chars(style)

    def italic(self):
        style = QTextCharFormat()
        style.setFontItalic(not self.edit.fontItalic())
        self.chars(style)

    def strike(self):
        style = QTextCharFormat()
        style.setFontStrikeOut(not self.edit.currentCharFormat().fontStrikeOut())
        self.chars(style)

    def heading(self):
        cursor = self.edit.textCursor()
        level = 0 if cursor.blockFormat().headingLevel() else 2
        block = QTextBlockFormat()
        block.setHeadingLevel(level)
        cursor.mergeBlockFormat(block)
        style = QTextCharFormat()
        style.setFontWeight(QFont.Bold if level else QFont.Normal)
        style.setProperty(QTextFormat.FontSizeAdjustment, 2 if level else 0)
        cursor.select(QTextCursor.BlockUnderCursor)
        cursor.mergeCharFormat(style)
        self.edit.setFocus()

    def listed(self, kind):
        cursor = self.edit.textCursor()
        if cursor.currentList():
            block = cursor.blockFormat()
            cursor.currentList().remove(cursor.block())
            block = cursor.blockFormat()
            block.setIndent(0)
            cursor.setBlockFormat(block)
        else:
            cursor.createList(kind)
        self.edit.setFocus()

    def quote(self):
        cursor = self.edit.textCursor()
        on = not cursor.blockFormat().intProperty(QTextFormat.BlockQuoteLevel)
        block = cursor.blockFormat()
        block.setProperty(QTextFormat.BlockQuoteLevel, int(on))
        block.setLeftMargin(18 if on else 0)
        cursor.setBlockFormat(block)
        self.edit.setFocus()

    def paintEvent(self, _):
        length = len(self.edit.toPlainText())
        self.back("Статья", f"{length} зн." if length else "")


class Reader(Sheet):
    listen = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.words, self.size = "", 14
        self.page = Page(self)
        self.smaller, self.bigger = self.button("A−", lambda: self.zoom(-1)), self.button("A+", lambda: self.zoom(1))
        self.voice = self.button("Прослушать", lambda: self.listen.emit(plain(self.words)), glyph="speak")
        self.copy = self.button("Копировать", lambda: QGuiApplication.clipboard().setText(plain(self.words)), glyph="copy")
        self.done = self.button("Закрыть", self.hide, True, "x")
        for button in (self.voice, self.copy, self.done):
            button.full = button.width()

    def present(self, words):
        self.words = words
        self.open()
        self.fill()
        self.page.setFocus()

    def style(self):
        self.dress(self.page)

    def fill(self):
        self.page.document().setDefaultFont(face(self.size, 400))
        self.page.document().setMarkdown(titled(self.words), PLAIN)

    def zoom(self, step):
        self.size = max(12, min(22, self.size + step))
        self.fill()

    def arrange(self):
        card = self.card()
        self.page.setGeometry(int(card.x()) + 16, int(card.y()) + 50, int(card.width()) - 32, int(card.height()) - 108)
        x, y = int(card.x()) + 16, int(card.bottom()) - 46
        row = (self.smaller, self.bigger, self.voice, self.copy, self.done)
        wordy = (self.voice, self.copy, self.done)
        need = sum(b.full if b in wordy else b.width() for b in row) + 6 * 4 + 32
        for button in wordy:                                  # узко — остаются значки с подсказкой
            tight = need > card.width()
            button.label = "" if tight else button.accessibleName()
            button.setToolTip(button.accessibleName() if tight else "")
            button.setFixedWidth(button.height() if tight else button.full)
        for button in (self.smaller, self.bigger, self.voice, self.copy):
            button.move(x, y)
            x += button.width() + 6
        self.done.move(int(card.right()) - 16 - self.done.width(), y)

    def paintEvent(self, _):
        self.back("Статья", "")
