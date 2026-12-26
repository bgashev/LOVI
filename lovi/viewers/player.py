"""Плеер: почти пустое окно. Обложка или кадр, а управление — одна всплывающая капсула.
Очередь и настройки живут в боковой панели, остальное под «⋯» и «В LOVI»."""
import json
import os
import threading
from collections import OrderedDict
from types import SimpleNamespace

from PySide6.QtCore import Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QCursor, QImage, QKeySequence, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaMetaData, QMediaPlayer, QVideoFrame
from PySide6.QtMultimediaWidgets import QVideoWidget
from PySide6.QtWidgets import QFileDialog, QHBoxLayout, QMenu, QStackedWidget, QVBoxLayout, QWidget

from ..editor.controls import ICONS, IconButton
from ..playlist import clock
from ..store import data_dir
from ..menusigns import dress
from ..widgets import round_menu
from . import KINDS, bridge, peaks, queuelist, subs, tags
from .base import ViewerWindow
from .canvas import NEUTRAL, Canvas
from .capsule import HIGH, Capsule, Clock, Dot, Gap, Line, Quiet, Wave, Word
from .eqpanel import EqPanel, Pipe
from .helper import Helper
from .mini import Mini
from .queuepanel import QueuePanel
from .stage import Fader, Panel, Stage, link, made_art, pill_button

AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")
LISTS = (".m3u", ".m3u8")
RATES = (.5, .75, 1.0, 1.25, 1.5, 2.0)
KEEP = 200  # стольким файлам помним место остановки

ICONS.update({
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "track_back": '<path d="M18 6l-9 6 9 6zM6 6v12"/>',
    "track_next": '<path d="M6 6l9 6-9 6zM18 6v12"/>',
    "back10": '<path d="M11 6l-6 6 6 6M19 6l-6 6 6 6"/>',
    "ahead10": '<path d="M13 6l6 6-6 6M5 6l6 6-6 6"/>',
    "shuffle": '<path d="M3 6h3l12 12h3M3 18h3L18 6h3M18 3l3 3-3 3M18 15l3 3-3 3"/>',
    "mini": '<rect x="3" y="5" width="18" height="14" rx="3"/><rect x="12" y="12" width="6" height="4" rx="1"/>',
    "sub": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 14h4M13 14h4M7 11h2"/>',
    "pic": '<circle cx="12" cy="12" r="8"/><path d="M12 4v16M12 8h6M12 12h8M12 16h6"/>',
})


class Screen(QVideoWidget):
    clicked = Signal()
    double = Signal()
    wheeled = Signal(int)
    asked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        elif event.button() == Qt.RightButton:
            self.asked.emit()

    def wheelEvent(self, event):
        if event.angleDelta().y():
            self.wheeled.emit(5 if event.angleDelta().y() > 0 else -5)

    def mouseDoubleClickEvent(self, _):
        self.double.emit()


