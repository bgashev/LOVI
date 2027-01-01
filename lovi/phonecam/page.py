"""«Камера»: телефон вместо веб-камеры и микрофона. «Видоискатель»: картинка во всё окно,
под ней капсулы с действиями, настройки выезжают по шестерёнке."""
import os
import threading
import time

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QKeySequence, QPainter, QShortcut, QTransform
from PySide6.QtWidgets import QWidget

from .. import journal, bridge, stats, store
from ..screenrec.keys import Key
from ..studio import FullPage, drop_menu
from ..viewers.pdfview import Cap
from ..viewers.stage import Pill
from ..widgets import T
from . import effects, audio, cert, guide, record, pipe, server, vcam
from .drawer import WIDE, Drawer
from .parts import EDGE, RecordButton, View, clock, fit

LOCAL = {"mirror": False, "turn": 0, "gain": 10, "buffer": "low", "device": None,
         "grid": False, "frame": 0}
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
    if isinstance(stored.get("grid"), bool):
        result["grid"] = stored["grid"]
    if stored.get("frame") in (0, 1, 2):
        result["frame"] = stored["frame"]
    return result


def turned(image, mirror, turn):
    if mirror:
        image = image.mirrored(True, False)
    if turn:
        image = image.transformed(QTransform().rotate(turn))
    return image


QUIET = 2.0      # телефон пингует каждые 0,7 с: дольше молчит — картинка замерла, пора сказать
FROZEN = 1.4     # нет кадров дольше — размываем картинку и говорим, что камера не отвечает


class CameraWindow(QWidget):
    """Чистое окно только с картинкой: его захватывает OBS или демонстрация экрана."""

    def __init__(self):
        super().__init__(None, Qt.Window)
        self.setWindowTitle("Камера — окно")
        self.resize(960, 540)
        self.image = None

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.fillRect(self.rect(), Qt.black)
        if self.image is not None:
            p.drawImage(fit(self.image, QRectF(self.rect())), self.image)


