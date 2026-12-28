"""Раздел «Сокращения»: слева список, справа одно сокращение и как оно будет выглядеть."""
from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFrame, QLabel, QLineEdit, QPlainTextEdit, QWidget

from ..prefs.kit import glass_switch
from ..llm.edges import Edges
from ..studio import face, text
from ..voiceparts import cool
from ..widgets import Knobs, T
from .. import haze
from . import art, short, steps as nodes, system
from .board import blend
from .hud import tinted
from .panel import LEFT, Flat, scroller

WIDE = 380
PARTS = (("Дата", "{дата}"), ("Время", "{время}"), ("Из буфера", "{буфер}"), ("Спросить меня", "{ответ}"), ("Курсор сюда", "{курсор}"))


class Rows(QWidget):
    """Список: сокращение плашкой, рядом начало текста, тумблер. Ниже заготовки."""
    chosen, flipped = Signal(str), Signal(str)
    idea = Signal(int)

    def __init__(self, service):
        super().__init__()
        self.service, self.now, self.over, self.rows = service, None, None, []
        self.knobs = Knobs(self)
        self.setMouseTracking(True)
        service.changed.connect(self.refresh)
        self.refresh()

    def refresh(self):
        self.rows, y = [], 0
        for one in self.service.short:
            self.rows.append(("mine", one["id"], y, 62, one))
            y += 68
        have = {one["key"].lower() for one in self.service.short}
        fresh = [(n, i) for n, i in enumerate(short.IDEAS) if i[0] not in have]
        if fresh:
            self.rows.append(("head", "", y + (6 if y else 0), 28, "Заготовки"))
            y += 40 if y else 34
            for n, idea in fresh:
                self.rows.append(("idea", n, y, 50, idea))
                y += 54
        self.setFixedHeight(y + 8)
        self.update()

    def box(self, y, high):
        return QRectF(0, y, self.width() - 10, high)

    def hit(self, at):
        return next(((kind, key, at.x() > self.width() - 72) for kind, key, y, high, _ in self.rows if kind != "head" and self.box(y, high).contains(at)), None)

    def mouseMoveEvent(self, event):
        found = self.hit(event.position())
        self.setCursor(Qt.PointingHandCursor if found else Qt.ArrowCursor)
        if (found and found[:2]) != self.over:
            self.over = found and found[:2]
            self.update()

    def leaveEvent(self, _):
        self.over = None
        self.update()

    def mouseReleaseEvent(self, event):
        found = self.hit(event.position())
        if found:
            kind, key, edge = found
            self.idea.emit(key) if kind == "idea" else (self.flipped if edge else self.chosen).emit(key)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        for kind, key, y, high, data in self.rows:
            box, lit = self.box(y, high), self.over == (kind, key)
            if kind == "head":
                text(p, box.adjusted(6, 0, 0, 0), data, 11, T["mu"], 700, align=LEFT)
                continue
            mine = kind == "mine"
            p.setPen(QPen(tinted(T["ac"], .6), 1.6) if mine and self.now == key else Qt.NoPen)
            p.setBrush(blend(T["card"], T["fg"], .05 if lit else 0))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 18, 18)
            word, line, note = (data["key"], data["text"], data["note"]) if mine else data
            on = not mine or data["on"]
            wide = min(150.0, QFontMetricsF(face(13, 700)).horizontalAdvance(word or "=…") + 24)
            chip = QRectF(box.left() + 12, box.center().y() - 15, wide, 30)
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(T["ac"], .16) if on and mine else cool())
            p.drawRoundedRect(chip, 10, 10)
            text(p, chip, word or "=…", 13, T["ac"] if on and mine else T["mu"], 700)
            left, room = chip.right() + 12, box.right() - chip.right() - (72 if mine else 52)
            first = " ".join(line.split()) or "Текста пока нет"
            if note:
                text(p, QRectF(left, box.center().y() - 19, room, 19), note, 13, T["fg"] if on else T["mu"], 700, align=LEFT, elide=True)
                text(p, QRectF(left, box.center().y(), room, 17), first, 11, T["mu"], 500, align=LEFT, elide=True)
            else:
                text(p, QRectF(left, box.top(), room, box.height()), first, 13, T["fg"] if on else T["mu"], 600, align=LEFT, elide=True)
            if mine:
                glass_switch(p, QRectF(box.right() - 50, box.center().y() - 11, 38, 22), self.knobs.at(key, data["on"]))
            else:
                art.sign(p, "plus", QRectF(box.right() - 32, box.center().y() - 9, 18, 18), T["ac"] if lit else T["mu"])


