"""«LOVI Камера»: телефон вместо веб-камеры и микрофона. Слева картинка, справа настройки."""
import os
import sys
import time

from PySide6.QtCore import QEasingCurve, QRectF, Qt, QTimer, QUrl, QVariantAnimation
from PySide6.QtGui import QColor, QDesktopServices, QImage, QPainter, QPainterPath, QTransform
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget)

from .. import bridge, stats, store
from ..editor.controls import Ticks
from ..parts import font
from ..screenrec.tiles import Tile
from ..studio import FullPage, drop_menu
from ..touchpad.page import Code, Switch
from ..widgets import T, button
from . import audio, cert, guide, server, stage

LOCAL = {"mirror": False, "turn": 0, "gain": 10, "buffer": "low", "device": None}
CABLE_URL = ("https://existential.audio/blackhole/" if sys.platform == "darwin"
             else "https://vb-audio.com/Cable/")
MODES = (("both", "Оба"), ("video", "Камера"), ("audio", "Микрофон"))
CAMERAS = (("environment", "Основная"), ("user", "Фронтальная"))
SIZES = (("480", "480p"), ("720", "720p"), ("1080", "1080p"))
RATES = (("15", "15"), ("30", "30"), ("60", "60"))
BUFFERS = (("low", "Минимум"), ("smooth", "Без щелчков"))
BUFFER_MS = {"low": 40, "smooth": 120}


def own_addresses():
    return bridge.addresses()


def local_settings(stored):
    result = dict(LOCAL)
    stored = stored if isinstance(stored, dict) else {}
    if isinstance(stored.get("mirror"), bool):
        result["mirror"] = stored["mirror"]
    if stored.get("turn") in (0, 90, 180, 270):
        result["turn"] = stored["turn"]
    if isinstance(stored.get("gain"), int) and 0 <= stored["gain"] <= 30:
        result["gain"] = stored["gain"]
    if stored.get("buffer") in BUFFER_MS:
        result["buffer"] = stored["buffer"]
    if isinstance(stored.get("device"), str):
        result["device"] = stored["device"]
    return result


def turned(image, mirror, turn):
    if mirror:
        image = image.mirrored(True, False)
    if turn:
        image = image.transformed(QTransform().rotate(turn))
    return image


def fit(image, box):
    scale = min(box.width() / image.width(), box.height() / image.height())
    wide, high = image.width() * scale, image.height() * scale
    return QRectF(box.center().x() - wide / 2, box.center().y() - high / 2, wide, high)


class Screen(QWidget):
    """Картинка с телефона; пока её нет — телефон с QR-кодом."""

    def __init__(self, phone):
        super().__init__()
        self.phone, self.image, self.chip, self.level, self.sound_only = phone, None, "", 0.0, False
        self.live = False
        phone.setParent(self)
        self.setMinimumSize(300, 200)

    def resizeEvent(self, _):
        self.phone.setGeometry(self.rect().adjusted(8, 8, -8, -8))

    def paintEvent(self, _):
        if not self.live:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, 20, 20)
        p.setClipPath(shape)
        p.fillRect(box, QColor("#121110"))
        if self.image is not None and not self.sound_only:
            p.drawImage(fit(self.image, box), self.image)
        else:  # только микрофон: круг дышит по громкости
            c = box.center()
            p.setPen(Qt.NoPen)
            for k, alpha in ((2.1, 30), (1.5, 60), (1.0, 255)):
                colour = QColor(T["ac"])
                colour.setAlpha(alpha)
                p.setBrush(colour)
                radius = 36 * (k if k == 1 else 1 + (k - 1) * min(1.0, self.level * 2.5))
                p.drawEllipse(c, radius, radius)
        p.setPen(Qt.NoPen)
        if self.chip:
            p.setFont(font(10))
            wide = p.fontMetrics().horizontalAdvance(self.chip) + 24
            chip = QRectF(14, 14, wide, 26)
            p.setBrush(QColor(0, 0, 0, 150))
            p.drawRoundedRect(chip, 13, 13)
            p.setPen(QColor("#FFFFFF"))
            p.drawText(chip, Qt.AlignCenter, self.chip)
            p.setPen(Qt.NoPen)
        track = QRectF(16, box.height() - 20, box.width() - 32, 5)
        p.setBrush(QColor(255, 255, 255, 40))
        p.drawRoundedRect(track, 2.5, 2.5)
        p.setBrush(QColor(T["ac"]))
        p.drawRoundedRect(QRectF(track.left(), track.top(), track.width() * min(1.0, self.level), 5),
                          2.5, 2.5)


