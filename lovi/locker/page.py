"""Locker: большое окно инструмента. Две вкладки — «Файлы» и «Программы», всё спрашивается карточками поверх."""
import math
import os
import sys
import time

from PySide6.QtCore import QFileInfo, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import QAbstractButton, QFileDialog, QFileIconProvider, QScrollArea, QVBoxLayout, QWidget

from .. import pace
from ..glidescroll import GlideScroll
from ..showcase import GlassSegmented
from ..prefs.kit import draw_icon
from ..studio import TOP, FullPage, face, menu, text
from ..toolparts import painter
from ..voiceparts import header, place_header
from ..widgets import T, button, reduced_motion
from . import flows, guard, keeper, keys, store, windows
from .parts import Lock, Option, Sheet, Task, confirm, padlock, styles
from .vault import EXT, Refused

SIDE = 22
ROW = 72
ZONE = 176      # меньше этого зона «перетащи ещё» под списком не сжимается
# значок по надписи кнопки: надпись строки меняется вместе с состоянием, значок идёт за ней
SIGNS = {"Открыть": "unlock", "Запереть": "lock", "Дозапереть": "lock", "Найти": "search", "Подожди": "clock",
         "Запереть всё": "lock", "Настройки": "gear"}


def plural(count, one, few, many):
    tail, ten = count % 100, count % 10
    word = many if 10 < tail < 20 else one if ten == 1 else few if 1 < ten < 5 else many
    return f"{count} {word}"


def weight(size):
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if size < 1024 or unit == "ГБ":
            return f"{size:.0f} {unit}" if unit in ("Б", "КБ") else f"{size:.1f} {unit}".replace(".", ",")
        size /= 1024


def reveal(path):
    """Открыть папку, а файл — показать в его папке (сам по себе не запускаем)."""
    QDesktopServices.openUrl(QUrl.fromLocalFile(path if os.path.isdir(path) else os.path.dirname(path)))


class Small(QAbstractButton):
    """Невысокая кнопка строки. main — залитая акцентом."""

    def __init__(self, words, slot, main=False, parent=None, sign=None):
        super().__init__(parent)
        self.main, self.sign = main, sign
        self.setText(words)
        self.setAccessibleName(words)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.clicked.connect(lambda _=False: slot())
        self.fit()

    def say(self, words, main):
        if (words, main) != (self.text(), self.main):
            self.main = main
            self.setText(words)
            self.setAccessibleName(words)
            self.fit()
            self.update()

    def glyph(self):
        """Имя значка или None."""
        return SIGNS.get(self.text()) if self.sign is None else self.sign

    def fit(self):
        if self.text() == "⋯":
            self.setFixedSize(34, 32)
            return
        wide = QFontMetrics(face(12, 800)).horizontalAdvance(self.text())
        self.setFixedSize(max(84, wide + (51 if self.glyph() is not None else 34)), 32)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        fill = QColor(T["ac" if self.main else "soft"])
        if self.underMouse() and self.isEnabled():
            fill = fill.lighter(108) if self.main else fill.darker(106)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(box, 16, 16)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        if self.text() == "⋯":
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]))
            for i in (-1, 0, 1):
                p.drawEllipse(box.center() + QPointF(i * 6.5, 0), 1.8, 1.8)
        else:
            ink = "on" if self.main else "fg"
            sign = self.glyph()
            if sign is None:
                text(p, box, self.text(), 12, T[ink], 800)
                return
            wide = QFontMetrics(face(12, 800)).horizontalAdvance(self.text())
            left = box.center().x() - (15 + 6 + wide) / 2
            draw_icon(p, sign, left, box.center().y() - 7.5, 15, ink)
            text(p, QRectF(left + 21, box.top(), wide + 4, box.height()), self.text(), 12, T[ink], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)


class Big(Small):
    """Главные кнопки экрана: повыше, со значком перед словами."""
    TALL, SIGN = 40, 18

    def __init__(self, sign, words, slot, main=False, parent=None):
        super().__init__(words, slot, main, parent, sign)

    def fit(self):
        font = face(13, 800)
        self.setFixedSize(max(168, QFontMetrics(font).horizontalAdvance(self.text()) + self.SIGN + 50), self.TALL)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        fill = QColor(T["ac" if self.main else "soft"])
        if self.underMouse() and self.isEnabled():
            fill = fill.lighter(108) if self.main else fill.darker(106)
        p.setPen(QPen(QColor(T["ac"]), 1.5) if self.hasFocus() else Qt.NoPen)
        p.setBrush(fill)
        p.drawRoundedRect(box, self.TALL / 2, self.TALL / 2)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        ink = "on" if self.main else "fg"
        p.setFont(face(13, 800))
        wide = p.fontMetrics().horizontalAdvance(self.text())
        left = box.center().x() - (self.SIGN + 9 + wide) / 2
        draw_icon(p, self.sign, left, box.center().y() - self.SIGN / 2, self.SIGN, ink)
        text(p, QRectF(left + self.SIGN + 9, box.top(), wide + 4, box.height()), self.text(), 13, T[ink], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)


