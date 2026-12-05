"""«LOVI TouchPad»: телефон вместо мыши и тачпада. QR-код, разрешение, настройки."""
import sys
import time

from PySide6.QtCore import (QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer,
                            QVariantAnimation)
from PySide6.QtGui import QColor, QCursor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractButton, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QScrollArea, QSlider, QToolTip, QVBoxLayout, QWidget)

from .. import bridge, stats, store
from ..parts import font
from ..studio import FullPage, drop_menu
from ..widgets import T, button
from . import inject, server

IDLE = 45 * 60  # без дела дольше — выключаемся сами
SLIDERS = (("speed", "Скорость курсора", 5, 35), ("scroll", "Скорость прокрутки", 3, 30))
SWITCHES = (("accel", "Ускорение при резком движении"), ("natural", "Естественная прокрутка"),
            ("pinch", "Масштаб щипком"), ("three", "Жесты тремя и четырьмя пальцами"),
            ("haptic", "Вибрация (только Android)"))
BLUETOOTH = ("Без роутера, по Bluetooth: на телефоне включи «Режим модема» (раздачу сети), на "
             "компьютере подключись к телефону как к сети Bluetooth, затем нажми «Обновить» и "
             "выбери новый адрес. Напрямую, без сети, браузер телефона по Bluetooth "
             "подключаться не умеет.")


def own_addresses():
    return bridge.addresses()


class Code(QWidget):
    def __init__(self):
        super().__init__()
        self.matrix = None
        self.setFixedSize(180, 180)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF" if self.matrix else T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 16, 16)
        if self.matrix:
            p.setRenderHint(QPainter.Antialiasing, False)
            count = len(self.matrix)
            cell = (self.width() - 16) // count
            left = (self.width() - cell * count) // 2
            for y, row in enumerate(self.matrix):
                for x, dark in enumerate(row):
                    if dark:
                        p.fillRect(left + x * cell, left + y * cell, cell, cell, QColor("#161412"))
        p.end()


class Phone(QWidget):
    """Силуэт телефона: в нём QR-код. Ждём — расходятся волны, подключён — галочка."""

    def __init__(self, code):
        super().__init__()
        self.code, self.mode, self.clock = code, "off", 0.0
        code.setParent(self)
        self.setMinimumSize(280, 330)
        self.timer = QTimer(self)
        self.timer.setInterval(40)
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
        self.clock = (self.clock + .012) % 1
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


