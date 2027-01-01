"""Окошко «Загрузить переписку» и вопрос «Отдать переписку?»."""
import threading
import time

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QWidget

from ..studio import text
from ..toolparts import painter
from ..widgets import T, animate
from .draw import Round, icon, square

WHAT = (("light", "doc", "Только лёгкое", "Текст, стикеры, чек-листы"),
        ("media", "photo", "С фото и голосовыми", "Всё лёгкое, снимки и записи"),
        ("all", "folder", "Всё целиком", "Вместе с файлами"))
WHEN = (("day", "Сегодня"), ("week", "Неделя"), ("month", "Месяц"), ("all", "Всё время"))


def since(key, now=None):
    now = now or time.time()
    if key == "day":
        day = time.localtime(now)
        return now - (day.tm_hour * 3600 + day.tm_min * 60 + day.tm_sec)
    return {"week": now - 7 * 86400, "month": now - 31 * 86400, "all": 0}[key]


def human(size):
    for unit in ("Б", "КБ", "МБ"):
        if size < 1024:
            return f"{size:.0f} {unit}"
        size /= 1024
    return f"{size:.1f} ГБ"


class Loader(QWidget):
    sized = Signal(int, object)          # номер запроса, объёмы

    def __init__(self, page):
        super().__init__(page)
        self.page, self.pid, self.mode = page, None, ""
        self.what, self.when = "light", "week"
        self.sizes, self.asked, self.info = None, 0, {}
        self.alpha, self.buttons, self.fade = 1.0, {}, None
        self.sized.connect(self._sized)
        self.hide()

    @property
    def engine(self):
        return self.page.engine

    def _open(self, mode, pid):
        for button in self.buttons.values():
            button.deleteLater()
        self.mode, self.pid, self.buttons = mode, pid, {}
        if mode == "choose":
            for key, words in WHEN:
                self.buttons[key] = Round(self, "", words, lambda key=key: self.pick_when(key), 30, label=words)
            self.buttons["go"] = Round(self, "down", "Загрузить", self.load, 34, "ac", "on", "Загрузить")
            self.buttons["no"] = Round(self, "x", "Отмена", self.close_, 34, "soft", "fg", "Отмена")
        else:
            self.buttons["go"] = Round(self, "up", "Отдать", self.give, 34, "ac", "on", "Отдать")
            self.buttons["no"] = Round(self, "x", "Не отдавать", self.refuse, 34, "soft", "fg", "Не отдавать")
        for button in self.buttons.values():
            button.show()
        self.setGeometry(self.page.rect())
        self.arrange()
        self.show()
        self.raise_()
        self.fade = animate(self, 0.0, 1.0, 180, self._alpha)

    def _alpha(self, value):
        self.alpha = value
        for button in self.buttons.values():
            button.alpha = value
            button.update()
        self.update()

    def choose(self, pid):
        self._open("choose", pid)
        self.pick_when(self.when)

    def consent(self, pid, info):
        self.info = info
        self._open("give", pid)

    def pick_when(self, key):
        self.when, self.sizes = key, None
        for other, _words in WHEN:
            button = self.buttons[other]
            button.fill, button.ink = ("ac", "on") if other == key else ("soft", "fg")
            button.update()
        self.asked += 1
        number, pid, start = self.asked, self.pid, since(key)

        def work():
            found = self.engine.ask_sizes(pid, start)
            try:
                self.sized.emit(number, found)
            except RuntimeError:             # окно уже закрыли вместе с программой
                pass
        threading.Thread(target=work, daemon=True).start()
        self.update()

    def _sized(self, number, found):
        if number == self.asked:
            self.sizes = found if found is not None else {}
            self.update()

    def load(self):
        ok = self.engine.ask_history(self.pid, since(self.when), self.what)
        self.close_()
        self.page.say("Жду разрешения на его компьютере" if ok else "Он не в сети")

    def give(self):
        self.engine.give_history(self.pid)
        self.close_()
        self.page.say("Отдаю переписку")

    def refuse(self):
        self.engine.refuse_history(self.pid)
        self.close_()

    def close_(self):
        self.hide()

    def card(self):
        wide = min(390, self.width() - 24)
        high = 360 if self.mode == "choose" else 196
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def row(self, i):
        card = self.card()
        return QRectF(card.x() + 16, card.y() + 58 + i * 58, card.width() - 32, 52)

    def arrange(self):
        card = self.card()
        if self.mode == "choose":
            pills = [self.buttons[key] for key, _ in WHEN]
            wide = sum(b.width() for b in pills) + 6 * (len(pills) - 1)
            x = card.center().x() - wide / 2
            for button in pills:
                button.move(int(x), int(card.y() + 244))
                x += button.width() + 6
        pair = [self.buttons[key] for key in ("no", "go") if key in self.buttons]
        x = card.center().x() - (sum(b.width() for b in pair) + 8) / 2
        for button in pair:
            button.move(int(x), int(card.bottom() - 50))
            x += button.width() + 8

    def resizeEvent(self, _):
        if self.buttons:
            self.arrange()

    def mousePressEvent(self, event):
        if self.mode == "choose":
            for i, (key, *_rest) in enumerate(WHAT):
                if self.row(i).contains(event.position()):
                    self.what = key
                    self.update()
            if not self.card().contains(event.position()):
                self.close_()

    def mouseMoveEvent(self, _):
        pass

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(self.alpha)
        p.fillRect(self.rect(), QColor(0, 0, 0, 160))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 24, 24)
        if self.mode == "give":
            icon(p, "up", square(card.center().x(), card.y() + 34, 24), T["ac"])
            text(p, QRectF(card.x(), card.y() + 58, card.width(), 24), "Отдать переписку?", 16, T["fg"], 800)
            text(p, QRectF(card.x() + 16, card.y() + 88, card.width() - 32, 18),
                 "Он просит вернуть ему ваш чат", 12, T["mu"], 500, elide=True)
            what = next(name for key, _g, name, _u in WHAT if key == self.info.get("scope", "light"))
            text(p, QRectF(card.x() + 16, card.y() + 108, card.width() - 32, 18),
                 f"{what}: {self.info.get('count', 0)} сообщ., {human(self.info.get('size', 0))}", 12, T["fg"], 600, elide=True)
            return
        text(p, QRectF(card.x(), card.y() + 18, card.width(), 24), "Загрузить переписку", 16, T["fg"], 800)
        for i, (key, glyph, name, under) in enumerate(WHAT):
            box = self.row(i)
            chosen = key == self.what
            p.setPen(QPen(QColor(T["ac"]), 1.5) if chosen else Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 16, 16)
            icon(p, glyph, square(box.x() + 26, box.center().y(), 20), T["ac"] if chosen else T["mu"])
            amount = self.sizes.get(key) if self.sizes else None
            note = human(amount[1]) if amount else "…" if self.sizes is None else ""
            side = 66
            text(p, QRectF(box.x() + 50, box.y() + 8, box.width() - 54 - side, 18), name, 13, T["fg"], 700,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.x() + 50, box.y() + 27, box.width() - 54 - side, 16), under, 11, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
            text(p, QRectF(box.right() - side - 12, box.y(), side, box.height()), note, 11, T["mu"], 600,
                 align=Qt.AlignRight | Qt.AlignVCenter)
        amount = self.sizes.get(self.what) if self.sizes else None
        words = (f"Сообщений: {amount[0]}" if amount else "Считаю на его компьютере…" if self.sizes is None
                 else "Объём узнать не удалось")
        text(p, QRectF(card.x(), card.y() + 282, card.width(), 16), words, 11, T["mu"], 600)
