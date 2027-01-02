"""Тумблер «Оставлять после выхода» в шапке инструмента и карточка с тремя шагами.

Сам процесс без окна живёт в background.py, здесь только то, что видит человек: капсула справа в шапке Dock,
виджетов, персонажа и HotKey, а по нажатию карточка «включи тумблер → выйди из LOVI → всё на месте»."""
from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFontMetricsF, QPainter, QPen, QPixmap, QTransform
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import background, menusigns, voiceparts
from .hotkey.art import trace
from .prefs.kit import glass_switch
from .studio import SIDE, TOP, face, text
from .toolparts import painter
from .widgets import Knobs, T, animate, reduced_motion

ICONS = {
    **menusigns.PARTS,
    "yes": "M5 12.5l4.5 4.5L19 7", "no": "M6 6l12 12M18 6L6 18",
    "toggle": "M8 7h8a5 5 0 0 1 0 10H8a5 5 0 0 1 0-10zM16 10a2 2 0 1 0 0 4a2 2 0 1 0 0-4z",
    "out": "M14 4H5v16h9M10 12h11M17 8l4 4l-4 4", "desk": "M3 4h18v12H3zM8 20h8M12 16v4M7 12.5h10",
    "next": "M9 5l7 7l-7 7", "pc": "M4 5.5l7-1v7H4zM13 4.2l7-1v8.3h-7zM4 13h7v6.5l-7-1zM13 13h7v7.8l-7-1z"}

#        в капсуле и карточке   когда остаётся       когда нет           чего не хватает
PARTS = {"dock": ("Dock", "Dock на месте", "Dock исчезнет", "Сначала включи «Показывать Dock»"),
         "widgets": ("виджеты", "Виджеты на месте", "Виджеты исчезнут", "Сначала поставь виджет на стол"),
         "pet": ("персонажа", "Персонаж гуляет", "Персонаж уйдёт", "Сначала выпусти персонажа"),
         "hotkey": ("HotKey", "Клавиши работают", "Клавиши молчат", "Пока нет включённых сценариев")}

# всплывающая подсказка: где остаётся, когда и зачем
WHY = {"dock": "Где: Dock остаётся на экране.\nКогда: ты полностью вышел из LOVI, а не просто свернул окно.\n"
               "Зачем: запускать программы из Dock, не держа всю LOVI открытой.",
       "widgets": "Где: виджеты остаются на рабочем столе.\nКогда: ты полностью вышел из LOVI, а не просто свернул окно.\n"
                  "Зачем: видеть время, погоду и остальное, не держа всю LOVI открытой.",
       "pet": "Где: персонаж продолжает гулять по экрану.\nКогда: ты полностью вышел из LOVI, а не просто свернул окно.\n"
              "Зачем: компания остаётся, а вся LOVI не занимает память.",
       "hotkey": "Где: твои горячие клавиши работают во всей системе.\nКогда: ты полностью вышел из LOVI, а не просто свернул окно.\n"
                 "Зачем: запускать сценарии, не держа всю LOVI открытой."}
BOOT_WHY = ("Когда включаешь компьютер, запустится только то, что включено выше, без окна LOVI. "
            "Остальная программа откроется, когда сам нажмёшь на значок.")


def icon(p, name, box, colour, width=1.9):
    k = min(box.width(), box.height()) / 24
    p.save()
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(colour), max(1.4, width * k), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    move = QTransform().translate(box.center().x() - 12 * k, box.center().y() - 12 * k).scale(k, k)
    p.drawPath(move.map(trace(ICONS[name])))
    p.restore()


def plate(p, box, colour, radius):
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colour))
    p.drawRoundedRect(box, radius, radius)


def working(part, host):
    """Есть ли чему оставаться: выключенный док или пустой стол жить без LOVI не будут."""
    if part == "dock" and getattr(host, "dock", None) is not None:
        return bool(host.dock.state["on"])
    if part in ("widgets", "pet") and getattr(host, "desk", None) is not None:
        state = host.desk.state
        return bool(state["pet"]["on"] if part == "pet" else state["on"] and state["all"])
    return background.alive({**host.settings, background.KEY: [part]}) == [part]