class Switch(QAbstractButton):
    """Строка с переключателем-пилюлей."""

    def __init__(self, title):
        super().__init__()
        self.setText(title)
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(40)
        self.share = 0.0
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
        pill = QRectF(self.width() - 40, self.height() / 2 - 11, 38, 22)
        off, on = QColor(T["soft"]), QColor(T["ac"])
        mixed = QColor(*(round(a + (b - a) * share) for a, b in zip(off.getRgb()[:3], on.getRgb()[:3])))
        p.setPen(Qt.NoPen)
        p.setBrush(mixed)
        p.drawRoundedRect(pill, 11, 11)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QPointF(pill.left() + 11 + 16 * share, pill.center().y()), 8, 8)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11, False))
        p.drawText(QRectF(0, 0, self.width() - 48, self.height()),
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
    key, title, empty = "touchpad", "LOVI TouchPad · ALFA", ""
    want, least = (1040, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.hub = None
        self.mouse = None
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
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button("Отклонить", "soft", lambda: self.answer(False)))
        row.addWidget(button("Разрешить", "go", lambda: self.answer(True)))
        self.address_btn = button("", "chip", self.pick_address)
        self.kick_btn = button("Отключить телефон", "soft", self.kick)
        self.power = button("", "soft", self.toggle)

        left = QFrame()
        left.setObjectName("panel")
        left.setFixedWidth(320)
        column = QVBoxLayout(left)
        column.setContentsMargins(20, 16, 20, 16)
        column.setSpacing(6)
        column.addWidget(self.phone, 1)
        column.addWidget(self.state)
        column.addWidget(self.hint)
        column.addWidget(self.ask_row)
        column.addWidget(self.kick_btn)
        column.addSpacing(6)
        bottom = QHBoxLayout()
        bottom.addWidget(self.address_btn)
        bottom.addStretch()
        bottom.addWidget(self.power)
        column.addLayout(bottom)
        pair.addWidget(left)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        right = QWidget()
        stack = QVBoxLayout(right)
        stack.setContentsMargins(0, 0, 0, 0)
        stack.setSpacing(12)

        def card():
            frame = QFrame()
            frame.setObjectName("panel")
            inner = QVBoxLayout(frame)
            inner.setContentsMargins(20, 14, 20, 14)
            inner.setSpacing(8)
            stack.addWidget(frame)
            return inner

        self.sliders, self.switches, self.numbers = {}, {}, []
        column = card()
        for name, title, low, high in SLIDERS:
            row = QHBoxLayout()
            word = QLabel(title)
            word.setFixedWidth(150)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, high)
            slider.setValue(round(self.settings[name] * 10))
            value = self.label(f"{slider.value() / 10:g}×")
            value.setFixedWidth(34)
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            slider.valueChanged.connect(lambda v, name=name: self.set(name, v / 10))
            slider.valueChanged.connect(lambda v, value=value: value.setText(f"{v / 10:g}×"))
            self.numbers.append((slider, value))
            row.addWidget(word)
            row.addWidget(slider, 1)
            row.addWidget(value)
            column.addLayout(row)
            self.sliders[name] = slider

        column = card()
        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(2)
        for i, (name, title) in enumerate(SWITCHES):
            item = Switch(title)
            item.setChecked(self.settings[name])
            item.toggled.connect(lambda v, name=name: self.set(name, v))
            grid.addWidget(item, i // 2, i % 2)
            self.switches[name] = item
        column.addLayout(grid)

        column = card()
        column.addWidget(Gestures())
        column.addWidget(self.label("На телефоне есть ещё клавиатура с диктовкой, звук, плеер и "
                                    "перелистывание слайдов."))

        self.system_note = self.label(
            "macOS спросит доступ: «Системные настройки → Конфиденциальность и безопасность → "
            "Универсальный доступ» — включи LOVI. После обновления LOVI это придётся повторить."
            if inject.MAC else
            "Окнами, запущенными от администратора, телефон управлять не сможет.")
        stack.addWidget(self.system_note)
        stack.addWidget(self.label(
            "Только в своей сети: связь между телефоном и компьютером не шифруется."))
        row = QHBoxLayout()
        ways = button("Без Wi-Fi: по Bluetooth", "chip", lambda: QToolTip.showText(
            QCursor.pos(), "<p>" + BLUETOOTH + "</p>", ways, ways.rect(), 15000))
        ways.setToolTip("<p>" + BLUETOOTH + "</p>")
        row.addWidget(ways)
        self.firewall_btn = button("Открыть доступ в брандмауэре", "chip", self.firewall)
        self.firewall_btn.setVisible(inject.WINDOWS)
        row.addWidget(self.firewall_btn)
        row.addStretch()
        stack.addLayout(row)
        stack.addStretch()
        scroll.setWidget(right)
        pair.addWidget(scroll, 1)
        self.paint_style()

    def paint_style(self):
        self.body_widget.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#panel QLabel {{ border: none; background: transparent; }}
QSlider {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 3px; background: {T['soft']}; border-radius: 1px; }}
QSlider::sub-page:horizontal {{ background: {T['fg']}; border-radius: 1px; }}
QSlider::handle:horizontal {{ width: 16px; margin: -7px 0; border-radius: 8px; background: {T['fg']}; }}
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
            self.hub = server.Hub(self.mouse, self.ip, self.settings)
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
        if hub and self.mouse and not self.mouse.allowed():
            self.hint.setText("Сначала разреши «Универсальный доступ» для LOVI (см. подсказку справа)")
        self.phone.show_mode("off" if not hub else "ask" if asking else "on" if active else "wait")
        self.ask_row.setVisible(bool(asking))
        self.code.setVisible(bool(hub) and not active)
        self.kick_btn.setVisible(bool(active))
        self.address_btn.setVisible(bool(hub))
        self.address_btn.setText(f"Адрес {self.ip} ▾")
        self.power.setText("Выключить" if hub else "Включить")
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
                slider.setValue(round(self.settings[name] * 10))
                slider.blockSignals(False)
            for name, box in self.switches.items():
                box.blockSignals(True)
                box.setChecked(self.settings[name])
                box.blockSignals(False)
                box.update()
            for slider, value in self.numbers:
                value.setText(f"{slider.value() / 10:g}×")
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
