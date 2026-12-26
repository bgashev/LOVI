"""Поле «Заметки»: обычный текст, а к строке можно приставить чекбокс, свернуть под неё другие строки или назначить день.

Приметы строки лежат в формате её абзаца, поэтому «Отменить» возвращает и их. На диск текст ложится как раньше, простым
текстом, а приметы рядом, отдельным списком: заметки прежних версий открываются без перемен."""
import datetime
from collections import namedtuple

from PySide6.QtCore import QEasingCurve, QEvent, QMimeData, QPoint, QPointF, QRect, QRectF, Qt
from PySide6.QtGui import QAction, QColor, QFontMetricsF, QKeySequence, QPainterPath, QPaintEvent, QPen, QSyntaxHighlighter, QTextBlockFormat, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QTextEdit, QWidget

from ..hotkey import art
from ..smart import halt
from ..studio import face, text
from ..toolparts import painter
from ..widgets import animate, reduced_motion

LIMIT = 4000                    # знаков в одной заметке
KIND, DONE, DUE, INNER, SHUT = (QTextFormat.UserProperty + n for n in range(1, 6))
SHORT = ("янв", "фев", "мар", "апр", "мая", "июн", "июл", "авг", "сен", "окт", "ноя", "дек")
MONTH = ("Январь", "Февраль", "Март", "Апрель", "Май", "Июнь", "Июль", "Август", "Сентябрь", "Октябрь", "Ноябрь", "Декабрь")
WORDS = {"todo": "Чекбокс", "fold": "Список", "date": "Дата"}
LATE = "#B3261E"
LEFT = Qt.AlignLeft | Qt.AlignVCenter

# kind: "" строка, "c" чекбокс, "f" список; due: день или None; inner: строка внутри списка; shut: список свёрнут
Mark = namedtuple("Mark", "kind done due inner shut", defaults=("", False, None, False, False))
PLAIN = Mark()


def today():
    return datetime.date.today()


def day_words(day):
    """«сегодня», «завтра», «30 дек»."""
    far = (day - today()).days
    near = {-1: "вчера", 0: "сегодня", 1: "завтра"}.get(far)
    return near or f"{day.day} {SHORT[day.month - 1]}" + (f" {day.year}" if abs(far) > 300 else "")


def pack(marks):
    """Приметы для диска; у заметки из одного текста их нет совсем."""
    rows = [[m.kind, int(m.done), m.due.isoformat() if m.due else "", int(m.inner), int(m.shut)] if m != PLAIN else 0 for m in marks]
    return rows if any(rows) else []


def unpack(rows, lines):
    """Приметы с диска. Не сошлись с текстом (его правила прежняя версия) или испорчены — заметка остаётся простым текстом."""
    if not isinstance(rows, list) or len(rows) != lines:
        return [PLAIN] * lines
    out = []
    for row in rows:
        try:
            kind, done, due, inner, shut = row
            out.append(Mark(kind if kind in ("c", "f") else "", bool(done) and kind == "c", datetime.date.fromisoformat(due) if due and kind == "c" else None, bool(inner) and kind != "f", bool(shut) and kind == "f"))
        except (TypeError, ValueError):
            out.append(PLAIN)
    return out


def read(block):
    form = block.blockFormat()
    due = form.property(DUE)
    return Mark(form.property(KIND) or "", bool(form.property(DONE)), datetime.date.fromisoformat(due) if due else None, bool(form.property(INNER)), bool(form.property(SHUT)))


