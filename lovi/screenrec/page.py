"""«Запись экрана»: экран, окно или область; звук, курсор, отсчёт, пауза, MP4 и обрезка."""
import os
import time
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPen, QPixmap

from .. import stats, toolwork
from ..loader import card as soft
from ..studio import FullPage, drop_menu, rounded, text
from ..toolparts import painter
from ..viewers.pdfview import Cap
from ..widgets import T, button
from . import recorder, sound, system
from .keys import Chip, Key, ModeSwitch, SourceChip
from .overlays import AreaPicker, Countdown, RecPanel
from .tiles import StartButton, icon

MODES = (("screen", "Экран"), ("window", "Окно"), ("area", "Область"))
WAITS = (0, 3, 5)


def physical(screen):
    """Экран Qt → (x, y, w, h) в настоящих пикселях для захвата."""
    ratio = screen.devicePixelRatio()
    box = screen.geometry()
    if system.WINDOWS:
        screens = sorted(QGuiApplication.screens(),
                         key=lambda s: (s.geometry().x(), s.geometry().y()))
        found = system.monitors()
        if len(found) == len(screens):
            return found[screens.index(screen)]
    if system.MAC:  # AVFoundation считает от угла самого экрана
        return 0, 0, round(box.width() * ratio), round(box.height() * ratio)
    return box.x(), box.y(), round(box.width() * ratio), round(box.height() * ratio)


def inside(outer, rect):
    """Обрезать прямоугольник по экрану."""
    x, y = max(rect[0], outer[0]), max(rect[1], outer[1])
    right = min(rect[0] + rect[2], outer[0] + outer[2])
    bottom = min(rect[1] + rect[3], outer[1] + outer[3])
    return (x, y, right - x, bottom - y) if right - x > 16 and bottom - y > 16 else None


FRAME_MS = 16   # предпросмотр до 60 кадров в секунду


