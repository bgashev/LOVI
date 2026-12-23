"""«Текст с экрана»: настройки и кнопка захвата."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QPushButton, QWidget

from .. import voiceparts
from ..parts import font
from ..studio import TOP, FullPage
from ..toolparts import heading, painter
from ..voiceparts import header, place_header
from ..widgets import T
from . import engine, glyphs, service

SIDE = 22
WIDE, ROW, GAP = 640, 64, 8
ROWS = (("key", "Горячая клавиша", "в любой программе"),
        ("ai", "Уточнять с LOVI AI", "на быстром ПК тихо поправит готовый результат"),
        ("lang", "Языки", "чем меньше отмечено, тем точнее"),
        ("copy", "Сразу копировать", "текст уже в буфере, когда появляется карточка"),
        ("qr", "Читать QR-коды", "покажу, что в них зашито"),
        ("line", "Склеивать переносы", "для абзацев из узких колонок"),
        ("chat", "В LOVI AI", "в самом чате то же делает «/текст»"))
SWITCHES = {"ai": ("screentext_smart", True), "copy": ("screentext_copy", True), "qr": ("screentext_qr", True),
            "line": ("screentext_join", False)}


class Rows(QWidget):
    """Молочные плашки: значок по эталону, подпись и общая капсула справа."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        self.hits = []
        self.focus = -1
        self.recording = False   # ждём своё сочетание клавиш
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName("Настройки захвата")

    @property
    def settings(self):
        return self.page.box.host.settings

    def paintEvent(self, _):
        p = painter(self)
        self.hits = []
        for i, (kind, title, hint) in enumerate(ROWS):
            box = QRectF(0, i * (ROW + GAP), self.width(), ROW)
            p.setPen(Qt.NoPen)
            p.setBrush(voiceparts.cool())
            p.drawRoundedRect(box, 22, 22)
            p.drawImage(QRectF(box.left() + 10, box.top() + 9, 46, 46), glyphs.art(kind))
            p.setPen(QColor(T["fg"]))
            p.setFont(font(13))
            p.drawText(QRectF(68, box.top() + 13, 330, 19), Qt.AlignLeft | Qt.AlignVCenter, title)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(11, False))
            p.drawText(QRectF(68, box.top() + 33, 360, 17), Qt.AlignLeft | Qt.AlignVCenter, hint)
            right, middle = box.right() - 14, box.center().y()
            if kind == "key":
                current = self.settings.get("screentext_key", "off")
                own = service.custom(current)
                word = "Нажми клавиши…" if self.recording else own[0] if own else "Своё…"
                items = [(("key", k), v[0], k == current and not self.recording)
                         for k, v in service.COMBOS.items() if k == "ctrl_alt_t" or k == current == "f8"]
                items.append((("record", ""), word, bool(own) or self.recording))
                items.append((("key", "off"), service.COMBOS["off"][0], current == "off" and not self.recording))
                self.capsule(p, right, middle, items)
            elif kind == "lang":
                chosen = engine.chosen(self.settings)
                self.capsule(p, right, middle, [(("lang", k), v[0], k in chosen)
                                                for k, v in engine.MODELS.items()])
            elif kind == "chat":
                self.capsule(p, right, middle, [(("chat", ""), "Захватить в чат", False)])
            else:
                self.switch(p, QRectF(right - 42, middle - 12, 42, 24), kind)
        for number, (cell, action) in enumerate(self.hits):
            if number == self.focus and self.hasFocus():
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 1.6))
                p.drawRoundedRect(cell, cell.height() / 2, cell.height() / 2)

    def capsule(self, p, right, middle, items):
        """Одна подложка на всю группу; выбранное под молочной линзой с тонкой кромкой."""
        p.setFont(font(12))
        wides = [p.fontMetrics().horizontalAdvance(word) + 26 for _, word, _ in items]
        left = right - sum(wides) - 8
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(left, middle - 18, sum(wides) + 8, 36), 18, 18)
        x, runs = left + 4, []   # соседние отмеченные — под одной общей линзой
        for i, ((_, _, on), wide) in enumerate(zip(items, wides)):
            if on:
                if runs and i and items[i - 1][2]:
                    runs[-1].setRight(x + wide)
                else:
                    runs.append(QRectF(x, middle - 14, wide, 28))
            x += wide
        tone = QColor(T["ac"])
        tone.setAlpha(130)
        p.setPen(QPen(tone, 1.3))
        p.setBrush(voiceparts.cool())
        for run in runs:
            p.drawRoundedRect(run, 14, 14)
        x = left + 4
        for (action, word, on), wide in zip(items, wides):
            cell = QRectF(x, middle - 14, wide, 28)
            p.setPen(QColor(T["fg" if on or action[0] == "chat" else "mu"]))
            p.drawText(cell, Qt.AlignCenter, word)
            self.hits.append((cell, action))
            x += wide

    def switch(self, p, box, kind):
        key, default = SWITCHES[kind]
        on = bool(self.settings.get(key, default))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac"] if on else T["line"]))
        p.drawRoundedRect(box, 12, 12)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(box.right() - 12 if on else box.left() + 12, box.center().y()), 9, 9)
        self.hits.append((box, ("switch", kind)))

    def hit(self, point):
        return next((action for cell, action in self.hits if cell.contains(point)), None)

    def mouseMoveEvent(self, event):
        self.setCursor(Qt.PointingHandCursor if self.hit(event.position()) else Qt.ArrowCursor)

    def mousePressEvent(self, event):
        action = self.hit(event.position())
        if action:
            self.act(action)

    def keyPressEvent(self, event):
        if self.recording:
            if event.key() == Qt.Key_Escape:
                self.recording = False
                return self.update()
            combo = service.from_qt(event.key(), event.modifiers(), sys.platform == "darwin")
            if combo:
                self.recording = False
                self.act(("key", combo))
            elif event.key() not in (Qt.Key_Control, Qt.Key_Alt, Qt.Key_Shift, Qt.Key_Meta):
                self.page.box.say("Нужно Ctrl, Alt, Shift или Win плюс буква, цифра или пробел; F1–F24 можно одну")
            return
        step = {Qt.Key_Right: 1, Qt.Key_Down: 1, Qt.Key_Left: -1, Qt.Key_Up: -1}.get(event.key())
        if step and self.hits:
            self.focus = (self.focus + step) % len(self.hits)
            self.update()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) \
                and 0 <= self.focus < len(self.hits):
            self.act(self.hits[self.focus][1])
        else:
            super().keyPressEvent(event)

    def act(self, action):
        what, value = action
        host = self.page.box.host
        if what == "record":
            self.recording = True
            service.shared(host).hotkey.stop()   # пока пишем новое, старое не срабатывает
            self.setFocus()
            return self.update()
        if what == "key":
            self.recording = False
            host.set_option("screentext_key", value)
            if value != "off" and not service.shared(host).apply_hotkey():
                self.page.box.say("Эту клавишу занять не получилось")
            elif value == "off":
                service.shared(host).apply_hotkey()
        elif what == "lang":
            chosen = engine.chosen(self.settings)
            chosen = [k for k in engine.MODELS if (k in chosen) != (k == value)]
            if not chosen:
                return self.page.box.say("Хотя бы один язык нужен")
            host.set_option("screentext_langs", chosen)
        elif what == "switch":
            key, default = SWITCHES[value]
            host.set_option(key, not self.settings.get(key, default))
        else:
            host.switch_tab(0)
            chat = host.tools.page
            chat.screen_ask()
            chat.screen_capture()
        self.update()


