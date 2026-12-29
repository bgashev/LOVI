"""«TouchPad»: телефон вместо мыши и тачпада. QR-код, разрешение, настройки."""
import sys
import time

from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QHBoxLayout, QLabel,
                               QVBoxLayout, QWidget)

from .. import bridge, softcode, stats, store, tips
from ..cutoutparts import Go
from ..glide import Glide
from ..shutterpage import Dock
from ..parts import font
from ..studio import FullPage, drop_menu
from ..widgets import T, button
from . import inject, server
from .parts import SWITCH_TEXT, Caption, Plate, dress

IDLE = 45 * 60  # без дела дольше — выключаемся сами
SLIDERS = (("speed", "Скорость курсора", 5, 35), ("scroll", "Прокрутка", 3, 30))
SWITCHES = (("accel", "Ускорение при резком движении"), ("natural", "Естественная прокрутка"),
            ("pinch", "Масштаб щипком"), ("three", "Жесты тремя и четырьмя пальцами"),
            ("haptic", "Вибрация (только Android)"))
BLUETOOTH = ("Без роутера, по Bluetooth: на телефоне включи «Режим модема» (раздачу сети), на "
             "компьютере подключись к телефону как к сети Bluetooth, затем нажми «Обновить» и "
             "выбери новый адрес. Напрямую, без сети, браузер телефона по Bluetooth "
             "подключаться не умеет.")


def own_addresses():
    return bridge.addresses()


class Code(softcode.CodeBox):
    def __init__(self):
        super().__init__(180)


class Phone(QWidget):
    """Силуэт телефона: в нём QR-код. Ждём — расходятся волны, подключён — галочка."""

    def __init__(self, code):
        super().__init__()
        self.code, self.mode, self.clock = code, "off", 0.0
        code.setParent(self)
        self.setMinimumSize(280, 330)
        self.timer = QTimer(self)
        self.timer.setInterval(16)
        self.timer.timeout.connect(self.tick)

    def show_mode(self, mode):
        """off, wait, ask или on."""
        self.mode = mode
        self.timer.start() if mode in ("wait", "ask") and self.isVisible() else self.timer.stop()
        self.update()

    def showEvent(self, _):
        self.show_mode(self.mode)

    def hideEvent(self, _):
        self.timer.stop()

    def tick(self):
        self.clock = (self.clock + .0048) % 1
        self.update()

    def body(self):
        high = min(360.0, self.height() - 12.0)
        wide = max(212.0, high * .56)
        return QRectF((self.width() - wide) / 2, (self.height() - high) / 2, wide, high)

    def resizeEvent(self, _):
        c = self.body().center()
        self.code.move(round(c.x() - self.code.width() / 2), round(c.y() - self.code.height() / 2))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        body = self.body()
        if self.mode in ("wait", "ask"):
            p.setBrush(Qt.NoBrush)
            for k in range(3):
                share = (self.clock + k / 3) % 1
                colour = QColor(T["ac"])
                colour.setAlphaF(.4 * (1 - share))
                p.setPen(QPen(colour, 1.5))
                grow = share * 36
                p.drawRoundedRect(body.adjusted(-grow, -grow * .3, grow, grow * .3), 38 + grow, 38 + grow)
        p.setPen(QPen(QColor(T["fg"]), 5))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(body, 36, 36)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["fg"]))
        p.drawRoundedRect(QRectF(body.center().x() - 30, body.top() + 12, 60, 14), 7, 7)
        p.drawRoundedRect(QRectF(body.center().x() - 36, body.bottom() - 15, 72, 4), 2, 2)
        c = body.center()
        if self.mode == "on":
            p.setBrush(QColor(T["ok"]))
            p.drawEllipse(c, 46, 46)
            p.setPen(QPen(QColor("#FFFFFF"), 7, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(c.x() - 20, c.y() + 1), QPointF(c.x() - 6, c.y() + 15),
                            QPointF(c.x() + 21, c.y() - 13)])
        elif self.mode == "off":
            p.setPen(QPen(QColor(T["mu"]), 6, Qt.SolidLine, Qt.RoundCap))
            p.drawArc(QRectF(c.x() - 30, c.y() - 30, 60, 60), 125 * 16, 290 * 16)
            p.drawLine(QPointF(c.x(), c.y() - 40), QPointF(c.x(), c.y() - 12))
        p.end()


