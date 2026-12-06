"""LOVI Плеер: «Воздух». Обложка и сияние для музыки, чистый кадр для видео,
всё управление в одной капсуле."""
import json
import os
import threading
import time

from PySide6.QtCore import QEvent, QRectF, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QCursor, QImage, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import (QFileDialog, QHBoxLayout, QMenu, QStackedWidget, QVBoxLayout,
                               QWidget)

from ..editor import media
from ..editor.controls import ICONS, IconButton
from ..playlist import clock
from ..store import data_dir
from ..toolparts import painter
from ..widgets import T, label, round_menu
from . import KINDS, queuelist, subs, tags
from .base import ViewerWindow
from .canvas import NEUTRAL, Canvas
from .eqpanel import EqPanel, Pipe
from .mini import Mini
from .queuepanel import WIDE, QueuePanel
from .stage import Capsule, PlayButton, Pop, Stage, chip, slider

AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")
LISTS = (".m3u", ".m3u8")
RATES = (.5, .75, 1.0, 1.25, 1.5, 2.0)
KEEP = 200  # стольким файлам помним место остановки

ICONS.update({
    "track_back": '<path d="M18 6l-9 6 9 6zM6 6v12"/>',
    "track_next": '<path d="M6 6l9 6-9 6zM18 6v12"/>',
    "shuffle": '<path d="M3 6h3l12 12h3M3 18h3L18 6h3M18 3l3 3-3 3M18 15l3 3-3 3"/>',
    "mini": '<rect x="3" y="5" width="18" height="14" rx="3"/><rect x="12" y="12" width="6" height="4" rx="1"/>',
    "sub": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 14h4M13 14h4M7 11h2"/>',
    "pic": '<circle cx="12" cy="12" r="8"/><path d="M12 4v16M12 8h6M12 12h8M12 16h6"/>',
})