class Viewer(Helper, ViewerWindow):
    kind = "player"
    floating = True
    least = (620, 480)
    waved = Signal(str, object)
    neared = Signal(str, object)
    known = Signal(str, object)
    learned = Signal(str, object)
    framed = Signal()
    blind = set()       # кодеки, которых видеокарта этого компьютера не умеет: узнаём один раз
    usual = (960, 640)

    def __init__(self, host=None, home=None):
        super().__init__(host, home)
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
        self.canvas, self.stage = Canvas(), Stage()
        self.canvas.lift = HIGH + 34.0      # капсула при открытии на виду
        # быстрый вывод рисует система, и в прозрачном окне программы его не видно: внутри показываем холстом
        self.screen_ = None if home else Screen()
        self.player.setVideoOutput(self.screen_ or self.canvas.sink)
        if hasattr(self.player, "setPitchCompensation"):
            self.player.setPitchCompensation(True)
        for item in self.surfaces():
            self.stack.addWidget(item)
        self.root.addWidget(self.stage, 1)

        self.bridge, self.facts = bridge.Bridge(self.player, self), None
        self.known.connect(self.keep_facts)
        self.watch = QTimer(self)       # ждём первую картинку: молчит — показываем сами
        self.watch.setInterval(150)
        self.watch.timeout.connect(self.check_picture)
        self.pipe = Pipe(self.player, self.audio)
        self.waves = {}         # файл → волна; None — считается
        self.waved.connect(self.keep_wave)
        self.covers = OrderedDict()     # обложки соседних песен
        self.neared.connect(self.keep_cover)
        self.build_panel()
        self.build_controls()
        self.helper_start()

        for item in self.surfaces():
            item.clicked.connect(self.toggle)
            item.asked.connect(self.more_menu)
            item.wheeled.connect(self.louder)
            item.double.connect(self.toggle_full)
        self.stage.clicked.connect(self.toggle)
        self.stage.doubled.connect(self.toggle_full)
        self.stage.swiped.connect(self.turn)
        self.stage.asked.connect(self.more_menu)
        self.stage.wheeled.connect(self.louder)
        self.player.positionChanged.connect(self.moved)
        self.player.durationChanged.connect(self.moved)
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.mediaStatusChanged.connect(self.status)
        self.player.errorOccurred.connect(self.failed)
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
                           (",", lambda: self.frame(-1)), (".", lambda: self.frame(1)),
                           ("A", self.toggle_ab), ("B", self.add_mark), ("T", lambda: self.path and self.open_page("words")),
                           ("PgDown", lambda: self.next_place(1)), ("PgUp", lambda: self.next_place(-1))):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.arrange()

    def surfaces(self):
        """Чем показываем видео: быстрый вывод системы и свой холст."""
        return [item for item in (self.screen_, self.canvas) if item is not None]

    def build_controls(self):
        """Две капсулы: над музыкой — часть окна, над видео — своё окошко (видео рисует система)."""
        self.stage.video, self.stage.panel = self.stack, self.panel
        for item in (self.stack, self.panel):
            item.setParent(self.stage)
        self.decks = [self.build_deck(True), self.build_deck(False)]
        self.play_button, self.volume = self.decks[0].play, self.decks[0].volume
        self.volume.valueChanged.connect(lambda _: self.loudly())
        self.volume.valueChanged.connect(lambda v: self.decks[1].volume.setValue(v))
        self.decks[1].volume.valueChanged.connect(lambda v: self.volume.setValue(v))
        for deck in self.decks:
            deck.volume.share = self.audio.volume()
        self.quiet = Quiet(self, self.held, lambda: bool(not self.path or self.page))
        self.quiet.faded.connect(self.fade)

    def build_deck(self, music):
        cap = Capsule(self.stage, over=not music and self.home is None)
        d = SimpleNamespace(cap=cap, wave=Wave(), clock=Clock(), volume=Line("Громкость"))
        d.play = Dot("play", "Играть", "Пробел", self.toggle, go=True)
        if music:
            back = Dot("track_back", "Предыдущая песня", "P", lambda: self.step(-1), wide=True)
            ahead = Dot("track_next", "Следующая песня", "N", lambda: self.step(1), wide=True)
            d.extra = Dot("list", "Очередь", "Q", self.toggle_queue)
            d.extra.setCheckable(True)
        else:
            back = Dot("back10", "Назад на 10 секунд", "J", lambda: self.jump(-10), wide=True)
            ahead = Dot("ahead10", "Вперёд на 10 секунд", "", lambda: self.jump(10), wide=True)
            d.extra = Dot("full", "Во весь экран", "F", self.toggle_full)
        d.mute = Dot("volume", "Без звука", "M", self.toggle_mute, wide=True)
        d.lovi = Word("Дальше" if self.home else "В LOVI", "Отдать файл другому инструменту", self.lovi_menu)
        d.more = Dot("more", "Ещё", "", self.more_menu)
        d.wave.seek.connect(self.seek_share)
        cap.add(back, d.play, ahead, d.wave, d.clock, Gap(), d.mute, d.volume, d.extra, d.lovi, d.more)
        cap.stretch = d.wave
        return d

    @property
    def deck(self):
        return self.decks[0 if self.sound else 1]

    # --- появление и уход ---------------------------------------------------------
    def held(self, point):
        return self.deck.cap.holds(point) or (
            self.panel.isVisible() and self.panel.rect().contains(self.panel.mapFromGlobal(point)))

    def fade(self, alpha):
        for deck in self.decks:
            deck.cap.fade(alpha)
        self.title.alpha = self.drops.alpha = alpha
        for item in (self.title, self.drops, *self.drops.items):
            item.update()
        self.canvas.lift = (HIGH + 34) * alpha
        self.canvas.update()
        blank = alpha < .02
        for item in (self.stage, *self.surfaces()):
            if blank:
                item.setCursor(Qt.BlankCursor)
            elif item.cursor().shape() == Qt.BlankCursor:
                item.unsetCursor()

    def place_caps(self):
        shown = {"music": 0, "video": 1}.get(self.stage.mode)
        for n, deck in enumerate(self.decks):
            deck.cap.want(n == shown)
            if n == shown:
                deck.cap.place(self.stage.film() if n else self.stage.body())
                deck.cap.raise_()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "decks"):
            self.place_caps()
            if self.bridge.on:
                self.bridge.aim(self.sink_now(), self.screen_px())

    # --- волна --------------------------------------------------------------------
    def ask_wave(self):
        """Волну считаем в фоне и один раз; у очень длинных файлов остаётся ровная линия."""
        path, length = self.path, self.player.duration() / 1000
        if not path or not 1 < length <= peaks.LONGEST or path in self.waves:
            return
        if not self.sound and self.player.position() < 2500:    # сначала пусть видео разойдётся: диск один
            return
        self.waves[path] = None

        def work():
            found = peaks.read(path)
            try:
                self.waved.emit(path, found)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def keep_wave(self, path, found):
        self.waves[path] = found
        if path == self.path:
            for deck in self.decks:
                deck.wave.peaks = found
                deck.wave.update()

    def build_panel(self):
        percent = lambda v: f"{v}%"
        self.panel = Panel(self.stage)
        self.panel.closed.connect(lambda: self.show_page(None))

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
        self.listen_button = pill_button("Расслышать речь", lambda: (self.show_page("words"), self.lines or self.hear_words()))
        self.size_slider = Fader("Размер", 14, 40, 22, str, self.sub_size)
        self.shift_slider = Fader("Сдвиг по времени", -100, 100, 0,
                                  lambda v: f"{v / 10:+.1f} с".replace(".", ",") if v else "0,0 с",
                                  self.sub_shift)
        self.panel.add("subs", "Субтитры",
                       page(self.sub_name, self.listen_button, self.size_slider, self.shift_slider),
                       link("Выключить", self.drop_subs))
        self.helper_pages(page)

    # --- боковая панель -----------------------------------------------------------
    def show_page(self, name):
        self.page = name
        if name:
            self.panel.turn(name)
        if name == "queue":
            self.queue_panel.fill(self.queue.items, self.path)
        self.decks[0].extra.setChecked(name == "queue")
        self.stage.side = bool(name)
        self.stage.arrange()
        self.place_caps()

    def open_page(self, name):
        self.show_page(None if self.page == name else name)

    def backdrop(self):
        return "#000000" if hasattr(self, "stage") and self.stage.mode == "video" else super().backdrop()

    def arrange(self):
        """Что показывать для музыки, а что для видео."""
        self.stage.mode = "empty" if not self.path else "music" if self.sound else "video"
        if getattr(self, "halo", None):     # кайма углов одного цвета с фоном
            self.halo.update()
        self.stage.full = self.isFullScreen()
        self.cap, self.lovi = self.deck.cap, self.deck.lovi
        allowed = (*(("queue", "eq") if self.sound else ("pic", "subs")), "tone", "words", "marks", "hear")
        self.show_page(self.page if self.path and self.page in allowed else None)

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
        self.elide()
        if not self.queue.select(path):
            self.queue.set([p for p in self.siblings()
                            if (os.path.splitext(p)[1].lower() in AUDIO) == self.sound] or [path], path)
        if self.mini and self.mini.video == self.sound:
            self.leave_mini()
        self.subs, self.shift_ms = None, 0
        self.sub_name.setText("Открыть файл…")
        self.canvas.say("")
        self.helper_load(path)
        self.look["turn"] = 0
        self.key = 0  # тон подбирают под конкретную песню
        self.key_slider.setValue(0)
        for deck in self.decks:
            deck.wave.share, deck.wave.peaks = 0.0, self.waves.get(path) or []
        self.resume_at = self.memory.get("places", {}).get(path, 0)
        if self.pipe.eq.flat and not self.sound:
            self.pipe.stop()  # фильм на ровном эквалайзере идёт обычным путём: так картинка точно вровень со звуком
        if self.sound:
            self.show_track(path)
        else:
            beside = subs.beside(path)
            if beside:
                self.load_subs(beside, quiet=True)
        if self.bridge.on:
            self.bridge.stop()
            self.player.setVideoOutput(self.screen_ or self.canvas.sink)
        self.surface()
        self.arrange()
        if not self.sound:
            self.sink_now().setVideoFrame(QVideoFrame())    # кадр прошлого фильма не должен сойти за новый
        self.player.setSource(QUrl.fromLocalFile(path))
        self.look_inside(path)
        self.pipe.clear()
        self.apply_eq(tuple(self.eq.gains))
        self.queue_panel.fill(self.queue.items, path)
        self.neighbours()
        self.player.play()
        if self.mini:
            self.mini.update()

    # --- кодек, которого не знает видеокарта -----------------------------------------
    def look_inside(self, path):
        self.facts, self.waited, self.trouble, self.opened_once = None, 0, False, False
        self.watch.stop()
        if self.sound:
            return

        def work():
            found = bridge.read_facts(path)
            try:
                self.known.emit(path, found)
            except RuntimeError:
                pass
        threading.Thread(target=work, daemon=True).start()

    def keep_facts(self, path, found):
        if path != self.path or self.sound or self.bridge.on:
            return
        self.opened_once = not found    # разобрать не смог и FFmpeg: больше надеяться не на что
        if not found:
            return self.say("Не получается проиграть этот файл") if self.trouble else None
        self.facts = found
        if found["codec"] in self.blind:
            return self.build_bridge()
        self.watch.start()

    def check_picture(self):
        """Плеер играет, а кадров нет: видеокарта такого кодека не умеет."""
        sink = self.player.videoSink()
        if self.sound or not self.facts or sink is not None and sink.videoFrame().isValid():
            return self.watch.stop()
        status = self.player.mediaStatus()
        if status == QMediaPlayer.LoadingMedia or status == QMediaPlayer.NoMedia:
            return
        self.waited += 1
        if self.waited >= (4 if self.facts["codec"] == "av1" else 10) or status in (
                QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia):
            self.blind.add(self.facts["codec"])
            self.build_bridge()

    def build_bridge(self):
        self.watch.stop()
        paused = self.player.playbackState() == QMediaPlayer.PausedState
        ended = self.player.mediaStatus() in (QMediaPlayer.EndOfMedia, QMediaPlayer.InvalidMedia)
        self.player.setVideoOutput(None)
        if self.facts["sound"] and self.player.mediaStatus() != QMediaPlayer.InvalidMedia:
            self.player.setActiveVideoTrack(-1)
            if ended:
                self.player.setPosition(0)
        else:       # без звука плееру нечем мерить время: даём ему тишину той же длины
            try:
                quiet = bridge.silence(max(.5, self.facts["length"]))
            except (OSError, bridge.subprocess.SubprocessError):
                return self.say("Не получается проиграть этот файл")
            self.player.setSource(QUrl.fromLocalFile(quiet))
        self.bridge.start(self.path, self.facts, self.sink_now(), self.screen_px())
        if not paused:
            self.player.play()

    def screen_px(self):
        target = self.mini.canvas if self.mini and self.mini.canvas else self.stack
        return round(max(target.width(), target.height()) * self.devicePixelRatioF())

    def target_now(self):
        if self.mini and self.mini.canvas:
            return self.mini.canvas
        return self.canvas if self.subs or self.look != NEUTRAL or self.screen_ is None else self.screen_

    def sink_now(self):
        target = self.target_now()
        return target.videoSink() if isinstance(target, Screen) else target.sink

    def show_track(self, path):
        data = tags.read(path)
        cover = QImage()
        if data["cover"]:
            cover.loadFromData(data["cover"])
        title = data["title"] or os.path.splitext(os.path.basename(path))[0]
        line = data["artist"] or os.path.basename(os.path.dirname(path))
        self.stage.set_track(title, line, cover)

    def neighbours(self):
        """Обложки соседних песен: видны по бокам, к ним смахивают. Читаем их в фоне."""
        items, near, missing = self.queue.items, {}, []
        if self.sound and len(items) > 1:
            for side in (-1, 1):
                path = items[(self.queue.at + side) % len(items)]
                if path not in self.covers:
                    self.covers[path] = made_art(os.path.splitext(os.path.basename(path))[0])
                    missing.append(path)
                near[side] = self.covers[path]
        self.stage.near = near
        self.stage.update()
        if not missing:
            return

        def work():
            for path in missing:
                image, data = QImage(), tags.read(path)
                if data["cover"]:
                    image.loadFromData(data["cover"])
                if image.isNull():
                    image = made_art(data["title"] or os.path.splitext(os.path.basename(path))[0])
                elif max(image.width(), image.height()) > 900:
                    image = image.scaled(900, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                try:
                    self.neared.emit(path, image)
                except RuntimeError:
                    return
        threading.Thread(target=work, daemon=True).start()

    def keep_cover(self, path, image):
        self.covers[path] = image
        while len(self.covers) > 12:
            self.covers.popitem(last=False)
        self.neighbours()

    def elide(self):
        """У музыки название и так крупно под обложкой."""
        self.title.show_text("" if self.sound or not self.path else os.path.basename(self.path))

    def status(self, status):
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia) and self.resume_at:
            at, self.resume_at = self.resume_at, 0
            if at < self.player.duration() - 8000:
                self.player.setPosition(at)
                self.say(f"Продолжаю с {clock(at / 1000)}")
        if status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self.show_marks()
        if status == QMediaPlayer.EndOfMedia and self.ab and self.ab[1] is not None:
            self.player.setPosition(self.ab[0])
            return self.player.play()
        if status == QMediaPlayer.EndOfMedia:
            self.memory.get("places", {}).pop(self.path, None)
            if self.loop:
                self.player.setPosition(0)
                self.player.play()
            elif self.sound:
                if self.queue.at + 1 < len(self.queue.items):
                    self.stage.push(1)

    def failed(self, error, text):
        if not self.sound and not self.bridge.on and self.path and error in (
                QMediaPlayer.FormatError, QMediaPlayer.ResourceError):
            self.trouble = True
            if self.opened_once:
                return self.say("Не получается проиграть этот файл")
            return      # check_picture попробует показать файл сам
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
        self.memory["volume"] = self.volume.value() / 100       # не настоящую: её меняют выравнивание и таймер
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
        """Музыка идёт через запас всегда: обычный путь Qt после нескольких пауз начинает хрипеть."""
        self.pipe.tune(gains, self.key, self.player.playbackRate())
        self.memory["eq"] = list(gains)
        # уже идём через фильтр — там и остаёмся: переключать пути посреди движения ручки —
        # это щелчки и паузы
        wanted = not self.pipe.eq.flat or self.key != 0 or self.pipe.on or self.sound
        self.eq.note = ""
        if wanted and not self.pipe.start() and (self.key or not self.pipe.eq.flat):
            self.eq.note = "Звуковая карта не поддерживает эквалайзер"
            if self.key:
                self.say("Звуковая карта не даёт менять тон")
        self.eq.update()

    def set_key(self, semitones):
        self.key = semitones
        self.apply_eq(tuple(self.eq.gains))

    def reset_tone(self):
        self.key_slider.setValue(0)
        self.tempo_slider.setValue(100)

    # --- очередь -----------------------------------------------------------------
    def toggle_queue(self):
        if not self.sound or not self.path:
            return
        self.open_page("queue")

    def step(self, direction):
        """Соседний файл: у музыки обложка сначала доезжает."""
        self.stage.push(direction) if self.sound and len(self.queue.items) > 1 else self.turn(direction)

    def turn(self, direction):
        path = self.queue.step(direction)
        if path and (path != self.path or len(self.queue.items) == 1):
            self.load(path)

    def refill(self):
        self.queue_panel.fill(self.queue.items, self.path)
        self.neighbours()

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
        target, sink = self.target_now(), self.sink_now()
        old = self.player.videoSink()
        if self.bridge.on:
            self.bridge.aim(sink, self.screen_px())
        elif sink is not old:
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
                                              "Субтитры (*.srt *.vtt *.ass *.ssa)")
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
        if self.home is not None:
            return self.home.box.back()     # играет в окошке, а программа свободна
        self.hide()

    def leave_mini(self, show=True):
        mini, self.mini = self.mini, None
        if mini is None:
            return
        if self.path:
            self.surface()
        mini.hide()
        mini.deleteLater()
        if show and self.home is not None:
            from . import open_here
            self.main_window()
            open_here(self.host, self.kind)
        elif show:
            self.show()
            self.raise_()
            self.activateWindow()

    def left(self):
        """Музыка играет дальше, видео без зрителя ждёт."""
        if not self.sound and not self.mini:
            self.player.pause()

    def hand(self):
        return {"path": self.path, "at": self.player.position(), "queue": list(self.queue.items), "rate": self.tempo_slider.value(),
                "paused": self.player.playbackState() != QMediaPlayer.PlayingState}

    def take(self, kept):
        """Продолжить с того же места, с той же очередью."""
        if not kept.get("path") or not os.path.isfile(kept["path"]):
            return
        self.queue.set(kept["queue"], kept["path"])
        self.load(kept["path"])
        self.tempo_slider.setValue(kept["rate"])
        self.resume_at, self.moving = 0, kept

        def settle():
            """Перемотать можно, только когда файл открылся."""
            if self.moving is not kept or self.path != kept["path"]:
                return
            if not self.player.duration():
                return QTimer.singleShot(40, self, settle)
            self.moving = None
            self.player.setPosition(kept["at"])
            if kept["paused"]:
                self.player.pause()
        settle()

    moving = None

    def present(self):
        if self.home is not None:
            mini, self.mini = self.mini, None
            if mini is not None:
                mini.hide()
                mini.deleteLater()
                if self.path:
                    self.surface()
            return super().present()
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
        self.pipe.play(playing, self.player.mediaStatus() == QMediaPlayer.EndOfMedia)
        for item in (*(deck.play for deck in self.decks), self.mini.play_button if self.mini else None):
            if item:
                item.icon_name = "pause" if playing else "play"
                item.update()
        self.stage.set_playing(playing and self.sound)

    def moved(self, *_):
        length, at = self.player.duration(), self.player.position()
        self.ask_wave()
        deck, share = self.deck, at / length if length else 0.0
        deck.wave.share = share
        found = deck.wave.peaks
        self.stage.loud = found[min(len(found) - 1, int(share * len(found)))] if found else 0.0
        if deck.cap.alpha > .01:        # спрятанную капсулу не перерисовываем
            deck.wave.update()
        deck.clock.say(f"{clock(at / 1000)} / {clock(length / 1000)}")
        if self.subs:
            words = self.subs.at(at, self.shift_ms)
            self.canvas.say(words)
            if self.mini and self.mini.canvas:
                self.mini.canvas.say(words)
        self.helper_moved(at)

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
        for deck in self.decks:
            deck.mute.set_icon("mute" if self.audio.isMuted() else "volume")
        self.say("Без звука" if self.audio.isMuted() else f"Громкость {self.volume.value()}%")

    def toggle_loop(self):
        self.loop = not self.loop
        self.say("Повтор включён" if self.loop else "Повтор выключен")

    def set_rate(self, rate):
        self.player.setPlaybackRate(rate)
        if self.tempo_slider.value() != round(rate * 100):
            self.tempo_slider.blockSignals(True)
            self.tempo_slider.setValue(round(rate * 100))
            self.tempo_slider.blockSignals(False)
        self.apply_eq(tuple(self.eq.gains))

    def rate_step(self, by):
        now = min(range(len(RATES)), key=lambda i: abs(RATES[i] - self.player.playbackRate()))
        rate = RATES[max(0, min(len(RATES) - 1, now + by))]
        self.tempo_slider.setValue(round(rate * 100))
        self.say(f"Темп {round(rate * 100)}%")

    def more_menu(self):
        """Всё, чего нет на капсуле. Инструменты LOVI — на соседней кнопке."""
        menu = round_menu(QMenu(self))
        actions = {menu.addAction("Открыть файл…"): self.browse}

        def add(name, slot, on=None):
            action = menu.addAction(name)
            if on is not None:
                action.setCheckable(True)
                action.setChecked(on)
            actions[action] = slot

        if self.path:
            menu.addSeparator()
            if self.sound:
                add("Эквалайзер", self.toggle_eq, self.page == "eq")
            else:
                add("Субтитры", lambda: self.open_page("subs"), self.page == "subs")
                add("Картинка", lambda: self.open_page("pic"), self.page == "pic")
            add("Слова песни" if self.sound else "Речь и слова", lambda: self.open_page("words"), self.page == "words")
            add("Главы и отметки", lambda: self.open_page("marks"), self.page == "marks")
            add("Тон и темп", lambda: self.open_page("tone"), self.page == "tone")
            add("Прослушивание", lambda: self.open_page("hear"), self.page == "hear")
            menu.addSeparator()
            add("Повторять", self.toggle_loop, self.loop)
            add("Повторять отрезок", self.toggle_ab, bool(self.ab))
            if self.sound:
                add("Перемешать очередь", self.shuffle_queue)
            else:
                add("Кадр в PNG", self.snapshot)
                self.track_actions(menu, actions)
            add("Мини-плеер", self.enter_mini)
            add("Обычное окно" if self.isFullScreen() else "Во весь экран", self.toggle_full)
        dress(menu)
        cap = self.deck.cap
        pointer = QCursor.pos()
        chosen = menu.exec(self.menu_spot(menu, self.deck.more) if cap.holds(pointer) else pointer)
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
            image = self.sink_now().videoFrame().toImage()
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
        hidden = full and not self.sound        # над видео во весь экран нет даже названия
        self.title.setVisible(not hidden)
        self.drops.setVisible(not hidden)
        self.stage.full = full
        self.stage.arrange()
        self.place_caps()
        self.quiet.wake()

    def take_files(self, paths):
        self.queue.set(paths if len(paths) > 1 else [])
        self.load(paths[0])

    def escape_inside(self):
        if self.page:
            self.show_page(None)
            return True
        return False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and self.page and not self.isFullScreen():
            return self.show_page(None)
        super().keyPressEvent(event)

    # --- «В LOVI» -----------------------------------------------------------------
    def lovi_entries(self):
        if self.sound:
            first = [self.tool_entry("Аудиоредактор", "audio"),
                     self.tool_entry("Анализ звука", "analysis")]
        else:
            first = [self.tool_entry("Быстрая обрезка", "video"),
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
        self.helper_stop()
        self.remember()
        self.watch.stop()
        self.bridge.stop()
        self.pipe.stop()
        self.player.stop()
        self.player.setSource(QUrl())  # отпустить файл: на Windows иначе не удалить
        self.path = None
        self.queue.set([])
        self.arrange()
        self.stage.timer.stop()