class Chip(QWidget):
    """Пилюля состояния над настройками."""

    def __init__(self):
        super().__init__()
        self.text, self.warn = "", False
        self.setFixedHeight(28)

    def show_text(self, text, warn=True):
        self.text, self.warn = text, warn
        self.setFixedWidth(int(QFontMetricsF(font(10, True)).horizontalAdvance(text)) + 46)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 14, 14)
        p.setBrush(QColor(T["ac"] if self.warn else T["ok"]))
        p.drawEllipse(QPointF(15, 14), 4, 4)
        p.setPen(QColor(T["mu"]))
        p.setFont(font(10, True))
        p.drawText(QRectF(28, 0, self.width() - 34, 28), Qt.AlignVCenter, self.text)
        p.end()


class Switch(QAbstractButton):
    """Строка с переключателем-пилюлей."""

    def __init__(self, title):
        super().__init__()
        self.setText(title)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(40)
        self.share, self.mark = 0.0, ""         # mark — значок перед подписью
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(220)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.step)
        self.toggled.connect(self.slide)

    def step(self, value):
        self.share = value
        self.update()

    def slide(self, on):
        self.move_to.stop()
        self.move_to.setStartValue(float(self.share))
        self.move_to.setEndValue(1.0 if on else 0.0)
        self.move_to.start()

    def sizeHint(self):
        return QSize(190, 40)

    def minimumSizeHint(self):
        return QSize(190, 40)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        # при blockSignals анимация не запускается: положение берём из состояния
        share = self.share if self.move_to.state() == QVariantAnimation.Running else float(self.isChecked())
        self.share = share
        from ..prefs.kit import glass_switch
        glass_switch(p, QRectF(self.width() - 43, self.height() / 2 - 12, 42, 24), share, self.isEnabled(), self.hasFocus())
        p.setPen(QColor(T["fg"]))
        p.setFont(font(12 if self.mark else 11, False))
        left = 23 if self.mark else 0
        if self.mark:
            from ..screenrec.tiles import icon
            icon(p, self.mark, QPointF(8, self.height() / 2), T["mu"], 16)
        p.drawText(QRectF(left, 0, self.width() - 54 - left, self.height()),
                   Qt.AlignVCenter | Qt.TextWordWrap, self.text())
        p.end()


