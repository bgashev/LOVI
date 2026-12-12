"""LOVI Плеер: у музыки конверт с пластинкой, у видео кадр и ряд кнопок под ним.
Очередь и настройки живут в боковой панели."""
import json
import os
import time

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QImage, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMenu, QStackedWidget, QVBoxLayout, QWidget

from ..editor.controls import ICONS, IconButton
from ..playlist import clock
from ..store import data_dir
from ..widgets import round_menu
from . import KINDS, queuelist, subs, tags
from .base import ViewerWindow
from .canvas import NEUTRAL, Canvas
from .eqpanel import EqPanel, Pipe
from .mini import Mini
from .pdfview import Cap
from .queuepanel import QueuePanel
from .stage import (NARROW, Fader, Key, Line, Panel, Pill, Stage, chip, link, pill_button)

AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")
LISTS = (".m3u", ".m3u8")
RATES = (.5, .75, 1.0, 1.25, 1.5, 2.0)
KEEP = 200  # стольким файлам помним место остановки

ICONS.update({
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "track_back": '<path d="M18 6l-9 6 9 6zM6 6v12"/>',
    "track_next": '<path d="M6 6l9 6-9 6zM18 6v12"/>',
    "shuffle": '<path d="M3 6h3l12 12h3M3 18h3L18 6h3M18 3l3 3-3 3M18 15l3 3-3 3"/>',
    "mini": '<rect x="3" y="5" width="18" height="14" rx="3"/><rect x="12" y="12" width="6" height="4" rx="1"/>',
    "sub": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 14h4M13 14h4M7 11h2"/>',
    "pic": '<circle cx="12" cy="12" r="8"/><path d="M12 4v16M12 8h6M12 12h8M12 16h6"/>',
})


class Screen(QVideoWidget):
    clicked = Signal()
    double = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()

    def mouseDoubleClickEvent(self, _):
        self.double.emit()


