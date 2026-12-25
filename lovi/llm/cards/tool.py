"""Карточка инструмента: рисунок, одна строка о деле, «Открыть» и готовые просьбы для чата."""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QWidget

from ... import pace
from ...widgets import T, reduced_motion
from .. import lens, skills, toolbook
from . import kit


class Art(QWidget):
    """Стеклянная иллюстрация инструмента. Появляется с лёгким всплытием, под курсором приподнимается."""

    def __init__(self, tool, fresh):
        super().__init__()
        from ...taskdock import art
        self.picture = art({"phone": "touchpad"}.get(tool, tool))
        self.setFixedSize(60, 60)
        self.born, self.lift, self.over = time.monotonic(), 0.0, False
        self.grow = 0.0 if fresh and not reduced_motion() else 1.0
        self.clock = QTimer(self)
        pace.steady(self.clock)
        self.clock.timeout.connect(self.step)
        if self.grow < 1:
            self.clock.start()

    def hover(self, on):
        self.over = on
        if not reduced_motion():
            self.clock.start()

    def step(self):
        passed = time.monotonic() - self.born - .22          # сначала садится сама карточка
        if self.grow < 1:
            t = max(0.0, min(1.0, passed / .6))
            self.grow = 1 - math.exp(-6 * t) * math.cos(7 * t) if t < 1 else 1.0
        goal = 1.0 if self.over else 0.0
        self.lift += (goal - self.lift) * .2
        if abs(goal - self.lift) < .01:
            self.lift = goal
            if self.grow >= 1:
                self.clock.stop()
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        side = 56 * max(.01, self.grow)
        p.setOpacity(max(0.0, min(1.0, self.grow * 1.4)))
        p.drawImage(QRectF(30 - side / 2, 30 - side / 2 - 3 * self.lift, side, side), self.picture)


class ToolCard(kit.Card):
    def __init__(self, made, page, fresh):
        tool = toolbook.key_of(made.get("tool", ""))
        note, wishes, _ = toolbook.BOOK.get(tool, ("", (), ""))
        super().__init__("auto", skills.PLACES.get(tool, "Инструмент"), "Открыто" if made.get("opened") else note)
        self.made, self.page, self.tool = made, page, tool
        self.head.removeWidget(self.tile)
        self.tile.hide()
        self.art = Art(tool, fresh)
        self.head.insertWidget(0, self.art)
        self.head.setSpacing(12)
        self.names.insertStretch(0)          # рисунок выше двух строк: подпись держится у названия
        self.names.addStretch()
        self.body.setContentsMargins(14, 12, 16, 14)
        self.go = lens.Capsule("Вернуться туда" if made.get("opened") else "Открыть", self.open, "ink", "open", 34)
        self.head.addWidget(self.go, 0, Qt.AlignVCenter)
        self.chips = []
        if wishes:
            line = QWidget()
            row = QHBoxLayout(line)
            row.setContentsMargins(70, 0, 0, 0)
            row.setSpacing(6)
            for title, wish in wishes:
                chip = lens.Capsule(title, lambda wish=wish: self.ask(wish))
                row.addWidget(chip)
                self.chips.append(chip)
            row.addStretch()
            self.body.addWidget(line)

    def enterEvent(self, _):
        self.art.hover(True)

    def leaveEvent(self, _):
        self.art.hover(False)

    def open(self):
        self.page.open_place({"tool": self.tool}, [p for p in self.made.get("files", [])])

    def ask(self, wish):
        self.page.wish(wish)


class SettingsCard(kit.Card):
    """Настройки прямо в разговоре: тема, значок в трее, папка загрузок."""

    def __init__(self, made, page, fresh):
        super().__init__("auto", "Настройки", "Меняются сразу")
        self.page, self.host = page, page.box.host
        self.actions(kit.Glyph("open", "Все настройки", lambda: self.host.open_target("settings")))
        self.theme = kit.Switch([("light", "sun", "Светлая"), ("dark", "contrast", "Тёмная"), ("system", "screen", "Как в системе")],
                                self.host.settings.get("theme", "system"))
        self.theme.picked.connect(self.dress)
        self.row(self.theme, None)
        self.folder = lens.Capsule("Папка загрузок", self.host.open_folder, "", "folder")
        self.tray = lens.Capsule("Значок в трее", self.flip, "", "window")
        self.tray.setCheckable(True)
        self.tray.setChecked(bool(self.host.settings.get("clip")))
        self.tray.setEnabled(self.host.tray_ready())
        self.row(self.folder, self.tray, None)

    def dress(self, mode):
        QTimer.singleShot(0, self.host, lambda: self.host.set_theme(mode))   # смена темы перестраивает и саму карточку

    def flip(self):
        on = not self.host.settings.get("clip")
        switch = getattr(self.host, "tray_switch", None)
        if switch:
            switch.setChecked(on)
        self.host.set_catch(on)
        self.tray.setChecked(bool(self.host.settings.get("clip")))


class Key(QWidget):
    """Клавиша диктовки, нарисованная клавишей."""

    def __init__(self, text):
        super().__init__()
        self.text = text
        self.setFixedSize(lens.QFontMetrics(lens.font(12, True)).horizontalAdvance(text) + 30, 34)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -3)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 60))
        p.drawRoundedRect(box.translated(0, 2), 10, 10)
        p.setBrush(QColor(T["card"]))
        p.setPen(lens.QPen(lens.tint("fg", .16), 1))
        p.drawRoundedRect(box, 10, 10)
        p.setPen(QColor(T["fg"]))
        p.setFont(lens.font(12, True))
        p.drawText(box, Qt.AlignCenter, self.text)


class DictateCard(kit.Card):
    """Диктовка везде: включить, увидеть клавишу, попасть в настройки."""

    def __init__(self, made, page, fresh):
        super().__init__("mic", "Диктовка везде")
        from ...dictate import keys
        self.host = page.box.host
        combo = str(self.host.dictate.get("dictate_key"))
        said = keys.COMBOS.get(combo) or keys.custom(combo) or ("Своя клавиша",)
        self.actions(kit.Glyph("open", "Все настройки", lambda: self.host.open_target("dictate")))
        self.turn = kit.Switch([("on", "mic", "Включена"), ("off", "close", "Выключена")],
                               "on" if self.host.dictate.get("dictate_on") else "off")
        self.turn.picked.connect(self.flip)
        self.row(self.turn, None, Key(said[0]))
        self.show_state(True)

    def flip(self, key):
        self.show_state(self.host.dictate.enable(key == "on") or key == "off")

    def show_state(self, works):
        on = self.host.dictate.get("dictate_on")
        self.sub.put("Клавиша не отвечает: проверь её в настройках" if not works else
                     "Держи клавишу и говори в любом поле" if on else "Клавиша ничего не делает")