class Fade(QSyntaxHighlighter):
    """Сделанное бледнеет."""
    ink = QColor("#000000")

    def highlightBlock(self, words):
        mark = read(self.currentBlock())
        if mark.done:
            form, ink = QTextCharFormat(), QColor(self.ink)
            ink.setAlphaF(.5 * ink.alphaF())
            form.setForeground(ink)
            self.setFormat(0, len(words.encode("utf-16-le")) // 2, form)


class Pad(QTextEdit):
    def __init__(self, parent, words="", rows=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setFrameShape(QTextEdit.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setMouseTracking(True)
        self.k, self.ink, self.mute, self.accent, self.on_accent = 1.0, QColor("#26211C"), QColor("#847A6E"), QColor("#6E68F0"), QColor("#FFFFFF")
        self.busy, self.aim, self.over, self.held, self.was = False, False, False, None, 0
        self.play, self.film, self.anim, self.days, self.day = None, None, None, None, today()        # play: (номер строки, что, 0…1)
        self.sized, self.moving = None, False
        self.fade = Fade(self.document())
        self.setPlainText(words)
        self.wear(unpack(rows, self.document().blockCount()))
        self.textChanged.connect(self.settle)
        self.cursorPositionChanged.connect(self.step)
        self.selectionChanged.connect(self.step)
        self.settle()

    # --- строки ---
    def blocks(self):
        block = self.document().begin()
        while block.isValid():
            yield block
            block = block.next()

    def marks(self):
        return [read(b) for b in self.blocks()]

    def rows(self):
        return pack(self.marks())

    def boss(self, block):
        """Список, внутри которого стоит строка, или None."""
        while block.isValid() and read(block).inner:
            block = block.previous()
        return block if block.isValid() and read(block).kind == "f" else None

    def kids(self, block):
        out, block = [], block.next()
        while block.isValid() and read(block).inner:
            out.append(block)
            block = block.next()
        return out

    @property
    def narrow(self):
        return self.viewport().width() < 190 * self.k

    def chip_wide(self, words):
        return QFontMetricsF(face(12 * self.k, 600)).horizontalAdvance(words) + 16 * self.k

    def form(self, mark):
        """Формат абзаца: приметы и место под значок слева и под дату справа."""
        k, out = self.k, QTextBlockFormat()
        for key, value in ((KIND, mark.kind), (DONE, mark.done), (DUE, mark.due.isoformat() if mark.due else ""), (INNER, mark.inner), (SHUT, mark.shut)):
            if value:
                out.setProperty(key, value)
        if mark.kind or mark.inner:
            out.setTopMargin(4 * k)
            out.setBottomMargin(4 * k + (21 * k if mark.due and self.narrow else 0))
        out.setLeftMargin((20 * k if mark.inner else 0) + (25 * k if mark.kind else 0))
        if mark.kind == "f":
            out.setRightMargin((44 if self.narrow else 108) * k)
        elif mark.due and not self.narrow:
            out.setRightMargin(self.chip_wide(day_words(mark.due)) + 8 * k)
        return out

    def put(self, block, mark, cursor=None):
        one = QTextCursor(block)
        if cursor is not None:
            one = cursor
            one.setPosition(block.position())
        one.setBlockFormat(self.form(mark))

    def wear(self, marks):
        """Разложить все строки заново. Отмены не касается: сами слова не меняются."""
        busy, self.busy = self.busy, True
        self.document().setUndoRedoEnabled(False)
        one = QTextCursor(self.document())
        one.beginEditBlock()
        for block, mark in zip(list(self.blocks()), marks):
            self.put(block, mark, one)
        one.endEditBlock()
        self.document().setUndoRedoEnabled(True)
        self.busy = busy

    def settle(self):
        """После правки: строки без своего списка встают к краю, свёрнутые прячутся."""
        if self.busy:
            return
        self.busy = True
        doc, boss, moved, lost = self.document(), None, False, []
        for block in self.blocks():
            mark = read(block)
            if not mark.inner:
                boss = mark if mark.kind == "f" else None
            elif boss is None:
                lost.append(block.blockNumber())
            seen = not (mark.inner and boss is not None and boss.shut)
            if seen != block.isVisible():
                block.setVisible(seen)
                moved = True
        if lost and not doc.isRedoAvailable():
            one = QTextCursor(doc)
            one.joinPreviousEditBlock()
            for n in lost:
                block = doc.findBlockByNumber(n)
                self.put(block, read(block)._replace(inner=False), one)
            one.endEditBlock()
        if moved:
            doc.markContentsDirty(0, doc.characterCount())
        self.busy = False
        self.step()

    def step(self):
        """Курсор не ходит по свёрнутым строкам."""
        if self.moving:
            return
        one = self.textCursor()
        block, back = one.block(), one.position() < self.was
        if not self.busy and not block.isVisible() and not one.hasSelection():
            while block.isValid() and not block.isVisible():
                block = block.previous() if back else block.next()
            if not block.isValid():
                block = self.boss(one.block()) or self.document().begin()
                back = True
            one.setPosition(block.position() + (block.length() - 1 if back else 0))
            self.moving = True                          # перестановка сама зовёт нас ещё раз
            self.setTextCursor(one)
            self.moving = False
        self.was = one.position()
        self.tell()
        self.viewport().update()

    def tell(self):
        """Экранному чтецу: что за строка под курсором."""
        m = read(self.textCursor().block())
        words = [WORDS["todo"], "отмечен" if m.done else "не отмечен"] if m.kind == "c" else [WORDS["fold"], "свёрнут" if m.shut else "развёрнут"] if m.kind == "f" else []
        if m.due:
            words.append(("просрочено: " if m.due < today() and not m.done else "срок: ") + day_words(m.due))
        self.setAccessibleDescription(", ".join(words))

    # --- краски и размер ---
    def tint(self, k, ink, mute, accent, on_accent):
        self.k, self.ink, self.mute, self.accent, self.on_accent = k, QColor(ink), QColor(mute), QColor(accent), QColor(on_accent)
        self.fade.ink = self.ink
        self.fit()
        self.busy = True
        self.fade.rehighlight()
        self.busy = False

    def fit(self):
        """Отступы зависят от размера виджета и от дня: «завтра» короче, чем «сегодня»."""
        key = self.k, self.narrow, self.day
        if key != self.sized:
            self.sized = key
            self.wear(self.marks())
            self.settle()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.sized:
            self.fit()

    def turn_day(self):
        if self.day != today():
            self.day = today()
            self.fit()
            self.viewport().update()

    # --- действия ---
    def row(self):
        """Строка, к которой относится кнопка: под курсором, а если в заметке не пишут — новая в конце."""
        if not self.hasFocus():
            one = QTextCursor(self.document())
            one.movePosition(QTextCursor.End)
            if one.block().text() or read(one.block()) != PLAIN:
                one.insertBlock(self.form(PLAIN))
            self.setTextCursor(one)
            self.window().activateWindow()
            self.setFocus()
        return self.textCursor().block()

    def act(self, key):
        one = self.textCursor()
        one.beginEditBlock()                           # новая строка и значок на ней — одно действие
        self.busy = True
        block = self.row()
        {"todo": self.todo, "fold": self.fold, "date": self.dated}[key](block)
        self.busy = False
        one.endEditBlock()
        self.settle()
        self.ensureCursorVisible()
        if key == "date":
            self.ask_day(self.textCursor().block())

    def todo(self, block):
        mark = read(block)
        if mark.kind == "f":
            self.free(block)
        self.put(block, PLAIN._replace(inner=mark.inner) if mark.kind == "c" else Mark("c", inner=mark.inner))
        if mark.kind != "c":
            self.run(block, "new")

    def dated(self, block):
        if read(block).kind != "c":
            self.todo(block)

    def free(self, block):
        for kid in self.kids(block):
            self.put(kid, read(kid)._replace(inner=False))

    def fold(self, block):
        if read(block).kind == "f":
            self.free(block)
            return self.put(block, PLAIN)
        self.put(block, Mark("f"))
        self.run(block, "new")
        if not self.kids(block):
            one = QTextCursor(block)
            one.movePosition(QTextCursor.EndOfBlock)
            one.insertBlock(self.form(Mark(inner=True)))
            if not block.text():
                one.setPosition(block.position())
            self.setTextCursor(one)

    def tick(self, block):
        mark = read(block)
        self.put(block, mark._replace(done=not mark.done))
        if not mark.done:
            self.run(block, "tick")

    def turn(self, block, shut=None):
        """Свернуть или развернуть список."""
        mark = read(block)
        shut = not mark.shut if shut is None else shut
        if shut == mark.shut:
            return
        kids = self.kids(block)
        if shut and self.textCursor().block() in kids:
            one = QTextCursor(block)
            one.movePosition(QTextCursor.EndOfBlock)
            self.setTextCursor(one)
        calm = reduced_motion() or not self.isVisible() or not kids
        halt(self.anim)
        self.film = self.play = None
        was, at = None if calm else self.viewport().grab(), self.verticalScrollBar().value()
        tall = lambda: sum(self.document().documentLayout().blockBoundingRect(b).height() + 4 * self.k for b in kids)
        high = tall()
        self.put(block, mark._replace(shut=shut))
        if calm:
            return
        high = max(high, tall())
        now = self.viewport().grab()
        if self.verticalScrollBar().value() != at:
            return
        low = self.place(block).bottom() + 2 * self.k
        self.film = low, high, (was if shut else now), (now if shut else was), 0.0 if not shut else 1.0
        self.play = block.blockNumber(), "turn", self.film[4]
        self.anim = animate(self, self.film[4], 1.0 - self.film[4], 230, self.roll, QEasingCurve.OutCubic, self.rolled)

    def roll(self, t):
        if self.film:
            self.film = *self.film[:4], t
            self.play = self.play[0], "turn", t
            self.viewport().update()

    def rolled(self):
        self.film = self.play = None
        self.viewport().update()

    def run(self, block, what):
        if reduced_motion() or not self.isVisible():
            return
        halt(self.anim)
        self.film, n = None, block.blockNumber()
        self.play = n, what, 0.0

        def go(t):
            self.play = n, what, t
            self.viewport().update()
        self.anim = animate(self, 0.0, 1.0, 330, go, QEasingCurve.OutCubic, self.rolled)

    def ask_day(self, block):
        """Календарь рядом с виджетом: сама строка остаётся на виду."""
        n = block.blockNumber()

        def chosen(day):
            block = self.document().findBlockByNumber(n)
            if block.isValid() and read(block).kind == "c":
                self.put(block, read(block)._replace(due=day))
        if self.days is not None:
            self.days.close()
        self.days = Days(self, read(block).due, chosen)
        self.days.open_at(self.place(block))

    # --- клавиши ---
    def enough(self, more=1):
        return self.document().characterCount() - 1 - len(self.textCursor().selectedText()) + more > LIMIT

    def wipe(self, one):
        """Удалить выделенное, не перепутав приметы строк, которые от этого слились."""
        doc = self.document()
        first, last = doc.findBlock(one.selectionStart()), doc.findBlock(one.selectionEnd())
        whole = one.selectionStart() == first.position() and one.selectionEnd() < last.position() + last.length() - 1
        mark = read(last if whole else first)
        one.removeSelectedText()
        if first.blockNumber() != last.blockNumber():
            self.put(one.block(), mark)

    def keyPressEvent(self, event):
        self.step()
        key, mods = event.key(), event.modifiers()
        one = self.textCursor()
        block, mark = one.block(), read(one.block())
        enter, free = key in (Qt.Key_Return, Qt.Key_Enter), not one.hasSelection()
        start, end = one.atBlockStart(), one.atBlockEnd()
        if enter and mods & (Qt.ControlModifier | Qt.MetaModifier):
            if mark.kind == "c":
                self.tick(block)
            elif mark.kind == "f":
                self.turn(block)
        elif enter:
            if not self.enough():
                self.edit(self.enter, one)
        elif key == Qt.Key_Tab and free and self.tuck(block, mark):
            pass
        elif key == Qt.Key_Backtab and mark.inner:
            self.edit(lambda o: self.untuck(o.block(), o.positionInBlock(), o), one)
        elif key == Qt.Key_Backspace and free and start and mark != PLAIN:
            self.edit(self.unmark, one)
        elif key == Qt.Key_Backspace and free and start and block.previous().isValid():
            if not block.previous().isVisible():
                return self.turn(self.boss(block.previous()), False)            # под свёрнутым списком: сначала покажем, к чему приклеиваем
            one.movePosition(QTextCursor.PreviousCharacter, QTextCursor.KeepAnchor)
            self.edit(self.wipe, one)
        elif key == Qt.Key_Delete and free and end and block.next().isValid():
            if not block.next().isVisible():
                return self.turn(block, False)
            one.movePosition(QTextCursor.NextCharacter, QTextCursor.KeepAnchor)
            self.edit(self.wipe, one)
        elif not free and (key in (Qt.Key_Backspace, Qt.Key_Delete) or event.matches(QKeySequence.Cut)):
            if event.matches(QKeySequence.Cut):
                self.copy()
            self.edit(self.wipe, one)
        elif event.text().isprintable() and event.text() and not mods & (Qt.ControlModifier | Qt.MetaModifier) and (self.enough(len(event.text())) or not free):
            if not self.enough(len(event.text())):
                self.edit(lambda o: (self.wipe(o), o.insertText(event.text())), one)
        else:
            super().keyPressEvent(event)
            self.step()                                 # «Отменить» возвращает курсор без предупреждения

    def edit(self, do, one):
        """Несколько правок как одна: отменяются вместе."""
        one.beginEditBlock()
        self.busy = True
        do(one)
        self.busy = False
        one.endEditBlock()
        self.settle()
        self.setTextCursor(one)
        self.step()
        self.ensureCursorVisible()

    def enter(self, one):
        if one.hasSelection():
            self.wipe(one)
        block, mark = one.block(), read(one.block())
        if not block.text() and mark.kind == "c":                               # пустой чекбокс: список дел закончен
            return self.put(block, PLAIN._replace(inner=mark.inner))
        if not block.text() and mark.inner and not read(block.next()).inner:
            return self.put(block, PLAIN)
        if mark.kind == "f":
            tail = block.text()[one.positionInBlock():]
            kids = self.kids(block)
            if not mark.shut and not tail and kids and not kids[0].text():
                return one.setPosition(kids[0].position())
            one.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
            one.removeSelectedText()
            last = kids[-1] if mark.shut and kids else block
            one.setPosition(last.position() + last.length() - 1)
            one.insertBlock(self.form(PLAIN if mark.shut else Mark(inner=True)))
            one.insertText(tail)
            return one.setPosition(one.block().position())
        if one.atBlockStart() and block.text():                                 # строка уходит вниз вместе со своей датой, сверху встаёт пустая
            one.insertBlock()
            self.put(one.block().previous(), Mark(mark.kind, inner=mark.inner))
            return one.setPosition(one.block().position())
        one.insertBlock(self.form(Mark(mark.kind, inner=mark.inner)))

    def unmark(self, one):
        block, mark = one.block(), read(one.block())
        if mark.kind == "f":
            self.free(block)
            self.put(block, PLAIN)
        elif mark.kind == "c":
            self.put(block, PLAIN._replace(inner=mark.inner))
        else:
            self.untuck(block, 0, one)

    def tuck(self, block, mark):
        """Tab: строка уходит в список над ней."""
        boss = self.boss(block.previous()) if block.previous().isValid() else None
        if mark.inner or mark.kind == "f" or boss is None:
            return False
        self.turn(boss, False)
        self.put(block, mark._replace(inner=True))
        return True

    def untuck(self, block, at, one):
        """Строка выходит из списка и встаёт сразу под ним."""
        mark, words, after = read(block)._replace(inner=False), block.text(), []
        nxt = block.next()
        while nxt.isValid() and read(nxt).inner:
            after.append(nxt)
            nxt = nxt.next()
        if not after:
            return self.put(block, mark)
        one.setPosition(after[-1].position() + after[-1].length() - 1)
        one.insertBlock(self.form(mark))
        one.insertText(words)
        old = QTextCursor(block)
        old.movePosition(QTextCursor.NextBlock, QTextCursor.KeepAnchor)
        stay = read(block.next())
        old.removeSelectedText()
        self.put(old.block(), stay)
        one.setPosition(one.block().position() + at)

    def insertFromMimeData(self, source):
        words = source.text().replace("\r\n", "\n").replace("\r", "\n").replace("\u2028", "\n").replace("\u2029", "\n")
        room = LIMIT - (self.document().characterCount() - 1 - len(self.textCursor().selectedText()))
        words = words[:max(0, room)]
        if words:
            self.edit(lambda one: self.pour(one, words), self.textCursor())

    def pour(self, one, words):
        if one.hasSelection():
            self.wipe(one)
        mark = read(one.block())
        first, *rest = words.split("\n")
        if rest and mark.shut:                          # вставленное ляжет внутрь списка: раскрываем, чтобы его было видно
            self.put(one.block(), mark._replace(shut=False))
        one.insertText(first)
        fresh = self.form(Mark("c" if mark.kind == "c" else "", inner=mark.inner or mark.kind == "f"))
        for line in rest:
            one.insertBlock(fresh)
            one.insertText(line)

    def createMimeDataFromSelection(self):
        out = QMimeData()
        out.setText(self.textCursor().selection().toPlainText())
        return out

    def contextMenuEvent(self, event):
        """Те же три действия словами: до них доходят клавиатурой и экранным чтецом."""
        box, mark = self.createStandardContextMenu(), read(self.textCursor().block())
        first = box.actions()[0] if box.actions() else None
        for key, on in (("todo", mark.kind == "c"), ("fold", mark.kind == "f"), ("date", bool(mark.due))):
            one = QAction(WORDS[key], box, checkable=True, checked=on)
            one.triggered.connect(lambda _=False, key=key: self.act(key))
            box.insertAction(first, one)
        box.insertSeparator(first)
        box.setAttribute(Qt.WA_DeleteOnClose)
        box.popup(event.globalPos())

    # --- где что стоит ---
    def place(self, block):
        """Слова строки на виду: от верха первой её линии до низа последней."""
        box = self.document().documentLayout().blockBoundingRect(block).translated(0, -self.verticalScrollBar().value())
        lay = block.layout()
        first, last = lay.lineAt(0), lay.lineAt(max(0, lay.lineCount() - 1))
        top = box.top() + (first.y() if first.isValid() else 0)
        low = box.top() + last.y() + last.height() if last.isValid() else box.bottom()
        return QRectF(box.left() + block.blockFormat().leftMargin(), top, max(1.0, self.viewport().width() - box.left() - block.blockFormat().leftMargin()), low - top)

    def line(self, block):
        """Середина первой линии."""
        first = block.layout().lineAt(0)
        return self.place(block).top() + (first.height() if first.isValid() else 16 * self.k) / 2

    def sign(self, block):
        k = self.k
        return QRectF(self.place(block).left() - 25 * k, self.line(block) - 8.5 * k, 17 * k, 17 * k)

    def urgent(self, block):
        """Свёрнутый список не прячет срочное: самый ранний подошедший день внутри него."""
        days = [m.due for m in map(read, self.kids(block)) if m.due and not m.done and m.due <= today()]
        return min(days) if days else None

    def chip(self, block, mark):
        """Дата у строки: (день, место) или None."""
        k = self.k
        day = mark.due if mark.kind == "c" else self.urgent(block) if mark.kind == "f" and mark.shut and not self.narrow else None
        if day is None:
            return None
        wide, at = self.chip_wide(day_words(day)), self.place(block)
        if self.narrow:
            left = max(0.0, min(at.left(), self.viewport().width() - wide))         # не влезает под словами: встаёт левее, а не режется краем
            return day, QRectF(left, at.bottom() + 2 * k, wide, 18 * k)
        return day, QRectF(self.viewport().width() - 2 * k - wide, self.line(block) - 9 * k, wide, 18 * k)

    def spots(self):
        for block in self.blocks():
            mark = read(block)
            if block.isVisible() and mark.kind:
                yield "sign", block, self.sign(block).adjusted(-3, -3, 5, 3)
                chip = self.chip(block, mark)
                if chip:
                    yield "day", block, chip[1]

    def under(self, at):
        return next(((what, block) for what, block, box in self.spots() if box.contains(QPointF(at))), None)

    # --- мышь ---
    def mouseMoveEvent(self, event):
        hit = None if event.buttons() else self.under(event.position())
        super().mouseMoveEvent(event)
        if not event.buttons():
            self.viewport().setCursor(Qt.PointingHandCursor if hit else Qt.IBeamCursor)

    def mousePressEvent(self, event):
        hit = self.under(event.position()) if event.button() == Qt.LeftButton else None
        self.held = hit and (hit[0], hit[1].blockNumber())
        if not hit:
            super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        self.mousePressEvent(event) if self.under(event.position()) else super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        held, self.held = self.held, None
        if held is None:
            return super().mouseReleaseEvent(event)
        hit = self.under(event.position())
        if hit and (hit[0], hit[1].blockNumber()) == held:
            what, block = hit
            if read(block).kind == "f":
                self.turn(block)
            elif what == "sign":
                self.tick(block)
            else:
                self.ask_day(block)

    def viewportEvent(self, event):
        if event.type() in (QEvent.Enter, QEvent.Leave):
            self.over = event.type() == QEvent.Enter
            self.viewport().update()
        return super().viewportEvent(event)

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.viewport().update()

    def here(self):
        """Что уже есть у строки под курсором: эти иконки в капсуле подсвечены."""
        if not self.hasFocus():
            return ()
        mark = read(self.textCursor().block())
        return [key for key, on in (("todo", mark.kind == "c"), ("fold", mark.kind == "f"), ("date", mark.due)) if on]

    def point(self, on):
        """Мышь на иконке в капсуле: показываем, какой строки она коснётся."""
        if on != self.aim:
            self.aim = on
            self.viewport().update()

    # --- вид ---
    def shade(self, alpha):
        out = QColor(self.ink)
        out.setAlphaF(alpha)
        return out

    def paintEvent(self, event):
        whole = self.viewport().rect()
        if self.aim:
            p = painter(self.viewport())
            p.setPen(Qt.NoPen)
            p.setBrush(self.shade(.1))
            if self.hasFocus():
                box = self.place(self.textCursor().block())
            else:
                last = next((b for b in reversed(list(self.blocks())) if b.isVisible()), self.document().begin())
                box = self.place(last)
                if last.text() or read(last) != PLAIN:
                    box = QRectF(box.left(), box.bottom() + 7 * self.k, box.width(), 16 * self.k)
            p.drawRoundedRect(QRectF(1, box.top() - 3 * self.k, whole.width() - 2, box.height() + 6 * self.k), 8 * self.k, 8 * self.k)
            p.end()
        if self.film is None:
            super().paintEvent(event)
            p = painter(self.viewport())
        else:
            low, high, wide, tight, t = self.film       # верх рисуем вживую, строки списка выезжают, остальное едет вниз
            super().paintEvent(QPaintEvent(QRect(0, 0, whole.width(), round(low))))
            p = painter(self.viewport())
            d, w, h = wide.devicePixelRatio(), whole.width(), whole.height()
            gone = high * t
            p.save()
            p.setOpacity(t)
            p.drawPixmap(QRectF(0, low, w, gone), wide, QRectF(0, low * d, w * d, gone * d))
            p.restore()
            p.drawPixmap(QRectF(0, low + gone, w, h - low), tight, QRectF(0, low * d, w * d, (h - low) * d))
            p.setClipRect(QRectF(0, 0, w, low))
        blocks = [b for b in self.blocks() if b.isVisible()]
        for block in blocks:
            mark, box = read(block), self.place(block)
            if box.bottom() + 24 * self.k < 0 or box.top() > whole.height():
                continue
            n, what, t = self.play or (-1, "", 1.0)
            what, t = (what, t) if n == block.blockNumber() else ("", 1.0)
            if mark.kind == "c":
                self.draw_check(p, block, mark, what, t)
            elif mark.kind == "f":
                self.draw_fold(p, block, mark, what, t)
            chip = self.chip(block, mark)
            if chip:
                self.draw_day(p, *chip, mark.done)
        bar = self.verticalScrollBar()
        if self.over and bar.maximum() > 2 and self.film is None:
            tall = max(14.0, whole.height() * whole.height() / (whole.height() + bar.maximum()))
            p.setPen(Qt.NoPen)
            p.setBrush(self.shade(.22))
            p.drawRoundedRect(QRectF(whole.width() - 2.6, (whole.height() - tall) * bar.value() / bar.maximum(), 2.6, tall), 1.3, 1.3)

    def draw_check(self, p, block, mark, what, t):
        k, box = self.k, self.sign(block)
        p.save()
        if what == "new":
            p.translate(box.center())
            p.scale(.4 + .6 * t, .4 + .6 * t)
            p.translate(-box.center())
            p.setOpacity(t)
        inner = box.adjusted(k, k, -k, -k)
        if mark.done:
            p.setOpacity(.8)
            p.setPen(Qt.NoPen)
            p.setBrush(self.accent)
            p.drawRoundedRect(box, 5 * k, 5 * k)
            tail, c = QPainterPath(), box.center()
            tail.moveTo(c + QPointF(-3.8, .3) * k)
            tail.lineTo(c + QPointF(-1.1, 3) * k)
            tail.lineTo(c + QPointF(4, -2.8) * k)
            pen = QPen(self.on_accent, 2.2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
            if what == "tick":
                long = tail.length() / pen.widthF()
                pen.setDashPattern([max(.01, long * t), long * 2])
                pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPath(tail)
        else:
            p.setPen(QPen(self.shade(.85), 1.9 * k))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(inner, 4.5 * k, 4.5 * k)
        p.restore()
        if mark.done:                                   # черта проходит по строке вслед за галочкой
            at, lay = self.document().documentLayout().blockBoundingRect(block).topLeft() - QPointF(0, self.verticalScrollBar().value()), block.layout()
            left = (t if what == "tick" else 1.0) * sum(lay.lineAt(n).naturalTextWidth() for n in range(lay.lineCount()))
            p.setPen(QPen(self.shade(.5), 1.5 * k))
            for n in range(lay.lineCount()):
                line = lay.lineAt(n)
                wide = min(left, line.naturalTextWidth())
                if wide > 0:
                    y = at.y() + line.y() + line.height() * .55
                    p.drawLine(QPointF(at.x() + line.x(), y), QPointF(at.x() + line.x() + wide, y))
                left -= line.naturalTextWidth()

    def draw_fold(self, p, block, mark, what, t):
        k, c = self.k, self.sign(block).center()
        open_ = t if what == "turn" else 0.0 if mark.shut else 1.0
        p.save()
        p.translate(c)
        if what == "new":
            p.setOpacity(t)
            p.scale(.4 + .6 * t, .4 + .6 * t)
        p.rotate(90 * open_)
        art.sign(p, "right1", QRectF(-9 * k, -9 * k, 18 * k, 18 * k), self.ink, 2.8)
        p.restore()
        box, lay = self.place(block), block.layout()
        if not block.text():
            text(p, box, "Список", 14 * k, self.mute, 600, align=LEFT)
        todo = [m for m in map(read, self.kids(block)) if m.kind == "c"]
        if todo and lay.lineCount():
            line = lay.lineAt(lay.lineCount() - 1)
            x = box.left() + max(line.naturalTextWidth(), 0 if block.text() else 52 * k) + 8 * k
            text(p, QRectF(x, box.bottom() - line.height(), 60 * k, line.height()), f"{sum(m.done for m in todo)}/{len(todo)}", 12.5 * k, self.mute, 600, align=LEFT)
            day = self.urgent(block) if mark.shut and self.narrow else None
            if day:
                p.setPen(Qt.NoPen)
                p.setBrush(QColor(LATE) if day < today() else self.accent)
                p.drawEllipse(QPointF(x + 27 * k, box.bottom() - line.height() / 2), 3.4 * k, 3.4 * k)

    def draw_day(self, p, day, box, done):
        now = day <= today() and not done
        p.setPen(Qt.NoPen)
        p.setBrush((QColor(LATE) if day < today() else self.accent) if now else self.shade(.11))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        text(p, box, day_words(day), 12 * self.k, (QColor("#FFFFFF") if day < today() else self.on_accent) if now else self.shade(.5 if done else .9), 600)


class Days(QWidget):
    """Календарь: чёрный, как капсула. Стрелки ходят по дням, Enter ставит, Delete убирает, Esc закрывает."""
    PAD, CELL, ROW = 10, 32, 30

    def __init__(self, pad, day, done):
        super().__init__(pad, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.pad, self.kept, self.done, self.at, self.hot, self.keys = pad, day, done, day or today(), "", False
        self.month = self.at.replace(day=1)
        self.setAccessibleName("Дата")
        self.destroyed.connect(lambda _=None, pad=pad: Days.gone(pad))
        self.fit()

    @staticmethod
    def gone(pad):
        try:
            pad.days = None
        except RuntimeError:
            pass

    def fit(self):
        self.setFixedSize(2 * self.PAD + 7 * self.CELL, round(max(b.bottom() for b in self.cells().values())) + self.PAD)
        self.setAccessibleDescription(f"{self.at.day} {SHORT[self.at.month - 1]} {self.at.year}")
        self.update()

    def open_at(self, box):
        """Сбоку от виджета, если там есть место, иначе под строкой."""
        tile, area = self.pad.window().geometry(), self.pad.screen().availableGeometry()
        row = self.pad.viewport().mapToGlobal(box.topLeft().toPoint()).y()
        x, y = tile.right() + 9, row - 20
        if x + self.width() > area.right():
            x = tile.left() - 8 - self.width()
        if x < area.left():
            x, y = max(area.left(), tile.right() - self.width()), row + round(box.height()) + 8
        self.move(x, max(area.top() + 4, min(y, area.bottom() - 4 - self.height())))
        self.show()
        self.setFocus()

    def cells(self):
        """Всё, что нажимается: ключ и место."""
        top, wide = self.PAD, 7 * self.CELL
        out, x = {}, self.PAD
        for key in (0, 1, 7):
            out["go", key] = QRectF(x, top, (wide - 8) / 3, 30)
            x += (wide - 8) / 3 + 4
        top += 38
        right = self.PAD + wide
        out["turn", 1], out["turn", -1] = QRectF(right - 32, top, 32, 30), QRectF(right - 64, top, 32, 30)
        if self.kept:
            out["off", 0] = QRectF(right - 96, top, 32, 30)
        top, lead = top + 54, self.month.weekday()
        for n in range((self.later(1) - self.month).days):
            out["day", n + 1] = QRectF(self.PAD + (lead + n) % 7 * self.CELL, top + (lead + n) // 7 * self.ROW, self.CELL, self.ROW)
        return out

    def later(self, n):
        """Первое число через n месяцев."""
        year, month = divmod(self.month.year * 12 + self.month.month - 1 + n, 12)
        return datetime.date(max(1, min(9998, year)), month + 1, 1)

    def choose(self, day):
        done = self.done
        self.close()
        done(day)

    def press(self, key):
        what, n = key
        if what == "go":
            self.choose(today() + datetime.timedelta(n))
        elif what == "off":
            self.choose(None)
        elif what == "day":
            self.choose(self.month.replace(day=n))
        else:
            self.month = self.later(n)
            self.at = self.month
            self.fit()

    def look(self, day):
        self.keys, self.at, self.month = True, day, day.replace(day=1)
        self.fit()

    def keyPressEvent(self, event):
        key = event.key()
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1, Qt.Key_Up: -7, Qt.Key_Down: 7}.get(key)
        if step:
            self.look(self.at + datetime.timedelta(step))
        elif key in (Qt.Key_PageUp, Qt.Key_PageDown):
            self.look(self.later(1 if key == Qt.Key_PageDown else -1))
        elif key in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.choose(self.at)
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.choose(None)
        elif key == Qt.Key_Escape:
            self.close()

    def under(self, event):
        return next((k for k, b in self.cells().items() if b.contains(event.position())), "")

    def mouseMoveEvent(self, event):
        hot = self.under(event)
        if hot != self.hot:
            self.hot, self.keys = hot, False
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.setToolTip({"off": "Убрать дату", "turn": "Другой месяц"}.get(hot[0] if hot else "", ""))
            self.update()

    def mouseReleaseEvent(self, event):
        key = self.under(event)
        if key and event.button() == Qt.LeftButton:
            self.press(key)

    def wheelEvent(self, event):
        if event.angleDelta().y():
            self.press(("turn", -1 if event.angleDelta().y() > 0 else 1))

    def paintEvent(self, _):
        p, white = painter(self), QColor("#FFFFFF")
        glow = lambda a: QColor(255, 255, 255, a)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#0B0B0C"))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        text(p, QRectF(self.PAD + 8, self.PAD + 38, 140, 30), f"{MONTH[self.month.month - 1]} {self.month.year}", 13.5, white, 700, align=LEFT)
        for n, name in enumerate(("пн", "вт", "ср", "чт", "пт", "сб", "вс")):
            text(p, QRectF(self.PAD + n * self.CELL, self.PAD + 69, self.CELL, 22), name, 12, "#9B9691", 500)
        for (what, n), box in self.cells().items():
            day = self.month.replace(day=n) if what == "day" else None
            chosen = day is not None and day == self.kept
            fill = white if chosen else glow(44) if self.hot == (what, n) else glow(26) if what == "go" else None
            p.setPen(Qt.NoPen)
            if fill is not None:
                p.setBrush(fill)
                p.drawRoundedRect(box, 12, 12)
            if day is not None:
                if day == today() and not chosen or self.keys and day == self.at:
                    p.setPen(QPen(white if self.keys and day == self.at else glow(140), 1.6))
                    p.setBrush(Qt.NoBrush)
                    p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 11, 11)
                text(p, box, str(n), 13.5, "#0B0B0C" if chosen else "#8B8681" if day < today() else white, 600)
            elif what == "go":
                text(p, box, {0: "Сегодня", 1: "Завтра", 7: "+7 дней"}[n], 13, white, 600)
            else:
                side = QRectF(box.center().x() - 8, box.center().y() - 8, 16, 16)
                art.sign(p, "x" if what == "off" else "right1" if n > 0 else "left1", side, white, 2.4)
