"""Опрос в переписке группы и два окна: «Новый опрос» и «Новая группа»."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import Round, appear, icon, mix, square
from .groups import MOST, OPTIONS

WIDE = 288.0


def measure(item, message):
    from .view import lines
    title = lines(message["title"], face(13, 800), WIDE - 28)
    rows = [lines(row["t"], face(12, 600), WIDE - 104) for row in message["items"]]
    head = title[2] + 36
    item["poll"] = title, rows, head
    return WIDE, head + sum(max(34.0, r[2] + 16) + 4 for r in rows) + 30


def paint(talk, p, item, box):
    message, mid = item["m"], item["m"]["id"]
    title, rows, head = item["poll"]
    votes = message.get("votes", {})
    mine = votes.get(talk.me)
    p.setPen(QColor(T["fg"]))
    for layout, top in title[0]:
        layout.draw(p, QPointF(box.x() + 14, box.y() + 11 + top))
    icon(p, "poll", square(box.x() + 20, box.y() + title[2] + 22, 12), T["mu"], 2.2)
    text(p, QRectF(box.x() + 31, box.y() + title[2] + 14, 180, 16), "Опрос · один ответ", 11, T["mu"], 700,
         align=Qt.AlignLeft | Qt.AlignVCenter)
    y = box.y() + head
    for n, body in enumerate(rows):
        high = max(34.0, body[2] + 16)
        line = QRectF(box.x() + 8, y, box.width() - 16, high)
        count = sum(v == n for v in votes.values())
        share = count / len(votes) if votes else 0.0
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], T["ac"], .10) if line.contains(talk.mouse) else QColor(T["card"]))
        p.drawRoundedRect(line, 11, 11)
        if share:
            p.setBrush(mix(T["card"], T["ac"], .30 if n == mine else .18))
            p.drawRoundedRect(QRectF(line.x(), line.y(), max(22.0, line.width() * share), line.height()), 11, 11)
        dot = square(line.x() + 17, line.center().y(), 16)
        p.setPen(Qt.NoPen if n == mine else QPen(mix(T["card"], T["mu"], .7), 1.6))
        p.setBrush(QColor(T["ac"]) if n == mine else Qt.NoBrush)
        p.drawEllipse(dot)
        if n == mine:
            icon(p, "check", square(dot.center().x(), dot.center().y(), 10), T["on"], 2.8)
        p.setPen(QColor(T["fg"]))
        for layout, top in body[0]:
            layout.draw(p, QPointF(line.x() + 32, line.y() + (high - body[2]) / 2 + top))
        if votes:
            text(p, QRectF(line.right() - 52, line.y(), 44, high), f"{round(share * 100)}%", 11, T["fg"], 800,
                 align=Qt.AlignRight | Qt.AlignVCenter)
        talk.hits.append((line, "vote", mid, str(n)))
        y += high + 4
    total = len(votes)
    text(p, QRectF(box.x() + 14, y, box.width() - 110, 18),
         "Пока никто не голосовал" if not total else f"Проголосовали: {total}", 11, T["mu"], 500,
         align=Qt.AlignLeft | Qt.AlignVCenter)


class Window(QWidget):
    """Общая рамка: затемнение, карточка, заголовок со значком, две кнопки в ряд."""
    WIDTH, glyph, title = 380, "poll", ""

    def __init__(self, parent, ok_words, ok_glyph, send):
        super().__init__(parent)
        self.send, self.note = send, ""
        self.no = Round(self, "x", "Отмена", self.hide, 34, "soft", "fg", "Отмена")
        self.yes = Round(self, ok_glyph, ok_words, self.done, 34, "ac", "on", ok_words)
        self.shut = Round(self, "x", "Закрыть", self.hide, 30)
        self.hide()

    def field(self, placeholder, limit):
        line = QLineEdit(self)
        line.setPlaceholderText(placeholder)
        line.setAccessibleName(placeholder)
        line.setMaxLength(limit)
        line.setFont(face(13, 500))
        line.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; border: 1px solid transparent; border-radius: 12px; "
                           f"color: {T['fg']}; padding: 0 12px; }} QLineEdit:focus {{ border: 1px solid {T['ac']}; }}")
        line.returnPressed.connect(self.done)
        line.show()
        return line

    def open(self):
        self.note = ""
        self.setGeometry(self.parentWidget().rect())
        self.arrange()
        self.show()
        self.raise_()
        appear(self)

    def card(self):
        high = self.high()
        wide = min(self.WIDTH, self.width() - 24)
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def place_buttons(self):
        card = self.card()
        x = card.right() - 18 - self.yes.width()
        self.yes.move(int(x), int(card.bottom() - 50))
        self.no.move(int(x - 8 - self.no.width()), int(card.bottom() - 50))
        self.shut.move(int(card.right()) - 44, int(card.y()) + 14)

    def resizeEvent(self, _):
        self.arrange()

    def mousePressEvent(self, _):
        pass

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.hide()

    def hideEvent(self, _):
        self.parentWidget().field.setFocus(Qt.OtherFocusReason)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 130))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 22, 22)
        icon(p, self.glyph, square(card.x() + 30, card.y() + 29, 18), T["ac"])
        text(p, QRectF(card.x() + 48, card.y() + 18, card.width() - 70, 22), self.title, 15, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if self.note:
            text(p, QRectF(card.x() + 20, card.bottom() - 48, self.no.x() - card.x() - 28, 30), self.note, 11, T["ac"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        self.body(p, card)

    def body(self, p, card):
        pass


class NewPoll(Window):
    title = "Новый опрос"

    def __init__(self, parent, send):
        super().__init__(parent, "Отправить", "up", send)
        self.question, self.rows = None, []

    def present(self):
        for line in [self.question, *self.rows]:
            if line:
                line.deleteLater()
        self.question = self.field("Вопрос", 200)
        self.rows = []
        for _ in range(2):
            self.add_row()
        self.open()
        self.question.setFocus()

    def add_row(self):
        line = self.field(f"Вариант {len(self.rows) + 1}", 100)
        line.textEdited.connect(self.grow)
        self.rows.append(line)

    def grow(self, _):
        """Заполнил последний вариант — появляется следующий."""
        if self.rows[-1].text().strip() and len(self.rows) < OPTIONS:
            self.add_row()
            self.arrange()
            self.update()

    def high(self):
        return 50 + 44 + len(self.rows) * 38 + 66

    def arrange(self):
        if not self.question:
            return
        card = self.card()
        x, wide = int(card.x()) + 20, int(card.width()) - 40
        self.question.setGeometry(x, int(card.y()) + 52, wide, 36)
        for n, line in enumerate(self.rows):
            line.setGeometry(x, int(card.y()) + 96 + n * 38, wide, 32)
        self.place_buttons()

    def done(self):
        options = [line.text() for line in self.rows if line.text().strip()]
        if not self.question.text().strip() or len(options) < 2:
            self.note = "Нужны вопрос и два варианта"
            return self.update()
        if self.send(self.question.text(), options):
            self.hide()


class NewGroup(Window):
    glyph, title = "users", "Новая группа"

    def __init__(self, parent, make):
        super().__init__(parent, "Создать", "check", make)
        self.name, self.people, self.chosen = None, [], set()

    def present(self, people):
        """people: [(id, имя)] — кто сейчас в сети и умеет группы."""
        if self.name:
            self.name.deleteLater()
        self.people, self.chosen = people[:10], set()
        self.name = self.field("Название группы", 40)
        self.open()
        self.name.setFocus()

    def high(self):
        return 52 + 46 + max(1, len(self.people)) * 38 + 66

    def row(self, n):
        card = self.card()
        return QRectF(card.x() + 20, card.y() + 98 + n * 38, card.width() - 40, 34)

    def arrange(self):
        if not self.name:
            return
        card = self.card()
        self.name.setGeometry(int(card.x()) + 20, int(card.y()) + 52, int(card.width()) - 40, 36)
        self.place_buttons()

    def mousePressEvent(self, event):
        for n, (pid, _) in enumerate(self.people):
            if self.row(n).contains(event.position()):
                if pid in self.chosen:
                    self.chosen.discard(pid)
                elif len(self.chosen) < MOST - 1:
                    self.chosen.add(pid)
                self.note = ""
                self.update()

    def body(self, p, card):
        if not self.people:
            text(p, self.row(0), "Рядом никого с новой LOVI", 12, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        for n, (pid, name) in enumerate(self.people):
            box, on = self.row(n), pid in self.chosen
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .12) if on else QColor(T["soft"]))
            p.drawRoundedRect(box, 11, 11)
            icon(p, "user", square(box.x() + 20, box.center().y(), 15), T["fg"])
            text(p, QRectF(box.x() + 36, box.y(), box.width() - 72, box.height()), name, 13, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            mark = square(box.right() - 18, box.center().y(), 18)
            p.setPen(Qt.NoPen if on else QPen(mix(T["card"], T["mu"], .7), 1.6))
            p.setBrush(QColor(T["ac"]) if on else Qt.NoBrush)
            p.drawEllipse(mark)
            if on:
                icon(p, "check", square(mark.center().x(), mark.center().y(), 11), T["on"], 2.8)

    def done(self):
        if not self.chosen:
            self.note = "Отметь, кого добавить"
            return self.update()
        self.hide()
        self.send(self.name.text(), [pid for pid, _ in self.people if pid in self.chosen])