class Gestures(QWidget):
    """Памятка жестов: сколько пальцев — точками, что делает — коротко."""
    ITEMS = ((1, "Курсор", "касание: клик, дважды: двойной"),
             (2, "Прокрутка", "касание: правый клик, щипок: масштаб"),
             (3, "Окна", "вверх: обзор, вниз: рабочий стол"),
             (4, "Рабочие столы", "проведи в стороны"))

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(176)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        wide = (self.width() - 10) / 2
        for i, (fingers, title, text) in enumerate(self.ITEMS):
            box = QRectF((i % 2) * (wide + 10), (i // 2) * 92, wide, 82)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["bg"]))
            p.drawRoundedRect(box, 16, 16)
            p.setBrush(QColor(T["ac"]))
            for k in range(fingers):
                p.drawEllipse(QPointF(box.left() + 18 + k * 13, box.top() + 18 + (4 if k in (0, 3) and fingers > 2 else 0)), 4.5, 4.5)
            p.setPen(QColor(T["fg"]))
            p.setFont(font(11))
            p.drawText(QRectF(box.left() + 14, box.top() + 32, wide - 24, 18), Qt.AlignVCenter, title)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(9, False))
            p.drawText(QRectF(box.left() + 14, box.top() + 50, wide - 22, 30), Qt.TextWordWrap, text)
        p.end()


class TouchPadPage(FullPage):
    key, title, empty = "touchpad", "TouchPad", ""
    want, least = (1040, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.hub = None
        self.mouse = None
        self.blocked = False
        self.problem = ""
        self.ips, self.ip = [], ""
        self.asked = None
        self.seen = 0
        self.settings = server.clean_settings(box.host.settings.get("touchpad", {}))
        self.find = own_addresses
        self.tick_timer = QTimer(self)
        self.tick_timer.setInterval(300)
        self.tick_timer.timeout.connect(self.tick)
        self.build()

    def label(self, value, name="muted"):
        item = QLabel(value)
        item.setObjectName(name)
        item.setWordWrap(True)
        return item

    def build(self):
        self.body_widget = QWidget(self)
        pair = QHBoxLayout(self.body_widget)
        pair.setContentsMargins(0, 0, 0, 0)
        pair.setSpacing(14)

        self.state = self.label("", "head")
        self.state.setAlignment(Qt.AlignCenter)
        self.hint = self.label("")
        self.hint.setAlignment(Qt.AlignCenter)
        self.code = Code()
        self.phone = Phone(self.code)
        self.ask_row = QWidget()
        row = QHBoxLayout(self.ask_row)
        row.setContentsMargins(0, 8, 0, 4)
        row.setSpacing(8)
        self.no_btn = button("Отклонить", "soft", lambda: self.answer(False))
        self.yes_btn = button("Разрешить", "go", lambda: self.answer(True))
        row.addStretch()
        for item in (self.no_btn, self.yes_btn):        # по размеру слова, а не на пол-окна
            item.setFixedSize(156, 42)
            row.addWidget(item)
        row.addStretch()
        self.no_btn.setStyleSheet("border-radius: 21px; font-weight: 700; padding: 0;")
        self.yes_btn.setStyleSheet("min-height: 0; padding: 0;")
        self.address_btn = button("", "chip", self.pick_address, menu=True)
        self.kick_btn = button("Отключить телефон", "soft", self.kick)

        left = QFrame()
        left.setObjectName("panel")
        column = QVBoxLayout(left)
        column.setContentsMargins(20, 16, 20, 16)
        column.setSpacing(6)
        column.addWidget(self.phone, 1)
        column.addWidget(self.state)
        column.addWidget(self.hint)
        column.addWidget(self.ask_row)
        column.addWidget(self.kick_btn, 0, Qt.AlignHCenter)
        column.addWidget(self.address_btn, 0, Qt.AlignHCenter)
        pair.addWidget(left, 1)

        right = QFrame()
        right.setObjectName("panel")
        right.setFixedWidth(430)
        stack = QVBoxLayout(right)
        stack.setContentsMargins(18, 12, 18, 14)
        stack.setSpacing(3)
        self.chip = Chip()
        stack.addWidget(self.chip, 0, Qt.AlignHCenter)
        self.note = self.label("")
        self.note.setContentsMargins(12, 8, 12, 8)
        stack.addWidget(self.note)

        self.sliders, self.switches = {}, {}
        stack.addWidget(Caption("КУРСОР"))
        usual = server.clean_settings({})
        for (name, title, low, high), glyph in zip(SLIDERS, ("t_speed", "t_scroll")):
            slider = Glide("cut:" + glyph, title, low, high, round(self.settings[name] * 10),
                           round(usual[name] * 10), lambda v: f"{round(v) / 10:g}×")
            slider.changed.connect(lambda v, name=name: self.set(name, round(v) / 10))
            stack.addWidget(slider)
            self.sliders[name] = slider

        stack.addWidget(Caption("ЖЕСТЫ"))
        for name, _ in SWITCHES:
            glyph, title, hint = SWITCH_TEXT[name]
            item = Plate(glyph, title, hint)
            item.setChecked(self.settings[name])
            item.toggled.connect(lambda v, name=name: self.set(name, v))
            stack.addWidget(item)
            self.switches[name] = item

        system_note = self.label(
            "macOS спросит доступ: «Системные настройки → Конфиденциальность и безопасность → "
            "Универсальный доступ» — включи LOVI. После обновления LOVI это придётся повторить."
            if inject.MAC else
            "Окнами, запущенными от администратора, телефон управлять не сможет.")
        stack.addStretch()

        self.power = Go()
        self.power.clicked.connect(self.toggle)
        self.power.setToolTip(system_note.text())
        self.dock = Dock(self, ("t_wifi", "Адрес в сети", self.pick_address),
                         ("t_phone", "Как без Wi-Fi: по Bluetooth",
                          lambda: tips.show(self, BLUETOOTH, QCursor.pos())))
        self.firewall_btn = button("Открыть доступ в брандмауэре", "chip", self.firewall)
        self.firewall_btn.hide()
        base = QHBoxLayout()
        base.setSpacing(8)
        base.addStretch()
        base.addWidget(self.dock)
        self.power.setFixedWidth(208)
        base.addWidget(self.power)
        base.addStretch()
        stack.addWidget(self.firewall_btn, 0, Qt.AlignHCenter)
        stack.addSpacing(8)
        stack.addLayout(base)
        pair.addWidget(right)
        self.firewall_btn.setVisible(inject.WINDOWS)    # после того, как встала на место: иначе мелькнёт отдельным окном
        self.paint_style()

    def paint_style(self):
        self.body_widget.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#panel QLabel {{ border: none; background: transparent; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        self.sync()

    def layout_page(self, area):
        self.body_widget.setGeometry(area)

    def status(self):
        return "Телефон вместо мыши, клавиатуры и пульта"

    def refresh(self):
        super().refresh()
        if self.hub is None and not self.problem:
            self.start()
        self.sync()

    # --- сервер ----------------------------------------------------------------------
    def start(self):
        self.stop()
        self.problem = ""
        self.ips = self.find()
        if not self.ips:
            self.problem = "Нет сети: подключись к Wi-Fi или к телефону по Bluetooth"
            return self.sync()
        if self.ip not in self.ips:
            self.ip = self.ips[0]
        try:
            self.mouse = self.mouse or inject.system()
            if not self.mouse.allowed():
                self.mouse.ask()          # на Mac покажет системное окно доступа
            self.hub = server.Hub(self.mouse, self.ip, self.settings)
            self.hub.accent = QColor(T["ac"]).name()
            import segno
            code = segno.make(self.hub.url, error="m", micro=False)
            self.code.matrix = [[bool(v) for v in row] for row in code.matrix]
        except (OSError, ImportError, AttributeError) as error:
            self.stop()
            self.problem = f"Не получилось включить: {error}"
            return self.sync()
        self.seen = self.hub.changed
        self.tick_timer.start()
        stats.track("tool.touchpad")
        self.sync()

    def stop(self):
        self.tick_timer.stop()
        if self.hub:
            self.hub.stop()
            self.hub = None
        self.asked = None
        self.code.matrix = None
        self.code.update()

    def toggle(self):
        if getattr(self, "blocked", False) and self.mouse:
            self.mouse.ask()
            return self.sync()
        if self.hub:
            self.stop()
            self.problem = "Выключен"
            return self.sync()
        self.start()

    def sync(self):
        hub = self.hub
        asking = hub.asking if hub else None
        active = hub.active if hub else None
        if not hub:
            self.state.setText(self.problem or "Выключен")
            self.hint.setText("")
        elif asking:
            self.state.setText(f"{asking.name} просит управлять компьютером")
            self.hint.setText("Разрешай, только если это твой телефон")
        elif active:
            self.state.setText(f"{active.name} управляет компьютером")
            self.hint.setText("Окно можно свернуть: TouchPad продолжит работать")
        else:
            self.state.setText("Наведи камеру телефона")
            self.hint.setText("Телефон и компьютер должны быть в одной сети")
        blocked = bool(hub and self.mouse and not self.mouse.allowed())
        if blocked:
            self.hint.setText("Без доступа курсор не будет двигаться")
        self.chip.show_text(self.state.text() if len(self.state.text()) < 34 else "Телефон подключается",
                            warn=not active)
        self.note.setStyleSheet(f"background: {T['soft']}; border-radius: 16px; color: {T['fg']};")
        self.note.setVisible(blocked)
        self.chip.setVisible(not blocked)
        self.note.setText("Нужен доступ к управлению: нажми «Дать доступ», включи LOVI в разделе "
                          "«Универсальный доступ». После обновления LOVI это нужно повторить.")
        self.blocked = blocked
        self.phone.show_mode("off" if not hub else "ask" if asking else "on" if active else "wait")
        self.ask_row.setVisible(bool(asking))
        self.code.setVisible(bool(hub) and not active)
        self.kick_btn.setVisible(bool(active))
        self.address_btn.setVisible(bool(hub))
        self.address_btn.setText(f"Адрес {self.ip}")
        for item, glyph, tone in ((self.no_btn, "t_no", "fg"), (self.yes_btn, "t_yes", "on"), (self.address_btn, "t_wifi", "mu"),
                                  (self.kick_btn, "t_kick", "fg"), (self.firewall_btn, "t_shield", "mu")):
            dress(item, glyph, T[tone])
        self.power.glyph = "t_lock" if blocked else "t_power"
        self.power.set_state("ready", "Дать доступ" if blocked else "Выключить" if hub else "Включить")
        self.code.update()

    def tick(self):
        hub = self.hub
        if not hub:
            return
        asking = hub.asking
        if asking and asking is not self.asked:
            window = self.window()
            if window.isMinimized() or not window.isVisible() or self.isHidden():
                window.showNormal()
                window.raise_()
                window.activateWindow()
                if self.isHidden():
                    self.box.host.open_target("touchpad")
        self.asked = asking
        if hub.changed != self.seen:  # настройки поменяли на телефоне
            self.seen = hub.changed
            self.settings = dict(hub.settings)
            self.save()
            for name, slider in self.sliders.items():
                slider.blockSignals(True)
                slider.set(round(self.settings[name] * 10))
                slider.blockSignals(False)
                slider.update()
            for name, box in self.switches.items():
                box.blockSignals(True)
                box.setChecked(self.settings[name])
                box.blockSignals(False)
                box.update()
        if time.monotonic() - hub.used > IDLE:
            self.stop()
            self.problem = "Выключился: долго не пользовались"
        self.sync()

    def answer(self, yes):
        if self.hub:
            self.hub.answer(yes)
            self.sync()

    def kick(self):
        if self.hub:
            self.hub.kick()

    def save(self):
        self.box.host.settings["touchpad"] = self.settings
        store.save_settings(self.box.host.settings)

    def set(self, name, value):
        self.settings = server.clean_settings({name: value}, self.settings)
        self.save()
        if self.hub:
            self.hub.apply(self.settings)

    def pick_address(self):
        items = [(("✓ " if ip == self.ip else "") + ip, lambda ip=ip: self.use(ip))
                 for ip in self.ips]
        items.append(("Обновить список", self.start))
        drop_menu(self.address_btn, items)

    def use(self, ip):
        self.ip = ip
        self.start()

    def firewall(self):
        if sys.platform == "win32":
            ok = bridge.allow_in_firewall()
            self.box.say("Доступ открыт" if ok else "Без разрешения телефон может не подключиться")

    # --- общее с остальными инструментами ----------------------------------------------
    def add(self, paths):
        pass

    def clear(self):
        pass

    def browse(self):
        pass

    def loaded(self):
        return bool(self.hub)

    def shutdown(self):
        self.stop()