class Wave(QWidget):
    """Полоса перемотки: у звука с настоящей волной, у видео ровная."""
    seek = Signal(float)  # доля 0..1

    def __init__(self, tall=30):
        super().__init__()
        self.share, self.levels, self.hover = 0.0, [], None
        self.setFixedHeight(tall)
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)
        self.length = 0.0
        self.setAccessibleName("Перемотка")

    def at(self, x):
        return max(0.0, min(1.0, (x - 8) / max(1, self.width() - 16)))

    def mousePressEvent(self, event):
        self.seek.emit(self.at(event.position().x()))

    def mouseMoveEvent(self, event):
        self.hover = self.at(event.position().x())
        if event.buttons() & Qt.LeftButton:
            self.seek.emit(self.hover)
        if self.length:
            self.setToolTip(clock(self.hover * self.length))
        self.update()

    def leaveEvent(self, _):
        self.hover = None
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        wide, middle = self.width() - 16, self.height() / 2
        done, rest = QColor(T["fg"]), QColor(T["fg"])
        rest.setAlpha(48)
        if self.levels:
            count = max(1, int(wide / 4))
            for i in range(count):
                a, b = i * len(self.levels) // count, (i + 1) * len(self.levels) // count
                level = max(self.levels[a:max(b, a + 1)] or [0])
                high = max(2.0, min(1.0, level) * (self.height() - 4))
                p.setBrush(done if i / count <= self.share else rest)
                p.drawRoundedRect(QRectF(8 + i * 4, middle - high / 2, 2, high), 1, 1)
        else:
            thick = 4 if self.hover is not None else 2
            p.setBrush(rest)
            p.drawRoundedRect(QRectF(8, middle - thick / 2, wide, thick), thick / 2, thick / 2)
            p.setBrush(done)
            p.drawRoundedRect(QRectF(8, middle - thick / 2, wide * self.share, thick),
                              thick / 2, thick / 2)
            p.drawEllipse(QRectF(8 + wide * self.share - 5, middle - 5, 10, 10))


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
    waved = Signal(str, object)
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
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.screen_, self.canvas, self.stage = Screen(), Canvas(), Stage()
        self.player.setVideoOutput(self.screen_)
        if hasattr(self.player, "setPitchCompensation"):
            self.player.setPitchCompensation(True)
        for item in (self.stage, self.screen_, self.canvas):
            self.stack.addWidget(item)
        self.stage.set_track("Брось сюда видео или музыку", "или нажми Ctrl+O", None, empty=True)
        self.root.addWidget(self.stack, 1)
        self.queue_panel = QueuePanel(self.stage, self.shuffle_queue, self.save_queue,
                                      self.add_files, self.open_list)
        self.queue_panel.chosen.connect(self.load)
        self.queue_panel.list.dropped.connect(self.queue_add)
        self.queue_panel.list.reordered.connect(self.reordered)
        self.queue_panel.list.removed.connect(self.queue_remove)
        self.stage.installEventFilter(self)

        self.pipe = Pipe(self.player, self.audio)
        saved = self.memory.get("eq")
        self.eq = EqPanel(saved if isinstance(saved, list) and len(saved) == 7 and
                          all(isinstance(g, (int, float)) for g in saved) else (0,) * 7)
        self.eq.changed.connect(self.apply_eq)
        self.eq.hide()
        holder = QHBoxLayout()
        holder.setContentsMargins(14, 0, 14, 0)
        holder.addStretch()
        self.eq.setMaximumWidth(640)
        holder.addWidget(self.eq, 100)
        holder.addStretch()
        self.root.addLayout(holder)
        self.build_pops()
        self.build_dock()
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
        self.waved.connect(self.got_wave)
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
        self.show_kind()

    def build_header(self):
        for item in self.header.findChildren(IconButton):
            item.hide()  # «Открыть» и «В LOVI» переехали в «Ещё»
        self.lovi.hide()
        self.eq_button = self.action("eq", "Эквалайзер", "E", self.toggle_eq)
        self.sub_button = self.action("sub", "Субтитры", "", lambda: self.sub_pop.open_at(
            self.sub_button, above=False))
        self.pic_button = self.action("pic", "Настройка картинки", "", lambda: self.pic_pop.open_at(
            self.pic_button, above=False))
        self.action("mini", "Мини-плеер", "I", self.enter_mini)
        self.more_button = self.action("more", "Ещё", "", self.more_menu)

    def build_dock(self):
        self.panel = QWidget()
        outer = QHBoxLayout(self.panel)
        outer.setContentsMargins(10, 0, 10, 0)
        capsule = Capsule()
        capsule.setMaximumWidth(680)
        capsule.setFixedHeight(132)
        outer.addStretch()
        outer.addWidget(capsule, 100)
        outer.addStretch()
        box = QVBoxLayout(capsule)
        box.setContentsMargins(28, 14, 28, 22)
        box.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(6)
        self.time, self.total = label("0:00", "muted"), label("0:00", "muted")
        for item in (self.time, self.total):
            item.setStyleSheet(f"font-size: 11px; color: {T['mu']};")
            item.setMinimumWidth(38)
        self.total.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.wave = Wave()
        self.wave.seek.connect(self.seek_share)
        top.addWidget(self.time)
        top.addWidget(self.wave, 1)
        top.addWidget(self.total)
        box.addLayout(top)
        row = QHBoxLayout()
        row.setSpacing(2)
        left, right = QWidget(), QWidget()
        near, far = QHBoxLayout(left), QHBoxLayout(right)
        for side in (near, far):
            side.setContentsMargins(0, 0, 0, 0)
            side.setSpacing(2)
        left.setMinimumWidth(150)
        right.setMinimumWidth(150)
        self.tone_chip = chip("Тон 0 · Темп 100%", lambda: self.tone_pop.open_at(self.tone_chip))
        near.addWidget(self.tone_chip)
        near.addStretch()
        self.shuffle_button = IconButton("shuffle", "Перемешать", "", self.shuffle_queue, still=True)
        self.loop_button = IconButton("loop", "Повтор", "L", self.toggle_loop, still=True)
        self.loop_button.setCheckable(True)
        self.play_button = PlayButton(self.toggle)
        self.mute_button = IconButton("volume", "Громкость", "M", lambda: self.volume_pop.open_at(
            self.mute_button), still=True)
        self.queue_button = IconButton("list", "Очередь", "Q", self.toggle_queue, still=True)
        self.queue_button.setCheckable(True)
        self.full_button = IconButton("full", "Во весь экран", "F", self.toggle_full, still=True)
        far.addStretch()
        for item in (self.mute_button, self.queue_button, self.full_button):
            far.addWidget(item)
        row.addWidget(left, 1)
        for item in (self.shuffle_button,
                     IconButton("track_back", "Предыдущий", "P", lambda: self.step(-1), still=True),
                     self.play_button,
                     IconButton("track_next", "Следующий", "N", lambda: self.step(1), still=True),
                     self.loop_button):
            row.addWidget(item)
        row.addWidget(right, 1)
        box.addLayout(row)
        self.root.addWidget(self.panel)

    def build_pops(self):
        percent = lambda v: f"{v}%"
        self.tone_pop = Pop(self, "ТОН И ТЕМП", self.reset_tone)
        self.key_slider = self.tone_pop.row("Тон, полутоны", -6, 6, 0,
                                            lambda v: f"{v:+d}" if v else "0", self.set_key)
        self.tempo_slider = self.tone_pop.row("Темп", 50, 200, 100, percent,
                                              lambda v: self.set_rate(v / 100))
        self.tone_pop.note("Меняются независимо друг от друга. Чем дальше от нуля, тем заметнее "
                           "обработка.")
        self.pic_pop = Pop(self, "КАРТИНКА", self.reset_picture)
        self.look_sliders = {
            key: self.pic_pop.row(name, low, high, 100, percent,
                                  lambda v, key=key: self.set_look(key, v))
            for key, name, low, high in (("light", "Яркость", 50, 150),
                                         ("contrast", "Контраст", 50, 150),
                                         ("color", "Насыщенность", 0, 200))}
        chips = QHBoxLayout()
        chips.addWidget(chip("Повернуть на 90°", lambda: self.set_look(
            "turn", (self.look["turn"] + 90) % 360)))
        chips.addWidget(chip("Вписать / заполнить", lambda: self.set_look(
            "fill", not self.look["fill"])))
        chips.addStretch()
        self.pic_pop.box.addLayout(chips)
        self.sub_pop = Pop(self, "СУБТИТРЫ", self.drop_subs, reset_name="Выключить")
        line = QHBoxLayout()
        self.sub_name = chip("Открыть файл…", self.pick_subs)
        line.addWidget(self.sub_name)
        line.addStretch()
        self.sub_pop.box.addLayout(line)
        self.sub_pop.row("Размер", 14, 40, 22, str, self.sub_size)
        self.sub_pop.row("Сдвиг по времени", -100, 100, 0,
                         lambda v: f"{v / 10:+.1f} с".replace(".", ",") if v else "0,0 с",
                         self.sub_shift)
        self.sub_pop.note("Файл .srt или .vtt рядом с видео подхватывается сам.")
        self.volume_pop = Pop(self, "ГРОМКОСТЬ", self.toggle_mute, wide=240, reset_name="Без звука")
        self.volume = slider(0, 100, round(self.audio.volume() * 100), "Громкость")
        self.volume.valueChanged.connect(lambda v: self.audio.setVolume(v / 100))
        self.volume_pop.box.addWidget(self.volume)

    def show_kind(self):
        """Что показывать для музыки, а что для видео."""
        for item in (self.shuffle_button, self.loop_button, self.queue_button, self.eq_button):
            item.setVisible(self.sound)
        for item in (self.sub_button, self.pic_button, self.full_button):
            item.setVisible(not self.sound)
        if not self.sound:
            self.queue_button.setChecked(False)
            self.queue_panel.reveal(False)
            self.stage.aside(0)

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
        self.wave.levels, self.wave.share = [], 0.0
        self.wave.setFixedHeight(30 if self.sound else 18)
        self.resume_at = self.memory.get("places", {}).get(path, 0)
        if self.pipe.eq.flat:
            self.pipe.stop()  # новый файл на ровном эквалайзере — обычным путём
        if self.sound:
            self.show_track(path)
        else:
            beside = subs.beside(path)
            if beside:
                self.load_subs(beside, quiet=True)
        self.show_kind()
        self.surface()
        self.player.setSource(QUrl.fromLocalFile(path))
        self.pipe.clear()
        self.apply_eq(tuple(self.eq.gains))
        self.tone_text()
        self.queue_panel.fill(self.queue.items, path)
        self.player.play()
        if self.sound:
            threading.Thread(target=self.make_wave, args=(path,), daemon=True).start()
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

    def make_wave(self, path):
        try:
            levels = media.peaks(path)
        except Exception:
            levels = []
        try:
            self.waved.emit(path, levels)
        except RuntimeError:
            pass

    def got_wave(self, path, levels):
        if path == self.path and levels:
            top = max(levels) or 1
            self.wave.levels = [v / top for v in levels]
            self.wave.update()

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
        self.eq.setVisible(not self.eq.isVisible())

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

    # --- очередь -----------------------------------------------------------------
    def eventFilter(self, source, event):
        if source is self.stage and event.type() == QEvent.Resize:
            self.queue_panel.place()
        return super().eventFilter(source, event)

    def toggle_queue(self):
        if not self.sound:
            return
        open_ = not self.queue_panel.open
        self.queue_button.setChecked(open_)
        self.queue_panel.fill(self.queue.items, self.path)
        self.queue_panel.reveal(open_)
        self.stage.aside(WIDE + 12 if open_ else 0)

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
            self.stack.setCurrentWidget(self.stage)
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
        self.sub_pop.hide()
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
        for pop in (self.tone_pop, self.pic_pop, self.sub_pop, self.volume_pop):
            pop.hide()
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

    def moved(self, *_):
        length, at = self.player.duration(), self.player.position()
        self.wave.length = length / 1000
        self.wave.share = at / length if length else 0.0
        self.wave.update()
        self.time.setText(clock(at / 1000))
        self.total.setText(clock(length / 1000))
        levels = self.wave.levels
        self.stage.target = .25 + .75 * levels[min(len(levels) - 1, int(self.wave.share * len(levels)))] \
            if levels else .5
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

    def more_menu(self):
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
        chosen = menu.exec(self.more_button.mapToGlobal(self.more_button.rect().bottomLeft()))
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
        self.panel.setVisible(True)
        if full:
            self.eq.hide()
        self.canvas.unsetCursor()
        self.unsetCursor()
        if full:
            self.idle = time.monotonic()
            self.watch.start(300)
        else:
            self.watch.stop()

    def hide_panel(self):
        """Во весь экран: мышь замерла — панель и курсор прячутся."""
        pointer = QCursor.pos()
        if pointer != self.pointer:
            self.pointer, self.idle = pointer, time.monotonic()
            self.panel.show()
            self.screen_.unsetCursor()
            self.canvas.unsetCursor()
        elif time.monotonic() - self.idle > 2.5 and \
                self.player.playbackState() == QMediaPlayer.PlayingState:
            self.panel.hide()
            self.screen_.setCursor(Qt.BlankCursor)
            self.canvas.setCursor(Qt.BlankCursor)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.queue_panel.open and not self.isFullScreen():
            return self.toggle_queue()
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
        self.stage.timer.stop()
        self.watch.stop()