class Tabs(GlassSegmented):
    """Вкладки со значком перед словом: кнопки под надписями прозрачные и пустые."""

    def __init__(self, options, current, width, height):
        super().__init__(tuple((key, "") for key, _, _ in options), current, width, height)
        self.faces = [(words, sign) for _, words, sign in options]
        for item, (words, _) in zip(self.buttons, self.faces):
            item.setAccessibleName(words)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        for i, (words, sign) in enumerate(self.faces):
            ink = "fg" if i == self.index else "mu"
            wide = QFontMetrics(face(13, 800)).horizontalAdvance(words)
            left = i * self.cell + (self.cell - 16 - 7 - wide) / 2
            draw_icon(p, sign, left, (self.high - 16) / 2, 16, ink)
            text(p, QRectF(left + 23, 0, wide + 4, self.high), words, 13, T[ink], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)


def mark(key):
    """Значок строки меню."""
    return lambda p, box, color: draw_icon(p, key, box.x() + 1, box.y() + 1, box.width() - 2, color)


def state_sign(state, tone):
    if tone == "bad":
        return "alert"
    if state.startswith("Открыт"):
        return "unlock"
    return "lock" if state.startswith("Заперт") else "clock"


class Row(QWidget):
    """Одна запертая вещь: значок с замком, имя, где лежит, что можно сделать."""

    def __init__(self, ident, parent=None, icon=None):
        super().__init__(parent)
        self.ident, self.icon = ident, icon
        self.name = self.sub = self.state = ""
        self.tone, self.share = "mu", None
        self.heat, self.born, self.ticked = 0.0, time.monotonic(), time.monotonic()
        self.setFixedHeight(ROW)
        self.setAttribute(Qt.WA_Hover)
        self.lock = Lock(44, self)
        self.act = Small("Открыть", lambda: self.on_act(), True, self)
        self.more = Small("⋯", lambda: self.on_more(), False, self)
        self.more.setAccessibleName("Ещё")
        self.on_act = self.on_more = lambda: None
        self.clock = QTimer(self)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.tick)
        self.clock.start()

    def set(self, name, sub, state, tone, opened, act, main, share=None):
        self.name, self.sub, self.state, self.tone, self.share = name, sub, state, tone, share
        self.lock.show_state(opened, tone if tone != "mu" else "ac")
        if self.icon is not None:
            self.lock.setFixedSize(20, 20)
        self.act.say(act, main)
        self.act.setEnabled(share is None)
        self.more.setEnabled(share is None)
        self.setAccessibleName(f"{name}: {state}")
        self.place()
        self.update()

    def place(self):
        self.more.move(self.width() - 14 - self.more.width(), (ROW - 32) // 2)
        self.act.move(self.more.x() - 8 - self.act.width(), (ROW - 32) // 2)
        if self.icon is None:
            self.lock.move(14, (ROW - 44) // 2)
        else:
            self.lock.move(40, ROW - 32)

    def resizeEvent(self, _):
        self.place()

    def tick(self):
        now = time.monotonic()
        dt, self.ticked = min(now - self.ticked, .05), now
        want = 1.0 if self.underMouse() else 0.0
        self.heat += (want - self.heat) * (1 - math.exp(-dt * 14))
        self.update()
        if abs(want - self.heat) < .01 and now - self.born > .5:
            self.heat = want
            self.clock.stop()

    def enterEvent(self, _):
        self.ticked = time.monotonic()
        self.clock.start()

    leaveEvent = enterEvent

    def paintEvent(self, _):
        p = painter(self)
        age = 1.0 if reduced_motion() else min((time.monotonic() - self.born) / .3, 1.0)
        p.setOpacity(age)
        box = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        box.translate(0, 8 * (1 - age) ** 2 - 1.5 * self.heat)
        edge = QColor(T["ac"])
        edge.setAlphaF(.45 * self.heat)
        p.setPen(QPen(edge if self.heat > .05 else QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(box, 18, 18)
        if self.icon is not None:
            p.drawPixmap(QRectF(box.left() + 16, box.center().y() - 16, 32, 32).toRect(), self.icon)
        left = box.left() + 70
        status = self.act.x() - 14
        said = QFontMetrics(face(11, 800)).horizontalAdvance(self.state)
        wide = said + 13 + 6 + 26
        pill = QRectF(status - wide, box.center().y() - 12, wide, 24)
        room = max(60, pill.left() - left - 10)
        text(p, QRectF(left, box.top() + 13, room, 20), self.name, 14, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        text(p, QRectF(left, box.top() + 34, room, 18), self.sub, 11, T["mu"], 600,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        back = QColor(T[self.tone])
        back.setAlphaF(.14)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(pill, 12, 12)
        start = pill.center().x() - (13 + 6 + said) / 2
        draw_icon(p, state_sign(self.state, self.tone), start, pill.center().y() - 6.5, 13, self.tone)
        text(p, QRectF(start + 19, pill.top(), said + 4, pill.height()), self.state, 11, T[self.tone], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if self.share is not None:
            bar = QRectF(left, box.bottom() - 7, box.right() - left - 18, 3)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(bar, 1.5, 1.5)
            p.setBrush(QColor(T["ac"]))
            p.drawRoundedRect(QRectF(bar.left(), bar.top(), max(3, bar.width() * self.share), 3), 1.5, 1.5)


class LockerPage(FullPage):
    key, title, empty = "locker", "Locker", ""
    want, least = (1040, 700), (900, 620)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.setAcceptDrops(True)
        self.vault = store.Vault()
        keeper.hold_alive(self.vault)
        guard.remember_app()
        self.message, self.said = "", 0.0
        self.rows, self.app_rows, self.rules = {}, {}, []
        self.working = {}               # запись → доля сделанного
        self.queue, self.results = [], []
        self.drag = False
        self.drop_box = None            # зона под списком: сюда тянуть, тут же кнопки «добавить»
        self.tab = Tabs((("files", "Файлы", "file"), ("apps", "Программы", "apps")), "files", 132, 34)
        self.tab.setParent(self)
        self.tab.changed.connect(lambda _: self.reload())
        self.area = GlideScroll(self)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setStyleSheet("background: transparent;")
        self.area.viewport().setStyleSheet("background: transparent;")
        self.list = QWidget()
        self.column = QVBoxLayout(self.list)
        self.column.setContentsMargins(0, 0, 0, 0)
        self.column.setSpacing(4)
        self.column.addStretch(1)
        self.area.setWidget(self.list)
        self.add_file = Big("file", "Запереть файл", self.pick_file, False, self)
        self.add_folder = Big("folder", "Запереть папку", self.pick_folder, True, self)
        self.add_app = Big("pc", "Добавить программу", self.pick_app, True, self)
        self.enable = Big("shield", "Включить защиту программ", self.enable_guard, True, self)
        self.big = Lock(104, self)
        self.little = Lock(56, self)
        self.little.hide()
        self.gear = Small("Настройки", lambda: flows.settings(self), False, self)
        self.shut = Small("Запереть всё", self.lock_all, True, self)
        self.clock = QTimer(self)
        self.clock.setInterval(1000)
        self.clock.timeout.connect(self.second)
        self.ticks = 0
        self.arrange()

    # --- ход времени ---
    def showEvent(self, event):
        super().showEvent(event)
        if hasattr(self, "clock"):      # общая страница прячет себя ещё при постройке
            self.clock.start()
            self.reload()

    def hideEvent(self, event):
        super().hideEvent(event)
        if hasattr(self, "clock"):
            self.clock.stop()

    def second(self):
        self.ticks += 1
        if self.ticks % 4 == 0:
            keeper.ensure(self.vault)
        if self.said and time.monotonic() - self.said > 7:
            self.message, self.said = "", 0.0
        self.reload()

    # --- слова ---
    def say(self, words):
        self.message, self.said = words, time.monotonic()
        self.update()

    def status(self):
        if self.message:
            return self.message
        if self.tab.key() == "apps":
            return "Запертая программа не запустится без PIN, даже если закрыть LOVI"
        return "Запертое зашифровано: закрывай LOVI, переименовывай, переноси — без PIN не открыть"

    # --- настройки ---
    def minutes(self):
        return int(self.box.host.settings.get("locker_minutes", store.OPEN_MINUTES))

    def set_minutes(self, value):
        self.box.host.settings["locker_minutes"] = value
        from .. import store as app_store
        app_store.save_settings(self.box.host.settings)

    # --- раскладка ---
    def arrange(self):
        if not hasattr(self, "gear"):
            return
        place_header(self, TOP, SIDE)
        width, height = self.width(), self.height()
        self.tab.move((width - self.tab.width()) // 2, TOP + 56)
        x = width - SIDE
        for item in (self.gear, self.shut):
            if not item.isHidden():
                x -= item.width()
                item.move(x, TOP + 4)
                x -= 8
        wide = min(760, width - 2 * SIDE)
        left = (width - wide) // 2
        top = TOP + 104
        self.drop_box = None
        if self.shown_empty() is None:
            # список по высоте своих строк, всё остальное место — зоне «перетащи ещё»
            count = len(self.rows if self.tab.key() == "files" else self.app_rows)
            tall = max(ROW, min(count * ROW + max(0, count - 1) * 4, height - top - 18 - ZONE - 10))
            self.area.setGeometry(left, top, wide, tall)
            under = top + tall + 10
            self.drop_box = QRect(left, under, wide, max(150, height - 18 - under))
        middle = TOP + 104 + max(0, (height - TOP - 104 - 320) // 2)
        items = [b for b in (self.add_file, self.add_folder, self.add_app) if not b.isHidden()]
        x = (width - sum(b.width() for b in items) - 12 * max(0, len(items) - 1)) // 2
        # на пустом экране кнопки сразу под пояснением, при списке — посередине зоны под ним
        if self.drop_box is None:
            y = middle + 216
            self.little.hide()
        else:
            start = self.drop_box.y() + (self.drop_box.height() - 140) // 2
            y = start + 100
            self.little.move((width - self.little.width()) // 2, start)
            self.little.show()
        for item in items:
            item.move(x, y)
            x += item.width() + 12
        self.big.move((width - self.big.width()) // 2, middle)
        self.enable.move((width - self.enable.width()) // 2, middle + 216)

    def shown_empty(self):
        """(заголовок, пояснение) пустого экрана или None, когда есть список."""
        if self.tab.key() == "files":
            if self.rows:
                return None
            return ("Перетащи сюда папку или файл", "Всё внутри зашифруется. Открыть можно только PIN-кодом, "
                                                   "лицом или кодом восстановления")
        if not guard.supported():
            return ("Замок на программы — пока только на Windows", "Файлы и папки на Mac уже запираются")
        if not guard.installed():
            return ("Защита программ выключена", "Ставится один раз: Windows спросит разрешение администратора")
        if self.app_rows:
            return None
        return ("Ни одной запертой программы", "Мессенджер, браузер, игра: добавь, и без PIN не запустится")

    def paintEvent(self, _):
        p = painter(self)
        header(p, self.title, self.status(), TOP, SIDE, room=max(160, self.width() - 2 * SIDE - 52 - 310))
        empty = self.shown_empty()
        if empty:
            top = self.big.y() + 126
            text(p, QRectF(SIDE, top, self.width() - 2 * SIDE, 26), empty[0], 17, T["fg"], 800)
            text(p, QRectF((self.width() - 480) / 2, top + 30, 480, 44), empty[1], 12, T["mu"], 600,
                 align=Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap)
        elif self.drop_box is not None:
            edge = QColor(T["ac" if self.drag else "mu"])
            edge.setAlphaF(.8 if self.drag else .28)
            p.setPen(QPen(edge, 1.2, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.drop_box).adjusted(1, 1, -1, -1), 20, 20)
            words = ("Перетащи сюда ещё папку или файл" if self.tab.key() == "files"
                     else "Мессенджер, браузер, игра: запри ещё одну")
            text(p, QRectF(self.drop_box.x(), self.little.y() + 68, self.drop_box.width(), 20), words, 13, T["mu"], 700)
        if self.drag:
            pen = QPen(QColor(T["ac"]), 2, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(12, TOP + 96, -12, -12), 22, 22)

    # --- список ---
    def reload(self):
        files = self.tab.key() == "files"
        try:
            items = self.vault.items()
        except Refused as error:
            self.say(str(error))
            items = {}
        self.fill_files(items)
        installed = guard.supported() and guard.installed()
        if not files and installed:
            self.ask_rules()
        ready = self.vault.keys.ready
        for ident, row in self.rows.items():
            row.setVisible(files)
        for row in self.app_rows.values():
            row.setVisible(not files)
        self.add_file.setVisible(files)
        self.add_folder.setVisible(files)
        self.add_app.setVisible(not files and installed)
        self.enable.setVisible(not files and guard.supported() and not installed)
        self.gear.setVisible(ready)
        self.shut.setVisible(any(r["state"] == "open" for r in items.values()) or any(r.get("open") for r in self.rules))
        empty = self.shown_empty() is not None
        if empty and (self.big.isHidden()):
            self.big.show_state(False)
        self.big.setVisible(empty)
        self.area.setVisible(not empty)
        if empty:
            self.little.hide()
        self.arrange()
        self.update()

    def fill_files(self, items):
        for ident in [i for i in self.rows if i not in items and i != "new"]:
            row = self.rows.pop(ident)
            row.hide()
            row.deleteLater()
        for ident, record in sorted(items.items(), key=lambda kv: -kv[1].get("added", 0)):
            row = self.rows.get(ident)
            if row is None:
                row = self.rows[ident] = Row(ident, self.list)
                row.on_act = lambda i=ident: self.press(i)
                row.on_more = lambda i=ident: self.more(i)
                self.column.insertWidget(self.column.count() - 1, row)
            opened = record["state"] == "open"
            where = record["at"] if opened else record["box"]
            sub = f"{weight(record.get('size', 0))} · {os.path.dirname(where)}"
            share = self.working.get(ident)
            if share is not None:
                state, tone = f"{round(share * 100)} %", "ac"
                act, main = "Подожди", False
            elif opened:
                left = max(0, int(record.get("until", 0) - time.time()))
                state, tone = f"Открыто · {left // 60}:{left % 60:02d}" if left else "Запираю…", "ok"
                act, main = "Запереть", True
            elif record["state"] != "locked":
                state, tone, act, main = "Работаю…", "ac", "Подожди", False
            elif not os.path.exists(record["box"]) and not self.vault.box_of(ident, record):
                state, tone, act, main = "Не найден", "bad", "Найти", False
            else:
                state, tone, act, main = "Заперто", "ac", "Открыть", False
                if record.get("lost"):
                    sub = "Открытое унесли или удалили: заперта прежняя копия"
                elif record.get("left"):
                    sub = f"Не заперто, менялось во время замка: {record['left'][0]}"
            seen = self.vault.exposed(ident, record)
            if share is None and seen:          # рядом лежит незапертое: «Заперто» тут написать нельзя
                state, tone, act, main = "Не заперто", "bad", "Дозапереть" if seen == "left" else "Запереть", True
                sub = (f"Не убралось и лежит открытым: {record['left'][0]}" if seen == "left" else
                       f"«{os.path.basename(record['at'])}» лежит рядом обычной, не запертой")
                opened = True
            row.set(record["name"], sub, state, tone, opened, act, main, share)

    def press(self, ident):
        record = self.vault.items().get(ident)
        if record is None:
            return
        seen = self.vault.exposed(ident, record)
        if record["state"] == "open":
            self.relock(ident)
        elif seen == "left":
            self.run(ident, lambda _: self.vault.finish(ident), lambda left: self.report([(record["name"], left, "")]))
        elif seen == "beside":
            self.add([record["at"]])
        elif not self.vault.box_of(ident, record):
            self.browse()
        else:
            self.open_item(ident)

    def more(self, ident):
        record = self.vault.items().get(ident)
        if record is None:
            return
        entries = []
        if self.vault.exposed(ident, record):
            entries += [("Запереть заново", lambda: self.add([record["at"]]), mark("lock")),
                        ("Открыть запертое", lambda: self.open_item(ident), mark("unlock"))]
        if record["state"] == "open":
            entries += [("Показать открытое", lambda: reveal(record["at"]), mark("eye")),
                        ("Ещё на время", lambda: (self.vault.keep_open(ident, self.minutes()), self.reload()), mark("clock"))]
        if self.vault.box_of(ident, record):
            entries += [("Показать в папке", lambda: reveal(record["box"]), mark("folder")),
                        ("Снять замок совсем", lambda: self.unlock_for_good(ident), mark("unlock"))]
        else:
            entries += [("Убрать из списка", lambda: (self.vault.forget(ident), self.reload()), mark("bin"))]
        row = self.rows[ident]
        menu(self, entries).exec(row.more.mapToGlobal(row.more.rect().bottomLeft()))

    # --- запереть ---
    def with_keys(self, then):
        if self.vault.keys.ready:
            then()
            return

        def made(_private, _pin, _code):
            self.say("Готово: сейф создан")
            self.reload()
            then()
        flows.setup(self, made, lambda: self.say("Ничего не заперто: сначала нужны PIN и код восстановления"))

    def pick_file(self):
        paths, _ = QFileDialog.getOpenFileNames(self.window(), "Что запереть")
        self.add(paths)

    def pick_folder(self):
        path = QFileDialog.getExistingDirectory(self.window(), "Какую папку запереть")
        if path:
            self.add([path])

    def add(self, paths):
        paths = [os.path.abspath(p) for p in paths if p and os.path.exists(p)]
        if not paths:
            return
        if self.tab.key() != "files":
            self.tab.select("files")
        boxes = [p for p in paths if p.lower().endswith(EXT)]
        for path in boxes:
            try:
                self.vault.adopt(path)
            except Refused as error:
                self.say(str(error))
        plain = [p for p in paths if p not in boxes]
        for path in list(plain):
            why = store.forbidden(path)
            if why:
                plain.remove(path)
                self.results.append((os.path.basename(path), [], why))
        self.reload()
        if not plain:
            self.next()
        if not plain:
            return
        name = f"«{os.path.basename(plain[0])}»" if len(plain) == 1 else plural(len(plain), "объект", "объекта", "объектов")

        def ask():
            confirm(self, f"Запереть {name}?", "Вместо обычных появится зашифрованный файл .lovilock рядом. Чтобы "
                    "добавить что-то в папку, сначала открой её. Пока идёт замок, не меняй файлы.",
                    "Запереть", go, cancelled=lambda: self.say(f"{name} не заперто"))

        def go():
            self.queue += plain
            self.next()
        self.with_keys(ask)

    def report(self, results):
        """Итог замка отдельной карточкой: сама не исчезает. [(имя, что осталось открытым, почему не вышло)]."""
        failed = [r for r in results if r[2]]
        partial = [r for r in results if r[1] and not r[2]]
        sheet = Sheet(self, 380, keep=True)
        if failed:
            sheet.add(Lock(64, opened=1.0))
            sheet.label("Не заперто" if len(failed) == len(results) else "Заперто не всё", 18, "bad", 800)
            for name, _left, why, *_ in failed[:4]:
                sheet.label(f"«{name}»: {why}", 12)
            sheet.label("Эти файлы лежат как были, без защиты", 12, "mu")
        elif partial:
            sheet.add(Lock(64, opened=1.0))
            sheet.label("Заперто не всё", 18, "bad", 800)
            for name, left, *_ in partial[:4]:
                sheet.label(f"«{name}»: не убралось «{left[0]}»" + (f" и ещё {len(left) - 1}" if len(left) > 1 else ""), 12)
            sheet.label("Закрой программы и папки с этими файлами и нажми «Дозапереть» в списке", 12, "mu")
        else:
            sheet.add(Lock(64, opened=0.0))
            sheet.label("Заперто", 18, weight=800)
            name = results[0][0] if len(results) == 1 else None
            sheet.label(f"«{name}» теперь файл «{name}.lovilock». Открыть можно только через Locker: всё, что положишь "
                        "в открытую папку, запрётся вместе с ней." if name else
                        "Всё стало файлами .lovilock. Открыть их можно только через Locker.", 12, "mu")
            if any("onedrive" in str(r[3:]).lower() for r in results):
                sheet.label("Это OneDrive: прежние файлы ещё лежат в его корзине в интернете", 12, "bad")
        sheet.buttons(("Понятно", "go", sheet.close_))
        sheet.open()

    def next(self):
        if not self.queue or self.working:
            if not self.queue and not self.working and self.results:
                results, self.results = self.results, []
                self.report(results)
            return
        path = self.queue.pop(0)
        name = os.path.basename(path)
        self.say(f"Запираю «{name}»…")
        self.working["new"] = 0.0
        row = self.rows.get("new")
        if row is None:
            row = self.rows["new"] = Row("new", self.list)
            self.column.insertWidget(0, row)

        def show(share):
            self.working["new"] = share
            row.set(name, os.path.dirname(path), f"{round(share * 100)} %", "ac", share < .97, "Подожди", False, share)

        def done(value, why):
            self.working.pop("new", None)
            gone = self.rows.pop("new", None)
            if gone is not None:
                gone.hide()
                gone.deleteLater()
            if why:
                self.results.append((name, [], why, path))
            else:
                from . import gate
                gate.associate()
                self.results.append((name, value[1], "", path))
                self.say(f"«{name}» заперто" if not value[1] else f"«{name}»: заперто не всё")
            self.reload()
            self.next()

        show(0.0)
        self.reload()
        row.show()
        self.area.show()
        self.big.hide()
        Task(self, lambda progress: self.vault.lock(path, progress), done, show)

    # --- открыть и запереть ---
    def run(self, ident, work, after, failed=None):
        if ident in self.working:
            return
        self.working[ident] = 0.0

        def show(share):
            self.working[ident] = share
            self.reload()

        def done(value, why):
            self.working.pop(ident, None)
            if why:
                (failed or self.say)(why)
            else:
                after(value)
            self.reload()
            self.next()
        self.reload()
        Task(self, work, done, show)

    def with_private(self, ident, title, then):
        """PIN, лицо или код — смотря чем заперто."""
        record = self.vault.item(ident)
        if not self.vault.keys.ready or self.vault.foreign(ident):
            box = self.vault.box_of(ident, record)
            from .vault import read_header
            info = read_header(box)[0]
            flows.ask_code(self, title, "Это заперто другим сейфом: нужен его код восстановления",
                           lambda code: keys.open_code(info["code"], code), then)
            return
        face = self.vault.keys.open_face if self.vault.keys.face else None
        flows.ask_pin(self, title, record["name"], self.vault.keys.open_pin, then, face=face,
                      forgot=lambda: (self.close_sheets(), flows.forgot(self, then)))

    def close_sheets(self):
        for sheet in self.findChildren(Sheet):
            sheet.close_()

    def open_item(self, ident):
        def opened(private):
            minutes = self.minutes()

            def after(path):
                keeper.ensure(self.vault)
                self.say(f"Открыто на {minutes} мин: потом запру сам")
                reveal(path)
            self.run(ident, lambda progress: self.vault.open(ident, private, minutes, progress), after)
        self.with_private(ident, "Открыть", opened)

    def relock(self, ident):
        name = self.vault.item(ident)["name"]

        def after(_):
            left = (self.vault.items().get(ident) or {}).get("left")
            if left:
                self.report([(name, left, "")])
            else:
                self.say("Заперто")
        self.run(ident, lambda progress: self.vault.relock(ident, progress), after,
                 lambda why: self.report([(name, [], why)]))

    def unlock_for_good(self, ident):
        def opened(private):
            self.run(ident, lambda progress: self.vault.remove_lock(ident, private, progress),
                     lambda path: self.say(f"Замок снят: «{os.path.basename(path)}» снова обычный"))
        self.with_private(ident, "Снять замок", opened)

    def lock_all(self):
        for ident, record in self.vault.items().items():
            if record["state"] == "open":
                self.relock(ident)
        if guard.supported() and guard.installed():
            self.tell("lock")

    # --- программы ---
    def tell(self, do, **words):
        try:
            self.rules = guard.ask(do, wait=1.0, **words)["rules"]
        except Refused as error:
            self.say(str(error))
        self.ask_rules()

    def ask_rules(self):
        if getattr(self, "asking", False):
            return
        self.asking = True

        def done(value, why):
            self.asking = False
            if why:
                self.say(why)
                return
            self.rules = value["rules"]
            self.fill_apps()
        Task(self, lambda _: guard.ask("list", wait=1.0), done)

    def fill_apps(self):
        known = {rule["id"] for rule in self.rules}
        for ident in [i for i in self.app_rows if i not in known]:
            row = self.app_rows.pop(ident)
            row.hide()
            row.deleteLater()
        fresh = False
        for rule in self.rules:
            ident = rule["id"]
            row = self.app_rows.get(ident)
            if row is None:
                fresh = True
                icon = QFileIconProvider().icon(QFileInfo(rule["path"])).pixmap(QSize(64, 64))
                row = self.app_rows[ident] = Row(ident, self.list, icon=icon)
                row.on_act = lambda i=ident: self.press_app(i)
                row.on_more = lambda i=ident: self.more_app(i)
                self.column.insertWidget(self.column.count() - 1, row)
            opened = rule["open"]
            if rule["missing"]:
                state, tone = "Не найдена", "bad"
            elif opened:
                state, tone = "Открыта, пока работает", "ok"
            else:
                state, tone = "Заперта", "ac"
            row.set(rule["name"], rule["path"], state, tone, opened, "Запереть" if opened else "Открыть", opened)
            row.setVisible(self.tab.key() == "apps")
        if self.tab.key() == "apps":
            empty = self.shown_empty() is not None
            self.big.setVisible(empty)
            self.area.setVisible(not empty)
            if fresh:
                self.arrange()
            self.update()

    def rule(self, ident):
        return next((r for r in self.rules if r["id"] == ident), None)

    def press_app(self, ident):
        rule = self.rule(ident)
        if rule is None:
            return
        if rule["open"]:
            self.tell("lock", id=ident)
            return

        def opened(_):
            self.ask_rules()
            try:
                guard.launch(f'"{rule["path"]}"', os.path.dirname(rule["path"]))
                self.say(f"Открываю «{rule['name']}»")
            except OSError:
                self.say("Замок снят на минуту: запусти программу как обычно")

        face = None
        if self.vault.keys.face:
            face = lambda: guard.ask("open", id=ident, token=self.vault.keys.face_token() or "")
        flows.ask_pin(self, "Открыть программу", rule["name"], lambda pin: guard.ask("open", id=ident, pin=pin),
                      opened, face=face)

    def more_app(self, ident):
        rule = self.rule(ident)
        if rule is None:
            return

        def remove():
            flows.ask_pin(self, "Убрать замок", rule["name"], lambda pin: guard.ask("remove", id=ident, pin=pin),
                          lambda _: (self.say("Замок с программы снят"), self.ask_rules()))
        entries = [("Убрать замок", remove, mark("unlock"))]
        if rule["running"]:
            entries.append(("Закрыть сейчас", lambda: self.close_app(rule), mark("power")))
        row = self.app_rows[ident]
        menu(self, entries).exec(row.more.mapToGlobal(row.more.rect().bottomLeft()))

    def close_app(self, rule, pin=None):
        def kill(value):
            windows.close(rule["path"])         # сначала по-хорошему: пусть спросит про сохранение

            def force():
                try:
                    guard.ask("kill", id=rule["id"], pin=value)
                except Refused as error:
                    self.say(str(error))
                self.ask_rules()
            QTimer.singleShot(4000, self, force)
            self.say(f"Закрываю «{rule['name']}»")

        def ask():
            if pin:
                kill(pin)
                return

            def check(entered):
                guard.ask("check", pin=entered)
                return entered
            flows.ask_pin(self, "Закрыть программу", rule["name"], check, kill)

        confirm(self, f"Закрыть «{rule['name']}»?", "Что в ней не сохранено, пропадёт. Без закрытия замок "
                "подействует только со следующего запуска.", "Закрыть", ask)

    def enable_guard(self):
        def install(pin):
            self.say("Ставлю службу: разреши в окне Windows")

            def done(_, why):
                self.say(why or "Защита программ включена")
                self.reload()

            def work(_):
                guard.install(pin, self.vault.keys.guard_code())
                if self.vault.keys.face:
                    guard.ask("face", pin=pin, new=self.vault.keys.face_token())
            Task(self, work, done)

        def ask():
            def check(pin):
                self.vault.keys.open_pin(pin)
                return pin
            flows.ask_pin(self, "Включить защиту", "Подтверди PIN-кодом Locker", check, install)
        self.with_keys(ask)

    def pick_app(self):
        sheet = Sheet(self, 420)
        sheet.add(Lock(56))
        sheet.label("Какую программу запереть", 17, weight=800)
        running = windows.programs()[:6]
        sheet.label("Из открытых сейчас" if running else "Выбери файл программы", 12, "mu")

        def choose(path, name):
            sheet.close_()
            self.add_program(path, name)

        rows = QVBoxLayout()
        rows.setSpacing(2)
        for path, name in running:
            icon = QFileIconProvider().icon(QFileInfo(path)).pixmap(QSize(64, 64))
            rows.addWidget(Option("pc" if icon.isNull() else icon, name[:40], "",
                                  lambda p=path, n=name: choose(p, n)))
        sheet.layout_.addLayout(rows)

        def browse():
            path, _ = QFileDialog.getOpenFileName(self.window(), "Программа", os.environ.get("ProgramFiles", ""),
                                                  "Программы (*.exe)")
            if path:
                choose(os.path.normpath(path), os.path.splitext(os.path.basename(path))[0])
        rows.addWidget(Option("search", "Выбрать другой файл .exe", "Любая программа на этом компьютере", browse))
        sheet.buttons(("Отмена", "soft", sheet.close_))
        sheet.open()

    def add_program(self, path, name):
        held = {}

        def check(pin):
            reply = guard.ask("add", pin=pin, path=path, name=name)
            held["pin"] = pin
            return reply

        def added(reply):
            self.rules = reply["rules"]
            self.fill_apps()
            self.reload()
            self.say(f"«{name}» под замком")
            rule = self.rule(reply["id"])
            if rule and rule["running"]:
                self.close_app(rule, held.get("pin"))
        flows.ask_pin(self, f"Запереть «{name}»", "Без PIN она больше не запустится", check, added)

    # --- мышь с файлами ---
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.drag = True
            self.update()

    def dragLeaveEvent(self, _):
        self.drag = False
        self.update()

    def dropEvent(self, event):
        self.drag = False
        self.update()
        event.acceptProposedAction()
        self.add([url.toLocalFile() for url in event.mimeData().urls()])

    # --- общее у инструментов ---
    def browse(self):
        path, _ = QFileDialog.getOpenFileName(self.window(), "Запертый файл", "", f"Запертое (*{EXT})")
        if path:
            self.add([path])

    def refresh(self):
        super().refresh()
        self.reload()

    def retheme(self):
        super().retheme()
        for sheet in self.findChildren(Sheet):
            sheet.setStyleSheet(styles())

    def clear(self):
        pass

    def loaded(self):
        return bool(self.working)

    def shutdown(self):
        self.clock.stop()
