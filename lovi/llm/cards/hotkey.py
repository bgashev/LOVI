"""Карточка LOVI HotKey в разговоре: собранный сценарий ниткой узлов. Включается только кнопкой человека."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QWidget

from ...hotkey import art, ready, service, steps as nodes, words
from ...studio import text
from ...widgets import T
from .. import lens
from . import kit


class Thread(QWidget):
    """Узлы в строку: значок, под ним название. Не влезли — переносятся."""
    CELL, HIGH, COLS = 104, 78, 4

    def __init__(self, one):
        super().__init__()
        self.one = one
        self.setFixedHeight(-(-(len(one["steps"]) + 1) // self.COLS) * self.HIGH)

    def spot(self, n):
        return QPointF((n % self.COLS + .5) * self.CELL, n // self.COLS * self.HIGH + 22)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        items = [("key" if self.one["when"]["kind"] == "keys" else "clock", ready.when_text(self.one["when"]))]
        items += [(nodes.STEPS[s["do"]].icon, nodes.STEPS[s["do"]].title) for s in self.one["steps"]]
        line = QColor(T["ac"])
        line.setAlpha(110)
        for n in range(1, len(items)):
            if n % self.COLS:
                p.setPen(QPen(line, 2, Qt.SolidLine, Qt.RoundCap))
                p.drawLine(self.spot(n - 1) + QPointF(24, 0), self.spot(n) - QPointF(24, 0))
        for n, (icon, name) in enumerate(items):
            at = self.spot(n)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]) if not n else kit.inner())
            p.drawRoundedRect(QRectF(at.x() - 20, at.y() - 20, 40, 40), 13, 13)
            art.sign(p, icon, QRectF(at.x() - 10, at.y() - 10, 20, 20), "#FFFFFF" if not n else T["fg"])
            text(p, QRectF(at.x() - self.CELL / 2 + 3, at.y() + 24, self.CELL - 6, 16), name, 11, T["mu"], 600, elide=True)


class HotKeyCard(kit.Card):
    def __init__(self, made, page, fresh):
        one = ready.tidy(made["one"]) if made.get("one") else None
        super().__init__("star", one["name"] if one else "LOVI HotKey", "Готов, осталось включить" if one else "Продумываю сценарий")
        self.made, self.page, self.thread = made, page, None
        self.service = service.shared(page.box.host)
        self.on = lens.Capsule("Включить", self.take, "ink", "check", 34)
        self.change = lens.Capsule("Открыть в HotKey", self.open, "", "open", 34)
        self.row(self.on, self.change, None)
        if one:
            self.fill(one)
        elif not fresh:
            self.sad("Сценарий не собрался")
        else:
            self.on.hide()
            settings = dict(page.box.host.settings)
            kit.background(self, lambda stopped: words.think(made["asked"], settings, stopped=stopped), self.thought)

    def thought(self, one, _):
        if not one:
            return self.sad("Не понял, из каких шагов его собрать. Скажи проще: что сделать и с чем")
        self.made["one"] = one
        self.page.save_chats()
        self.fill(one)

    def sad(self, line):
        self.sub.setText(line)
        self.on.hide()

    def fill(self, one):
        self.one = one
        self.title.setText(one["name"])
        self.sub.setText("Готов, осталось включить")
        if self.thread is None:
            self.thread = Thread(one)
            self.body.insertWidget(1, self.thread)
        self.on.show()
        self.sync()

    def sync(self):
        mine = self.service.find(self.one["id"])
        if mine:
            self.on.setText("Включён")
            self.on.setEnabled(False)
            when = mine["when"]
            self.sub.setText("Клавиши уже заняты, выбери другие в HotKey" if mine["id"] in self.service.taken else
                             "Работает. " + (ready.when_text(when) if when["kind"] != "keys" or when["combo"] else "Осталось задать клавиши в HotKey"))

    def take(self):
        self.service.put(self.one)
        self.sync()

    def open(self):
        """В полном окне; если ещё не включён, кладём выключенным, чтобы человек проверил."""
        if getattr(self, "one", None) and not self.service.find(self.one["id"]):
            self.service.put({**self.one, "on": False})
        self.page.box.open("hotkey")
        page = self.page.box.pages.get("hotkey")
        if page is not None and getattr(self, "one", None):
            page.open(self.one["id"])
