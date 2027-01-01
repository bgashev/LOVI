"""Настройки «Рядом»: небольшое окно с вкладками поверх переписки."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from .draw import Round, icon, square

MARKS = ("bell", "lock", "sticker", "tune")      # значки вкладок
TABS = (
    ("Уведомления", (("notify", "bell", "Уведомления", "Всплывают, когда переписка не на экране"),
                     ("preview", "eye", "Текст в уведомлении", "Иначе только «Новое сообщение»"),
                     ("sound", "speak", "Звук тук-тука", "Когда тебя зовут"))),
    ("Приватность", (("receipts", "checks", "Отчёты о прочтении", "Цветные галочки у собеседника"),
                     ("typing", "dots", "Показывать «печатает…»", "Собеседник видит, что ты пишешь"),
                     ("autofile", "clip", "Файлы сами от проверенных", "Иначе скачиваются по нажатию"),
                     ("!wipe", "trash", "Вся переписка у себя", "Стереть|Точно стереть?"))),
    ("Стикеры", (("peel", "sticker", "Анимация наклеивания", "Новый стикер «приклеивается»"),
                 ("suggest", "bolt", "Подсказки по эмодзи", "Ввёл эмодзи — видишь стикеры"),
                 ("!recent", "timer", "Недавние стикеры", "Очистить"))),
    ("Разное", (("!folder", "folder", "Принятые файлы", "Открыть папку"),
                ("!ips", "wifi", "Адреса, вписанные по IP", "Забыть"))),
)
WIDE, HIGH, ROW = 500, 400, 52


def on(settings, key):
    return bool((settings.get("chat_prefs") or {}).get(key, True))


class Switch(QWidget):
    def __init__(self, parent, name, value, changed):
        super().__init__(parent)
        self.value, self.changed = value, changed
        self.setFixedSize(40, 24)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.TabFocus)

    def flip(self):
        self.value = not self.value
        self.update()
        self.changed(self.value)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.flip()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.flip()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["fg"]), 1.4) if self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["ac" if self.value else "line"]))
        p.drawRoundedRect(QRectF(1, 1, 38, 22), 11, 11)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(19 if self.value else 3, 3, 18, 18))


class Prefs(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.tab, self.made, self.sure = page, 0, [], False
        self.name = QLineEdit(self)
        self.name.setAccessibleName("Имя в сети")
        self.name.setMaxLength(40)
        self.name.editingFinished.connect(lambda: page.rename(self.name.text()))
        self.hide()

    def present(self):
        self.setGeometry(self.page.rect())
        self.build(0)
        self.show()
        self.raise_()
        self.setFocus()

    def close_(self):
        if self.tab == 3 and self.name.isVisible():
            self.page.rename(self.name.text())
        self.hide()
        self.page.reload()

    def card(self):
        return QRectF((self.width() - WIDE) / 2, (self.height() - HIGH) / 2, WIDE, HIGH)

    def pill(self, words, slot, main, glyph="", height=30):
        button = Round(self, glyph, words, slot, height, "ac" if main else "soft", "on" if main else "fg", words)
        self.made.append(button)
        button.show()
        return button

    def build(self, tab):
        for old in self.made:
            old.hide()
            old.deleteLater()
        self.made, self.tab, self.sure = [], tab, False
        card = self.card()
        tabs = [self.pill(title, lambda n=n: self.build(n), n == tab, MARKS[n]) for n, (title, _) in enumerate(TABS)]
        x = card.center().x() - (sum(b.width() for b in tabs) + 6 * (len(tabs) - 1)) / 2
        for button in tabs:
            button.move(int(x), int(card.y()) + 52)
            x += button.width() + 6
        self.name.setVisible(tab == 3)
        y = self.first()
        for key, mark, title, extra in TABS[tab][1]:
            right, middle = int(card.right()) - 24, int(y + ROW / 2)
            if key.startswith("!"):
                if key != "!ips" or self.page.box.host.settings.get("chat_ips"):
                    glyph = {"!folder": "folder", "!ips": "x", "!recent": "x", "!wipe": "trash"}[key]
                    button = self.pill(extra.split("|")[0], lambda key=key: self.act(key), False, glyph)
                    button.setProperty("key", key)
                    button.move(right - button.width(), middle - 15)
            else:
                switch = Switch(self, title, on(self.page.box.host.settings, key),
                                lambda value, key=key: self.page.set_pref(key, value))
                switch.move(right - 40, middle - 12)
                switch.show()
                self.made.append(switch)
            y += ROW
        if tab == 3:
            self.name.setFont(face(13, 600))
            self.name.setStyleSheet(f"QLineEdit {{ background: {T['soft']}; border: 1px solid transparent; border-radius: 17px; "
                                    f"color: {T['fg']}; padding: 0 14px; }} QLineEdit:focus {{ border: 1px solid {T['line']}; }}")
            self.name.setText(self.page.engine.name)
            self.name.setGeometry(int(card.right()) - 24 - 200, int(y) + 9, 200, 34)
        done = self.pill("Готово", self.close_, True, "check", 34)
        done.move(int(card.center().x() - done.width() / 2), int(card.bottom()) - 50)
        self.update()

    def first(self):
        return self.card().y() + 96

    def act(self, key):
        button = next(b for b in self.made if b.property("key") == key)
        if key == "!wipe" and not self.sure:                 # стирание — только со второго нажатия
            self.sure = True
            right, y = button.x() + button.width(), button.y()
            button.hide()
            fresh = self.pill("Точно стереть?", lambda: self.act(key), True, "trash")
            fresh.setProperty("key", key)
            button.setProperty("key", "")
            return fresh.move(right - fresh.width(), y)
        self.page.tidy(key[1:])
        if key != "!folder":
            button = next(b for b in self.made if b.property("key") == key)
            button.hide()

    def resizeEvent(self, _):
        if self.isVisible():
            self.build(self.tab)

    def mousePressEvent(self, event):
        if not self.card().contains(event.position()):       # щелчок мимо — закрыть
            self.close_()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_()

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 160))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 26, 26)
        text(p, QRectF(card.x(), card.y() + 18, card.width(), 24), "Настройки «Рядом»", 16, T["fg"], 800)
        y = self.first()
        for key, mark, title, extra in TABS[self.tab][1]:
            self.badge(p, card, y, mark)
            hint = "" if key.startswith("!") else extra
            if key == "!ips" and not self.page.box.host.settings.get("chat_ips"):
                hint = "Пока ни одного"
            text(p, QRectF(card.x() + 68, y + (8 if hint else 17), 280, 18), title, 13, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
            if hint:
                text(p, QRectF(card.x() + 68, y + 27, 300, 16), hint, 11, T["mu"], 500, align=Qt.AlignLeft | Qt.AlignVCenter)
            y += ROW
        if self.tab == 3:
            self.badge(p, card, y, "user")
            text(p, QRectF(card.x() + 68, y + 17, 160, 18), "Имя в сети", 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)

    def badge(self, p, card, y, mark):
        """Значок строки в мягком квадрате."""
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(card.x() + 24, y + 10, 32, 32), 11, 11)
        icon(p, mark, square(card.x() + 40, y + 26, 17), T["ac"])