class PhoneCamPage(FullPage):
    key, title, empty = "webcam", "Камера", ""
    want, least = (1100, 760), (900, 640)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        stored = box.host.settings.get("phonecam", {})
        # зум и фонарик каждый раз с чистого листа: свет сам загораться не должен
        self.settings = {**server.clean_settings(stored), "zoom": 1.0, "torch": False}
        self.local = local_settings(stored)
        self.fx = effects.clean(stored.get("fx") if isinstance(stored, dict) else None)
        self.fx_work, self.fx_hidden = effects.Worker(self.got_effect), False
        self.hub = self.road = None
        self.problem, self.ips, self.ip, self.asked = "", [], "", None
        self.find = own_addresses
        self.latest, self.shown_frame = None, None  # кадр из потока сети
        self.latest_jpeg = None
        self.framed = 0.0                            # когда пришёл последний кадр
        self.muted = False
        self.feed = vcam.open_feed()                 # «LOVI Camera», если её включили
        self.recorder, self.saving, self.saved = None, None, ""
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
    def build(self):
        self.view = View(self, self.answer, self.toggle, self.open_guide)
        self.view.zoom.zoomed.connect(lambda v: self.set("zoom", v))
        self.view.zoom.torched.connect(lambda v: self.set("torch", v))
        self.code = self.view.waiting.code
        self.on_air, self.lost = None, False
        self.view.waiting.reconnect = self.reconnect

        self.gear = Key("gear", "Настройки", self.toggle_drawer, wide=36, tall=32)
        self.help_key = Key("help", "Телефон ругается на сайт?", self.open_guide, wide=36, tall=32)
        header = Pill(self.gear, self.help_key)
        header.setParent(self)
        self.actions.append(header)

        self.mic_key = Key("mic", "Микрофон телефона", self.mute, toggle=True)
        self.flip_key = Key("refresh", "Сменить камеру телефона", self.flip)
        self.mirror_key = Key("mirror", "Отразить по горизонтали", self.mirror)
        self.turn_key = Key("turn", "Повернуть", self.rotate)
        self.shot_key = Key("photo", "Снимок · Ctrl+S", self.snapshot)
        self.grid_key = Key("grid", "Сетка третей", self.grid)
        self.frame_key = Key("frame", "Рамка для обрезки: 9:16, 1:1", self.next_frame)
        self.window_key = Key("window", "Окно камеры: для OBS и демонстрации", self.open_window)
        self.fx_key = Key("spark", "Эффекты: кожа, фон, маски", self.open_effects)
        self.record_btn = RecordButton(self.toggle_record)
        self.left_cap, self.rec_cap, self.right_cap = Cap(self), Cap(self), Cap(self)
        self.left_cap.add(self.mic_key, self.flip_key, self.mirror_key, self.turn_key)
        self.rec_cap.add(self.record_btn)
        self.right_cap.add(self.fx_key, self.shot_key, self.grid_key, self.frame_key)
        self.right_cap.divider()
        self.right_cap.add(self.window_key)
        self.caps = (self.left_cap, self.rec_cap, self.right_cap)
        for cap in self.caps:
            cap.fit()
            cap.hide()

        self.drawer = Drawer(self)
        self.drawer.retheme()
        QShortcut(QKeySequence("Ctrl+S"), self, self.snapshot,
                  context=Qt.WidgetWithChildrenShortcut)
        self.guide = guide.Guide(self, self.guide_seen)

    def retheme(self):
        super().retheme()
        self.drawer.retheme()
        self.guide.paint_style()
        self.sync()

    def layout_page(self, area):
        area = area.adjusted(-EDGE, -EDGE, EDGE, EDGE)  # поле под тени карточек
        live = bool(self.hub and self.hub.active)
        open_ = not self.drawer.isHidden()
        dock = sum(cap.width() for cap in self.caps)
        high = area.height() - (self.left_cap.height() if live else 0)
        wide = area.width() - (WIDE + 2 if open_ else 0)
        self.view.setGeometry(area.left(), area.top(), wide, high)
        # узкое окно с открытыми настройками: кнопкам отдаём всю ширину, карточка короче
        beside = wide >= dock
        if open_:
            self.drawer.setGeometry(area.right() + 1 - WIDE, area.top(), WIDE,
                                    area.height() if beside or not live else high)
        if live:
            room = wide if beside or not open_ else area.width()
            x = area.left() + (room - dock) // 2
            for cap in self.caps:
                cap.move(x, area.top() + high)
                x += cap.width()
        self.guide.place(self.body())

    def toggle_drawer(self):
        self.drawer.setVisible(self.drawer.isHidden())
        self.sync()

    def status(self):
        if self.saving is not None:
            return "Сохраняю запись…"
        hub = self.hub
        if hub and hub.active:
            return f"{hub.active.name} на связи"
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
            self.guide.place(self.body())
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
            self.hub = server.Hub(self.ip, self.settings, self.got_video, self.got_audio,
                                  certificate)
            self.hub.accent = QColor(T["ac"]).name()
            self.road = pipe.Pipe(self.hub, self.ips, "cam", self)
            self.road.changed.connect(self.recode)
            self.recode()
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
        self.end_record()
        self.slow.stop()
        self.fast.stop()
        if self.road:
            self.road.stop()
            self.road = None
        if self.hub:
            self.hub.stop()
            self.hub = None
        self.asked = None
        self.on_air, self.lost = None, False
        self.latest = self.shown_frame = self.latest_jpeg = None
        self.view.image = None
        self.speaker.restart.emit()
        self.code.matrix = None
        self.code.update()

    def recode(self):
        """Код: страница на сайте, а без интернета адрес этого компьютера. Пока решается, место кода пустует."""
        if not self.hub:
            return
        state = self.road.state if self.road else "off"
        if state == "wait":
            self.code.matrix = None
        else:
            import segno
            made = segno.make(self.hub.url if state == "off" else self.road.url, error="m", micro=False)
            self.code.matrix = [[bool(v) for v in row] for row in made.matrix]
        self.help_key.setVisible(state == "off")
        self.view.waiting.plain = state == "off"
        self.sync()

    def toggle(self):
        if self.hub:
            self.stop()
            self.problem = "Выключена"
            return self.sync()
        self.start()

    def set_camera(self, on):
        """Добавить «LOVI Camera» в список камер Windows или убрать оттуда."""
        try:
            if on:
                vcam.install()
                self.feed = vcam.Feed()
                if self.view.image is not None:
                    self.feed.send(self.view.image)
            else:
                if self.feed is not None:
                    self.feed.close()
                    self.feed = None
                vcam.remove()
        except (OSError, ValueError):
            journal.note()
            self.feed = None
            self.view.chip = "Камера не добавилась"
        self.sync()

    def got_video(self, data):
        """Из потока сети: разбираем сразу, окну отдаём только самый свежий кадр."""
        image = QImage.fromData(data, "JPG")
        if image.isNull():
            return
        shown = turned(image, self.local["mirror"], self.local["turn"])
        self.framed = time.monotonic()
        fx = self.fx
        if effects.active(fx) and not self.fx_hidden:   # эффекты считает своя нить, сеть не ждёт
            return self.fx_work.put(shown, dict(fx))
        self.show_frame(shown, data)

    def show_frame(self, image, data):
        self.latest, self.latest_jpeg = image, data
        recorder = self.recorder
        if recorder is not None:
            recorder.feed_video(data)

    def got_effect(self, _source, result):
        """Из нити эффектов. Запись сама отражает и поворачивает, поэтому кадр ей возвращаем «как с телефона»."""
        back = result
        turn, mirror = self.local["turn"], self.local["mirror"]
        if turn:
            back = back.transformed(QTransform().rotate(-turn))
        if mirror:
            back = back.mirrored(True, False)
        buffer = QBuffer()
        buffer.open(QIODevice.WriteOnly)
        back.save(buffer, "JPG", 90)
        self.show_frame(result, bytes(buffer.data()))

    # --- эффекты ----------------------------------------------------------------------
    def set_fx(self, name, value):
        self.fx = effects.clean({**self.fx, name: value})
        self.save()
        self.sync()

    def reset_fx(self):
        self.fx = dict(effects.DEFAULT)
        self.save()
        self.sync()

    def before_fx(self, on):
        self.fx_hidden = bool(on)

    def open_effects(self):
        if self.drawer.isHidden():
            self.toggle_drawer()
        self.drawer.open_tab("fx")

    def got_audio(self, pcm, rate):
        if self.muted:
            return
        self.speaker.feed(pcm, rate)
        recorder = self.recorder
        if recorder is not None:
            recorder.feed_audio(pcm, rate)

    def frame_tick(self):
        hub, view = self.hub, self.view
        if view.image is not None:
            silent = not view.sound_only and time.monotonic() - self.framed > FROZEN
            view.fade(silent and view.live, gone=self.lost and not (hub and hub.active))
            if view.stale and view.veil >= 1 and not view.gone:
                view.update()                        # точка на плашке дышит
            elif view.gone and view.veil >= 1:
                view.update()
        image = self.latest
        if image is None or image is self.shown_frame:
            return
        self.shown_frame = self.view.image = image
        if self.feed is not None:
            self.feed.send(image)
        self.view.update()
        if self.window_ is not None and self.window_.isVisible():
            self.window_.image = image
            self.window_.update()

    def sync(self):
        hub = self.hub
        asking = hub.asking if hub else None
        active = hub.active if hub else None
        view, waiting = self.view, self.view.waiting
        if not hub:
            waiting.show_mode("off", self.problem or "Выключена")
        elif asking:
            waiting.show_mode("ask", f"{asking.name} хочет стать камерой",
                              "Разрешай, только если это твой телефон")
        elif self.lost and not active:
            waiting.show_mode("lost", "Камера отключена",
                              "Трансляция на телефоне остановлена. Открой на нём страницу снова, и картинка вернётся")
        else:
            waiting.show_mode("wait", "Наведи камеру телефона")
        frozen = self.lost and not active and not asking and view.image is not None and self.settings["mode"] != "audio"
        waiting.setVisible(not active and not frozen)
        view.live = bool(active) or frozen
        if not view.live or view.image is None:
            view.stale, view.veil, view.gone = False, 0.0, False
            view.back.hide()
        view.sound_only = self.settings["mode"] == "audio"
        view.grid, view.frame = self.local["grid"], self.local["frame"]
        view.recording = clock(self.recorder.seconds()) if self.recorder else ""
        if active and not view.sound_only and view.zoom.show_caps(
                hub.caps, self.settings["zoom"], self.settings["torch"]):
            view.zoom.show()
        else:
            view.zoom.hide()
        view.place()
        if (asking or active) and self.guide.isVisible():  # телефон дошёл: плашка не нужна
            self.guide.dismiss()
        for cap in self.caps:
            cap.setVisible(bool(active))
        self.gear.set_on(not self.drawer.isHidden())
        self.fx_key.set_on(effects.active(self.fx))
        self.mic_key.setEnabled(self.settings["mode"] != "video")
        self.mic_key.set_on(not self.muted and self.settings["mode"] != "video")
        picture = self.settings["mode"] != "audio"
        for key in (self.flip_key, self.mirror_key, self.turn_key, self.shot_key, self.grid_key,
                    self.frame_key, self.window_key):
            key.setEnabled(picture)
        self.mirror_key.set_on(self.local["mirror"])
        self.turn_key.set_on(bool(self.local["turn"]))
        self.grid_key.set_on(self.local["grid"])
        self.frame_key.set_on(bool(self.local["frame"]))
        self.record_btn.setEnabled(self.saving is None)
        if self.recorder:
            self.record_btn.show_state(True, view.recording)
        else:
            self.record_btn.show_state(False, "Записать")
        devices = dict(audio.outputs())
        self.drawer.sync(devices.get(self.device(), "Никуда (только индикатор)"))
        self.arrange()
        view.update()
        self.code.update()
        self.update()

    def tick(self):
        hub = self.hub
        self.check_saved()
        if not hub:
            return
        hub.expire()
        was, self.on_air = self.on_air, hub.active
        if was and not hub.active:          # эфир был и пропал: сами не выключали (kick забывает его заранее)
            self.lost = True
            self.latest = self.latest_jpeg = None     # последний кадр остаётся на экране, размытый
            self.view.chip = ""
        elif hub.active:
            self.lost = False
            if time.monotonic() - hub.active.seen > QUIET:
                self.view.chip = "" if self.view.image is not None else "Нет сигнала с телефона…"
                self.stat = (time.monotonic() + 1, hub.frames, hub.bytes)   # не затирать эти слова скоростью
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
        if self.recorder and not hub.active:  # телефон ушёл — сохраняем, что успели
            self.end_record()
        if hub.changed != self.seen:  # камеру переключили на телефоне
            self.seen = hub.changed
            self.settings = dict(hub.settings)
            self.save()
        then, frames, size = self.stat
        now = time.monotonic()
        if now - then >= 1:
            if hub.active and self.view.stale:
                self.view.chip = ""                  # об этом уже говорит плашка
            elif hub.active and now - hub.active.seen <= QUIET:
                rate = (hub.frames - frames) / (now - then)
                image = self.view.image
                parts = [f"{image.width()}×{image.height()}", f"{rate:.0f} к/с"] if image else []
                self.view.chip = "  ·  ".join(parts + [f"{hub.rtt} мс"])
            self.stat = (now, hub.frames, hub.bytes)
        self.view.battery = hub.battery if hub.active else None
        self.view.level = self.speaker.level()
        self.sync()

    # --- запись на компьютер ----------------------------------------------------------
    def folder(self):
        folder = self.box.host.settings.get("folder") or os.path.expanduser("~")
        os.makedirs(folder, exist_ok=True)
        return folder

    def toggle_record(self):
        if self.recorder:
            return self.end_record()
        if self.saving is not None or not (self.hub and self.hub.active):
            return
        picture = self.settings["mode"] != "audio"
        image = self.view.image
        if picture and image is None:
            return self.box.say("Картинки ещё нет")
        try:
            path = os.path.join(self.folder(), time.strftime("Камера %Y-%m-%d %H-%M-%S")
                                + (".mp4" if picture else ".m4a"))
            size = (image.width(), image.height()) if picture else (0, 0)
            self.recorder = record.Recorder(path, picture, size, self.local["mirror"],
                                            self.local["turn"])
        except OSError as error:
            return self.box.say(f"Запись не началась: {error}")
        if picture and self.latest_jpeg:
            self.recorder.feed_video(self.latest_jpeg)
        self.slow.start()
        self.sync()

    def end_record(self):
        """Файл дописывается в стороне, чтобы окно не замирало."""
        recorder, self.recorder = self.recorder, None
        if recorder is None:
            return
        self.saved = ""
        self.saving = threading.Thread(target=lambda: setattr(self, "saved", recorder.stop()))
        self.saving.start()
        self.slow.start()
        self.sync()

    def check_saved(self):
        if self.saving is None or self.saving.is_alive():
            return
        self.saving = None
        self.box.say("Запись в папке загрузок" if self.saved else "Не получилось сохранить запись")
        if not self.hub:
            self.slow.stop()
        self.sync()

    def answer(self, yes):
        if self.hub:
            self.hub.answer(yes)
            self.sync()

    def reconnect(self):
        self.lost = False
        self.view.image = self.shown_frame = None
        self.sync()

    def kick(self):
        if self.hub:
            self.hub.kick()
            self.on_air, self.lost = None, False
            self.latest = self.shown_frame = self.latest_jpeg = None
            self.view.image = None
            self.sync()

    # --- настройки --------------------------------------------------------------------
    def save(self):
        self.box.host.settings["phonecam"] = {**self.settings, **self.local, "fx": self.fx}
        store.save_settings(self.box.host.settings)

    def set(self, name, value):
        changes = {name: value}
        if name == "facing":  # у другой камеры свой зум, а фонарика может не быть
            changes.update(zoom=1.0, torch=False)
        self.settings = server.clean_settings(changes, self.settings)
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
        drop_menu(self.drawer.device, items)

    def mute(self):
        self.muted = not self.muted
        if self.muted:
            self.speaker.restart.emit()
        self.sync()

    def flip(self):
        self.set("facing", "user" if self.settings["facing"] == "environment" else "environment")

    def mirror(self):
        self.set_local("mirror", not self.local["mirror"])

    def rotate(self):
        self.set_local("turn", (self.local["turn"] + 90) % 360)

    def grid(self):
        self.set_local("grid", not self.local["grid"])

    def next_frame(self):
        self.set_local("frame", (self.local["frame"] + 1) % 3)

    def open_window(self):
        if self.window_ is None:
            self.window_ = CameraWindow()
        self.window_.image = self.view.image
        self.window_.show()
        self.window_.raise_()

    def snapshot(self):
        image = self.view.image
        if image is None or not (self.hub and self.hub.active):
            return self.box.say("Картинки ещё нет")
        path = os.path.join(self.folder(), time.strftime("Камера %Y-%m-%d %H-%M-%S.jpg"))
        self.box.say("Снимок в папке загрузок" if image.save(path, "JPG", 95)
                     else "Не получилось сохранить")

    def pick_address(self):
        items = [(("✓ " if ip == self.ip else "") + ip, lambda ip=ip: self.use(ip))
                 for ip in self.ips]
        items.append(("Обновить список", self.start))
        drop_menu(self.drawer.address, items)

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
        if self.saving is not None:
            self.saving.join(timeout=120)
        self.speaker.close()
        if self.window_ is not None:
            self.window_.close()