class ScreenTextPage(FullPage):
    key, title, empty = "screentext", "Текст с экрана", ""
    want, least = (900, 660), (760, 620)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.rows = Rows(self)
        self.grab_btn = QPushButton("  Захватить", self)
        self.grab_btn.setCursor(Qt.PointingHandCursor)
        self.grab_btn.clicked.connect(lambda _=False: self.capture())
        host = box.host
        if "screentext_key" not in host.settings:   # первый заход: включаем клавишу
            host.set_option("screentext_key", "ctrl_alt_t")
            service.shared(host).apply_hotkey()
        self.arrange()

    def capture(self):
        service.shared(self.box.host).capture(hide_app=True)

    def arrange(self):
        if not hasattr(self, "rows"):
            return
        place_header(self, TOP, SIDE)
        wide = min(WIDE, self.width() - 2 * SIDE)
        high = len(ROWS) * (ROW + GAP) - GAP
        left = (self.width() - wide) // 2
        top = TOP + 66 + max(0, (self.height() - TOP - 66 - high - 20) // 2)
        self.rows.setGeometry(left, top, wide, high)
        self.dress()
        self.grab_btn.setFont(heading(13))
        self.grab_btn.setFixedSize(150, 40)
        self.grab_btn.move(self.width() - SIDE - 150, TOP)

    def dress(self):
        """Кнопка перекрашивается вместе с темой и акцентом."""
        self.skin = (T["fg"], T["card"])
        self.grab_btn.setStyleSheet(
            f"QPushButton {{ background: {T['fg']}; color: {T['card']}; border: none; "
            f"border-radius: 20px; padding: 0 20px; font-size: 13px; font-weight: 700; }}")
        self.grab_btn.setIcon(glyphs.icon("scan", T["card"]))

    def paintEvent(self, _):
        if self.skin != (T["fg"], T["card"]):
            self.dress()
        header(painter(self), self.title, self.status(), TOP, SIDE)

    def status(self):
        return "Текст и QR-коды читаются на этом компьютере"

    def refresh(self):
        super().refresh()
        self.arrange()
        self.rows.update()

    def add(self, paths):
        """Картинку можно и бросить: прочитаем её."""
        if paths:
            service.shared(self.box.host).recognize(paths[0])

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return False

    def shutdown(self):
        pass