class RecordPage(FullPage):
    key, title, empty = "record", "Запись экрана", ""
    want, least = (1140, 760), (940, 660)

    def __init__(self, box):
        super().__init__(box)
        keep = box.host.settings
        self.mode = keep.get("record_mode", "screen")
        if self.mode == "window" and not (system.WINDOWS or system.MAC):
            self.mode = "screen"
        self.screen_index = 0
        self.window_item = None     # (номер, заголовок)
        self.area = None            # QRect в логических координатах экрана
        self.system_sound = keep.get("record_system", True)
        self.mic_on = keep.get("record_mic", False)
        self.mic = None             # (номер, название)
        self.cursor_on = keep.get("record_cursor", True)
        self.wait = keep.get("record_wait", 3)
        self.fps = keep.get("record_fps", 30)
        self.hide_main = keep.get("record_hide", True)
        self.recording = self.panel_window = self.overlay = None
        self.state = "idle"  # idle, wait, rec, saving
        self.result, self.thumb, self.note = None, QPixmap(), ""
        self.denied = False
        self.mac_screens, self.mics = None, None
        self.hotkeys = system.Hotkeys(self)
        self.hotkeys.record.connect(self.toggle)
        self.hotkeys.pause.connect(self.toggle_pause)
        self.modes = ModeSwitch(MODES, self)
        self.modes.changed.connect(self.set_mode)
        self.source_btn = SourceChip(self.choose_source)
        self.system_btn = Key("speaker", "Звук компьютера",
                              lambda: self.flip("system_sound", "record_system"), True)
        self.mic_btn = Key("mic", "Микрофон", lambda: self.flip("mic_on", "record_mic"), True)
        self.mic_pick = Key("down", "Выбрать микрофон", self.choose_mic, wide=26)
        self.cursor_btn = Key("cursor", "Курсор в записи",
                              lambda: self.flip("cursor_on", "record_cursor"), True)
        self.hide_btn = Key("hide", "Прятать LOVI на время записи",
                            lambda: self.flip("hide_main", "record_hide"), True)
        self.wait_btn = Chip("timer", "Отсчёт перед записью",
                             lambda: self.put("wait", WAITS[(WAITS.index(self.wait) + 1)
                                                            % len(WAITS)] if self.wait in WAITS else 3))
        self.rate_btn = Chip("fps", "Кадров в секунду",
                             lambda: self.put("fps", 60 if self.fps == 30 else 30))
        self.start_btn = StartButton(self.toggle)
        self.start_btn.setFixedSize(196, 44)
        self.pause_btn = Key("pause", "Пауза", self.toggle_pause)
        self.trim_btn = Key("trim", "Обрезать", self.trim, tall=40, wide=40)
        self.play_btn = Key("play", "Смотреть", self.play, tall=40, wide=40)
        self.show_btn = Key("folder", "Показать в папке", self.reveal, tall=40, wide=40)
        self.close_btn = Key("close", "Убрать", self.dismiss, tall=40, wide=40)
        self.allow_btn = button("Открыть настройки", "go", system.open_screen_settings)
        self.sound_cap, self.rate_cap, self.go_cap = Cap(self), Cap(self), Cap(self)
        self.sound_cap.add(self.system_btn, self.mic_btn, self.mic_pick)
        self.sound_cap.divider()
        self.sound_cap.add(self.cursor_btn, self.hide_btn)
        self.rate_cap.add(self.wait_btn, self.rate_btn)
        self.go_cap.add(self.pause_btn, self.start_btn)
        self.options = [self.modes, self.source_btn, self.system_btn, self.mic_btn, self.mic_pick,
                        self.cursor_btn, self.hide_btn, self.wait_btn, self.rate_btn]
        for item in (self.source_btn, self.trim_btn, self.play_btn, self.show_btn, self.close_btn,
                     self.allow_btn):
            item.setParent(self)
        self.stage, self.shot, self.ready_card = QRectF(), QRectF(), QRectF()
        self.glance = QTimer(self)
        self.glance.timeout.connect(self.look)
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.check)
        self.sync()

    # --- настройки -------------------------------------------------------------------
    def keep(self, key, value):
        self.box.host.settings[key] = value
        try:
            from .. import store
            store.save_settings(self.box.host.settings)
        except OSError:
            pass

    def put(self, name, value):
        setattr(self, name, value)
        self.keep("record_" + name, value)
        self.sync()

    def flip(self, name, key):
        setattr(self, name, not getattr(self, name))
        self.keep(key, getattr(self, name))
        if name == "mic_on" and self.mic_on:
            self.find_mics()
        self.sync()

    def set_mode(self, mode):
        self.mode = mode
        self.keep("record_mode", mode)
        self.sync()
        self.look()
        if mode == "area" and not self.area:
            self.choose_source()
        elif mode == "window" and not self.window_item:
            QTimer.singleShot(0, self.choose_source)

    def screens(self):
        return QGuiApplication.screens()

    def screen_now(self):
        found = self.screens()
        return found[min(self.screen_index, len(found) - 1)]

    def choose_source(self):
        if self.mode == "area":
            return self.pick_area()
        if self.mode == "window":
            found = system.windows()
            if not found:
                return self.say("Открытых окон не нашлось")
            entries = [(title[:60], lambda item=(handle, title): self.pick_window(item))
                       for handle, title in found[:18]]
        else:
            entries = [(self.screen_title(i, s), lambda i=i: self.pick_screen(i))
                       for i, s in enumerate(self.screens())]
        drop_menu(self.source_btn, entries)

    def screen_title(self, index, screen):
        rect = physical(screen)
        return f"Экран {index + 1} · {rect[2]}×{rect[3]}"

    def pick_screen(self, index):
        self.screen_index, self.area = index, None
        self.sync()
        self.look()

    def pick_window(self, item):
        self.window_item = item
        self.sync()
        self.look()

    def pick_area(self):
        screen = self.screen_now()
        host = self.box.host
        host.hide()

        def done(box):
            self.overlay = None
            host.show()
            host.activateWindow()
            if box is not None:
                self.area = box
            self.sync()
            self.look()

        def start():
            self.overlay = AreaPicker(screen)
            self.overlay.picked.connect(done)
            self.overlay.open()

        QTimer.singleShot(250, start)

    def find_mics(self):
        if self.mics is None:
            if system.MAC:
                try:
                    self.mac_screens, self.mics = recorder.mac_devices()
                except Exception:
                    self.mac_screens, self.mics = [], []
            else:
                self.mics = sound.microphones()
        if self.mics and self.mic not in self.mics:
            self.mic = self.mics[0]
        return self.mics

    def choose_mic(self):
        if not self.find_mics():
            return self.say("Микрофон не найден")
        drop_menu(self.mic_pick, [(name[:60], lambda m=(key, name): self.pick_mic(m))
                                  for key, name in self.mics])

    def pick_mic(self, mic):
        self.mic, self.mic_on = mic, True
        self.keep("record_mic", True)
        self.sync()

    def sync(self):
        self.modes.blocked = set() if system.WINDOWS or system.MAC else {"window"}
        self.modes.select(self.mode)
        self.modes.setToolTip("" if system.WINDOWS or system.MAC else "Запись одного окна — только в Windows и macOS")
        if self.mode == "screen":
            label = self.screen_title(self.screen_index, self.screen_now())
        elif self.mode == "window":
            label = self.window_item[1][:40] if self.window_item else "Выбрать окно"
        else:
            ratio = self.screen_now().devicePixelRatio()
            label = f"Область {int(self.area.width() * ratio)}×{int(self.area.height() * ratio)}" \
                if self.area else "Выделить область"
        self.source_btn.setText(label)
        has_system = system.WINDOWS and sound.system_available()
        self.system_btn.name("Звук компьютера" if has_system else "Звук Mac: в разработке" if system.MAC else "Звук компьютера недоступен")
        self.system_btn.soon = "скоро" if system.MAC and not has_system else ""
        self.system_btn.set_on(has_system and self.system_sound)
        self.mic_btn.name("Микрофон: " + self.mic[1] if self.mic_on and self.mic else "Микрофон")
        self.mic_btn.set_on(self.mic_on)
        self.cursor_btn.set_on(self.cursor_on)
        self.hide_btn.set_on(self.hide_main)
        self.wait_btn.setText(f"{self.wait} с")
        self.rate_btn.setText(f"{self.fps}")
        busy = self.state != "idle"
        for item in self.options:
            item.setEnabled(not busy and (item is not self.system_btn or has_system))
        ready = bool(self.result) and self.state == "idle"
        self.start_btn.setText({"idle": "Новая запись" if ready else "Начать запись",
                                "wait": "Отменить", "rec": "Остановить",
                                "saving": "Собираю видео…"}[self.state])
        self.start_btn.mode = self.state
        self.start_btn.setEnabled(self.state != "saving")
        self.start_btn.update()
        paused = bool(self.recording and self.recording.paused)
        self.pause_btn.mark = "play" if paused else "pause"
        self.pause_btn.name("Продолжить" if paused else "Пауза")
        self.pause_btn.setVisible(self.state == "rec")
        self.pause_btn.update()
        for item in (self.trim_btn, self.play_btn, self.show_btn, self.close_btn):
            item.setVisible(ready)
        self.source_btn.setVisible(self.state == "idle" and not ready and not self.denied)
        self.allow_btn.setVisible(self.denied)
        self.arrange()
        self.update()

    def say(self, line):
        self.note = line
        self.update()

    # --- что видно -------------------------------------------------------------------
    def status(self):
        if self.note:
            return self.note
        if self.state == "rec":
            return "Идёт запись"
        keys = "Ctrl+Shift+R — старт и стоп · Ctrl+Shift+P — пауза" if system.WINDOWS or system.MAC \
            else "Пока идёт запись, управление — на маленькой панели"
        return keys

    def loaded(self):
        return False

    def take(self, paths):
        pass

    def refresh(self):
        if system.MAC:
            self.denied = not system.screen_allowed()
        if system.WINDOWS or system.MAC:
            self.hotkeys.start()
        if self.mic_on:
            self.find_mics()
        self.look()
        self.glance.start(FRAME_MS)
        self.sync()

    def hideEvent(self, event):
        if not hasattr(self, "glance"):   # скрыли, пока страница ещё собиралась
            return super().hideEvent(event)
        self.glance.stop()
        if self.state == "idle":
            self.hotkeys.stop()
        super().hideEvent(event)

    def look(self):
        """Свежий снимок того, что будет записано."""
        if self.state != "idle" or self.denied or not self.isVisible() \
                or self.box.host.isMinimized():
            return
        started = time.perf_counter()
        screen = self.screen_now()
        if self.mode == "area" and self.area:
            a = self.area
            shot = screen.grabWindow(0, a.x(), a.y(), a.width(), a.height())
        elif self.mode == "window" and self.window_item and system.MAC:
            found = self.mac_window(.5)             # список окон дорогой: не на каждый кадр
            if not found:
                return
            where, box = found
            screen = self.screens()[where]
            corner = screen.geometry().topLeft()
            shot = screen.grabWindow(0, box[0] - corner.x(), box[1] - corner.y(), box[2], box[3])
        elif self.mode == "window" and self.window_item:
            shot = screen.grabWindow(self.window_item[0])
        else:
            shot = screen.grabWindow(0)
        size = self.thumb.size()
        if not self.shot.isNull() and shot.width() > self.shot.width() * 2:
            # уменьшаем сразу при захвате: рисовать каждый кадр полный 4K дорого
            ratio = self.devicePixelRatioF()
            shot = shot.scaled(int(self.shot.width() * ratio), int(self.shot.height() * ratio),
                               Qt.KeepAspectRatio, Qt.SmoothTransformation)
            shot.setDevicePixelRatio(1)
        self.thumb = shot
        if shot.size() != size:
            self.place()
        self.update(self.shot.toAlignedRect().adjusted(-2, -2, 2, 2) if not self.shot.isNull() else self.rect())
        # живой предпросмотр: 60 кадров, если снимок дешёвый; на медленном ПК сами реже,
        # чтобы снимки не съели всё время окна (не больше ~40 % времени на захват)
        spent = (time.perf_counter() - started) * 1000
        self.glance.setInterval(int(max(FRAME_MS, min(250, spent * 2.5))))

    def layout_page(self, area):
        wide = min(380, area.width())
        self.modes.setGeometry(area.center().x() - wide // 2, area.y(), wide, 40)
        caps = (self.sound_cap, self.rate_cap, self.go_cap)
        for cap in caps:
            cap.fit()
        low = area.bottom() - caps[0].height() + 13      # тень капсулы заходит на нижнее поле
        at = area.center().x() - sum(c.width() for c in caps) // 2
        for cap in caps:
            cap.move(at, low)
            at += cap.width()
        top = area.y() + 52
        self.stage = QRectF(area.x(), top, area.width(), max(80, low + 12 - top - 14))
        self.place()

    def place(self):
        """Снимок вписан в свободное место; метка и карточка готового файла сидят на нём."""
        if not hasattr(self, "stage") or self.stage.isNull():
            return
        stage = self.stage
        thumb = self.thumb
        wide, high = (thumb.width(), thumb.height()) if not thumb.isNull() else (16, 9)
        ratio = min(stage.width() / wide, stage.height() / high)
        self.shot = QRectF(stage.center().x() - wide * ratio / 2,
                           stage.center().y() - high * ratio / 2, wide * ratio, high * ratio)
        chip = self.source_btn.width_for(int(stage.width()) - 40)
        self.source_btn.setGeometry(int(stage.center().x() - chip / 2),
                                    int(min(self.shot.bottom(), stage.bottom()) - 44), chip, 32)
        room = min(620.0, stage.width() - 24)
        self.ready_card = QRectF(stage.center().x() - room / 2, stage.bottom() - 74, room, 62)
        right = int(self.ready_card.right()) - 10
        for item in (self.close_btn, self.show_btn, self.play_btn, self.trim_btn):
            item.setGeometry(right - 40, int(self.ready_card.y()) + 11, 40, 40)
            right -= 44
        self.allow_btn.setGeometry(int(stage.center().x()) - 110, int(stage.center().y()) + 40,
                                   220, 44)

    def dismiss(self):
        self.result = None
        self.sync()
        self.look()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if self.denied:
            box = self.stage
            soft(p, box, 22)
            mid = box.center().y()
            text(p, QRectF(box.x(), mid - 62, box.width(), 30), "macOS не разрешает запись экрана",
                 20, None, 900, True)
            for i, line in enumerate(("Системные настройки → Конфиденциальность → Запись экрана",
                                      "Включи LOVI и перезапусти программу")):
                text(p, QRectF(box.x(), mid - 24 + i * 22, box.width(), 20), line, 12, T["mu"], 600)
            return
        where = self.shot
        soft(p, where, 16)
        p.save()
        p.setClipPath(rounded(where, 16))
        if not self.thumb.isNull():
            p.drawPixmap(where, self.thumb, QRectF(self.thumb.rect()))
        busy = self.state in ("rec", "saving")
        if busy:
            p.fillRect(where, QColor(20, 14, 10, 175))
        p.restore()
        if busy:
            seconds = self.recording.seconds() if self.recording else 0
            stamp = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
            mid = where.center().y()
            text(p, QRectF(where.x(), mid - 46, where.width(), 66),
                 stamp if self.state == "rec" else "Собираю…", 48, "#FFFFFF", 900, True)
            text(p, QRectF(where.x(), mid + 26, where.width(), 22),
                 "на паузе" if self.recording and self.recording.paused else
                 "идёт запись" if self.state == "rec" else "свожу картинку и звук", 13,
                 "#D8D2CB", 700)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(T["ac"]), 2))
        p.drawRoundedRect(where.adjusted(1, 1, -1, -1), 15, 15)
        if self.result and self.state == "idle":
            self.paint_ready(p)

    def paint_ready(self, p):
        path, seconds, size = self.result
        box = self.ready_card
        soft(p, box, 22)
        mark = QRectF(box.x() + 11, box.y() + 11, 40, 40)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2F9E6E"))
        p.drawRoundedRect(mark, 14, 14)
        icon(p, "check", QPointF(mark.center()), "#FFFFFF", 20)
        weight = f"{size / 1048576:.1f} МБ" if size >= 1048576 else f"{size // 1024} КБ"
        room = box.width() - 64 - 4 * 44 - 14
        for y, line, px, colour, bold in (
                (12, os.path.basename(path), 13, None, 800),
                (33, f"{int(seconds) // 60}:{int(seconds) % 60:02d} · {weight} · готово", 11,
                 T["mu"], 600)):
            text(p, QRectF(box.x() + 63, box.y() + y, room, 18), line, px, colour, bold,
                 align=Qt.AlignLeft | Qt.AlignVCenter, elide=True)

    # --- запись ----------------------------------------------------------------------
    def mac_window(self, keep=0.0):
        """Mac: (номер экрана, (x, y, w, h) окна в точках) — AVFoundation снимает экран, окно вырезаем из него."""
        now, number = time.monotonic(), self.window_item[0]
        seen = getattr(self, "seen_window", None)
        if keep and seen and seen[1] == number and now - seen[0] < keep:
            return seen[2]
        box, found = system.window_rect(number), None
        if box:
            middle = QPoint(box[0] + box[2] // 2, box[1] + box[3] // 2)
            screens = self.screens()
            found = next((i for i, s in enumerate(screens) if s.geometry().contains(middle)), 0), box
        self.seen_window = now, number, found
        return found

    def capture_options(self):
        """Что именно снимать. Бросает recorder.Failed, если выбрать нечего."""
        screen = self.screen_now()
        whole = physical(screen)
        rect = whole
        index = self.screen_index
        if self.mode == "window" and system.MAC:
            if not self.window_item:
                raise recorder.Failed("Сначала выбери окно")
            found = self.mac_window()
            rect = None
            if found:
                index, box = found
                screen = self.screens()[index]
                whole, ratio, corner = physical(screen), screen.devicePixelRatio(), screen.geometry().topLeft()
                rect = inside(whole, (round((box[0] - corner.x()) * ratio), round((box[1] - corner.y()) * ratio),
                                      round(box[2] * ratio), round(box[3] * ratio)))
            if not rect:
                raise recorder.Failed("Это окно сейчас не видно: открой его и выбери заново")
        elif self.mode == "window":
            if not self.window_item:
                raise recorder.Failed("Сначала выбери окно")
            found = system.window_rect(self.window_item[0])
            outer = system.monitors()
            union = (min(m[0] for m in outer), min(m[1] for m in outer),
                     max(m[0] + m[2] for m in outer) - min(m[0] for m in outer),
                     max(m[1] + m[3] for m in outer) - min(m[1] for m in outer))
            rect = found and inside(union, found)
            if not rect:
                raise recorder.Failed("Это окно сейчас не видно: открой его и выбери заново")
        elif self.mode == "area":
            if not self.area:
                raise recorder.Failed("Сначала выдели область")
            ratio = screen.devicePixelRatio()
            a = self.area
            rect = inside(whole, (whole[0] + round(a.x() * ratio), whole[1] + round(a.y() * ratio),
                                  round(a.width() * ratio), round(a.height() * ratio))) or whole
        number = 0
        if system.MAC:
            if self.mac_screens is None:
                self.mac_screens, self.mics = recorder.mac_devices()
            if not self.mac_screens:
                raise recorder.Failed("macOS не отдаёт ни одного экрана: проверь разрешение")
            number = self.mac_screens[min(index, len(self.mac_screens) - 1)]
        mic = ""
        if self.mic_on and self.find_mics():
            mic = self.mic[0]
        return dict(rect=rect, screen=number, fps=self.fps, cursor=self.cursor_on, mic=mic,
                    system=self.system_sound and system.WINDOWS and sound.system_available())

    def toggle(self):
        if self.state == "idle":
            self.begin()
        elif self.state == "wait":
            if self.overlay:
                self.overlay.finish(False)
        elif self.state == "rec":
            self.finish()

    def begin(self):
        self.note = ""
        if system.MAC and not system.screen_allowed(ask=True):
            self.denied = True
            return self.sync()
        self.denied = False
        try:
            options = self.capture_options()
        except recorder.Failed as problem:
            return self.say(str(problem))
        except Exception as problem:
            return self.say("Не получилось: " + str(problem)[:80])
        screen = self.screen_now()
        self.state, self.result = "wait", None
        self.hotkeys.start()
        self.sync()
        if self.hide_main:
            self.box.host.showMinimized()
        if self.mode == "window":
            system.raise_window(self.window_item[0])
        if not self.wait:
            QTimer.singleShot(450 if self.hide_main else 0, lambda: self.go(options, screen))
            return
        self.overlay = Countdown(screen, self.wait)
        self.overlay.done.connect(lambda go: self.go(options, screen) if go else self.abort())
        self.overlay.open()

    def abort(self):
        self.overlay = None
        self.state = "idle"
        self.bring_back()
        self.sync()
        self.tell_chat("", "запись отменена")

    def tell_chat(self, path, error=""):
        """Если запись начали из чата LOVI AI — сообщить ему итог (один раз)."""
        callback, self.chat_done = getattr(self, "chat_done", None), None
        if callback:
            callback(path, error)

    def go(self, options, screen):
        if self.state != "wait":
            return
        self.overlay = None
        try:
            self.recording = recorder.Recording(options)
            self.recording.start()
        except (recorder.Failed, OSError) as problem:
            self.recording = None
            self.say(str(problem))
            return self.abort()
        self.state = "rec"
        self.panel_window = RecPanel(screen, self.reading)
        self.panel_window.pause.connect(self.toggle_pause)
        self.panel_window.stop.connect(self.finish)
        self.panel_window.cancel.connect(self.discard)
        self.panel_window.open()
        self.watch.start(300)
        self.box.busy.emit()
        self.sync()

    def reading(self):
        r = self.recording
        return (r.seconds(), r.paused, r.level()) if r else (0, False, 0)

    def check(self):
        if self.state != "rec":
            return
        if self.recording.problem():
            self.say("Запись оборвалась, сохраняю то, что успел")
            return self.finish()
        if self.recording.sound_problem() and not self.note:
            self.note = "Звук не пишется: " + self.recording.sound_problem()[:60]
        self.update()

    def toggle_pause(self):
        if self.state != "rec":
            return
        if self.recording.paused:
            try:
                self.recording.resume()
            except recorder.Failed as problem:
                self.say(str(problem))
        else:
            self.recording.pause()
        self.sync()

    def close_panel(self):
        self.watch.stop()
        if self.panel_window:
            self.panel_window.timer.stop()
            self.panel_window.close()
            self.panel_window = None

    def bring_back(self):
        host = self.box.host
        if host.isMinimized():  # развёрнутое окно возвращается развёрнутым
            host.setWindowState(host.windowState() & ~Qt.WindowMinimized)
            host.show()
        host.activateWindow()

    def target(self):
        folder = os.path.join(self.box.host.settings["folder"], "Записи экрана")
        stamp = time.strftime("%Y-%m-%d %H-%M-%S")
        return os.path.join(folder, f"Запись {stamp}.mp4")

    def finish(self):
        if self.state != "rec":
            return
        self.close_panel()
        self.state = "saving"
        recording, target = self.recording, self.target()
        self.last_seconds = recording.seconds()

        def job(progress, cancelled):
            try:
                return recording.stop(target)
            except recorder.Failed as problem:
                raise toolwork.Failed(str(problem))

        self.work.start(job)
        self.bring_back()
        self.sync()

    def on_progress(self, share, caption):
        pass

    def on_finished(self, result, error, stopped):
        self.state, self.recording = "idle", None
        if result and os.path.exists(result):
            self.result = (result, self.last_seconds, os.path.getsize(result))
            stats.track("tool.record")
        else:
            self.note = "Не получилось: " + (error or "ничего не записалось")
            stats.track("tool.fail")
        self.sync()
        self.look()
        self.box.busy.emit()
        self.tell_chat(self.result[0] if self.result else "", self.note if not self.result else "")

    def discard(self):
        if self.state != "rec":
            return
        self.close_panel()
        self.recording.discard()
        self.recording, self.state = None, "idle"
        self.note = "Запись выброшена"
        self.tell_chat("", "запись выброшена")
        self.bring_back()
        self.box.busy.emit()
        self.sync()
        self.look()

    def trim(self):
        if self.result:
            path = self.result[0]
            self.box.open("video")
            self.box.page.add([path])

    def play(self):
        if self.result:
            QDesktopServices.openUrl(QUrl.fromLocalFile(self.result[0]))

    def reveal(self):
        if self.result:
            self.box.host.reveal_path(Path(self.result[0]))

    def escape(self):
        if self.state == "wait":
            self.toggle()
            return True
        return False

    def shutdown(self):
        """Программу закрывают: идущую запись сохраняем, а не бросаем."""
        self.hotkeys.stop()
        self.glance.stop()
        if self.state == "rec":
            self.close_panel()
            try:
                self.recording.stop(self.target())
            except recorder.Failed:
                pass
        elif self.state == "saving" and self.work.thread:
            self.work.thread.join(20)