class CameraWindow(QWidget):
    """Чистое окно только с картинкой: его захватывает OBS или демонстрация экрана."""

    def __init__(self):
        super().__init__(None, Qt.Window)
        self.setWindowTitle("LOVI Камера — окно")
        self.resize(960, 540)
        self.image = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), Qt.black)
        if self.image is not None:
            p.drawImage(fit(self.image, QRectF(self.rect())), self.image)


class Seg(QWidget):
    """Сегменты на общей дорожке; тёмный ползунок переезжает к выбранному."""

    def __init__(self, options, current, pick):
        super().__init__()
        self.setFixedHeight(36)
        row = QHBoxLayout(self)
        row.setContentsMargins(3, 3, 3, 3)
        row.setSpacing(0)
        self.tiles, self.chosen = {}, None
        self.thumb, self.start = QRectF(), QRectF()
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(300)
        self.move_to.setStartValue(0.0)
        self.move_to.setEndValue(1.0)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.slide)
        for key, name in options:
            tile = Tile("slide", name, lambda key=key: pick(key))
            tile.setFixedHeight(30)
            row.addWidget(tile, len(name) + 4)
            self.tiles[key] = tile
        self.show_value(current)

    def target(self):
        tile = self.tiles.get(self.chosen)
        return QRectF(tile.geometry()) if tile else QRectF()

    def slide(self, share):
        to, was = self.target(), self.start
        self.thumb = QRectF(was.x() + (to.x() - was.x()) * share, to.y(),
                            was.width() + (to.width() - was.width()) * share, to.height())
        self.update()

    def show_value(self, current):
        if current == self.chosen:
            return
        self.chosen = current
        for key, tile in self.tiles.items():
            tile.set_on(key == current)
        self.move_to.stop()
        if self.isVisible() and not self.thumb.isEmpty():
            self.start = QRectF(self.thumb)
            self.move_to.start()
        else:
            self.thumb = self.target()
            self.update()

    def resizeEvent(self, _):
        self.move_to.stop()
        self.layout().activate()
        self.thumb = self.target()

    def showEvent(self, _):
        self.layout().activate()
        self.thumb = self.target()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.rect()), 18, 18)
        if not self.thumb.isEmpty():
            p.setBrush(QColor(T["fg"]))
            p.drawRoundedRect(self.thumb, 15, 15)


