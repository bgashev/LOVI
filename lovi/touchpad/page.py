"""«LOVI TouchPad»: телефон вместо мыши и тачпада. QR-код, разрешение, настройки."""
import sys
import time

from PySide6.QtCore import QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QScrollArea, QSlider,
                               QVBoxLayout, QWidget)

from .. import bridge, stats, store
from ..studio import FullPage, drop_menu
from ..widgets import T, button
from . import inject, server

IDLE = 45 * 60  # без дела дольше — выключаемся сами
SLIDERS = (("speed", "Скорость курсора", 5, 35), ("scroll", "Скорость прокрутки", 3, 30))
SWITCHES = (("accel", "Ускорение при резком движении"), ("natural", "Естественная прокрутка"),
            ("tap", "Клик касанием"), ("pinch", "Масштаб щипком"),
            ("three", "Жесты тремя и четырьмя пальцами"), ("buttons", "Кнопки мыши на телефоне"),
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
        self.setFixedSize(236, 236)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF" if self.matrix else T["soft"]))
        p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        if self.matrix:
            p.setRenderHint(QPainter.Antialiasing, False)
            count = len(self.matrix)
            cell = (self.width() - 28) // count
            left = (self.width() - cell * count) // 2
            for y, row in enumerate(self.matrix):
                for x, dark in enumerate(row):
                    if dark:
                        p.fillRect(left + x * cell, left + y * cell, cell, cell, QColor("#161412"))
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

        left = QFrame()
        left.setObjectName("panel")
        left.setFixedWidth(370)
        column = QVBoxLayout(left)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(10)
        self.state = self.label("", "head")
        self.state.setAlignment(Qt.AlignCenter)
        column.addWidget(self.state)
        self.code = Code()
        column.addWidget(self.code, 0, Qt.AlignCenter)
        self.hint = self.label("")
        self.hint.setAlignment(Qt.AlignCenter)
        column.addWidget(self.hint)
        self.ask_row = QWidget()
        row = QHBoxLayout(self.ask_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(button("Отклонить", "soft", lambda: self.answer(False)))
        row.addWidget(button("Разрешить", "go", lambda: self.answer(True)))
        column.addWidget(self.ask_row)
        self.address_btn = button("", "chip", self.pick_address)
        column.addWidget(self.address_btn, 0, Qt.AlignCenter)
        column.addStretch()
        self.kick_btn = button("Отключить телефон", "soft", self.kick)
        column.addWidget(self.kick_btn)
        self.power = button("", "go", self.toggle)
        column.addWidget(self.power)
        pair.addWidget(left)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        right = QFrame()
        right.setObjectName("panel")
        column = QVBoxLayout(right)
        column.setContentsMargins(20, 18, 20, 18)
        column.setSpacing(10)
        column.addWidget(self.label("Настройки", "head"))
        self.sliders, self.switches = {}, {}
        for name, title, low, high in SLIDERS:
            row = QHBoxLayout()
            word = QLabel(title)
            word.setFixedWidth(170)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(low, high)
            slider.setValue(round(self.settings[name] * 10))
            slider.valueChanged.connect(lambda v, name=name: self.set(name, v / 10))
            row.addWidget(word)
            row.addWidget(slider, 1)
            column.addLayout(row)
            self.sliders[name] = slider
        for name, title in SWITCHES:
            box = QCheckBox(title)
            box.setChecked(self.settings[name])
            box.toggled.connect(lambda v, name=name: self.set(name, v))
            column.addWidget(box)
            self.switches[name] = box
        column.addSpacing(6)
        column.addWidget(self.label("Жесты", "head"))
        column.addWidget(self.label(
            "1 палец: курсор · касание: клик · двойное касание: двойной клик · коснуться и сразу "
            "вести: перетаскивание\n2 пальца: прокрутка с инерцией · касание: правый клик · "
            "щипок: масштаб\n3 пальца: вверх — обзор окон, вниз — рабочий стол, в стороны — "
            "программы · касание: средний клик\n4 пальца в стороны: рабочие столы\nНа телефоне "
            "ещё есть клавиатура с диктовкой, звук, плеер и перелистывание слайдов."))
        column.addWidget(self.label("Bluetooth", "head"))
        column.addWidget(self.label(BLUETOOTH))
        self.system_note = self.label(
            "macOS спросит доступ: «Системные настройки → Конфиденциальность и безопасность → "
            "Универсальный доступ» — включи LOVI. После обновления LOVI это придётся повторить."
            if inject.MAC else
            "Окнами, запущенными от администратора, телефон управлять не сможет — так устроена "
            "Windows.")
        column.addWidget(self.system_note)
        column.addWidget(self.label(
            "Пользуйся только в своей сети: связь между телефоном и компьютером не шифруется."))
        row = QHBoxLayout()
        self.firewall_btn = button("Открыть доступ в брандмауэре", "soft", self.firewall)
        self.firewall_btn.setVisible(inject.WINDOWS)
        row.addWidget(self.firewall_btn)
        row.addStretch()
        column.addLayout(row)
        column.addStretch()
        scroll.setWidget(right)
        pair.addWidget(scroll, 1)
        self.paint_style()

    def paint_style(self):
        self.body_widget.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#panel QLabel {{ border: none; }}
QCheckBox {{ spacing: 9px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {T['mu']}; }}
QCheckBox::indicator:checked {{ background: {T['ac']}; border: 1px solid {T['ac']}; }}
QSlider::groove:horizontal {{ height: 5px; background: {T['soft']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {T['ac']}; border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; margin: -6px 0; border-radius: 8px; background: {T['fg']}; }}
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
            self.hint.setText("Сначала разреши «Универсальный доступ» для LOVI (см. справа)")
        self.ask_row.setVisible(bool(asking))
        self.code.setVisible(not active)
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
