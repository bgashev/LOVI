"""Настройки «Messenger»: разделы слева, справа живой предпросмотр того, что делают переключатели."""
import math
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QLineEdit, QWidget

from ..studio import face, text
from ..toolparts import painter
from ..widgets import T
from . import stick
from .draw import Round, icon, mix, square

# раздел: (название, значок, цвет, строки); строка: (ключ, значок, название, пояснение или подпись кнопки)
TABS = (
    ("Уведомления", "bell", "#FF6B4A", (("notify", "bell", "Уведомления", "Когда переписка не на экране"),
                                         ("preview", "eye", "Текст в уведомлении", "Иначе только «Новое сообщение»"),
                                         ("sound", "speak", "Звук тук-тука", "Когда тебя зовут"),
                                         ("qwerty", "redo", "Чинить раскладку", "«ghbdtn» станет «привет»"))),
    ("Приватность", "lock", "#2FA372", (("receipts", "checks", "Отчёты о прочтении", "Цветные галочки у собеседника"),
                                        ("typing", "dots", "Показывать «печатает…»", "Он видит, что ты пишешь"),
                                        ("autofile", "clip", "Файлы сами от проверенных", "Иначе по нажатию"),
                                        ("!wipe", "trash", "Вся переписка у себя", "Стереть"))),
    ("Стикеры", "sticker", "#8B6CF0", (("peel", "sticker", "Анимация наклеивания", "Новый стикер «приклеивается»"),
                                       ("suggest", "bolt", "Подсказки по эмодзи", "Ввёл эмодзи — видишь стикеры"),
                                       ("!recent", "timer", "Недавние стикеры", "Очистить"))),
    ("Разное", "tune", "#E2A52E", (("!name", "user", "Имя в сети", ""),
                                   ("!folder", "folder", "Принятые файлы", "Открыть"),
                                   ("!ips", "wifi", "Адреса по IP", "Забыть"))),
)
WIDE, HIGH, RAIL, ROW, STEP = 660, 408, 196, 54, 48
PALS = ("ghost:0", "cat:9", "heart:2", "cactus:11")     # кто живёт внизу слева в каждом разделе


def on(settings, key):
    return bool((settings.get("chat_prefs") or {}).get(key, True))


def ease(value, goal, speed=.28):
    return goal if abs(goal - value) < .01 else value + (goal - value) * speed