def kept(part, host):
    return part in background.picked(host.settings)


def set_kept(part, host, on):
    now = [p for p in background.picked(host.settings) if p != part] + ([part] if on else [])
    host.set_option(background.KEY, [p for p in background.PARTS if p in now])
    if not now and host.settings.get(background.BOOT):
        set_boot(host, False)


def booting(host):
    s = host.settings
    return bool(s.get(background.BOOT) and s.get("autostart") and background.picked(s))


def set_boot(host, on):
    """С компьютером запускать только выбранное. Выключили — автозапуск становится таким, каким был."""
    if on:
        if not host.settings.get(background.BOOT):
            host.set_option(background.BOOT + "_was", bool(host.settings.get("autostart")))
        host.set_option(background.BOOT, True)
        auto = True
    else:
        host.set_option(background.BOOT, False)
        auto = bool(host.settings.get(background.BOOT + "_was", host.settings.get("autostart")))
    host.set_autostart(auto)
    switch = getattr(host, "auto_switch", None)          # тот же выбор в настройках не должен врать
    if switch is not None:
        switch.blockSignals(True)
        switch.setChecked(auto)
        switch.slide(auto)
        switch.blockSignals(False)


class Chip(QAbstractButton):
    """Капсула в шапке: значок, «Оставлять …» и тумблер. Нажали — открылась карточка; по тумблеру — ещё и переключили."""
    HIGH, KNOB = 40, 40

    def __init__(self, page, part):
        super().__init__(page)
        self.page, self.part, self.card, self.at = page, part, None, QPointF()
        self.knobs = Knobs(self)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(self.press)
        self.fit()
        if not background.supported():
            self.hide()

    @property
    def host(self):
        return self.page.box.host

    def words(self):
        return f"Оставлять {PARTS[self.part][0]}"

    def fit(self):
        self.setFixedSize(int(QFontMetricsF(face(13, 700)).horizontalAdvance(self.words())) + 108, self.HIGH)
        self.setToolTip(WHY[self.part])
        self.setAccessibleName(self.words() + " после выхода из LOVI")

    def set_part(self, part):
        if part != self.part:
            self.part = part
            self.fit()
            self.shut()
            self.update()

    def switch_box(self):
        return QRectF(self.width() - self.KNOB - 10, (self.height() - 22) / 2, self.KNOB, 22)

    def mousePressEvent(self, event):
        self.at = event.position()
        super().mousePressEvent(event)

    def press(self):
        if self.switch_box().adjusted(-6, -9, 10, 9).contains(self.at):
            self.flip()
        self.at = QPointF()
        self.open()

    def flip(self):
        on = not kept(self.part, self.host)
        set_kept(self.part, self.host, on)
        if on:
            self.rouse()
        self.update()

    def rouse(self):
        """Просили оставить то, что выключено: включаем, чтобы от человека хватило одного тапа."""
        page = self.page
        if self.part == "dock":
            if not page.dock.state["on"]:
                page.power.click()
        elif self.part == "pet":
            if not page.desk.state["pet"]["on"]:
                page.desk.pet_set(on=True)
                page.sync()
        elif self.part == "widgets":
            if page.desk.state["all"] and not page.desk.state["on"]:
                page.desk.turn(True)
                page.sync()

    def open(self):
        if self.card is None:
            self.card = Card(self)
        self.card.appear()
        self.update()

    def shut(self):
        if self.card is not None:
            self.card.hide()

    def paintEvent(self, _):
        p = painter(self)
        on = kept(self.part, self.host)
        plate(p, QRectF(self.rect()), voiceparts.cool(), self.height() / 2)
        if self.hasFocus() or self.underMouse():
            p.setPen(voiceparts.pick(1.6, 1.0 if self.hasFocus() else .7))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 19, 19)
        icon(p, self.part, QRectF(14, 11, 18, 18), T["ac"] if on else T["mu"])
        text(p, QRectF(40, 0, self.width() - 92, self.height()), self.words(), 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        glass_switch(p, self.switch_box(), self.knobs.at("on", on))


class Card(QWidget):
    """Карточка поверх инструмента: что включить, что сделать потом и что останется."""
    WIDE, HIGH = 480, 344

    def __init__(self, chip):
        super().__init__(chip.page)
        self.chip, self.t, self.knob, self.spots, self.beat = chip, 1.0, 0.0, {}, 0.0
        self.knobs = Knobs(self)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.timer = QTimer(self)
        self.timer.setInterval(33)
        self.timer.timeout.connect(self.tick)
        chip.page.installEventFilter(self)
        self.hide()

    def appear(self):
        fresh = not self.isVisible()
        self.setGeometry(self.chip.page.rect())
        move = fresh and not reduced_motion()
        if fresh:
            self.knob = 1.0 if kept(self.chip.part, self.chip.host) else 0.0
            self.t = 0.0 if move else 1.0          # до show: иначе первый кадр целиком, потом пропал и проявился
        self.show()
        self.raise_()
        self.setFocus()
        self.timer.start()
        if move:
            animate(self, 0.0, 1.0, 260, self.rise)

    def rise(self, value):
        self.t = float(value)
        self.update()

    def tick(self):
        goal = 1.0 if kept(self.chip.part, self.chip.host) else 0.0
        self.knob = goal if reduced_motion() else self.knob + (goal - self.knob) * .35
        self.beat = 0.0 if reduced_motion() else (self.beat + 33 / 1600) % 1
        self.update()

    def hideEvent(self, event):
        self.timer.stop()
        self.chip.update()
        super().hideEvent(event)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(obj.rect())
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            return self.hide()
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            return self.act("main")
        super().keyPressEvent(event)

    def box(self):
        w, h = min(self.WIDE, self.width() - 24), self.HIGH
        return QRectF((self.width() - w) / 2, max(TOP, (self.height() - h) / 2), w, h)

    def spot(self, at):
        return next((name for name, box in self.spots.items() if box.contains(at)), None)

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.spot(event.position()) else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        at = event.position()
        name = self.spot(at)
        if name:
            self.act(name)
        elif not self.box().contains(at):
            self.hide()

    def act(self, name):
        part, host = self.chip.part, self.chip.host
        if name == "shut":
            return self.hide()
        if name in ("main", "step1"):
            self.chip.flip()
        elif name == "boot" and background.picked(host.settings):
            set_boot(host, not booting(host))
        elif name == "step2" and kept(part, host) and working(part, host):
            self.hide()
            return host.ask_quit()
        self.chip.update()
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        shade = QColor(T["bg"])
        shade.setAlphaF(.82 * self.t)
        p.fillRect(self.rect(), shade)
        if self.t >= 1.0:
            return self.content(p)
        # пока выезжает — сначала рисуем целиком в картинку: кнопки внутри не проявляются вразнобой
        ratio = self.devicePixelRatioF()
        picture = QPixmap(self.size() * ratio)
        picture.setDevicePixelRatio(ratio)
        picture.fill(Qt.transparent)
        inner = QPainter(picture)
        inner.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        self.content(inner)
        inner.end()
        p.setOpacity(self.t)
        p.drawPixmap(QPointF(0, (1 - self.t) * 12), picture)

    def content(self, p):
        part, host = self.chip.part, self.chip.host
        on = kept(part, host)
        alive = working(part, host)
        name, stays, goes, lack = PARTS[part]
        card = self.box()
        plate(p, card, T["bg"], 24)
        p.setPen(QPen(QColor(T["line"]), 1.2))
        p.setBrush(Qt.NoBrush)
        p.drawRoundedRect(card, 24, 24)
        x, y, w = card.left() + 18, card.top() + 14, card.width() - 36
        self.spots = {}
        text(p, QRectF(x + 2, y, w - 40, 26), "Когда выйдешь из LOVI", 14, T["fg"], 800, display=True, align=Qt.AlignLeft | Qt.AlignVCenter)
        shut = QRectF(x + w - 26, y, 26, 26)
        icon(p, "no", shut.adjusted(5, 5, -5, -5), T["mu"], 2.2)
        self.spots["shut"] = shut

        hero = QRectF(x, y + 36, w, 76)
        plate(p, hero, T["card"], 20)
        tile = QRectF(hero.left() + 14, hero.top() + 14, 48, 48)
        plate(p, tile, T["ac"] if on else voiceparts.cool(), 15)
        icon(p, part, tile.adjusted(11, 11, -11, -11), T["on"] if on else T["fg"])
        text(p, QRectF(tile.right() + 14, hero.top() + 17, w - 170, 22), self.chip.words(), 16, T["fg"], 800, display=True, align=Qt.AlignLeft | Qt.AlignVCenter)
        line = (lack if on and not alive else "Не закроется вместе с LOVI" if on else "Сейчас закроется вместе с LOVI")
        colour = T["ac"] if on else T["mu"]
        icon(p, "yes" if on and alive else "no" if not on else "next", QRectF(tile.right() + 14, hero.top() + 45, 13, 13), colour, 2.4)
        text(p, QRectF(tile.right() + 32, hero.top() + 42, w - 188, 19), line, 12, colour, 700, align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)
        switch = QRectF(hero.right() - 74, hero.center().y() - 17, 60, 34)
        if not on and not reduced_motion():                      # «нажми сюда»
            ring = QColor(T["ac"])
            ring.setAlphaF(.7 * (1 - self.beat))
            grow = 10 * self.beat
            p.setPen(QPen(ring, 2))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(switch.adjusted(-grow, -grow, grow, grow), 17 + grow, 17 + grow)
        glass_switch(p, switch, max(0.0, min(1.0, self.knob)))
        self.spots["main"] = switch.adjusted(-8, -8, 8, 8)

        top, cell = hero.bottom() + 10, (w - 32) / 3
        steps = (("toggle", "Тумблер включён" if on else "Включи тумблер", "done" if on else "now"),
                 ("out", "Выйди из LOVI" + ("\nнажми здесь" if on and alive else ""), "now" if on and alive else ""),
                 ("desk", stays if on and alive else goes, "" if on and alive else "no"))
        for n, (sign, words, how) in enumerate(steps):
            box = QRectF(x + n * (cell + 16), top, cell, 112)
            p.setOpacity(.42 if how == "no" else 1)
            if how == "now":
                wash = QColor(T["ac"])
                wash.setAlphaF(.08)
                plate(p, box, wash, 18)
                p.setPen(QPen(QColor(T["ac"]), 1.6, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRoundedRect(box.adjusted(1, 1, -1, -1), 17, 17)
            disc = QRectF(box.center().x() - 23, box.top() + 12, 46, 46)
            plate(p, disc, T["ac"] if how == "now" else voiceparts.cool(), 23)
            icon(p, sign, disc.adjusted(12, 12, -12, -12), T["on"] if how == "now" else T["fg"])
            badge = QRectF(disc.left() - 5, disc.top() - 4, 20, 20)
            plate(p, badge, T["ac"] if how == "done" else T["fg"], 10)
            if how == "done":
                icon(p, "yes", badge.adjusted(4, 4, -4, -4), T["on"], 3.4)
            else:
                text(p, badge, str(n + 1), 11, T["bg"], 800)
            for row, one in enumerate(words.split("\n")):
                text(p, QRectF(box.left() + 3, disc.bottom() + 9 + row * 16, box.width() - 6, 16), one, 12 if not row else 11,
                     T["fg"] if not row else T["ac"], 700 if not row else 600)
            p.setOpacity(1)
            if n:
                icon(p, "next", QRectF(box.left() - 14, box.center().y() - 6, 12, 12), T["mu"], 2.4)
            if n < 2:
                self.spots[f"step{n + 1}"] = box

        able = bool(background.picked(host.settings))
        boot = QRectF(x, top + 122, w, 58)
        p.setOpacity(1 if able else .45)
        plate(p, boot, T["card"], 18)
        icon(p, "pc", QRectF(boot.left() + 16, boot.center().y() - 10, 20, 20), T["fg"])
        text(p, QRectF(boot.left() + 50, boot.top() + 11, w - 130, 18), "Включать вместе с компьютером", 13, T["fg"], 700, align=Qt.AlignLeft | Qt.AlignVCenter)
        text(p, QRectF(boot.left() + 50, boot.top() + 30, w - 130, 17), "Только выбранное, без окна LOVI" if booting(host) else "Необязательно", 11, T["mu"], 500,
             align=Qt.AlignLeft | Qt.AlignVCenter)
        mini = QRectF(boot.right() - 62, boot.center().y() - 13, 46, 26)
        glass_switch(p, mini, self.knobs.at("boot", booting(host)), enabled=able)
        if able:
            self.spots["boot"] = mini.adjusted(-8, -8, 8, 8)


# --- в настройках «Система» ------------------------------------------------------
def section(host, tone):
    """Всё то же, что капсулы в шапках, одной карточкой: что остаётся работать после выхода из LOVI."""
    from . import clip, prefs

    class Row(prefs.SwitchRow):
        def __init__(self, part, name, top=True):
            super().__init__("dot", name, "", False, top=top)
            self.part = part
            self.setToolTip(WHY[part])

        def paintEvent(self, event):
            super().paintEvent(event)
            p = painter(self)
            plate(p, QRectF(0, 14, 32, 32), voiceparts.fill(), 10)
            icon(p, self.part, QRectF(8, 22, 16, 16), T["mu"])

    class Section(prefs.Card):
        def __init__(self):
            super().__init__("power", "После выхода из LOVI", "Что продолжит работать без основной программы", tone)
            self.rows = {}
            shown = [row for row in (("dock", "Dock"), ("widgets", "Виджеты"), ("pet", "Персонаж"), ("hotkey", "HotKey"))
                     if row[0] in background.PARTS]              # на Mac Dock не предлагаем
            for n, (part, name) in enumerate(shown):
                row = self.rows[part] = Row(part, name, top=n > 0)
                row.toggled.connect(lambda on, part=part: self.keep(part, on))
                self.add(row)
            self.boot = prefs.SwitchRow("power", "Включать вместе с компьютером", "", False)
            self.boot.setToolTip(BOOT_WHY)
            self.boot.toggled.connect(self.start)
            self.add(self.boot)
            self.sync()

        def keep(self, part, on):
            set_kept(part, host, on)
            self.sync()

        def start(self, on):
            set_boot(host, on)
            self.sync()

        def put(self, row, on, note):
            row.blockSignals(True)
            row.setChecked(on)
            row.slide(on)
            row.blockSignals(False)
            row.note = note
            row.update()

        def sync(self):
            for part, row in self.rows.items():
                _, stays, _, lack = PARTS[part]
                on = kept(part, host)
                note = "Закроется вместе с LOVI" if not on else stays if working(part, host) else lack
                self.put(row, on, note)
            able = bool(background.picked(host.settings)) and clip.can_autostart()
            self.put(self.boot, booting(host),
                     "Только выбранное, без окна LOVI" if able else
                     "Сначала включи хотя бы один пункт выше" if clip.can_autostart() else
                     "Работает только в установленной программе")
            self.boot.setEnabled(able)

        def showEvent(self, event):
            self.sync()
            super().showEvent(event)

    return Section()


# --- в шапке инструмента -----------------------------------------------------
def place(page):
    """Капсула встаёт справа в строке названия."""
    chip = page.alone
    chip.move(page.width() - SIDE - chip.width(), TOP)
    chip.raise_()
    if chip.card is not None and chip.card.isVisible():
        chip.card.raise_()


def room(page, wide):
    """Сколько места остаётся подсказке под названием: капсулу не задеваем."""
    chip = getattr(page, "alone", None)
    return wide if chip is None or chip.isHidden() else min(wide, chip.x() - SIDE - 66)


__all__ = ["Chip", "Card", "section", "place", "room", "working", "kept", "set_kept", "set_boot", "booting"]
