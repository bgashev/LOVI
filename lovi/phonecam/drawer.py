"""Настройки камеры: карточка справа с тремя вкладками, выезжает по шестерёнке."""
import sys

from PySide6.QtCore import QRectF, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from ..loader import card
from ..screenrec.keys import Key, ModeSwitch
from ..toolparts import painter
from ..touchpad.page import Switch
from ..viewers.sheet import PILL, pill, scrollbar
from ..viewers.stage import Fader
from . import fxpanel, vcam
from ..widgets import T, label

WIDE = 312  # вместе с полем под тень
MODES = (("both", "Оба"), ("video", "Камера"), ("audio", "Микрофон"))
SIZES = (("480", "480p"), ("720", "720p"), ("1080", "1080p"))
RATES = (("15", "15"), ("30", "30"), ("60", "60"))
BUFFERS = (("low", "Минимум"), ("smooth", "Без щелчков"))
CABLE_URL = ("https://existential.audio/blackhole/" if sys.platform == "darwin"
             else "https://vb-audio.com/Cable/")


class Drawer(QWidget):
    """page отдаёт настройки (settings, local) и принимает изменения (set, set_local)."""

    def __init__(self, page):
        super().__init__(page)
        self.page = page
        column = QVBoxLayout(self)
        column.setContentsMargins(16, 16, 10, 16)
        column.setSpacing(8)
        head = QHBoxLayout()
        self.tab = ModeSwitch((("camera", "Камера"), ("sound", "Звук"), ("link", "Связь"),
                               ("fx", "Эффекты")), marks=False, name="Раздел настроек").fit(34, 14)
        self.tab.changed.connect(self.open_tab)
        head.addWidget(self.tab)
        head.addStretch()
        head.addWidget(Key("close", "Закрыть настройки", page.toggle_drawer, wide=30, tall=30))
        column.addLayout(head)
        self.pages = QStackedWidget()
        self.pages.setStyleSheet("QStackedWidget { background: transparent; }")
        column.addWidget(self.pages, 1)
        self.segments, self.switches = {}, {}
        self.build_camera(self.sheet())
        self.build_sound(self.sheet())
        self.build_link(self.sheet())
        self.fx = fxpanel.Panel(page)
        self.sheet().addWidget(self.fx)
        self.hide()

    def sheet(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        inside = QWidget()
        column = QVBoxLayout(inside)
        column.setContentsMargins(0, 4, 8, 4)
        column.setSpacing(8)
        scroll.setWidget(inside)
        self.pages.addWidget(scroll)
        return column

    def words(self, value):
        item = label(value, "muted")
        item.setWordWrap(True)
        return item

    def segment(self, column, name, title, options, local=False):
        column.addWidget(self.words(title))
        item = ModeSwitch(options, marks=False, name=title).fit(34, 24)
        item.changed.connect(lambda key: (self.page.set_local if local else self.page.set)(name, key))
        self.segments[name] = item
        column.addWidget(item, 0, Qt.AlignLeft)

    def switch(self, column, name, title):
        item = Switch(title)
        item.toggled.connect(lambda on: self.page.set(name, on))
        self.switches[name] = item
        column.addWidget(item)

    def build_camera(self, column):
        self.vcam = None
        if vcam.supported():
            self.vcam = Switch("LOVI Camera")
            self.vcam.mark = "screen"
            self.vcam.toggled.connect(self.page.set_camera)
            column.addWidget(self.vcam)
            column.addWidget(self.words("Видна в Zoom, Meet, Discord и OBS как обычная веб-камера. Открытые программы перезапусти."))
        elif sys.platform == "darwin":
            column.addWidget(self.words("Своя камера «LOVI Camera» для Zoom и Meet — пока только на Windows."))
        self.segment(column, "mode", "Что передавать", MODES)
        self.segment(column, "res", "Качество", SIZES)
        self.segment(column, "fps", "Кадров в секунду", RATES)
        self.quality = Fader("Чёткость картинки", 3, 9, self.page.settings["quality"],
                             lambda v: f"{v * 10}%", lambda v: self.page.set("quality", v))
        column.addWidget(self.quality)
        column.addStretch()

    def build_sound(self, column):
        column.addWidget(self.words("Звук идёт в"))
        self.device = pill("", self.page.pick_device)
        column.addWidget(self.device)
        self.gain = Fader("Громкость", 0, 30, self.page.local["gain"], lambda v: f"{v * 10}%",
                          lambda v: self.page.set_local("gain", v))
        column.addWidget(self.gain)
        self.segment(column, "buffer", "Задержка звука", BUFFERS, True)
        self.switch(column, "noise", "Шумоподавление")
        self.switch(column, "echo", "Убирать эхо")
        self.switch(column, "auto", "Авто-усиление")
        column.addWidget(self.words(
            "Чтобы Zoom и OBS слышали телефон как микрофон, нужен виртуальный кабель: выбери его "
            "здесь, а там выбери его же микрофоном."))
        column.addWidget(pill("Скачать виртуальный кабель",
                              lambda: QDesktopServices.openUrl(QUrl(CABLE_URL))))
        column.addStretch()

    def build_link(self, column):
        column.addWidget(self.words("Адрес компьютера"))
        self.address = pill("", self.page.pick_address)
        column.addWidget(self.address)
        column.addWidget(pill("Телефон ругается на сайт?", self.page.open_guide))
        self.firewall = pill("Открыть доступ в брандмауэре", self.page.firewall)
        self.firewall.hide()
        column.addWidget(self.firewall)         # сначала место в окне, потом показ: иначе кнопка мелькает отдельным окном
        self.firewall.setVisible(sys.platform == "win32")
        column.addWidget(self.words(
            "Как веб-камера в Zoom: включи «LOVI Camera» на вкладке «Камера»." if vcam.supported() else
            "Как веб-камера в Zoom: «Окно камеры» → в OBS «Захват окна» → «Запустить виртуальную "
            "камеру»."))
        self.kick = pill("Отключить телефон", self.page.kick)
        column.addWidget(self.kick)
        self.power = pill("", self.page.toggle)
        column.addWidget(self.power)
        column.addStretch()

    def open_tab(self, key):
        self.tab.select(key)
        self.pages.setCurrentIndex(self.tab.index)

    def sync(self, device_name):
        page = self.page
        self.fx.sync()
        for name, item in self.segments.items():
            item.select((page.local if name in page.local else page.settings)[name])
        if self.vcam is not None and self.vcam.isChecked() != bool(page.feed):
            self.vcam.blockSignals(True)
            self.vcam.setChecked(bool(page.feed))
            self.vcam.slide(bool(page.feed))
            self.vcam.blockSignals(False)
        for name, item in self.switches.items():
            if item.isChecked() != page.settings[name]:
                item.blockSignals(True)
                item.setChecked(page.settings[name])
                item.slide(page.settings[name])
                item.blockSignals(False)
        self.device.setText(self.device.fontMetrics().elidedText(device_name, Qt.ElideRight, 230))
        self.address.setText(f"{page.ip or 'нет сети'}  ▾")
        self.kick.setVisible(bool(page.hub and page.hub.active))
        self.power.setText("Выключить камеру" if page.hub else "Включить камеру")

    def retheme(self):
        self.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget "
                           "{ background: transparent; border: none; }" + scrollbar())
        for item in self.findChildren(QPushButton):  # на карточке кнопкам нужна своя подложка
            item.setStyleSheet(f"QPushButton {{ {PILL} background: {T['soft']}; border: none; "
                               f"color: {T['fg']}; font-weight: 700; }}"
                               f"QPushButton:hover {{ background: {T['line']}; }}")
            item.setMinimumWidth(0)

    def paintEvent(self, _):
        p = painter(self)
        card(p, QRectF(self.rect()).adjusted(6, 6, -6, -6), 22)
