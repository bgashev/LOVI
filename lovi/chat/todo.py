"""Чек-лист в переписке: составить, отправить и отмечать вдвоём."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication, QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from . import marks
from .marks import NIGHT as N
from .draw import Round, appear, icon, mix, square

WIDE, MOST, LETTERS = 286.0, 30, 200


# --- пузырь в переписке ----------------------------------------------------
def measure(item, message):
    from .view import lines
    title = lines(message["title"], face(13, 800), WIDE - 66)
    rows = [lines(row["t"], face(12, 600), WIDE - 60) for row in message["items"]]
    head = max(46.0, title[2] + 30)
    item["todo"] = title, rows, head
    return WIDE, head + 14 + sum(max(28.0, r[2] + 12) for r in rows) + 24


def paint(talk, p, item, box):
    message, mid = item["m"], item["m"]["id"]
    title, rows, head = item["todo"]
    done, total = sum(row["done"] for row in message["items"]), len(message["items"])
    full = done == total
    tone = QColor(T["ok"] if full else T["ac"])
    badge = QRectF(box.x() + 12, box.y() + 12, 32, 32)
    p.setPen(Qt.NoPen)
    p.setBrush(mix(T["card"], tone.name(), .18))
    p.drawRoundedRect(badge, 6, 6)
    icon(p, "check" if full else "list", square(badge.center().x(), badge.center().y(), 17), tone.name(), 2.2)
    p.setPen(QColor(T["fg"]))
    for layout, top in title[0]:
        layout.draw(p, QPointF(box.x() + 52, box.y() + 11 + top))
    text(p, QRectF(box.x() + 52, box.y() + 11 + title[2], 180, 15),
         "Всё готово 🎉" if full else f"Готово {done} из {total}", 11, T["ok"] if full else T["mu"], 700,
         align=Qt.AlignLeft | Qt.AlignVCenter)
    track = QRectF(box.x() + 12, box.y() + head + 4, box.width() - 24, 5)
    p.setPen(Qt.NoPen)
    p.setBrush(mix(T["card"], T["mu"], .22))
    p.drawRoundedRect(track, 2.5, 2.5)
    if done:
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(track.x(), track.y(), max(5.0, track.width() * done / total), 5), 2.5, 2.5)
    y = box.y() + head + 14
    for n, (row, body) in enumerate(zip(message["items"], rows)):
        high = max(28.0, body[2] + 12)
        line = QRectF(box.x() + 6, y, box.width() - 12, high)
        if line.contains(talk.mouse):
            p.setPen(Qt.NoPen)
            p.setBrush(mix(T["card"], T["ac"], .10))
            p.drawRoundedRect(line, 4, 4)
        tick = QRectF(box.x() + 13, y + high / 2 - 9, 18, 18)
        size = talk.pop((mid, n), row["done"])
        tick = square(tick.center().x(), tick.center().y(), 18 * size)
        if row["done"]:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ok"]))
            p.drawRoundedRect(tick, 4, 4)
            icon(p, "check", square(tick.center().x(), tick.center().y(), 13), "#FFFFFF", 3)
        else:
            p.setPen(QPen(mix(T["card"], T["mu"], .75), 1.6))
            p.setBrush(QColor(T["card"]))
            p.drawRoundedRect(tick, 4, 4)
        top = y + (high - body[2]) / 2
        p.setPen(QColor(T["mu"] if row["done"] else T["fg"]))
        for layout, at in body[0]:
            layout.draw(p, QPointF(box.x() + 40, top + at))
        if row["done"]:
            p.setPen(QPen(QColor(T["mu"]), 1.3))
            for layout, at in body[0]:
                for i in range(layout.lineCount()):
                    run = layout.lineAt(i)
                    mid_y = top + at + run.y() + run.height() * .55
                    p.drawLine(QPointF(box.x() + 40, mid_y), QPointF(box.x() + 40 + run.naturalTextWidth(), mid_y))
        talk.hits.append((line, "tick", mid, str(n)))
        y += high


# --- окно составления ------------------------------------------------------
class Maker(QWidget):
    def showEvent(self, event):
        appear(self)
        super().showEvent(event)

    def hideEvent(self, event):
        super().hideEvent(event)
        self.page.field.setFocus()              # иначе фокус уезжает на случайную кнопку и она обводится

    def __init__(self, page):
        super().__init__(page)
        self.page, self.rows, self.scroll = page, [], 0
        self.title = self.edit("Название: «Правки по баннеру»", 80)
        self.shut = Round(self, "x", "Закрыть", self.close_, 32, marks.RAISE, marks.INK)
        self.more = Round(self, "plus", "Добавить пункт", lambda: self.add(""), 30, marks.RAISE, marks.INK, "Пункт")
        self.send_btn = Round(self, "up", "Отправить чек-лист", self.send, 38, "ac", "on", "Отправить")
        self.crosses = []
        for button in (self.shut, self.more, self.send_btn):
            button.corner = 6
        self.hide()

    def edit(self, hint, most):
        field = QLineEdit(self)
        field.setPlaceholderText(hint)
        field.setAccessibleName(hint)
        field.setMaxLength(most)
        field.installEventFilter(self)
        field.setStyleSheet(marks.FIELD)
        field.textChanged.connect(lambda _: self.refresh())
        return field

    def present(self):
        if not self.rows:
            for _ in range(3):
                self.add("", False)
        self.fill()
        self.show()
        self.raise_()
        self.arrange()
        self.title.setFocus()

    def close_(self):                      # набранное остаётся: вернёшься и допишешь
        self.hide()

    def add(self, words, focus=True, after=None):
        if len(self.rows) >= MOST:
            return None
        field = self.edit("Что сделать?", LETTERS)
        field.setText(words)
        field.setCursorPosition(0)                  # длинный пункт видно с начала
        cross = Round(self, "x", "Убрать пункт", lambda: self.drop(field), 24, marks.PANEL, marks.DIM)
        cross.corner = 4
        at = len(self.rows) if after is None else after + 1
        self.rows.insert(at, field)
        self.crosses.insert(at, cross)
        field.show()
        cross.show()
        self.arrange()
        if focus:
            field.setFocus()
            self.reach(at)
        return field

    def drop(self, field):
        n = self.rows.index(field)
        if len(self.rows) == 1:
            return field.clear()
        self.rows.pop(n).deleteLater()
        self.crosses.pop(n).deleteLater()
        self.arrange()
        self.rows[max(0, n - 1)].setFocus()

    def items(self):
        return [field.text().strip() for field in self.rows if field.text().strip()]

    def send(self):
        peer = self.page.peer()
        if not self.items():
            return
        if not peer or not peer.online:
            return self.page.say("Отправить можно, когда он в сети")
        if self.page.engine.send_list(peer.id, self.title.text().strip() or "Чек-лист", self.items()):
            for field, cross in zip(self.rows, self.crosses):
                field.deleteLater()
                cross.deleteLater()
            self.rows, self.crosses, self.scroll = [], [], 0
            self.title.clear()
            self.page.set_veil(False)
            self.hide()
        self.page.reload()

    # --- геометрия ---
    def fill(self):
        self.setGeometry(self.page.rect().adjusted(8, 48, -8, -8))

    def card(self):
        high = min(self.height() - 20, 226 + len(self.rows) * 42)
        return QRectF((self.width() - 460) / 2, (self.height() - high) / 2, 460, high)

    def area(self):
        card = self.card()
        return QRectF(card.x(), card.y() + 112, card.width(), card.height() - 206)

    def reach(self, n):
        area = self.area()
        top = n * 42
        self.scroll = max(min(self.scroll, top), int(top + 42 - area.height()), 0)
        self.arrange()

    def arrange(self):
        card, area = self.card(), self.area()
        self.scroll = max(0, min(self.scroll, int(len(self.rows) * 42 - area.height())))
        self.shut.move(int(card.right() - 44), int(card.y() + 14))
        self.title.setGeometry(int(card.x() + 20), int(card.y() + 60), int(card.width() - 40), 40)
        for n, (field, cross) in enumerate(zip(self.rows, self.crosses)):
            y = int(area.y() + n * 42 - self.scroll)
            seen = y >= area.y() - 4 and y + 36 <= area.bottom() + 4
            field.setGeometry(int(card.x() + 52), y, int(card.width() - 104), 36)
            cross.move(int(card.right() - 44), y + 6)
            field.setVisible(seen)
            cross.setVisible(seen)
        y = int(card.bottom() - 58)
        self.more.move(int(card.x() + 20), y + 4)
        self.send_btn.move(int(card.right() - 20 - self.send_btn.width()), y)
        self.update()

    def refresh(self):
        self.send_btn.setEnabled(bool(self.items()))
        self.update()

    def resizeEvent(self, _):
        self.arrange()

    def wheelEvent(self, event):
        self.scroll -= event.angleDelta().y() // 2
        self.arrange()

    # --- клавиши ---
    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_()

    def eventFilter(self, field, event):
        if event.type() == event.Type.FocusOut:
            field.setCursorPosition(0)
        if event.type() == event.Type.KeyPress:
            key = event.key()
            if key == Qt.Key_Escape:
                self.close_()
                return True
            if key in (Qt.Key_Return, Qt.Key_Enter):
                if event.modifiers() & Qt.ControlModifier:
                    self.send()
                elif field is self.title:
                    self.rows[0].setFocus()
                else:
                    n = self.rows.index(field)
                    if n + 1 < len(self.rows) and not self.rows[n + 1].text():
                        self.rows[n + 1].setFocus()
                        self.reach(n + 1)
                    else:
                        self.add("", True, n)
                return True
            if key == Qt.Key_Backspace and field is not self.title and not field.text() and len(self.rows) > 1:
                self.drop(field)
                return True
            if field is not self.title and key == Qt.Key_V and event.modifiers() & Qt.ControlModifier:
                found = [x.strip(" -•\t") for x in QApplication.clipboard().text().splitlines() if x.strip()]
                if len(found) > 1:                    # вставили список: раскладываем по пунктам
                    n = self.rows.index(field)
                    if not field.text():
                        field.setText(found.pop(0))
                    for words in found:
                        if self.add(words[:LETTERS], True, n) is None:
                            break
                        n += 1
                    return True
        return super().eventFilter(field, event)

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(8, 6, 5, 185))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        card, area = self.card(), self.area()
        p.setBrush(QColor(0, 0, 0, 70))
        p.drawRoundedRect(card.translated(0, 10), 10, 10)
        p.setBrush(QColor(N["card"]))
        p.drawRoundedRect(card, 10, 10)
        badge = QRectF(card.x() + 20, card.y() + 14, 34, 34)
        p.setBrush(mix(N["card"], N["ac"], .16))
        p.drawRoundedRect(badge, 6, 6)
        icon(p, "list", square(badge.center().x(), badge.center().y(), 19), N["ac"], 2.2)
        text(p, QRectF(card.x() + 64, card.y() + 20, 300, 22), "Чек-лист", 16, N["fg"], 900,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        for n in range(len(self.rows)):
            y = area.y() + n * 42 - self.scroll
            if self.rows[n].isVisibleTo(self):
                p.setPen(QPen(mix(N["card"], N["mu"], .6), 1.6))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(QRectF(card.x() + 24, y + 9, 18, 18), 4, 4)
        text(p, QRectF(card.x(), card.bottom() - 86, card.width(), 16),
             "Enter — новый пункт · Ctrl+Enter — отправить · можно вставить список целиком", 10, N["mu"], 600)