class Chip(QAbstractButton):
    """Вставка в текст одним нажатием."""

    def __init__(self, words, mark, slot):
        super().__init__()
        self.mark = mark
        self.setText(words)
        self.setAccessibleName(words)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setFixedSize(round(QFontMetricsF(face(12, 600)).horizontalAdvance(words)) + 40, 30)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(blend(cool(), T["ac"], .22 if self.underMouse() else 0))
        p.drawRoundedRect(QRectF(self.rect()), 15, 15)
        art.sign(p, self.mark, QRectF(10, 7, 16, 16), T["fg"], 2)
        text(p, QRectF(30, 0, self.width() - 38, self.height()), self.text(), 12, T["fg"], 600, align=LEFT)


class Shorts(QWidget):
    def __init__(self, service, parent):
        super().__init__(parent)
        self.service, self.one, self.filling = service, None, False
        self.rows = Rows(service)
        self.list = scroller(self.rows, self)
        self.list.viewport().setGraphicsEffect(Edges(self.list, 54))
        self.new = Flat("Новое сокращение", "plus", slot=self.fresh, high=42)
        self.key, self.note, self.body = QLineEdit(), QLineEdit(), QPlainTextEdit()
        self.key.setPlaceholderText("=адрес")
        self.note.setPlaceholderText("Например: полный адрес")
        self.body.setPlaceholderText("Во что развернуть. Можно в несколько строк")
        self.key.setMaxLength(24)
        self.note.setMaxLength(60)
        self.body.setFrameShape(QFrame.NoFrame)
        self.chips = [Chip(name, mark, lambda part=part: self.insert(part)) for (name, part), mark in zip(PARTS, ("day", "clock", "paste", "ask", "caret"))]
        self.drop = Flat("Удалить", "bin", slot=self.remove)
        self.why = QLabel()
        self.why.setWordWrap(True)
        self.edit = [self.key, self.note, self.body, *self.chips, self.drop, self.why]
        for item in (self.new, *self.edit):
            item.setParent(self)
        self.later = QTimer(self)
        self.later.setSingleShot(True)
        self.later.setInterval(350)
        self.later.timeout.connect(self.keep)
        self.key.textEdited.connect(self.typed)
        self.note.textEdited.connect(self.typed)
        self.body.textChanged.connect(self.typed)
        self.rows.chosen.connect(self.open)
        self.rows.flipped.connect(self.flip)
        self.rows.idea.connect(self.adopt)
        service.changed.connect(self.sync)
        self.dress()
        self.open(service.short[0]["id"] if service.short else None)

    def dress(self):
        style = f"background: {cool().name()}; color: {T['fg']}; border: 0; border-radius: 14px; "
        for item in (self.key, self.note):
            item.setStyleSheet(style + "padding: 0 14px; font-size: 14px;")
        self.body.setStyleSheet(style + "padding: 10px 10px; font-size: 14px;")
        self.why.setStyleSheet(f"background: transparent; color: {T['mu']}; font-size: 12px;")

    # --- места ---
    def half(self):
        return QRectF(WIDE + 14, 0, self.width() - WIDE - 14, self.height())

    def resizeEvent(self, _):
        self.new.move(0, 0)
        self.list.setGeometry(0, 54, WIDE, self.height() - 54)
        box = self.half().toRect().adjusted(24, 20, -24, -20)
        key = 210
        self.key.setGeometry(box.left(), box.top() + 22, key, 44)
        self.note.setGeometry(box.left() + key + 12, box.top() + 22, box.width() - key - 12, 44)
        tall = max(90, round((box.height() - 250) * .55))
        self.body.setGeometry(box.left(), box.top() + 100, box.width(), tall)
        x, y = box.left(), box.top() + 110 + tall
        for chip in self.chips:
            if x + chip.width() > box.right() and x > box.left():
                x, y = box.left(), y + 36
            chip.move(x, y)
            x += chip.width() + 8
        self.seen = QRectF(box.left(), y + 66, box.width(), max(40, box.bottom() - 52 - y - 66))
        self.drop.move(box.left(), box.bottom() - self.drop.height() + 1)
        self.why.setGeometry(box.left() + self.drop.width() + 14, box.bottom() - 37, box.width() - self.drop.width() - 14, 38)

    # --- дела ---
    def open(self, name):
        self.later.stop()
        self.one = next((o for o in self.service.short if o["id"] == name), None)
        self.rows.now = name
        self.rows.update()
        self.fill()

    def fill(self):
        self.filling = True
        one = self.one
        for item in self.edit:
            item.setVisible(one is not None)
        if one:
            self.key.setText(one["key"])
            self.note.setText(one["note"])
            self.body.setPlainText(one["text"])
        self.filling = False
        self.tell()

    def sync(self):
        """Набор поменялся не отсюда (например, приехал с другого компьютера)."""
        if self.one is None or self.later.isActive():
            return
        now = next((o for o in self.service.short if o["id"] == self.one["id"]), None)
        if now != self.one:
            self.one = now
            self.fill()

    def fresh(self):
        self.open(self.service.put_short({"key": "=", "text": "", "note": ""})["id"])
        self.key.setFocus()
        self.key.setCursorPosition(1)

    def adopt(self, n):
        key, line, note = short.IDEAS[n]
        self.open(self.service.put_short({"key": key, "text": line, "note": note})["id"])
        self.body.setFocus()

    def flip(self, name):
        one = next(o for o in self.service.short if o["id"] == name)
        self.service.put_short({**one, "on": not one["on"]})
        self.open(name)

    def remove(self):
        self.later.stop()
        gone, self.one = self.one["id"], None
        box = next((self.rows.box(y, high) for kind, key, y, high, _ in self.rows.rows if kind == "mine" and key == gone), None)
        act = lambda: (self.service.drop_short(gone), self.open(self.service.short[0]["id"] if self.service.short else None))
        act() if box is None else haze.remove(self.rows, box, act)

    def insert(self, part):
        self.body.insertPlainText(part)
        self.body.setFocus()

    def typed(self, *_):
        if not self.filling and self.one:
            self.later.start()
            self.tell()

    def drawn(self):
        return short.tidy({**self.one, "key": self.key.text(), "text": self.body.toPlainText(), "note": self.note.text()})

    def keep(self):
        if self.one:
            self.one = self.service.put_short(self.drawn())

    def tell(self):
        if self.one:
            now = self.drawn()
            why = short.why_not(now, self.service.short)
            self.why.setText(why or ("Развернётся сразу, как допишешь. Раскладка не важна" if short.signed(now["key"]) else "Развернётся после пробела. Со знаком в начале, например «=», сработает сразу"))
            self.why.setStyleSheet(f"background: transparent; color: {T['bad'] if why and now['text'] else T['mu']}; font-size: 12px;")
        self.update()

    def preview(self):
        class Now:
            files, text, answer = [], "", "Мадина"
            clipboard = staticmethod(lambda: "то, что скопировано")
        return nodes.fill(self.body.toPlainText(), Now).replace("{курсор}", "│")

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        box = self.half()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 26, 26)
        if self.one is None:
            from ..voiceparts import nothing
            return nothing(p, box, "art:short", "Пиши коротко, получай целиком", "«=адрес» в любой программе превратится в полный адрес", "Возьми заготовку слева или создай своё")
        left, top = box.left() + 24, box.top() + 20
        text(p, QRectF(left, top, 200, 16), "Сокращение", 11, T["mu"], 600, align=LEFT)
        text(p, QRectF(left + 222, top, 200, 16), "Что это", 11, T["mu"], 600, align=LEFT)
        text(p, QRectF(left, top + 78, 300, 16), "Полный текст", 11, T["mu"], 600, align=LEFT)
        seen = self.seen
        text(p, QRectF(left, seen.top() - 24, 300, 16), "Так будет в программе", 11, T["mu"], 600, align=LEFT)
        p.setPen(QPen(QColor(T["line"]), 1.3))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(seen, 16, 16)
        p.setClipRect(seen.adjusted(4, 4, -4, -6))
        p.setFont(face(14, 500))
        p.setPen(QColor(T["fg"]))
        p.drawText(seen.adjusted(16, 11, -16, -8), Qt.AlignLeft | Qt.AlignTop | Qt.TextWordWrap, self.preview())
