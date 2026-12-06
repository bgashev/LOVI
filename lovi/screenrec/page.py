"""«Запись экрана»: экран, окно или область; звук, курсор, отсчёт, пауза, MP4 и обрезка."""
import os
import sys
import time
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPen, QPixmap

from .. import stats, toolwork
from ..studio import FullPage, card, drop_menu, rounded, text
from ..toolparts import painter
from ..widgets import T, button
from . import recorder, sound, system
from .overlays import AreaPicker, Countdown, RecPanel
from .tiles import StartButton, Tile

PANEL = 316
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


class RecordPage(FullPage):
    key, title, empty = "record", "Запись экрана", ""
    want, least = (1140, 760), (940, 660)

    def __init__(self, box):
        super().__init__(box)
        keep = box.host.settings
        self.mode = keep.get("record_mode", "screen")
        if self.mode == "window" and not system.WINDOWS:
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
        self.modes = [Tile("tile", n, lambda k=k: self.set_mode(k), k) for k, n in MODES]
        self.source_btn = Tile("pick", "", self.choose_source)
        self.system_btn = Tile("row", "", lambda: self.flip("system_sound", "record_system"),
                               "speaker")
        self.mic_btn = Tile("row", "", lambda: self.flip("mic_on", "record_mic"), "mic")
        self.mic_pick = Tile("pick", "", self.choose_mic)
        self.mic_pick.setToolTip("Выбрать микрофон")
        self.mic_pick.setAccessibleName("Выбрать микрофон")
        self.cursor_btn = Tile("row", "Курсор", lambda: self.flip("cursor_on", "record_cursor"),
                               "cursor")
        self.hide_btn = Tile("row", "Прятать LOVI",
                             lambda: self.flip("hide_main", "record_hide"), "hide")
        self.waits = [Tile("seg", f"{n} с" if n else "Сразу", lambda n=n: self.put("wait", n))
                      for n in WAITS]
        self.rates = [Tile("seg", f"{n}", lambda n=n: self.put("fps", n)) for n in (30, 60)]
        self.start_btn = StartButton(self.toggle)
        self.pause_btn = button("Пауза", "soft", self.toggle_pause)
        self.trim_btn = Tile("act", "Обрезать", self.trim, "trim")
        self.play_btn = Tile("act", "Смотреть", self.play, "play")
        self.show_btn = Tile("act", "В папке", self.reveal, "folder")
        self.allow_btn = button("Открыть настройки", "go", system.open_screen_settings)
        self.options = [*self.modes, self.source_btn, self.system_btn, self.mic_btn, self.mic_pick,
                        self.cursor_btn, self.hide_btn, *self.waits, *self.rates]
        for item in (*self.options, self.start_btn, self.pause_btn, self.trim_btn, self.play_btn,
                     self.show_btn, self.allow_btn):
            item.setParent(self)
        self.panel, self.preview = QRect(), QRect()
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
        for item, (key, _) in zip(self.modes, MODES):
            item.set_on(key == self.mode)
        self.modes[1].setEnabled(system.WINDOWS)
        self.modes[1].setToolTip("" if system.WINDOWS else "Запись одного окна — только в Windows")
        if self.mode == "screen":
            label = self.screen_title(self.screen_index, self.screen_now())
        elif self.mode == "window":
            label = self.window_item[1][:40] if self.window_item else "Выбрать окно"
        else:
            ratio = self.screen_now().devicePixelRatio()
            label = f"{int(self.area.width() * ratio)}×{int(self.area.height() * ratio)} · заново" \
                if self.area else "Выделить область"
        self.source_btn.setText(label)
        has_system = system.WINDOWS and sound.system_available()
        self.system_btn.setText("Звук компьютера" if has_system else "Звук ПК: недоступен")
        self.system_btn.setEnabled(has_system)
        self.system_btn.set_on(bool(has_system and self.system_sound))
        self.mic_btn.setText(self.mic[1] if self.mic_on and self.mic else "Микрофон")
        self.mic_btn.setToolTip(self.mic_btn.text())
        self.mic_btn.set_on(bool(self.mic_on))
        self.cursor_btn.set_on(bool(self.cursor_on))
        self.hide_btn.set_on(bool(self.hide_main))
        for item, n in zip(self.waits, WAITS):
            item.set_on(n == self.wait)
        for item, n in zip(self.rates, (30, 60)):
            item.set_on(n == self.fps)
        busy = self.state != "idle"
        for item in self.options:
            item.setEnabled(not busy and (item is not self.modes[1] or system.WINDOWS)
                            and (item is not self.system_btn or has_system))
        self.start_btn.setText({"idle": "Начать запись", "wait": "Отменить",
                                "rec": "Остановить", "saving": "Собираю видео…"}[self.state])
        self.start_btn.mode = self.state
        self.start_btn.setEnabled(self.state != "saving")
        paused = bool(self.recording and self.recording.paused)
        self.pause_btn.setText("Продолжить" if paused else "Пауза")
        self.pause_btn.setVisible(self.state == "rec")
        ready = bool(self.result) and self.state == "idle"
        for item in (self.trim_btn, self.play_btn, self.show_btn):
            item.setVisible(ready)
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
        keys = "Ctrl+Shift+R — старт и стоп · Ctrl+Shift+P — пауза" if system.WINDOWS \
            else "Пока идёт запись, управление — на маленькой панели"
        return keys

    def loaded(self):
        return False

    def take(self, paths):
        pass

    def refresh(self):
        if system.MAC:
            self.denied = not system.screen_allowed()
        if system.WINDOWS:
            self.hotkeys.start()
        if self.mic_on:
            self.find_mics()
        self.look()
        self.glance.start(1500)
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
        screen = self.screen_now()
        if self.mode == "area" and self.area:
            a = self.area
            shot = screen.grabWindow(0, a.x(), a.y(), a.width(), a.height())
        elif self.mode == "window" and self.window_item:
            shot = screen.grabWindow(self.window_item[0])
        else:
            shot = screen.grabWindow(0)
        self.thumb = shot
        self.update()

    def layout_page(self, area):
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        self.panel = QRect(x + w - PANEL, y, PANEL, h)
        left = QRect(x, y, w - PANEL - 12, h)
        self.preview = QRect(left.x(), left.y(), left.width(), h - 84)
        px, pw = self.panel.x() + 14, PANEL - 28
        # ужимаем отступы и высоту плиток, если окно низкое
        tight = h < 640
        gap, tall, line = (6, 56, 38) if tight else (14, 70, 46)
        cy = self.panel.y() + (8 if tight else 14)
        self.titles, self.tracks = [], []

        def title(name):
            nonlocal cy
            self.titles.append((cy, name))
            cy += 18 if tight else 22

        def row(items, high, wides=None, space=6, after=gap):
            nonlocal cy
            wides = wides or [(pw - space * (len(items) - 1)) // len(items)] * len(items)
            at = px
            for item, wide in zip(items, wides):
                item.setGeometry(at, cy, wide, high)
                at += wide + space
            cy += high + after

        def segments(items):
            self.tracks.append(QRect(px, cy, pw, line - 6))
            at = px + 3
            wide = (pw - 6) // len(items)
            for item in items:
                item.setGeometry(at, cy + 3, wide, line - 12)
                at += wide
            nonlocal_move(line - 6 + gap)

        def nonlocal_move(by):
            nonlocal cy
            cy += by

        title("ЧТО ЗАПИСЫВАТЬ")
        row(self.modes, tall, after=6)
        row([self.source_btn], line - 6)
        title("ЗВУК")
        row([self.system_btn], line, after=4)
        row([self.mic_btn, self.mic_pick], line, [pw - 50, 44])
        title("ОТСЧЁТ")
        segments(self.waits)
        title("КАДРОВ В СЕКУНДУ")
        segments(self.rates)
        row([self.cursor_btn], line, after=4)
        row([self.hide_btn], line)
        low = left.bottom() - 62
        ready = bool(self.result) and self.state == "idle"
        narrow = left.width() < 600  # три кнопки готовой записи не лезут в ряд со стартом
        taken = 140 if self.state == "rec" else 346 if ready and not narrow else 0
        wide_start = min(260, left.width() - taken)
        if ready and narrow:
            self.preview.setHeight(h - 136)
        self.start_btn.setGeometry(left.x(), low, wide_start, 60)
        self.pause_btn.setGeometry(left.x() + wide_start + 10, low + 8, 130, 44)
        right = left.x() + left.width()
        for item, wide in ((self.show_btn, 92), (self.play_btn, 112), (self.trim_btn, 118)):
            item.setGeometry(right - wide, low - 46 if ready and narrow else low + 8, wide, 44)
            right -= wide + 6
        self.allow_btn.setGeometry(self.preview.center().x() - 110, self.preview.center().y() + 50,
                                   220, 44)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        card(p, self.panel, 22)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["bg"]))
        for track in self.tracks:
            p.drawRoundedRect(QRectF(track), track.height() / 2, track.height() / 2)
        for y, name in self.titles:
            text(p, QRect(self.panel.x() + 16, y, 240, 16), name, 10, T["mu"], 800,
                 align=Qt.AlignLeft | Qt.AlignVCenter)
        box = QRectF(self.preview)
        card(p, box, 22, edge=T["ac"] if self.state == "rec" else None)
        if self.denied:
            mid = box.center().y()
            text(p, QRectF(box.x(), mid - 62, box.width(), 30), "macOS не разрешает запись экрана",
                 20, None, 900, True)
            for i, line in enumerate(("Системные настройки → Конфиденциальность → Запись экрана",
                                      "Включи LOVI и перезапусти программу")):
                text(p, QRectF(box.x(), mid - 24 + i * 22, box.width(), 20), line, 12, T["mu"], 600)
            return
        if self.state == "saving" or self.state == "rec":
            seconds = self.recording.seconds() if self.recording else 0
            stamp = f"{int(seconds) // 60:02d}:{int(seconds) % 60:02d}"
            mid = box.center().y()
            text(p, QRectF(box.x(), mid - 52, box.width(), 70),
                 stamp if self.state == "rec" else "Собираю…", 52, None, 900, True)
            text(p, QRectF(box.x(), mid + 30, box.width(), 22),
                 "на паузе" if self.recording and self.recording.paused else
                 "идёт запись" if self.state == "rec" else "свожу картинку и звук", 13,
                 T["mu"], 700)
            return
        if not self.thumb.isNull():
            room = box.adjusted(14, 14, -14, -14)
            ratio = min(room.width() / self.thumb.width(), room.height() / self.thumb.height())
            wide, high = self.thumb.width() * ratio, self.thumb.height() * ratio
            where = QRectF(room.center().x() - wide / 2, room.center().y() - high / 2, wide, high)
            p.save()
            p.setClipPath(rounded(where, 12))
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            p.drawPixmap(where, self.thumb, QRectF(self.thumb.rect()))
            p.restore()
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            for cx, cy, dx, dy in ((where.left(), where.top(), 1, 1),
                                   (where.right(), where.top(), -1, 1),
                                   (where.left(), where.bottom(), 1, -1),
                                   (where.right(), where.bottom(), -1, -1)):
                p.drawLine(int(cx), int(cy), int(cx + 22 * dx), int(cy))
                p.drawLine(int(cx), int(cy), int(cx), int(cy + 22 * dy))
        if self.result:
            path, seconds, size = self.result
            pill = QRectF(box.x() + 14, box.bottom() - 52, box.width() - 28, 38)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(20, 18, 16, 220))
            p.drawRoundedRect(pill, 19, 19)
            weight = f"{size / 1048576:.1f} МБ" if size >= 1048576 else f"{size // 1024} КБ"
            line = f"Готово · {int(seconds) // 60}:{int(seconds) % 60:02d} · " \
                   f"{weight} · {os.path.basename(path)}"
            text(p, pill.adjusted(16, 0, -16, 0), line, 12, "#FFFFFF", 700, elide=True)

    # --- запись ----------------------------------------------------------------------
    def capture_options(self):
        """Что именно снимать. Бросает recorder.Failed, если выбрать нечего."""
        screen = self.screen_now()
        whole = physical(screen)
        rect = whole
        if self.mode == "window":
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
            number = self.mac_screens[min(self.screen_index, len(self.mac_screens) - 1)]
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