class Switch(QWidget):
    def __init__(self, parent, name, value, colour, changed):
        super().__init__(parent)
        self.value, self.changed, self.colour = value, changed, colour
        self.k = float(value)
        self.setFixedSize(44, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.setFocusPolicy(Qt.TabFocus)

    def flip(self):
        self.value = not self.value
        self.changed(self.value)

    def step(self):
        k = ease(self.k, float(self.value))
        if k != self.k:
            self.k = k
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.flip()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.flip()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(QPen(QColor(T["fg"]), 1.4) if self.hasFocus() else Qt.NoPen)
        p.setBrush(mix(T["line"], self.colour, self.k))
        p.drawRoundedRect(QRectF(1, 1, 42, 24), 12, 12)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        stretch = math.sin(self.k * math.pi) * 6            # в пути шарик чуть вытягивается
        knob = QRectF(3 + self.k * 18 - stretch / 2, 3, 20 + stretch, 20)
        p.drawRoundedRect(knob, 10, 10)
        if self.k > .5:
            p.setOpacity((self.k - .5) * 2)
            icon(p, "check", square(knob.center().x(), 13, 12), self.colour, 3.2)


class Prefs(QWidget):
    def __init__(self, page):
        super().__init__(page)
        self.page, self.tab, self.made, self.sure = page, 0, [], False
        self.slide, self.born, self.turned = 0.0, 0.0, 0.0
        self.tint = QColor(TABS[0][2])          # фон слева перетекает в цвет раздела
        self.name = QLineEdit(self)
        self.name.setAccessibleName("Имя в сети")
        self.name.setMaxLength(40)
        self.name.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.name.textChanged.connect(lambda _: self.update())
        self.name.editingFinished.connect(lambda: page.rename(self.name.text()))
        self.clock = QTimer(self)
        self.clock.setInterval(33)
        self.clock.timeout.connect(self.tick)
        self.hot = None                          # пункт или строка под мышью: ("item", n) либо ("row", n)
        self.setMouseTracking(True)
        self.hide()

    def present(self):
        self.born = time.monotonic()
        self.setGeometry(self.page.rect())
        self.build(0)
        self.slide = 0.0
        self.tint = QColor(TABS[0][2])
        self.show()
        self.raise_()
        self.setFocus()
        self.clock.start()

    def close_(self):
        if self.tab == 3:
            self.page.rename(self.name.text())
        self.clock.stop()
        self.hide()
        self.page.reload()

    def tick(self):
        self.slide = ease(self.slide, float(self.tab))
        self.tint = mix(self.tint.name(), TABS[self.tab][2], .16)
        for item in self.made:
            if isinstance(item, Switch):
                item.step()
        self.update()

    # --- раскладка ---
    def card(self):
        return QRectF((self.width() - WIDE) / 2, (self.height() - HIGH) / 2, WIDE, HIGH)

    def item(self, n):
        card = self.card()
        return QRectF(card.x() + 12, card.y() + 58 + n * STEP, RAIL - 24, 44)

    def stage(self):
        card = self.card()
        high = HIGH - 14 - 10 - len(TABS[self.tab][3]) * ROW - 10        # строки прижаты к низу, остальное — сцене
        return QRectF(card.x() + RAIL, card.y() + 14, card.width() - RAIL - 14, high)

    def row(self, n):
        stage = self.stage()
        return QRectF(stage.x(), stage.bottom() + 10 + n * ROW, stage.width(), ROW)

    def pill(self, words, slot, glyph, fill="card", ink="fg"):
        button = Round(self, glyph, words, slot, 30, fill, ink, words)
        self.made.append(button)
        button.show()
        return button

    def build(self, tab):
        for old in self.made:
            old.hide()
            old.deleteLater()
        if tab != self.tab:
            self.turned = time.monotonic()
        self.made, self.tab, self.sure = [], tab, False
        colour = TABS[tab][2]
        self.name.setVisible(tab == 3)
        for n, (key, _, title, extra) in enumerate(TABS[tab][3]):
            box = self.row(n)
            right, middle = int(box.right()) - 14, int(box.center().y())
            if key == "!name":
                self.name.setFont(face(13, 700))
                self.name.setStyleSheet(f"QLineEdit {{ background: {T['card']}; border: 1px solid {T['line']}; "
                                        f"border-radius: 16px; color: {T['fg']}; padding: 0 14px; }} "
                                        f"QLineEdit:focus {{ border: 1px solid {colour}; }}")
                self.name.setText(self.page.engine.name)
                self.name.setGeometry(right - 200, middle - 16, 200, 32)
            elif key.startswith("!"):
                if key != "!ips" or self.page.box.host.settings.get("chat_ips"):
                    glyph = {"!folder": "folder", "!wipe": "trash"}.get(key, "x")
                    button = self.pill(extra, lambda key=key: self.act(key), glyph)
                    button.setProperty("key", key)
                    button.move(right - button.width(), middle - 15)
            else:
                switch = Switch(self, title, on(self.page.box.host.settings, key), colour,
                                lambda value, key=key: self.page.set_pref(key, value))
                switch.move(right - 44, middle - 13)
                switch.show()
                self.made.append(switch)
        shut = Round(self, "x", "Закрыть", self.close_, 28, "card")
        self.made.append(shut)
        shut.move(int(self.card().right()) - 50, int(self.card().y()) + 24)
        shut.show()
        self.update()

    def act(self, key):
        button = next(b for b in self.made if b.property("key") == key)
        if key == "!wipe" and not self.sure:                 # стирание — только со второго нажатия
            self.sure = True
            right, y = button.x() + button.width(), button.y()
            button.hide()
            button.setProperty("key", "")
            fresh = self.pill("Точно стереть?", lambda: self.act(key), "trash", "ac", "on")
            fresh.setProperty("key", key)
            return fresh.move(right - fresh.width(), y)
        self.page.tidy(key[1:])
        if key != "!folder":
            next(b for b in self.made if b.property("key") == key).hide()

    def resizeEvent(self, _):
        if self.isVisible():
            self.build(self.tab)

    def mousePressEvent(self, event):
        at = event.position()
        if not self.card().contains(at):                     # щелчок мимо — закрыть
            return self.close_()
        for n in range(len(TABS)):
            if self.item(n).contains(at):
                if self.tab == 3:
                    self.page.rename(self.name.text())
                return self.build(n)
        if self.item(len(TABS)).contains(at):
            self.close_()
            return self.page.space.present()
        switches = [i for i in self.made if isinstance(i, Switch)]
        for n, switch in enumerate(switches):                # нажать можно на всю строку
            if self.row(n).contains(at):
                return switch.flip()

    def mouseMoveEvent(self, event):
        at, rows = event.position(), TABS[self.tab][3]
        hot = next((("item", n) for n in range(len(TABS) + 1) if self.item(n).contains(at)), None) or \
            next((("row", n) for n, (key, *_) in enumerate(rows) if not key.startswith("!") and self.row(n).contains(at)), None)
        if hot != self.hot:
            self.hot = hot
            self.setCursor(Qt.PointingHandCursor if hot else Qt.ArrowCursor)
            self.update()

    def leaveEvent(self, _):
        self.hot = None
        self.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close_()

    # --- рисунок ---
    def paintEvent(self, _):
        p = painter(self)
        now = time.monotonic()
        p.fillRect(self.rect(), QColor(0, 0, 0, int(150 * min(1.0, (now - self.born) / .22))))
        card = self.card()
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(card, 28, 28)
        self.rail(p, card)
        title, glyph, colour, rows = TABS[self.tab]
        stage = self.stage()
        shade = QLinearGradient(stage.topLeft(), stage.bottomRight())
        shade.setColorAt(0, mix(T["card"], colour, .24))
        shade.setColorAt(1, mix(T["card"], colour, .07))
        p.setPen(Qt.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(stage, 22, 22)
        p.save()
        shape = QPainterPath()
        shape.addRoundedRect(stage, 22, 22)
        p.setClipPath(shape)
        dot = QColor(colour)
        dot.setAlphaF(.22)
        p.setBrush(dot)
        for x in range(int(stage.x()) + 14, int(stage.right()), 22):          # мелкий узор сцены
            for y in range(int(stage.y()) + 14, int(stage.bottom()), 22):
                p.drawEllipse(square(x, y, 2.4))
        shift = (1 - min(1.0, (now - self.turned) / .25)) ** 2 * 18
        p.translate(0, shift)
        (self.show_notice, self.show_privacy, self.show_stickers, self.show_me)[self.tab](p, stage, colour, now)
        p.restore()
        for n, (key, mark, name, extra) in enumerate(rows):
            if self.hot == ("row", n):
                p.setPen(Qt.NoPen)
                p.setBrush(mix(T["card"], T["fg"], .06))
                p.drawRoundedRect(self.row(n).adjusted(2, 2, -2, -2), 16, 16)
            self.line(p, self.row(n), key, mark, name, extra, colour, n == len(rows) - 1)

    def rail(self, p, card):
        now = time.monotonic()
        panel = QRectF(card.x() + 6, card.y() + 6, RAIL - 16, card.height() - 12)
        tint = self.tint.name()
        shade = QLinearGradient(panel.topLeft(), panel.bottomRight())
        shade.setColorAt(0, mix(T["card"], tint, .05))
        shade.setColorAt(1, mix(T["card"], tint, .22))
        p.setPen(Qt.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(panel, 23, 23)
        text(p, QRectF(card.x() + 24, card.y() + 22, 150, 26), "Настройки", 17, T["fg"], 900,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        colour = TABS[self.tab][2]
        pick = self.item(0).translated(0, self.slide * STEP)          # подсветка скользит к разделу
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 16))
        p.drawRoundedRect(pick.translated(0, 3), 16, 16)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(pick, 16, 16)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(pick.right() - 8, pick.y() + 15, 3, 16), 1.5, 1.5)
        for n, (title, glyph, own, _) in enumerate(TABS):
            box = self.item(n)
            chosen = n == self.tab
            p.setPen(Qt.NoPen)
            hot = self.hot == ("item", n) and not chosen
            if hot:                                              # отзывается под мышью, как кнопка
                p.setBrush(mix(T["card"], own, .18))
                p.drawRoundedRect(box, 16, 16)
            p.setBrush(QColor(own) if chosen else QColor(T["card"]))
            p.drawRoundedRect(QRectF(box.x() + 8, box.y() + 6, 32, 32), 11, 11)
            icon(p, glyph, square(box.x() + 24, box.y() + 22, 18), "#FFFFFF" if chosen else own, 2.1)
            text(p, QRectF(box.x() + 50, box.y(), box.width() - 56, box.height()), title, 13,
                 T["fg" if chosen or hot else "mu"], 800 if chosen else 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        box = self.item(len(TABS))                       # «Память» открывается отдельным экраном
        hot = self.hot == ("item", len(TABS))
        p.setPen(Qt.NoPen)
        if hot:
            p.setBrush(mix(T["card"], "#3B8BD4", .18))
            p.drawRoundedRect(box, 16, 16)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(box.x() + 8, box.y() + 6, 32, 32), 11, 11)
        icon(p, "disk", square(box.x() + 24, box.y() + 22, 18), "#3B8BD4", 2.1)
        text(p, QRectF(box.x() + 50, box.y(), box.width() - 56, box.height()), "Память", 13, T["fg" if hot else "mu"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        icon(p, "reply", square(box.right() - 12, box.center().y(), 13), T["fg" if hot else "mu"], 2)
        # персонаж раздела: выпрыгивает при переходе и тихонько дышит
        pop = min(1.0, (now - max(self.turned, self.born)) / .35)
        size = 82 * (1 + math.sin(pop * math.pi) * .14) * (.6 + .4 * pop)
        middle, floor = panel.center().x(), panel.bottom() - 8
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 20))
        p.drawEllipse(QRectF(middle - 30, floor - 12, 60, 9))
        hop = math.sin(now * 2.2) * 2
        stick.paint(p, PALS[self.tab], QRectF(middle - size / 2, floor - size + hop, size, size), None, now)

    def line(self, p, box, key, mark, name, extra, colour, last):
        p.setPen(Qt.NoPen)
        p.setBrush(mix(T["card"], colour, .14))
        p.drawRoundedRect(QRectF(box.x() + 8, box.center().y() - 17, 34, 34), 12, 12)
        icon(p, mark, square(box.x() + 25, box.center().y(), 18), colour, 2.1)
        hint = "" if key.startswith("!") else extra
        if key == "!ips":
            saved = self.page.box.host.settings.get("chat_ips") or []
            hint = ", ".join(saved[-2:]) if saved else "Пока ни одного"
        elif key == "!folder":
            hint = "Папка «Messenger» в загрузках"
        elif key == "!wipe":
            hint = "У собеседников останется"
        text(p, QRectF(box.x() + 54, box.y() + (9 if hint else 18), 250, 18), name, 13, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if hint:
            text(p, QRectF(box.x() + 54, box.y() + 28, 260, 16), hint, 11, T["mu"], 500,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        if not last:
            p.setPen(QPen(QColor(T["line"]), 1))
            p.drawLine(int(box.x()) + 54, int(box.bottom()), int(box.right()) - 10, int(box.bottom()))

    def value(self, key):
        return on(self.page.box.host.settings, key)

    def bubble(self, p, box, colour, radius=18):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 24))
        p.drawRoundedRect(box.translated(0, 4), radius, radius)
        p.setBrush(QColor(colour))
        p.drawRoundedRect(box, radius, radius)

    def show_notice(self, p, stage, colour, now):
        """Уведомление, каким оно всплывёт."""
        live, loud = self.value("notify"), self.value("sound")
        from .toast import paint_drop, wide_for          # тот же рисунок, что и на экране
        words = "Макет готов, глянь 👀" if self.value("preview") else "Новое сообщение"
        t = min(1.0, (now % 4) / .82) if live else 1.0
        toast = QRectF(stage.center().x() - 145, stage.center().y() - 34, 290, 54)
        p.setOpacity(1 if live else .4)
        paint_drop(p, t, stage.center().x(), toast.y(), "Марат", words, wide_for("Марат", words))
        p.setOpacity(1)
        if not live:
            tag = QRectF(stage.center().x() - 46, toast.center().y() - 14, 92, 28)
            self.bubble(p, tag, T["fg"], 14)
            text(p, tag, "Тишина", 12, T["card"], 800)
        # кулачок стучит, пока звук включён
        knock = math.sin(now * 16) * 5 if loud and (now % 2) < .5 else 0
        spot = QRectF(stage.right() - 56, stage.bottom() - 54 + knock * .4, 40, 40)
        self.bubble(p, spot, colour if loud else T["soft"], 14)
        icon(p, "knock", square(spot.center().x() + knock * .3, spot.center().y(), 22), "#FFFFFF" if loud else T["mu"], 2)

    def show_privacy(self, p, stage, colour, now):
        """Что видит собеседник."""
        left, top = stage.x() + 22, stage.y() + 18
        text(p, QRectF(left, top - 6, 220, 16), "Так это видит собеседник", 10, T["mu"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        mine = QRectF(stage.right() - 214, top + 20, 192, 40)
        self.bubble(p, mine, mix(T["card"], colour, .34).name())
        text(p, QRectF(mine.x() + 14, mine.y(), 120, mine.height()), "Скоро буду", 12, T["fg"], 700,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        read = self.value("receipts")
        icon(p, "checks", square(mine.right() - 22, mine.y() + 24, 18), colour if read else T["mu"], 2.6)
        writing = self.value("typing")
        dots = QRectF(left, top + 72, 68, 34)
        p.setOpacity(1 if writing else .3)
        self.bubble(p, dots, T["card"], 17)
        for i in range(3):
            up = max(0.0, math.sin(now * 5 - i * .8)) * 5 if writing else 0
            p.setBrush(QColor(T["mu"]))
            p.drawEllipse(square(dots.x() + 20 + i * 14, dots.center().y() - up, 7))
        p.setOpacity(1)
        auto = self.value("autofile")
        tile = QRectF(stage.right() - 150, top + 72, 128, 38)
        self.bubble(p, tile, T["card"], 14)
        spin = (now % 2.4) / 2.4
        icon(p, "check" if auto and spin > .6 else "clip", square(tile.x() + 20, tile.center().y(), 16), colour, 2.4)
        text(p, QRectF(tile.x() + 36, tile.y() + 5, 88, 15), "макет.cdr", 11, T["fg"], 800,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        bar = QRectF(tile.x() + 36, tile.y() + 25, 78, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["line"]))
        p.drawRoundedRect(bar, 2, 2)
        if auto:
            p.setBrush(QColor(colour))
            p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * min(1.0, spin / .6), 4), 2, 2)

    def show_stickers(self, p, stage, colour, now):
        """Настоящий стикер: клеится по кругу, рядом подсказка по эмодзи."""
        since = now % 3.4 if self.value("peel") else None
        stick.paint(p, "cat:1", QRectF(stage.x() + 30, stage.center().y() - 66, 132, 132), since, now)
        tips = self.value("suggest")
        field = QRectF(stage.right() - 190, stage.bottom() - 58, 166, 36)
        self.bubble(p, field, T["card"], 18)
        text(p, QRectF(field.x() + 16, field.y(), 60, field.height()), "😂", 15, T["fg"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        if int(now * 2) % 2 == 0:
            p.setBrush(QColor(colour))
            p.drawRect(QRectF(field.x() + 42, field.y() + 10, 2, 16))
        if tips:
            strip = QRectF(field.x(), field.y() - 72, field.width(), 62)
            self.bubble(p, strip, T["card"], 18)
            for i, sid in enumerate(("cat:1", "ghost:1", "heart:1")):
                hop = max(0.0, math.sin(now * 3 - i * .7)) * 4
                stick.paint(p, sid, QRectF(strip.x() + 8 + i * 52, strip.y() + 8 - hop, 46, 46), None, 0)

    def show_me(self, p, stage, colour, now):
        """Визитка: таким тебя видят в сети."""
        plate = QRectF(stage.center().x() - 140, stage.center().y() - 58, 280, 116)
        p.save()
        p.translate(plate.center())
        p.rotate(math.sin(now * 1.3) * 1.6)
        p.translate(-plate.center())
        self.bubble(p, plate, T["card"], 22)
        name = self.name.text().strip() or self.page.engine.name
        p.setBrush(QColor(colour))
        p.drawRoundedRect(QRectF(plate.x() + 18, plate.y() + 20, 56, 56), 19, 19)
        text(p, QRectF(plate.x() + 18, plate.y() + 20, 56, 56), name[:1].upper(), 24, "#FFFFFF", 900)
        p.setBrush(QColor("#2FA372"))
        p.drawEllipse(square(plate.x() + 70, plate.y() + 72, 13))
        text(p, QRectF(plate.x() + 90, plate.y() + 25, 176, 24), name, 16, T["fg"], 900,
             align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        ip = self.page.engine.ips[0] if self.page.engine.ips else "нет сети"
        text(p, QRectF(plate.x() + 90, plate.y() + 52, 176, 18), ip, 12, T["mu"], 600, align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(plate.x() + 18, plate.bottom() - 30, 244, 16), "Так тебя видят соседи", 10, T["mu"], 600,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        p.restore()