class Viewer(ViewerWindow):
    kind = "player"
    least = (700, 540)
    usual = (960, 640)

    def __init__(self, host=None):
        super().__init__(host)
        self.player, self.audio = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.places_file = os.path.join(str(data_dir()), "player.json")
        try:
            with open(self.places_file, encoding="utf-8") as file:
                self.memory = json.load(file)
            if not isinstance(self.memory, dict):
                raise ValueError
        except (OSError, ValueError):
            self.memory = {}
        self.audio.setVolume(float(self.memory.get("volume", .8)))
        self.loop, self.resume_at = False, 0
        self.queue, self.mini, self.subs = queuelist.Queue(), None, None
        self.key, self.shift_ms, self.look = 0, 0, dict(NEUTRAL)
        self.sound = True
        self.page = None  # что открыто в боковой панели
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.screen_, self.canvas, self.stage = Screen(), Canvas(), Stage()
        self.player.setVideoOutput(self.screen_)
        if hasattr(self.player, "setPitchCompensation"):
            self.player.setPitchCompensation(True)
        for item in (self.screen_, self.canvas):
            self.stack.addWidget(item)
        self.root.addWidget(self.stage, 1)

        self.pipe = Pipe(self.player, self.audio)
        self.build_panel()
        self.build_controls()
        self.build_header()

        self.screen_.clicked.connect(self.toggle)
        self.canvas.clicked.connect(self.toggle)
        self.stage.clicked.connect(self.toggle)
        self.screen_.double.connect(self.toggle_full)
        self.canvas.double.connect(self.toggle_full)
        self.player.positionChanged.connect(self.moved)
        self.player.durationChanged.connect(self.moved)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.mediaStatusChanged.connect(self.status)
        self.player.errorOccurred.connect(self.failed)
        self.volume.valueChanged.connect(lambda _: self.pipe.volume())
        self.idle, self.pointer = time.monotonic(), None
        self.watch = QTimer(self)
        self.watch.timeout.connect(self.hide_panel)
        for keys, slot in (("E", self.toggle_eq), ("Space", self.toggle), ("K", self.toggle),
                           ("Left", lambda: self.jump(-5)), ("Right", lambda: self.jump(5)),
                           ("J", lambda: self.jump(-10)), ("Shift+Right", lambda: self.jump(30)),
                           ("Shift+Left", lambda: self.jump(-30)),
                           ("Up", lambda: self.louder(5)), ("Down", lambda: self.louder(-5)),
                           ("M", self.toggle_mute), ("F", self.toggle_full),
                           ("L", self.toggle_loop), ("C", self.snapshot),
                           ("Q", self.toggle_queue), ("I", self.enter_mini),
                           ("N", lambda: self.step(1)), ("P", lambda: self.step(-1)),
                           ("[", lambda: self.rate_step(-1)), ("]", lambda: self.rate_step(1)),
                           (",", lambda: self.frame(-1)), (".", lambda: self.frame(1))):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.arrange()

    def build_header(self):
        for item in self.header.findChildren(IconButton):
            item.hide()  # «Открыть» и «В LOVI» переехали на общую подложку
        self.lovi.hide()
        self.more_button = IconButton("more", "Ещё", "", lambda: self.more_menu(), still=True)
        self.actions_row.addWidget(Pill(
            IconButton("open", "Открыть", "Ctrl+O", self.browse, still=True),
            IconButton("mini", "Мини-плеер", "I", self.enter_mini, still=True), self.more_button))

    def build_controls(self):
        stage = self.stage
        self.seek_line, self.volume = Line("Перемотка"), Line("Громкость")
        self.seek_line.seek.connect(self.seek_share)
        self.volume.share = self.audio.volume()
        self.volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        self.shuffle_button = IconButton("shuffle", "Перемешать", "", self.shuffle_queue, still=True)
        self.loop_button = IconButton("loop", "Повтор", "L", self.toggle_loop, still=True)
        self.loop_button.setCheckable(True)
        self.back_button = Key("rew", "Назад", lambda: self.step(-1) if self.sound else self.jump(-10))
        self.play_button = Key("play", "Играть · Пробел", self.toggle)
        self.ahead_button = Key("fwd", "Вперёд", lambda: self.step(1) if self.sound else self.jump(10))
        self.mute_button = IconButton("volume", "Без звука", "M", self.toggle_mute, still=True)
        self.song_more = IconButton("more", "Ещё", "", lambda: self.more_menu(self.song_more),
                                    still=True)

        self.tone_chip = chip("Тон 0 · Темп 100%", lambda: self.open_page("tone"))
        self.tone_chip.setCheckable(True)

        def key(icon, title, keys, slot, check=True):
            item = IconButton(icon, title, keys, slot, still=True)
            item.setCheckable(check)
            return item

        self.eq_button = key("eq", "Эквалайзер", "E", self.toggle_eq)
        self.queue_button = key("list", "Далее", "Q", self.toggle_queue)
        foot = Cap(stage)
        foot.add(self.tone_chip, self.eq_button)
        foot.divider()
        foot.add(self.queue_button)
        self.sub_button = key("sub", "Субтитры", "", lambda: self.open_page("subs"))
        self.pic_button = key("pic", "Картинка", "", lambda: self.open_page("pic"))
        self.full_button = key("full", "Во весь экран", "F", self.toggle_full, False)
        vcap = Cap(stage)
        vcap.add(self.sub_button, self.pic_button, key("camera", "Кадр в PNG", "C", self.snapshot, False))
        vcap.divider()
        vcap.add(self.full_button)
        for cap in (foot, vcap):
            cap.fit()
        stage.parts = {"video": self.stack, "line": self.seek_line, "volume": self.volume,
                       "mute": self.mute_button, "shuffle": self.shuffle_button,
                       "back": self.back_button, "play": self.play_button,
                       "ahead": self.ahead_button, "loop": self.loop_button,
                       "more": self.song_more, "foot": foot, "vcap": vcap, "panel": self.panel}
        for item in stage.parts.values():
            item.setParent(stage)
        self.tone_text()

    def build_panel(self):
        percent = lambda v: f"{v}%"
        self.panel = Panel(self.stage)

        def page(*items, stretch=True):
            holder = QWidget()
            box = QVBoxLayout(holder)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(14)
            for item in items:
                box.addLayout(item) if isinstance(item, QHBoxLayout) else box.addWidget(item)
            if stretch:
                box.addStretch()
            return holder

        def pair(*items):
            row = QHBoxLayout()
            row.setSpacing(8)
            for item in items:
                row.addWidget(item, 1)
            return row

        self.queue_panel = QueuePanel()
        self.queue_panel.chosen.connect(self.load)
        self.queue_panel.list.dropped.connect(self.queue_add)
        self.queue_panel.list.reordered.connect(self.reordered)
        self.queue_panel.list.removed.connect(self.queue_remove)
        self.panel.add("queue", "Далее", self.queue_panel,
                       IconButton("plus", "Добавить файлы", "", self.add_files, still=True),
                       IconButton("open", "Открыть список", "", self.open_list, still=True),
                       IconButton("save", "Сохранить список", "", self.save_queue, still=True))

        saved = self.memory.get("eq")
        self.eq = EqPanel(saved if isinstance(saved, list) and len(saved) == 7 and
                          all(isinstance(g, (int, float)) for g in saved) else (0,) * 7)
        self.eq.changed.connect(self.apply_eq)
        self.panel.add("eq", "Эквалайзер", page(self.eq, stretch=False),
                       link("Сбросить", lambda: self.eq.set((0,) * 7)))

        self.key_slider = Fader("Тон, полутоны", -6, 6, 0,
                                lambda v: f"{v:+d}" if v else "0", self.set_key)
        self.tempo_slider = Fader("Темп", 50, 200, 100, percent, lambda v: self.set_rate(v / 100))
        self.panel.add("tone", "Тон и темп", page(self.key_slider, self.tempo_slider),
                       link("Сбросить", self.reset_tone))

        self.look_sliders = {
            key: Fader(name, low, high, 100, percent, lambda v, key=key: self.set_look(key, v))
            for key, name, low, high in (("light", "Яркость", 50, 150),
                                         ("contrast", "Контраст", 50, 150),
                                         ("color", "Насыщенность", 0, 200))}
        self.panel.add("pic", "Картинка", page(*self.look_sliders.values(), pair(
            pill_button("Повернуть", lambda: self.set_look("turn", (self.look["turn"] + 90) % 360)),
            pill_button("Заполнить", lambda: self.set_look("fill", not self.look["fill"])))),
            link("Сбросить", self.reset_picture))

        self.sub_name = pill_button("Открыть файл…", self.pick_subs)
        self.size_slider = Fader("Размер", 14, 40, 22, str, self.sub_size)
        self.shift_slider = Fader("Сдвиг по времени", -100, 100, 0,
                                  lambda v: f"{v / 10:+.1f} с".replace(".", ",") if v else "0,0 с",
                                  self.sub_shift)
        self.panel.add("subs", "Субтитры",
                       page(self.sub_name, self.size_slider, self.shift_slider),
                       link("Выключить", self.drop_subs))

    # --- боковая панель -----------------------------------------------------------
    def show_page(self, name):
        self.page = name
        if name:
            self.panel.turn(name)
        if name == "queue":
            self.queue_panel.fill(self.queue.items, self.path)
        for item, key in ((self.queue_button, "queue"), (self.eq_button, "eq"),
                          (self.tone_chip, "tone"), (self.sub_button, "subs"),
                          (self.pic_button, "pic")):
            item.setChecked(name == key)
            item.update()
        self.stage.side = bool(name)
        self.stage.arrange()

    def open_page(self, name):
        self.show_page(None if self.page == name else name)

    def arrange(self):
        """Что показывать для музыки, а что для видео."""
        self.stage.mode = "empty" if not self.path else "music" if self.sound else "video"
        self.back_button.setToolTip("Предыдущий · P" if self.sound else "Назад на 10 секунд · J")
        self.ahead_button.setToolTip("Следующий · N" if self.sound else "Вперёд на 10 секунд")
        allowed = ("queue", "eq", "tone") if self.sound else ("pic", "subs", "tone")
        page = self.page if self.page in allowed else None
        if (not page and self.path and self.sound and self.width() >= NARROW
                and self.memory.get("queue", True)):
            page = "queue"
        self.show_page(page)

    # --- файл ---------------------------------------------------------------
    def load(self, path):
        ext = os.path.splitext(path)[1].lower()
        if ext in subs.TYPES:
            return self.load_subs(path)
        if ext in LISTS:
            found = self.read_list(path)
            if not found:
                return self.say("В списке нет файлов, которые есть на диске")
            self.queue.set(found)
            path = found[0]
        self.remember()
        self.opened(path)
        self.sound = os.path.splitext(path)[1].lower() in AUDIO
        if not self.queue.select(path):
            self.queue.set([p for p in self.siblings()
                            if (os.path.splitext(p)[1].lower() in AUDIO) == self.sound] or [path], path)
        if self.mini and self.mini.video == self.sound:
            self.leave_mini()
        self.subs, self.shift_ms = None, 0
        self.sub_name.setText("Открыть файл…")
        self.canvas.say("")
        self.look["turn"] = 0
        self.key = 0  # тон подбирают под конкретную песню
        self.key_slider.setValue(0)
        self.seek_line.share = 0.0
        self.resume_at = self.memory.get("places", {}).get(path, 0)
        if self.pipe.eq.flat:
            self.pipe.stop()  # новый файл на ровном эквалайзере — обычным путём
        if self.sound:
            self.show_track(path)
        else:
            beside = subs.beside(path)
            if beside:
                self.load_subs(beside, quiet=True)
        self.surface()
        self.arrange()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.pipe.clear()
        self.apply_eq(tuple(self.eq.gains))
        self.tone_text()
        self.queue_panel.fill(self.queue.items, path)
        self.player.play()
        if self.mini:
            self.mini.update()

    def show_track(self, path):
        data = tags.read(path)
        cover = QImage()
        if data["cover"]:
            cover.loadFromData(data["cover"])
        title = data["title"] or os.path.splitext(os.path.basename(path))[0]
        line = data["artist"] or os.path.basename(os.path.dirname(path))
        self.stage.set_track(title, line, cover)

    def status(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.resume_at:
            at, self.resume_at = self.resume_at, 0
            if at < self.player.duration() - 8000:
                self.player.setPosition(at)
                self.say(f"Продолжаю с {clock(at / 1000)}")
        if status == QMediaPlayer.EndOfMedia:
            self.memory.get("places", {}).pop(self.path, None)
            if self.loop:
                self.player.setPosition(0)
                self.player.play()
            elif self.sound:
                following = self.queue.step(1, wrap=False)
                if following:
                    self.load(following)

    def failed(self, error, text):
        if error != QMediaPlayer.NoError:
            self.say("Не получается проиграть этот файл")

    def remember(self):
        """Где остановились: длинное видео откроется с того же места."""
        places = self.memory.setdefault("places", {})
        if self.path and self.player.duration() > 120000:
            at = self.player.position()
            places.pop(self.path, None)
            if 15000 < at < self.player.duration() - 15000:
                places[self.path] = at
        while len(places) > KEEP:
            places.pop(next(iter(places)))
        self.memory["volume"] = self.audio.volume()
        try:
            with open(self.places_file, "w", encoding="utf-8") as file:
                json.dump(self.memory, file, ensure_ascii=False)
        except OSError:
            pass

    # --- эквалайзер -------------------------------------------------------------
    def toggle_eq(self):
        if self.sound:
            self.open_page("eq")

    def apply_eq(self, gains):
        """Пока эквалайзер ровный и тон не сдвинут, звук идёт обычным путём, без обработки."""
        self.pipe.eq.set(gains)
        self.pipe.shift.set(self.key, self.player.playbackRate())
        self.memory["eq"] = list(gains)
        # уже идём через фильтр — там и остаёмся: переключать пути посреди движения ручки —
        # это щелчки и паузы
        wanted = not self.pipe.eq.flat or self.key != 0 or self.pipe.on
        self.eq.note = ""
        if wanted and not self.pipe.start():
            self.eq.note = "Звуковая карта не поддерживает эквалайзер"
            if self.key:
                self.say("Звуковая карта не даёт менять тон")
        self.eq.update()

    def set_key(self, semitones):
        self.key = semitones
        self.apply_eq(tuple(self.eq.gains))
        self.tone_text()

    def reset_tone(self):
        self.key_slider.setValue(0)
        self.tempo_slider.setValue(100)

    def tone_text(self):
        tempo = round(self.player.playbackRate() * 100)
        key = f"{self.key:+d}" if self.key else "0"
        self.tone_chip.setText(f"Тон {key} · Темп {tempo}%")
        self.tone_chip.setProperty("lit", bool(self.key) or tempo != 100)
        self.tone_chip.style().polish(self.tone_chip)
        if self.stage.parts:  # подпись стала длиннее — подложка подрастает
            self.stage.parts["foot"].fit()
            self.stage.arrange()

    # --- очередь -----------------------------------------------------------------
    def toggle_queue(self):
        if not self.sound or not self.path:
            return
        if self.width() >= NARROW:
            self.memory["queue"] = self.page != "queue"
        self.open_page("queue")

    def step(self, direction):
        path = self.queue.step(direction)
        if path and (path != self.path or len(self.queue.items) == 1):
            self.load(path)

    def refill(self):
        self.queue_panel.fill(self.queue.items, self.path)

    def shuffle_queue(self):
        self.queue.shuffle()
        self.refill()
        self.say("Очередь перемешана")

    def reordered(self):
        order = self.queue_panel.order()
        if sorted(order) == sorted(self.queue.items):
            playing = self.queue.current
            self.queue.set(order, playing)
        self.queue_panel.list.clear()
        self.refill()

    def queue_remove(self, row):
        self.queue.remove(row)
        self.refill()

    def read_list(self, path):
        try:
            return [p for p in queuelist.load(path)
                    if os.path.splitext(p)[1].lower() in KINDS["player"]]
        except OSError:
            return []

    def queue_add(self, paths):
        found = []
        for path in paths:
            ext = os.path.splitext(path)[1].lower()
            if ext in LISTS:
                found += self.read_list(path)
            elif ext in KINDS["player"] and os.path.isfile(path):
                found.append(path)
        if not found:
            return self.say("Здесь нет музыки или видео")
        if not self.path:
            self.queue.set(found)
            return self.load(found[0])
        self.queue.add(found)
        self.refill()

    def start_folder(self):
        return os.path.dirname(self.path) if self.path else os.path.expanduser("~")

    def add_files(self):
        kinds = " ".join("*" + e for e in AUDIO)
        paths, _ = QFileDialog.getOpenFileNames(self, "Добавить в очередь", self.start_folder(),
                                                f"Музыка ({kinds})")
        if paths:
            self.queue_add(paths)

    def open_list(self):
        path, _ = QFileDialog.getOpenFileName(self, "Открыть список", self.start_folder(),
                                              "Списки (*.m3u8 *.m3u)")
        if path:
            self.load(path)

    def save_queue(self):
        if not self.queue.items:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить список", os.path.join(self.start_folder(), "Плейлист.m3u8"),
            "Список (*.m3u8)")
        if path:
            try:
                self.queue.save(path)
                self.say("Список сохранён")
            except OSError:
                self.say("Не получилось сохранить список")

    def browse(self):
        kinds = " ".join("*" + e for e in (*KINDS["player"], *LISTS))
        path, _ = QFileDialog.getOpenFileName(self, "Открыть", self.start_folder(),
                                              f"Файлы ({kinds})")
        if path:
            self.queue.set([])
            self.load(path)

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if os.path.isfile(u.toLocalFile())]
        event.acceptProposedAction()
        if not paths:
            return
        first = os.path.splitext(paths[0])[1].lower()
        playable = [p for p in paths if os.path.splitext(p)[1].lower() in KINDS["player"]]
        if first in subs.TYPES or first in LISTS:
            return self.load(paths[0])
        if playable:
            self.queue.set(playable if len(playable) > 1 else [])
            return self.load(playable[0])
        super().dropEvent(event)

    # --- картинка и субтитры ------------------------------------------------------
    def surface(self):
        """Куда идёт картинка: обычный быстрый вывод, свой холст или мини-окошко."""
        if self.sound:
            return
        if self.mini and self.mini.canvas:
            target = self.mini.canvas
        elif self.subs or self.look != NEUTRAL:
            target = self.canvas
        else:
            target = self.screen_
        sink = target.videoSink() if target is self.screen_ else target.sink
        old = self.player.videoSink()
        if sink is not old:
            frame = old.videoFrame() if old is not None else None
            self.player.setVideoOutput(self.screen_ if target is self.screen_ else sink)
            if frame is not None and frame.isValid():
                sink.setVideoFrame(frame)  # на паузе новый вывод иначе остался бы чёрным
        if target is not self.screen_:
            target.change(self.look)
            target.size_px = self.canvas.size_px
        self.stack.setCurrentWidget(self.screen_ if target is self.screen_ else self.canvas)

    def set_look(self, key, value):
        self.look[key] = value
        if self.path and not self.sound:
            self.surface()

    def reset_picture(self):
        for item in self.look_sliders.values():
            item.setValue(100)
        self.look = dict(NEUTRAL)
        if self.path and not self.sound:
            self.surface()

    def load_subs(self, path, quiet=False):
        if self.sound or not self.path:
            return self.say("Субтитры подключаются к видео")
        try:
            found = subs.load(path)
        except OSError:
            found = None
        if not found or not found.cues:
            return None if quiet else self.say("Не получается прочитать субтитры")
        self.subs = found
        self.player.setActiveSubtitleTrack(-1)
        name = os.path.basename(path)
        self.sub_name.setText(name if len(name) < 34 else name[:20] + "…" + name[-10:])
        self.surface()
        self.moved()

    def pick_subs(self):
        path, _ = QFileDialog.getOpenFileName(self, "Субтитры", self.start_folder(),
                                              "Субтитры (*.srt *.vtt)")
        if path:
            self.load_subs(path)

    def drop_subs(self):
        self.subs = None
        self.player.setActiveSubtitleTrack(-1)
        self.sub_name.setText("Открыть файл…")
        for item in (self.canvas, self.mini.canvas if self.mini else None):
            if item:
                item.say("")
        if self.path and not self.sound:
            self.surface()

    def sub_size(self, value):
        self.canvas.size_px = value
        self.canvas.update()

    def sub_shift(self, value):
        self.shift_ms = value * 100
        self.moved()

    # --- мини-плеер -----------------------------------------------------------------
    def enter_mini(self):
        if self.mini or not self.path:
            return
        if self.isFullScreen():
            self.showNormal()
        self.mini = Mini(self, video=not self.sound)
        self.mini.play_button.icon_name = self.play_button.icon_name
        self.surface()
        self.mini.show()
        self.hide()

    def leave_mini(self, show=True):
        mini, self.mini = self.mini, None
        if mini is None:
            return
        if self.path:
            self.surface()
        mini.hide()
        mini.deleteLater()
        if show:
            self.show()
            self.raise_()
            self.activateWindow()

    def present(self):
        self.leave_mini()
        super().present()

    # --- управление ------------------------------------------------------------
    def toggle(self):
        if not self.path:
            return self.browse()
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def state_changed(self, state):
        playing = state == QMediaPlayer.PlayingState
        if not playing:
            self.pipe.clear()
        for item in (self.play_button, self.mini.play_button if self.mini else None):
            if item:
                item.icon_name = "pause" if playing else "play"
                item.update()
        self.stage.set_playing(playing and self.sound)
        self.play_button.update()

    def moved(self, *_):
        length, at = self.player.duration(), self.player.position()
        self.seek_line.length = length / 1000
        self.seek_line.share = at / length if length else 0.0
        self.seek_line.update()
        self.stage.set_times(clock(at / 1000), clock(max(0, length - at) / 1000))
        if self.subs:
            words = self.subs.at(at, self.shift_ms)
            self.canvas.say(words)
            if self.mini and self.mini.canvas:
                self.mini.canvas.say(words)

    def seek_share(self, share):
        self.pipe.clear()
        self.player.setPosition(round(share * self.player.duration()))

    def jump(self, seconds):
        self.pipe.clear()
        at = self.player.position() + int(seconds * 1000)
        self.player.setPosition(max(0, min(self.player.duration(), at)))

    def frame(self, direction):
        self.player.pause()
        self.jump(direction / 30)

    def louder(self, by):
        self.audio.setMuted(False)
        self.volume.setValue(self.volume.value() + by)
        self.say(f"Громкость {self.volume.value()}%")

    def toggle_mute(self):
        self.audio.setMuted(not self.audio.isMuted())
        self.pipe.volume()
        self.mute_button.icon_name = "mute" if self.audio.isMuted() else "volume"
        self.mute_button.update()

    def toggle_loop(self):
        self.loop = not self.loop
        self.loop_button.setChecked(self.loop)
        self.say("Повтор включён" if self.loop else "Повтор выключен")

    def set_rate(self, rate):
        self.player.setPlaybackRate(rate)
        if self.tempo_slider.value() != round(rate * 100):
            self.tempo_slider.blockSignals(True)
            self.tempo_slider.setValue(round(rate * 100))
            self.tempo_slider.blockSignals(False)
        self.apply_eq(tuple(self.eq.gains))
        self.tone_text()

    def rate_step(self, by):
        now = min(range(len(RATES)), key=lambda i: abs(RATES[i] - self.player.playbackRate()))
        rate = RATES[max(0, min(len(RATES) - 1, now + by))]
        self.tempo_slider.setValue(round(rate * 100))
        self.say(f"Темп {round(rate * 100)}%")

    def menu_at(self, widget, entries):
        menu = round_menu(QMenu(self))
        actions = {menu.addAction(name): slot for name, slot in entries}
        chosen = menu.exec(QCursor.pos() if widget is None
                           else widget.mapToGlobal(widget.rect().topLeft()))
        if chosen:
            actions[chosen]()

    def more_menu(self, anchor=None):
        anchor = anchor or self.more_button
        menu = round_menu(QMenu(self))
        actions = {menu.addAction("Открыть файл…"): self.browse}
        if self.path and not self.sound:
            actions[menu.addAction("Кадр в PNG")] = self.snapshot
            self.track_actions(menu, actions)
        menu.addSeparator()
        entries = [*self.lovi_entries(), None,
                   ("✦ Спросить LOVI AI про файл", lambda: self.to_tool("ai")),
                   ("Отправить на телефон (Мост)", lambda: self.to_tool("phone")),
                   ("Показать в папке", self.reveal)] if self.path else []
        entries += [("Открывать такие файлы всегда в LOVI…", self.make_default),
                    ("Окно LOVI Studio", self.main_window)]
        tools = round_menu(menu.addMenu("В LOVI"))
        for entry in entries:
            if entry is None:
                tools.addSeparator()
            else:
                actions[tools.addAction(entry[0])] = entry[1]
        chosen = menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        if chosen in actions:
            actions[chosen]()

    def track_actions(self, menu, actions):
        """Звуковые дорожки и встроенные субтитры самого файла."""
        for i, track in enumerate(self.player.audioTracks()):
            name = track.stringValue(QMediaMetaData.Language) or str(i + 1)
            actions[menu.addAction(f"Звук: {name}")] = \
                lambda i=i: self.player.setActiveAudioTrack(i)
        for i, track in enumerate(self.player.subtitleTracks()):
            name = track.stringValue(QMediaMetaData.Language) or str(i + 1)
            actions[menu.addAction(f"Встроенные субтитры: {name}")] = \
                lambda i=i: (self.drop_subs(), self.player.setActiveSubtitleTrack(i))

    def snapshot(self):
        if self.sound or not self.path:
            return self.say("Кадр можно снять только с видео")
        if self.stack.currentWidget() is self.canvas and self.canvas.image is not None:
            image = self.canvas.image  # с поворотом и настройками, как на экране
        else:
            image = self.player.videoSink().videoFrame().toImage()
        if image.isNull():
            return self.say("Кадра пока нет")
        stem = os.path.splitext(self.path)[0] + " — кадр " + \
            clock(self.player.position() / 1000).replace(":", "-")
        target, n = stem + ".png", 2
        while os.path.exists(target):
            target, n = f"{stem} ({n}).png", n + 1
        self.say("Кадр сохранён рядом с видео" if image.save(target)
                 else "Не получилось сохранить кадр")

    # --- полный экран ------------------------------------------------------------
    def full_changed(self, full):
        super().full_changed(full)
        full = full and not self.sound
        self.stage.bare = False
        self.stage.arrange()
        self.canvas.unsetCursor()
        self.unsetCursor()
        if full:
            self.show_page(None)
            self.idle = time.monotonic()
            self.watch.start(300)
        else:
            self.watch.stop()

    def bare(self, on):
        if self.stage.bare != on:
            self.stage.bare = on
            self.stage.arrange()
            for item in (self.screen_, self.canvas):
                item.setCursor(Qt.BlankCursor) if on else item.unsetCursor()

    def hide_panel(self):
        """Во весь экран: мышь замерла — управление и курсор прячутся."""
        pointer = QCursor.pos()
        if pointer != self.pointer:
            self.pointer, self.idle = pointer, time.monotonic()
            self.bare(False)
        elif time.monotonic() - self.idle > 2.5 and not self.page and \
                self.player.playbackState() == QMediaPlayer.PlayingState:
            self.bare(True)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.page and not self.isFullScreen() \
                and (self.page != "queue" or self.width() < NARROW):
            return self.show_page(None)
        super().keyPressEvent(event)

    # --- «В LOVI» -----------------------------------------------------------------
    def lovi_entries(self):
        if self.sound:
            first = [self.tool_entry("Обрезать звук", "audio"),
                     self.tool_entry("Анализ звука", "analysis")]
        else:
            first = [self.tool_entry("Быстрая обрезка", "video"),
                     self.tool_entry("Видеоредактор", "editor"),
                     self.tool_entry("Анализ звука", "analysis")]
        return [*first, self.tool_entry("Удалить голос", "voice"), None,
                self.tool_entry("Конвертировать", "convert"),
                self.tool_entry("Сжать", "compress")]

    def to_tool(self, key, path=None):
        self.leave_mini()
        self.player.pause()
        super().to_tool(key, path)

    def shutdown(self):
        self.leave_mini(show=False)
        self.remember()
        self.pipe.stop()
        self.player.stop()
        self.player.setSource(QUrl())  # отпустить файл: на Windows иначе не удалить
        self.path = None
        self.queue.set([])
        self.arrange()
        self.stage.timer.stop()
        self.watch.stop()