class PhoneCamPage(FullPage):
    key, title, empty = "webcam", "LOVI Камера · ALFA", ""
    want, least = (1100, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        stored = box.host.settings.get("phonecam", {})
        self.settings = server.clean_settings(stored)
        self.local = local_settings(stored)
        self.hub = None
        self.problem, self.ips, self.ip, self.asked = "", [], "", None
        self.find = own_addresses
        self.latest, self.shown_frame = None, None  # кадр из потока сети
        self.seen = 0
        self.stat = (time.monotonic(), 0, 0)
        self.speaker = audio.Speaker()
        self.window_ = None
        self.fast = QTimer(self)
        self.fast.setTimerType(Qt.PreciseTimer)
        self.fast.setInterval(8)
        self.fast.timeout.connect(self.frame_tick)
        self.slow = QTimer(self)
        self.slow.setInterval(300)
        self.slow.timeout.connect(self.tick)
        self.build()

    # --- вид --------------------------------------------------------------------------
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
        column = QVBoxLayout(left)
        column.setContentsMargins(14, 14, 14, 14)
        column.setSpacing(6)
        self.steps = stage.Steps()
        column.addWidget(self.steps)
        self.code = Code()
        self.phone = stage.BigPhone(self.code)
        self.screen_ = Screen(self.phone)
        column.addWidget(self.screen_, 1)
        self.state = self.label("", "head")
        self.state.setAlignment(Qt.AlignCenter)
        self.hint = self.label("")
        self.hint.setAlignment(Qt.AlignCenter)
        column.addWidget(self.state)
        column.addWidget(self.hint)
        self.help_btn = button("Телефон ругается на сайт? Покажу, что нажать", "chip", self.open_guide)
        column.addWidget(self.help_btn, 0, Qt.AlignHCenter)
        self.ask_row = QWidget()
        row = QHBoxLayout(self.ask_row)
        row.setContentsMargins(0, 0, 0, 0)
        row.addStretch()
        row.addWidget(button("Отклонить", "soft", lambda: self.answer(False)))
        row.addWidget(button("Разрешить", "go", lambda: self.answer(True)))
        row.addStretch()
        column.addWidget(self.ask_row)
        shots = QHBoxLayout()
        shots.addStretch()
        self.window_btn = Tile("act", "Окно камеры", self.open_window, "window")
        self.shot_btn = Tile("act", "Снимок", self.snapshot, "photo")
        for item, wide in ((self.window_btn, 150), (self.shot_btn, 112)):
            item.setFixedSize(wide, 38)
            shots.addWidget(item)
        shots.addStretch()
        column.addLayout(shots)
        row = QHBoxLayout()
        self.address_btn = button("", "chip", self.pick_address)
        row.addWidget(self.address_btn)
        row.addStretch()
        self.kick_btn = button("Отключить", "soft", self.kick)
        self.power = button("", "soft", self.toggle)
        row.addWidget(self.kick_btn)
        row.addWidget(self.power)
        column.addLayout(row)
        pair.addWidget(left, 1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setFixedWidth(320)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")
        right = QFrame()
        right.setObjectName("panel")
        column = QVBoxLayout(right)
        column.setContentsMargins(14, 14, 14, 14)
        column.setSpacing(7)

        def head(text):
            column.addSpacing(3)
            column.addWidget(self.label(text, "muted"))

        self.segments = {}

        def segment(name, title, options, local=False):
            head(title)
            source = self.local if local else self.settings
            item = Seg(options, source[name],
                       lambda v, name=name: (self.set_local if local else self.set)(name, v))
            self.segments[name] = item
            column.addWidget(item)

        def switch(name, title, local=False):
            item = Switch(title)
            item.setChecked((self.local if local else self.settings)[name])
            item.toggled.connect(
                lambda v, name=name: (self.set_local if local else self.set)(name, v))
            column.addWidget(item)
            return item

        segment("mode", "Что передавать", MODES)
        segment("facing", "Камера", CAMERAS)
        segment("res", "Качество", SIZES)
        segment("fps", "Кадров в секунду", RATES)
        self.quality = Ticks("Сжатие", 3, 9, self.settings["quality"], 6, lambda v: f"{round(v) * 10}%")
        self.quality.changed.connect(lambda v: self.set("quality", round(v)))
        column.addWidget(self.quality)
        switch("mirror", "Отразить по горизонтали", True)
        self.turn_btn = Tile("act", "", self.rotate, "refresh")
        self.turn_btn.setFixedHeight(36)
        column.addWidget(self.turn_btn)
        head("Звук идёт в")
        self.device_btn = Tile("act", "", self.pick_device, "speaker")
        self.device_btn.setFixedHeight(36)
        column.addWidget(self.device_btn)
        self.gain = Ticks("Громкость", 0, 30, self.local["gain"], 10, lambda v: f"{round(v) * 10}%")
        self.gain.changed.connect(lambda v: self.set_local("gain", round(v)))
        column.addWidget(self.gain)
        segment("buffer", "Задержка звука", BUFFERS, True)
        self.switches = [switch("noise", "Шумоподавление"), switch("echo", "Убирать эхо"),
                         switch("auto", "Авто-усиление")]
        column.addWidget(self.label(
            "Чтобы Zoom, OBS и другие слышали телефон как микрофон, нужен виртуальный кабель: "
            "выбери его здесь, а там выбери его же микрофоном."))
        column.addWidget(button("Скачать виртуальный кабель", "chip",
                                lambda: QDesktopServices.openUrl(QUrl(CABLE_URL))))
        column.addWidget(self.label(
            "Как веб-камера: «Окно камеры» → в OBS «Захват окна» → «Запустить виртуальную камеру»."))
        column.addWidget(button("Предупреждение на телефоне", "chip", self.open_guide))
        self.firewall_btn = button("Открыть доступ в брандмауэре", "chip", self.firewall)
        self.firewall_btn.setVisible(sys.platform == "win32")
        column.addWidget(self.firewall_btn)
        column.addStretch()
        scroll.setWidget(right)
        pair.addWidget(scroll)
        self.guide = guide.Guide(self, self.guide_seen)
        self.paint_style()

    def paint_style(self):
        self.body_widget.setStyleSheet(f"""
QFrame#panel {{ background: {T['card']}; border: 1px solid {T['line']}; border-radius: 22px; }}
QFrame#panel QLabel {{ border: none; background: transparent; }}
""")

    def retheme(self):
        super().retheme()
        self.paint_style()
        self.guide.paint_style()
        self.sync()

    def layout_page(self, area):
        self.body_widget.setGeometry(area)
        self.guide.place(area)

    def status(self):
        return "Телефон вместо веб-камеры и микрофона"

    def refresh(self):
        super().refresh()
        if self.hub is None and not self.problem:
            self.start()
        self.sync()
        # в первый раз плашка открывается сама, дальше только по кнопке
        if self.hub and not self.hub.active and not self.box.host.settings.get("phonecam_guide"):
            QTimer.singleShot(250, self.open_guide)

    def open_guide(self):
        if not self.guide.isVisible():
            self.guide.place(self.body_widget.geometry())
            self.guide.open(self.ip)

    def guide_seen(self):
        self.box.host.settings["phonecam_guide"] = True
        store.save_settings(self.box.host.settings)

    # --- сервер -----------------------------------------------------------------------
    def start(self):
        self.stop()
        self.problem = ""
        self.ips = self.find()
        if not self.ips:
            self.problem = "Нет сети: подключись к Wi-Fi"
            return self.sync()
        if self.ip not in self.ips:
            self.ip = self.ips[0]
        try:
            certificate = cert.ensure(store.data_dir() / "phonecam", self.ip)
            self.hub = server.Hub(self.ip, self.settings, self.got_video, self.speaker.feed,
                                  certificate)
            import segno
            code = segno.make(self.hub.url, error="m", micro=False)
            self.code.matrix = [[bool(v) for v in row] for row in code.matrix]
        except (OSError, ImportError, ValueError) as error:
            self.stop()
            self.problem = f"Не получилось включить: {error}"
            return self.sync()
        self.seen = self.hub.changed
        self.apply_sound()
        self.slow.start()
        self.fast.start()
        stats.track("tool.webcam")
        self.sync()

    def stop(self):
        self.slow.stop()
        self.fast.stop()
        if self.hub:
            self.hub.stop()
            self.hub = None
        self.asked = None
        self.latest = self.shown_frame = None
        self.screen_.image = None
        self.speaker.restart.emit()
        self.code.matrix = None
        self.code.update()

    def toggle(self):
        if self.hub:
            self.stop()
            self.problem = "Выключена"
            return self.sync()
        self.start()

    def got_video(self, data):
        """Из потока сети: разбираем сразу, окну отдаём только самый свежий кадр."""
        image = QImage.fromData(data, "JPG")
        if not image.isNull():
            self.latest = turned(image, self.local["mirror"], self.local["turn"])

    def frame_tick(self):
        image = self.latest
        if image is None or image is self.shown_frame:
            return
        self.shown_frame = self.screen_.image = image
        self.screen_.update()
        if self.window_ is not None and self.window_.isVisible():
            self.window_.image = image
            self.window_.update()

    def sync(self):
        hub = self.hub
        asking = hub.asking if hub else None
        active = hub.active if hub else None
        if not hub:
            self.state.setText(self.problem or "Выключена")
            self.hint.setText("")
        elif asking:
            self.state.setText(f"{asking.name} хочет стать камерой")
            self.hint.setText("Разрешай, только если это твой телефон")
        elif active:
            self.state.setText(f"{active.name} на связи")
            self.hint.setText("Окно можно свернуть: передача продолжится")
        else:
            self.state.setText("Наведи камеру телефона")
            self.hint.setText("Телефон и компьютер в одной сети Wi-Fi")
        self.screen_.live = bool(active)
        self.screen_.sound_only = self.settings["mode"] == "audio"
        self.phone.setVisible(not active)
        self.phone.show_mode("off" if not hub else "ask" if asking else "on" if active else "wait")
        self.code.setVisible(bool(hub) and not active and not asking)
        self.steps.setVisible(bool(hub) and not active)
        self.steps.show_mode(self.phone.mode)
        self.ask_row.setVisible(bool(asking))
        compact = self.height() < 700      # невысокое окно: место нужнее телефону
        self.help_btn.setVisible(bool(hub) and not active and not asking and not compact)
        self.hint.setVisible(bool(self.hint.text()) and not compact)
        if (asking or active) and self.guide.isVisible():  # телефон дошёл: плашка не нужна
            self.guide.dismiss()
        for item in (self.window_btn, self.shot_btn, self.kick_btn):
            item.setVisible(bool(active))
        self.address_btn.setVisible(bool(hub) and not active)
        self.address_btn.setText(f"Адрес {self.ip} ▾")
        self.power.setText("Выключить" if hub else "Включить")
        for name, item in self.segments.items():
            item.show_value((self.local if name in self.local else self.settings)[name])
        self.turn_btn.setText(f"Повернуть · {self.local['turn']}°")
        devices = dict(audio.outputs())
        self.device_btn.setText(devices.get(self.device(), "Никуда (только индикатор)"))
        self.screen_.update()
        self.code.update()

    def tick(self):
        hub = self.hub
        if not hub:
            return
        hub.expire()
        asking = hub.asking
        if asking and asking is not self.asked:
            window = self.window()
            if window.isMinimized() or not window.isVisible() or self.isHidden():
                window.showNormal()
                window.raise_()
                window.activateWindow()
                if self.isHidden():
                    self.box.host.open_target("webcam")
        self.asked = asking
        if hub.changed != self.seen:  # камеру переключили на телефоне
            self.seen = hub.changed
            self.settings = dict(hub.settings)
            self.save()
        then, frames, size = self.stat
        now = time.monotonic()
        if now - then >= 1:
            if hub.active:
                rate = (hub.frames - frames) / (now - then)
                speed = (hub.bytes - size) * 8 / (now - then) / 1e6
                image = self.screen_.image
                parts = [f"{image.width()}×{image.height()}", f"{rate:.0f} к/с"] if image else []
                self.screen_.chip = "  ·  ".join(parts + [f"{speed:.1f} Мбит/с",
                                                          f"сеть {hub.rtt} мс"])
            self.stat = (now, hub.frames, hub.bytes)
        self.screen_.level = self.speaker.level()
        self.sync()

    def answer(self, yes):
        if self.hub:
            self.hub.answer(yes)
            self.sync()

    def kick(self):
        if self.hub:
            self.hub.kick()
            self.latest = self.shown_frame = None
            self.screen_.image = None
            self.sync()

    # --- настройки --------------------------------------------------------------------
    def save(self):
        self.box.host.settings["phonecam"] = {**self.settings, **self.local}
        store.save_settings(self.box.host.settings)

    def set(self, name, value):
        self.settings = server.clean_settings({name: value}, self.settings)
        self.save()
        if self.hub:
            self.hub.apply(self.settings)
        self.sync()

    def set_local(self, name, value):
        self.local = local_settings({**self.local, name: value})
        self.save()
        self.apply_sound()
        self.sync()

    def device(self):
        """Пока человек не выбрал: виртуальный кабель, а без него никуда — из колонок
        рядом с телефоном пошёл бы свист."""
        chosen = self.local["device"]
        return audio.cable(audio.outputs()) if chosen is None else chosen

    def apply_sound(self):
        self.speaker.set(self.device(), BUFFER_MS[self.local["buffer"]], self.local["gain"] / 10)

    def pick_device(self):
        now = self.device()
        items = [(("✓ " if key == now else "") + name,
                  lambda key=key: self.set_local("device", key))
                 for key, name in [("", "Никуда (только индикатор)"), *audio.outputs()]]
        drop_menu(self.device_btn, items)

    def rotate(self):
        self.set_local("turn", (self.local["turn"] + 90) % 360)

    def open_window(self):
        if self.window_ is None:
            self.window_ = CameraWindow()
        self.window_.image = self.screen_.image
        self.window_.show()
        self.window_.raise_()

    def snapshot(self):
        image = self.screen_.image
        if image is None:
            return self.box.say("Картинки ещё нет")
        folder = self.box.host.settings.get("folder") or os.path.expanduser("~")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, time.strftime("Камера %Y-%m-%d %H-%M-%S.jpg"))
        self.box.say("Снимок в папке загрузок" if image.save(path, "JPG", 95)
                     else "Не получилось сохранить")

    def pick_address(self):
        items = [(("✓ " if ip == self.ip else "") + ip, lambda ip=ip: self.use(ip))
                 for ip in self.ips]
        items.append(("Обновить список", self.start))
        drop_menu(self.address_btn, items)

    def use(self, ip):
        self.ip = ip
        self.start()

    def firewall(self):
        ok = bridge.allow_in_firewall()
        self.box.say("Доступ открыт" if ok else "Без разрешения телефон может не подключиться")

    # --- общее с остальными инструментами ---------------------------------------------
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
        self.speaker.close()
        if self.window_ is not None:
            self.window_.close()
