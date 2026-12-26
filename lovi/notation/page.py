"""«Нотный редактор»: экран инструмента."""
import os
import struct
import threading
import time

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QFileDialog, QFrame, QLineEdit

from .. import stats, store
from ..analysis.icons import IconButton

from ..glidescroll import GlideScroll
from ..studio import TOP, FullPage, drop_menu
from ..toolparts import painter
from ..voiceparts import cool
from ..widgets import T
from . import bandsigns, compose, drift, edit, files, midi_in, soundlook, take, templates
from ..omr.check import Check
from .keys_in import KeysIn
from .model import CREDITS, LEFT, PARTS, Q, RIGHT, STRINGS, TUNING, VOICES, WHOLE, Pitch, Score, at_place, moved, spell
from .paper import Layout, Press
from .paper import FIELDS, said
from .invite import Invite
from .parts import EDGE, INNER, Looks, Mixer, NoteCard, Signs, Song, Tool, Transport, tiny
from .sheet import Sheet, dress
from .sound import Clock, Piano, bowed, gain, notes, pedal_moves

PAPER = (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".heif")   # это читает сканер
MASK = "Ноты LOVI (*.lovinotes)"
OPEN = "Ноты (*.lovinotes *.musicxml *.mxl *.xml *.mid *.midi *.pdf *.png *.jpg *.jpeg *.webp *.heic *.tif *.tiff)"
READS = (".lovinotes", ".musicxml", ".mxl", ".xml", ".mid", ".midi")
RU = ("До", "Ре", "Ми", "Фа", "Соль", "Ля", "Си")
MAJORS = ("До-бемоль", "Соль-бемоль", "Ре-бемоль", "Ля-бемоль", "Ми-бемоль", "Си-бемоль", "Фа", "До", "Соль", "Ре", "Ля", "Ми",
          "Си", "Фа-диез", "До-диез")
MINORS = ("Ля-бемоль", "Ми-бемоль", "Си-бемоль", "Фа", "До", "Соль", "Ре", "Ля", "Ми", "Си", "Фа-диез", "До-диез", "Соль-диез",
          "Ре-диез", "Ля-диез")
METERS = ((4, 4), (3, 4), (2, 4), (6, 8), (12, 8), (9, 8), (3, 8), (5, 4), (7, 8), (2, 2))
LETTERS = {Qt.Key_C: 0, Qt.Key_D: 1, Qt.Key_E: 2, Qt.Key_F: 3, Qt.Key_G: 4, Qt.Key_A: 5, Qt.Key_B: 6}
SIGN = {-2: "♭♭", -1: "♭", 0: "", 1: "♯", 2: "𝄪"}


# латинские имена, как в нотах: B — си-бемоль, H — си; минор со строчной
LATIN_MAJOR = ("Ces", "Ges", "Des", "As", "Es", "B", "F", "C", "G", "D", "A", "E", "H", "Fis", "Cis")
LATIN_MINOR = ("as", "es", "b", "f", "c", "g", "d", "a", "e", "h", "fis", "cis", "gis", "dis", "ais")
PACES = (1.0, .75, .5)       # темп для разучивания
PICKUPS = (("Нет", 0), ("Восьмая", Q // 2), ("Четверть", Q), ("Четверть с точкой", Q * 3 // 2), ("Две четверти", 2 * Q), ("Три четверти", 3 * Q))


def latin(fifths, minor):
    return LATIN_MINOR[fifths + 7] + "-moll" if minor else LATIN_MAJOR[fifths + 7] + "-dur"


def key_name(fifths, minor):
    return (MINORS if minor else MAJORS)[fifths + 7] + (" минор" if minor else " мажор")


def say(pitch):
    return f"{RU['CDEFGAB'.index(pitch.step)]}{SIGN[pitch.alter]} {pitch.octave}"


def fade_away(widget):
    """Экран сканера тает снимком: под ним уже стоят готовые ноты."""
    from PySide6.QtWidgets import QLabel

    from ..widgets import animate
    ghost = QLabel(widget.parentWidget())
    ghost.setAttribute(Qt.WA_TransparentForMouseEvents)
    ghost.setGeometry(widget.geometry())
    shot = widget.grab()
    widget.hide()
    widget.deleteLater()
    ghost.show()

    def step(value):
        image = shot.copy()
        image.fill(Qt.transparent)
        image.setDevicePixelRatio(shot.devicePixelRatio())
        p = painter(image)
        p.setOpacity(value)
        p.drawPixmap(0, 0, shot)
        p.end()
        ghost.setPixmap(image)
    step(1.0)
    animate(ghost, 1.0, 0.0, 380, step, done=ghost.deleteLater)


def _still(widget):
    """Карточка ещё на экране, а не удалена."""
    from shiboken6 import isValid
    return isValid(widget)


class NotesPage(FullPage):
    key, title, empty = "notes", "Нотный редактор", "Открыть ноты"
    want, least = (1220, 820), (940, 660)
    masks = OPEN
    exported = Signal(str, str)
    stepped = Signal(float)

    def __init__(self, box):
        super().__init__(box)
        self.consent.hide()
        self.score, self.path, self.dirty = Score(), "", False
        self.press, self.layout_ = Press(), None
        self.past, self.future = [], []
        self.level, self.dots, self.rest, self.alter = 2, 0, False, None     # чем пишем: 2 — четверть
        self.voice, self.staff, self.caret, self.pen = 0, RIGHT, 0, True
        self.picked = {}                             # {id: {midi…} или None — целиком}
        self.piece = None                            # буфер
        self.chosen = ""                             # имя выбранного знака на листе
        self.asking = None                           # что вписываем в строку: (вид, тик, стан)
        self.done_part = 0.0
        self.busy = None                             # идёт экспорт звука: Event для отмены
        self.exported.connect(self.on_exported)
        self.stepped.connect(self.on_step)
        self.base = None                             # снимок до перетаскивания
        self.held, self.chord = set(), None          # клавиши MIDI-клавиатуры, нажатые вместе
        self.second = 0.0
        self.piano = Piano(self)
        kept = store.load_settings()
        self.piano.set_look(soundlook.clean(kept.get("notes_sound") or kept.get("notes_space")))
        self.piano.moved.connect(self.follow)
        self.piano.stopped.connect(self.halted)
        self.piano.failed.connect(self.say)
        self.keys = KeysIn(self)
        self.keys.pressed.connect(self.key_down)
        self.keys.released.connect(self.key_up)
        self.taking = None                           # идёт запись: (Take, место, стан)

        self.sheet = Sheet(self)
        self.scroll = GlideScroll(self)
        self.scroll.setWidget(self.sheet)
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setFocusPolicy(Qt.NoFocus)
        self.scroll.verticalScrollBar().valueChanged.connect(lambda _: (self.place_card(), self.place_invites()))
        self.sheet.pressed.connect(self.on_press)
        self.sheet.dragged.connect(self.on_drag)
        self.sheet.released.connect(self.on_release)
        self.sheet.framed.connect(self.on_frame)
        self.sheet.titled.connect(self.edit_field)
        self.sheet.linked.connect(self.on_link)
        self.linking = ""                            # рисуем лигу мышью: "slur" или "tie"
        self.looping, self.clicking, self.pace = False, False, 1.0
        self.whole = 0.0                             # сколько пьеса длится, с
        self.invites, self.born = {}, {}              # {стан: кнопка «Сочинить»}; {стан: [вариант, снимок нот]}
        self.card = NoteCard(self)
        self.card.asked.connect(self.on_card)
        self.song = Song(self)
        self.song.asked.connect(self.on_song)
        self.looks = Looks(self)
        self.looks.sheet.connect(self.sheet_look)
        self.looks.whole.connect(lambda mode: self.box.host.set_theme(mode))
        self.sounds = soundlook.Sounds(self)
        self.sounds.changed.connect(self.set_sound)
        self.sounds.heard.connect(self.try_sound)
        self.mixer = Mixer(self)
        self.mixer.moved.connect(lambda key, value: self.mix(lambda: edit.set_setup(self.score, mix={**self.score.setup.get("mix", {}), key: value})))
        self.mixer.mute.connect(lambda key: self.mix(lambda: self.flip("mute", key)))
        self.mixer.alone.connect(lambda key: self.mix(lambda: self.flip("alone", key)))
        self.signs = Signs(self)
        self.signs.asked.connect(self.on_sign)
        self.entry = QLineEdit(self)
        self.entry.setAlignment(Qt.AlignCenter)
        self.entry.hide()
        self.entry.editingFinished.connect(self.title_done)

        self.song_btn = IconButton("tune", "Пьеса", self.toggle_song, "flat", self)
        self.file_btn = IconButton("file", "Файл", self.file_menu, "flat", self)
        self.back_song = IconButton("wave", "Разбор", self.to_analysis, "flat", self)
        self.back_song.setToolTip("Вернуться к разбору этой песни")
        self.back_song.hide()
        self.source = ""                             # песня, из разбора которой пришли ноты
        self.look_btn = IconButton("moon", "", self.toggle_look, "flat", self)
        self.look_btn.setFocusPolicy(Qt.NoFocus)
        self.scan_btn = IconButton("scan", "Сканер", self.scan, "flat", self)
        self.scan_btn.setToolTip("Снять бумажные ноты телефоном или прочитать с фото и PDF")
        self.scan_btn.setFocusPolicy(Qt.NoFocus)
        self.desk = None                             # экран сканера, пока открыт
        self.check = Check(self)                     # сверка сомнительных тактов с бумагой
        self.check.went.connect(self.go_bar)
        self.check.ended.connect(self.checked)
        self.tone_btn = IconButton("tone", "Настроить звук", self.toggle_sounds, "flat", self)
        self.tone_btn.setToolTip("Где стоит рояль, сколько эха, яркость и ширина")
        self.tone_btn.setFocusPolicy(Qt.NoFocus)
        self.head = (self.look_btn, self.back_song, self.scan_btn, self.tone_btn, self.song_btn, self.file_btn)
        for one in self.head:
            one.corner = INNER
        self.transport = Transport(self)
        self.play_btn = self.transport.play
        tool = lambda *a: Tool(*a)
        self.pen_btn = tool("pen", "Перо: клик ставит ноту", self.toggle_pen, self, "N")
        self.note_btns = [tool(f"note{n}", name, lambda n=n: self.set_level(n), self, key) for n, (name, key) in enumerate(
            (("Целая", "7"), ("Половинная", "6"), ("Четверть", "5"), ("Восьмая", "4"), ("Шестнадцатая", "3"),
             ("Тридцать вторая", "2")))]
        self.dot_btn = tool("dot", "С точкой", self.toggle_dot, self, ".")
        self.tuplet_btn = tool("tuplet", "Триоль", self.toggle_tuplet, self, "Ctrl+3")
        self.rest_btn = tool("rest4", "Пауза", self.toggle_rest, self, "0")
        self.sign_btns = {a: tool(kind, name, lambda a=a: self.set_sign(a), self, key) for a, kind, name, key in (
            (-1, "flat", "Бемоль", "−"), (0, "natural", "Бекар", "="), (1, "sharp", "Диез", "+"))}
        self.tie_btn = tool("tie", "Связать одинаковые: протяни от ноты к ноте", self.do_tie, self, "T")
        self.slur_btn = tool("slur", "Лига: протяни от ноты к ноте", self.do_slur, self, "S")
        self.voice_btns = [tool(f"voice{v + 1}", f"Голос {v + 1}", lambda v=v: self.set_voice(v), self,
                                f"Ctrl+Alt+{v + 1}") for v in range(VOICES)]
        self.undo_btn = tool("undo", "Отменить", self.undo, self, "Ctrl+Z")
        self.redo_btn = tool("redo", "Вернуть", self.redo, self, "Ctrl+Y")
        self.bin_btn = tool("bin", "Удалить", self.drop, self, "Del")
        self.signs_btn = tool("signs", "Знаки: оттенки, штрихи, пальцы, форма, текст", self.toggle_signs, self, "Z")
        self.groups = [[self.pen_btn], [*self.note_btns, self.dot_btn, self.tuplet_btn, self.rest_btn],
                       [*self.sign_btns.values(), self.tie_btn, self.slur_btn], self.voice_btns, [self.signs_btn],
                       [self.undo_btn, self.redo_btn, self.bin_btn]]
        self.caps = []
        self.keeper = QTimer(self)
        self.keeper.setSingleShot(True)
        self.keeper.setInterval(900)
        self.keeper.timeout.connect(self.keep)
        self.setFocusPolicy(Qt.StrongFocus)
        self.wake()

    # --- файл ------------------------------------------------------------------------
    @property
    def nest(self):
        return os.path.join(str(store.data_dir()), "notation")

    @property
    def draft(self):
        return os.path.join(self.nest, "черновик.lovinotes")

    def wake(self):
        """Открыться там, где остановились."""
        try:
            with open(self.draft, encoding="utf-8") as source:
                self.score = Score.parse(source.read())
        except (OSError, ValueError, KeyError, TypeError, IndexError):
            self.score = Score()
        self.fresh()

    def fresh(self):
        """Партитура сменилась целиком."""
        self.piano.stop()
        self.past, self.future, self.picked = [], [], {}
        self.caret, self.second = 0, 0.0
        self.pen = not self.score.events
        self.relay()

    def keep(self):
        """Черновик пишется сам: закрыть программу не страшно."""
        try:
            os.makedirs(self.nest, exist_ok=True)
            self.write(self.draft)
        except OSError:
            pass

    def write(self, target):
        with open(target + ".tmp", "w", encoding="utf-8") as out:
            out.write(self.score.dump())
        os.replace(target + ".tmp", target)

    def open_score(self, score, path=""):
        """Показать готовую партитуру (из файла или из другого инструмента)."""
        self.score, self.path, self.dirty = score, path, not path
        self.chosen = ""
        self.source = ""
        self.back_song.hide()
        self.fresh()
        self.arrange()
        self.keeper.start()

    def take(self, score, song="", t=0, moment=0.0):
        """Ноты из другого инструмента: прежний черновик откладывается, место в песне сохраняется."""
        self.guard(lambda: self.open_score(score))
        self.source = song
        self.back_song.setVisible(bool(song))
        self.arrange()
        self.caret = max(0, min(t - t % Q, score.end - 1))      # на долю: оттуда удобно продолжать
        self.second = 0.0                     # играть отсюда: место помнит курсор
        self.show_caret()

    def to_analysis(self):
        song, box = self.source, self.box
        if not os.path.isfile(song):
            return self.say("Песня переехала или удалена: разбор не открыть")
        self.piano.stop()
        box.open("analysis")
        page = box.page
        if page is not None and page.key == "analysis" and (page.path != song or not page.result):
            page.load(song)

    def file_menu(self):
        drop_menu(self.file_btn, [
            ("Новая…", lambda: QTimer.singleShot(0, self, self.new_menu), tiny("new")), ("Открыть…", self.browse, tiny("open")),
            ("Со сканера…", lambda: QTimer.singleShot(0, self, self.scan), tiny("scan")), ("Сохранить", self.save, tiny("save")),
            ("Сохранить как…", self.save_as, tiny("saveas")), ("В PDF", lambda: self.export("pdf"), tiny("pdf")),
            ("В PNG", lambda: self.export("png"), tiny("png")), ("В MusicXML", lambda: self.export("musicxml"), tiny("xml")), ("В MIDI", lambda: self.export("mid"), tiny("midi")),
            ("В MP3", lambda: self.export("mp3"), tiny("sound")), ("В WAV", lambda: self.export("wav"), tiny("wave")),
            *([("Партии отдельно…", self.export_parts, tiny("parts"))] if len(self.score.parts) + (0 in self.score.staves) > 1 else []),
            ("Печать…", self.print_out, tiny("print"))])

    def new_menu(self):
        drop_menu(self.file_btn, [(name, lambda name=name: self.guard(lambda: self.open_score(templates.make(name)))) for name, *_ in templates.READY])

    def export_parts(self):
        """Каждому музыканту — свои ноты: по PDF на партию."""
        start = os.path.dirname(self.path) or self.box.host.settings.get("folder", "")
        folder = QFileDialog.getExistingDirectory(self.window(), "Куда положить партии", start)
        if folder:
            self.write_parts(folder)

    def write_parts(self, folder):
        score, made = self.score, []
        groups = [((2 + n,), PARTS[key][1]) for n, (key, _) in enumerate(score.parts)]
        if 0 in score.staves:
            groups.append(((0, 1), "Рояль"))
        try:
            for staves, name in groups:
                own = edit.extract(score, list(staves))
                own.credits = {**own.credits, "subtitle": name}
                target = os.path.join(folder, f"{self.clean_name()} - {name}.pdf")
                files.pdf(own, target, self.press)
                made.append(target)
        except (OSError, RuntimeError, ValueError):
            return self.say("Не сохранилось: папка недоступна или файл занят")
        self.say(f"Партий сохранено: {len(made)}")
        return made

    def print_out(self):
        from PySide6.QtGui import QPageSize
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        printer = QPrinter(QPrinter.HighResolution)
        printer.setPageSize(QPageSize(QPageSize.A4))
        printer.setDocName(self.clean_name())
        if QPrintDialog(printer, self.window()).exec():
            try:
                files.printed(self.score, printer, self.press)
                self.say("Ушло на печать")
            except (OSError, RuntimeError):
                self.say("Принтер не ответил")

    # --- наружу ---
    KINDS = {"pdf": "PDF (*.pdf)", "png": "PNG (*.png)", "musicxml": "MusicXML (*.musicxml)", "mid": "MIDI (*.mid)", "mp3": "MP3 (*.mp3)",
             "wav": "WAV (*.wav)"}

    def clean_name(self):
        return "".join(c for c in self.score.title if c not in '\\/:*?"<>|').strip() or "Ноты"

    def export(self, kind):
        if self.busy:
            return self.say("Подожди: ещё пишется прошлый файл")
        folder = os.path.dirname(self.path) or self.box.host.settings.get("folder", "")
        target, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить", os.path.join(folder, f"{self.clean_name()}.{kind}"),
                                                self.KINDS[kind])
        if not target:
            return
        if not target.lower().endswith("." + kind):
            target += "." + kind
        self.write_out(kind, target)

    def write_out(self, kind, target):
        if kind in ("mp3", "wav"):                             # звук считается в стороне, писать ноты можно дальше
            score, stop, space = Score.parse(self.score.dump()), threading.Event(), dict(self.piano.look)
            self.busy = stop

            def work():
                from .. import voice
                try:
                    made = files.audio(score, self.stepped.emit, stop.is_set, space)
                    voice.write_audio(made, target, kind)
                    self.exported.emit(target, "")
                except Exception as problem:
                    self.exported.emit(target, "" if stop.is_set() else str(problem)[:120] or "неизвестная ошибка")
            threading.Thread(target=work, daemon=True).start()
            return self.say("Записываю звук…")
        try:
            if kind == "pdf":
                files.pdf(self.score, target, self.press)
            elif kind == "png":
                target = files.png(self.score, target, self.press)[0]
            elif kind == "mid":
                with open(target, "wb") as out:
                    out.write(files.midi(self.score))
            else:
                with open(target, "w", encoding="utf-8") as out:
                    out.write(files.musicxml(self.score))
        except (OSError, RuntimeError, ValueError):
            return self.say("Не сохранилось: папка недоступна или файл занят")
        self.say("Готово: " + os.path.basename(target))

    def on_step(self, share):
        self.done_part = share
        self.update()

    def on_exported(self, target, error):
        self.busy, self.done_part = None, 0.0
        self.update()
        self.say(f"Не получилось: {error}" if error else "Готово: " + os.path.basename(target))

    def new(self):
        self.guard(lambda: self.open_score(Score()))

    def guard(self, action):
        """Несохранённое не пропадает молча: прошлая партитура уходит в запасной файл."""
        if self.dirty and self.score.events:
            try:
                os.makedirs(self.nest, exist_ok=True)
                self.write(os.path.join(self.nest, "прошлый черновик.lovinotes"))
            except OSError:
                pass
        action()

    def browse(self):
        start = self.box.host.settings.get("folder", "")
        path, _ = QFileDialog.getOpenFileName(self.window(), "Открыть ноты", start,
                                              OPEN + ";;Прошлый черновик (прошлый*.lovinotes)")
        if path:
            self.load(path)

    # --- сканер ----------------------------------------------------------------------
    def scan(self, paths=()):
        """Бумажные ноты: телефон, фото или PDF."""
        from ..omr.desk import Desk
        if self.desk is None:
            self.piano.stop()
            self.close_song()
            self.check.hide()
            stats.track("tool.notes.scan")
            self.desk = Desk(self)
            self.desk.setGeometry(self.rect())
            self.desk.done.connect(self.scanned)
            self.desk.left.connect(self.leave_desk)
            self.desk.start()
        if paths:
            self.desk.session.bring(paths)

    def leave_desk(self):
        desk, self.desk = self.desk, None
        if desk is not None:
            desk.shutdown()
            fade_away(desk)
        self.setFocus()

    def scanned(self, score, places):
        self.guard(lambda: self.open_score(score))
        self.pen = False
        self.leave_desk()
        self.paint_state()
        self.arrange()
        self.check.begin(places)
        self.arrange()
        if self.check.isHidden():
            self.say(f"Готово: {score.bars} тактов, проверять нечего")
        if getattr(score, "paceless", False):
            self.ask_tempo()

    def ask_tempo(self):
        """Темп на листе не напечатан: спрашиваем, в каком играть."""
        from ..omr.tempoask import TempoAsk
        card = TempoAsk(self, self.score.bpm)
        before = self.score.bpm

        def play(on):
            self.piano.stop()
            if on:
                self.score.bpm = card.slide.value
                self.play_from(0)

        def done(bpm):
            self.piano.stop()
            self.score.bpm = before
            if bpm != before:
                self.do(lambda: setattr(self.score, "bpm", bpm))
        card.listen.connect(play)
        card.changed.connect(lambda _: card.playing and play(True))
        card.done.connect(done)
        self.piano.stopped.connect(lambda: _still(card) and card.playing and not self.piano.on and card.sound(False))
        return card

    def go_bar(self, bar):
        """Показать такт из сверки: его ноты подсвечены, лист подъехал."""
        if bar >= self.score.bars:
            return
        a, b = self.score.starts()[bar:bar + 2]
        self.pen, self.caret = False, a
        self.picked = {e.id: None for e in self.score.events if a <= e.t < b}
        self.show_caret()

    def checked(self):
        self.picked = {}
        self.paint_state()
        self.arrange()

    def load(self, path):
        if path.lower().endswith(PAPER):
            return self.scan([path])
        own = path.lower().endswith(".lovinotes")
        try:
            if own:
                with open(path, encoding="utf-8") as source:
                    score = Score.parse(source.read())
            elif path.lower().endswith((".mid", ".midi")):
                score = midi_in.read(path)
            else:
                score = files.from_musicxml(path)
        except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, struct.error) as problem:
            return self.say(f"Не открылось: {str(problem)[:80] or 'файл повреждён'}")
        self.guard(lambda: self.open_score(score, path if own else ""))
        self.dirty = not own

    def add(self, paths):
        paper = [p for p in paths if p.lower().endswith(PAPER)]
        if paper:
            return self.scan(paper)
        good = [p for p in paths if p.lower().endswith(READS)]
        if good:
            self.load(good[0])

    def clear(self):
        pass

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            self.write(self.path)
            self.dirty = False
            self.say("Сохранено")
        except OSError:
            self.say("Не сохранилось: папка недоступна или файл занят")

    def save_as(self):
        start = self.path or os.path.join(self.box.host.settings.get("folder", ""), self.clean_name() + ".lovinotes")
        path, _ = QFileDialog.getSaveFileName(self.window(), "Сохранить ноты", start, MASK)
        if path:
            self.path = path if path.lower().endswith(".lovinotes") else path + ".lovinotes"
            self.save()

    def say(self, line):
        self.box.toast(line)

    # --- правка с отменой ---------------------------------------------------------------
    def do(self, action, hear=True):
        """Выполнить правку. Если ничего не изменилось, отмены не будет."""
        before = self.score.snapshot()
        out = action()
        if self.score.snapshot() != before:
            self.past.append((before, self.caret))
            self.past = self.past[-300:]
            self.future = []
            self.touched()
        self.relay()
        return out

    def touched(self):
        self.dirty = True
        self.keeper.start()
        if self.piano.on:
            self.piano.stop()

    def travel(self, one, other):
        if not one:
            return
        shot, caret = one.pop()
        other.append((self.score.snapshot(), self.caret))
        self.score.restore(shot)
        self.caret, self.picked, self.chosen = min(caret, self.score.end - 1), {}, ""
        self.touched()
        self.relay()

    def undo(self):
        self.travel(self.past, self.future)

    def redo(self):
        self.travel(self.future, self.past)

    def relay(self):
        """Переложить строки (готовые берутся из памяти) и обновить кнопки."""
        known = {e.id: {p.midi for p in e.pitches} for e in self.score.events}
        self.picked = {id: some if some is None else some & known[id] for id, some in self.picked.items()
                       if id in known and (some is None or some & known[id])}
        try:
            self.layout_ = Layout(self.press, self.score)
        except RuntimeError as problem:
            self.say(f"Лист не разложился: {problem}")
            return
        self.caret = max(0, min(self.caret, self.score.end))
        if self.staff not in self.score.staves:
            self.staff = self.score.staves[0]
        self.sheet.goal = self.sheet.ghost = None
        self.whole = Clock(self.score, self.pace).length
        self.sheet.set_layout(self.layout_)
        self.place_invites()
        self.paint_state()

    def names(self, picked=None):
        """Имена головок выбранного."""
        out = set()
        for placed in self.layout_.rows if self.layout_ else ():
            for name in placed.row.heads:
                if name[0] != "n":
                    continue
                id, _, k = map(int, name[1:].split("_"))
                some = (self.picked if picked is None else picked).get(id, ())
                event = self.by_id.get(id)
                if event and (some is None or k < len(event.pitches) and event.pitches[k].midi in some):
                    out.add(name)
        return out

    def paint_state(self):
        self.by_id = {e.id: e for e in self.score.events}
        self.sheet.picked = self.names() | ({self.chosen} if self.chosen else set())
        self.sheet.pen = self.pen
        self.sheet.caret = self.caret if self.pen and not self.piano.on else None
        for n, item in enumerate(self.note_btns):
            item.set_on(n == self.level)
        self.dot_btn.set_on(bool(self.dots))
        self.rest_btn.set_on(self.rest)
        self.pen_btn.set_on(self.pen)
        self.tuplet_btn.set_on(bool(self.score.tuplet_at(*self.lane(), self.spot())))
        for a, item in self.sign_btns.items():
            item.set_on(a == self.alter)
        for v, item in enumerate(self.voice_btns):
            item.set_on(v == self.voice)
        self.undo_btn.setEnabled(bool(self.past))
        self.redo_btn.setEnabled(bool(self.future))
        self.bin_btn.setEnabled(bool(self.picked or self.chosen))
        self.signs_btn.set_on(not self.signs.isHidden())
        self.tie_btn.set_on(self.linking == "tie")
        self.slur_btn.set_on(self.linking == "slur")
        self.sheet.linking = self.linking
        self.transport.loop.set_on(self.looping)
        self.transport.click.set_on(self.clicking)
        self.transport.pace.setText(f"×{self.pace:g}".replace(".", ","))
        self.transport.pace.set_on(self.pace != 1)
        self.transport.update()
        self.sheet.update()
        self.place_card()
        self.show_song()
        self.update()

    # --- чем пишем -------------------------------------------------------------------
    def brush(self):
        return self.level, self.dots, self.rest, self.alter

    @property
    def length(self):
        base = WHOLE >> self.level
        return base * 3 // 2 if self.dots else base

    def lane(self):
        return self.staff, self.voice

    def spot(self):
        one = self.one()
        return one[0].t if one and not self.pen else min(self.caret, self.score.end - 1)

    def snap(self, staff, t):
        """Ближайшее место сетки для нынешней длительности."""
        t = max(0, min(self.score.end - 1, t + Q // 40))      # у самой черты — уже следующий такт
        x = self.score.tuplet_at(staff, self.voice, int(t))
        if x:
            size = x.d // x.num
            return x.t + min(x.num - 1, round((t - x.t) / size)) * size
        bar = self.score.bar_at(int(t))
        start, size = self.score.starts()[bar], self.score.size(bar)
        step = min(WHOLE // self.score.meter(bar)[1] if self.level <= 2 else Q, WHOLE >> self.level)
        return start + max(0, min((size - 1) // step, round((t - start) / step))) * step

    def set_level(self, level):
        self.level = level
        self.restyle()

    def toggle_dot(self):
        self.dots = 0 if self.dots else 1
        self.restyle()

    def restyle(self):
        """Новая длительность — и для пера, и для выбранных нот."""
        events = [self.by_id[i] for i in self.picked]
        if events and not self.pen:
            self.do(lambda: [self.stretch(e) for e in sorted(events, key=lambda e: e.t)])
        else:
            self.paint_state()

    def stretch(self, event):
        event = self.score.get(event.id)
        if event:
            x = self.score.tuplet_at(event.staff, event.voice, event.t)
            d = self.length * x.den // x.num if x else self.length
            edit.resize(self.score, event, min(d, x.end - event.t) if x else d)

    def toggle_rest(self):
        self.rest = not self.rest
        if self.rest and self.picked and not self.pen:
            self.rest = False
            return self.drop()
        self.paint_state()

    def set_sign(self, alter):
        if self.picked and not self.pen:
            return self.do(lambda: self.each(lambda e, p: Pitch(p.midi - p.alter + alter, p.step, alter)))
        self.alter = None if self.alter == alter else alter
        self.paint_state()

    def set_voice(self, voice):
        if self.picked and not self.pen:
            events = [self.by_id[i] for i in self.picked if self.by_id[i].voice != voice]
            if events:
                self.do(lambda: [edit.shift(self.score, self.score.get(e.id), e.t, voice=voice) for e in events
                                 if self.score.get(e.id)])
        self.voice = voice
        self.paint_state()

    def toggle_pen(self):
        self.pen = not self.pen
        if self.pen:
            one = self.one()
            if one:
                self.caret, self.staff, self.voice = one[0].t, one[0].staff, one[0].voice
            self.picked = {}
            self.keys.open()
        self.paint_state()

    # --- поставить ноту --------------------------------------------------------------
    def place(self, staff, t, pitch, join=False, loud=0.0):
        """Нота, звук в аккорд или пауза в месте t. Возвращает событие."""
        x = self.score.tuplet_at(staff, self.voice, t)
        d = self.length
        if x:
            d = min(max(x.d // x.num, d * x.den // x.num // (x.d // x.num) * (x.d // x.num)), x.end - t)
        self.staff = staff
        if self.rest:
            edit.grow(self.score, t + d)
            edit.clear(self.score, staff, self.voice, t, t + d)
            self.caret = t + d
            return None
        there = next((e for e in self.score.events if e.staff == staff and e.voice == self.voice and e.t == t), None)
        if there and join:
            out = edit.join(self.score, there, pitch)
        else:
            out = edit.put(self.score, staff, self.voice, t, d, [pitch], loud)
        self.caret = out.end
        self.picked = {out.id: {pitch.midi}}
        return out

    def on_press(self, touch):
        self.close_song()
        name, was = touch["name"], self.chosen
        self.chosen = name if name.startswith("m") else ""
        if self.chosen:
            self.picked = {}
            if was == self.chosen:                             # второй клик по выбранной надписи — правка
                self.edit_mark(name)
            return self.paint_state()
        if name.startswith("n"):
            return self.choose_head(touch)
        if touch["name"]:                                      # пауза: место ввода
            bar, lane, at = touch["name"][1:].split("_")
            self.staff, self.voice = int(lane[0]), int(lane[1])
            self.caret, self.picked = self.score.starts()[int(bar)] + int(at), {}
            self.second = 0.0                     # играть отсюда: место помнит курсор
            return self.paint_state()
        spot = touch["spot"]
        if not spot:
            self.picked = {}
            return self.paint_state()
        _, staff, t, place = spot
        pitch = self.pitch_at(staff, place, t)
        if not edit.LOW <= pitch.midi <= edit.HIGH:
            return
        self.do(lambda: self.place(staff, t, pitch, True))
        self.alter = None
        if not self.rest:
            self.hear([pitch], self.staff)
        self.paint_state()

    def pitch_at(self, staff, place, t):
        if self.score.kind(staff) == "drums":
            return at_place(place, 0)
        return at_place(place, self.alter, self.score.key_at(t)[0])

    def hear(self, pitches, staff):
        """Дать послушать: у ударных звучит ступень, а не высота."""
        drums = self.score.kind(staff) == "drums"
        self.piano.ping([p.place if drums else p.midi for p in pitches], part=self.score.part(staff))

    def choose_head(self, touch):
        id, _, k = map(int, touch["name"][1:].split("_"))
        event = self.by_id[id]
        midi, mods = event.pitches[k].midi, touch["mods"]
        if mods & Qt.ControlModifier:
            some = set(self.picked.get(id) or (p.midi for p in event.pitches) if id in self.picked else ())
            some ^= {midi}
            self.picked[id] = some
            if not some:
                self.picked.pop(id)
        elif mods & Qt.ShiftModifier and self.picked:
            times = [self.by_id[i].t for i in self.picked] + [event.t]
            staves = {self.by_id[i].staff for i in self.picked} | {event.staff}
            self.picked = {e.id: None for e in self.score.events if e.staff in staves and min(times) <= e.t <= max(times)}
        elif not (id in self.picked and (self.picked[id] is None or midi in self.picked[id])):
            self.picked = {id: {midi}}
        self.staff, self.voice = event.staff, event.voice
        self.caret = event.t
        self.second = 0.0                     # играть отсюда: место помнит курсор
        if not self.pen and len(self.picked) == 1:
            self.read_length(event)
        self.base = (self.score.snapshot(), dict(self.picked), midi)
        self.hear([event.pitches[k]], event.staff)
        self.paint_state()

    def read_length(self, event):
        x = self.score.tuplet_at(event.staff, event.voice, event.t)
        d = event.d * x.num // x.den if x else event.d
        for level in range(6):
            for dots in (0, 1):
                if (WHOLE >> level) * (3 if dots else 2) // 2 == d:
                    self.level, self.dots = level, dots

    # --- тянуть мышью ----------------------------------------------------------------
    def on_drag(self, touch, time, steps):
        if not self.base:
            return
        shot, picked, midi = self.base
        steps = round(steps)
        id = int(touch["name"][1:].split("_")[0])
        self.score.restore(shot)
        self.picked = dict(picked)
        main = self.score.get(id)
        goal = main.t
        if time:
            goal = self.snap(main.staff, main.t + time)
        by = goal - main.t
        heard = None
        if by:
            for e in sorted((self.score.get(i) for i in picked), key=lambda e: -e.t if by > 0 else e.t):
                if self.score.get(e.id) and e.t + by >= 0:
                    edit.shift(self.score, self.score.get(e.id), e.t + by)
        if steps:
            fresh = {}
            for i, some in picked.items():
                event = self.score.get(i)
                if not event:
                    continue
                made = set()
                for p in sorted(event.pitches, key=lambda p: -p.midi if steps > 0 else p.midi):
                    if some is None or p.midi in some:
                        new = edit.stepped(self.score, event, p, steps)
                        changed = edit.pitch_to(self.score, event, p.midi, new)
                        event = changed or event
                        made.add(new.midi if changed else p.midi)
                        if i == id and p.midi == midi and changed:
                            heard = new
                fresh[i] = made if some is not None else None
            self.picked = fresh
        if heard is not None and heard != getattr(self, "last_heard", None):
            self.hear([heard], self.staff)
        self.last_heard = heard
        self.relay()

    def on_release(self, moved_far):
        if self.base and moved_far and self.score.snapshot() != self.base[0]:
            self.past.append((self.base[0], self.caret))
            self.future = []
            edit.tidy(self.score)
            self.touched()
        self.base, self.last_heard = None, None
        self.relay()

    def on_frame(self, box, number, add):
        picked = dict(self.picked) if add else {}
        for placed in self.layout_.rows:
            if placed.page != number:
                continue
            for name, head in placed.row.heads.items():
                if name[0] == "n" and box.contains(head.translated(placed.x, placed.y).center()):
                    id, _, k = map(int, name[1:].split("_"))
                    event = self.by_id[id]
                    if picked.get(id, ()) is not None:
                        picked.setdefault(id, set()).add(event.pitches[k].midi)
        self.picked = picked
        self.paint_state()

    # --- действия с выбранным --------------------------------------------------------
    def one(self):
        """(событие, Pitch), если выбран ровно один звук."""
        if len(self.picked) != 1:
            return None
        id, some = next(iter(self.picked.items()))
        event = self.score.get(id)
        if not event:
            return None
        chosen = [p for p in event.pitches if some is None or p.midi in some]
        return (event, chosen[0]) if len(chosen) == 1 else None

    def each(self, change):
        """Каждому выбранному звуку — новый Pitch от change(событие, звук)."""
        fresh, heard = {}, []
        for id, some in self.picked.items():
            event = self.score.get(id)
            chosen = [p for p in event.pitches if some is None or p.midi in some]
            new = [change(event, p) for p in chosen]
            rest = [p for p in event.pitches if p not in chosen]
            if len({p.midi for p in (*rest, *new)}) < len(event.pitches) or \
                    any(not edit.LOW <= p.midi <= edit.HIGH for p in new):
                fresh[id] = some
                continue
            edit.swap(self.score, event, moved(event, pitches=tuple(sorted((*rest, *new), key=lambda p: p.midi))))
            fresh[id] = None if some is None else {p.midi for p in new}
            heard += new
        self.picked = fresh
        self.hear(heard[:6], self.staff)

    def drop(self):
        if self.chosen:
            name, self.chosen = self.chosen, ""
            _, kind, t, _ = name.split("-")
            if kind == "bpm":
                return self.say("Темп начала меняется в «Пьесе»")
            if kind == "jump":
                gone = lambda: setattr(self.score, "repeats", [r for r in self.score.repeats
                                                               if r[0] != int(t) or r[1] in ("start", "end", "dbl")])
            else:
                gone = lambda: edit.unmark(self.score, name)
            return self.do(gone)
        if self.picked:
            first = min(self.by_id[i].t for i in self.picked)
            self.do(lambda: edit.remove(self.score, dict(self.picked)))
            self.picked, self.caret = {}, first
            self.paint_state()

    def do_tie(self):
        """Соединить с такой же нотой дальше; если её нет — продлить на свою длину."""
        events = [self.by_id[i] for i in self.picked]
        if not events or self.linking:
            return self.start_link("tie")

        def go():
            for e in sorted(events, key=lambda e: -e.t):
                e = self.score.get(e.id)
                if e and not edit.tie(self.score, e):
                    edit.resize(self.score, e, e.d + self.length)
        self.do(go)

    def do_slur(self):
        """Выбраны ноты — лига сразу над ними, иначе рисуем её мышью."""
        if self.linking or len(self.picked) < 2:
            return self.start_link("slur")
        if not self.do(lambda: edit.slur(self.score, set(self.picked))):
            self.say("Выбери две ноты или больше в одной руке")

    def start_link(self, kind):
        """Лига мышью: протянуть от ноты к ноте или щёлкнуть по первой и по второй. Ещё раз или Esc — закончить."""
        self.linking = "" if self.linking == kind else kind
        self.sheet.arc = None
        self.paint_state()

    def on_link(self, one, two):
        a, b = (self.by_id.get(int(name[1:].split("_")[0])) for name in (one, two))
        if not a or not b or a is b:
            return
        a, b = sorted((a, b), key=lambda e: e.t)
        if (a.staff, a.voice) != (b.staff, b.voice):
            return self.say("Лига соединяет ноты одного голоса в одной руке")
        if self.linking == "slur":
            self.do(lambda: edit.slur(self.score, {a.id, b.id}))
        elif a.end != b.t or {p.midi for p in a.pitches} != {p.midi for p in b.pitches}:
            return self.say("Связать можно соседние одинаковые ноты. Для разных — лига, клавиша S")
        else:
            self.do(lambda: edit.tie(self.score, self.score.get(a.id)))
        self.piano.ping([p.midi for p in b.pitches], part=self.score.part(b.staff))

    def toggle_tuplet(self, num=3):
        staff, voice = self.lane()
        one = self.one()
        t = one[0].t if one else self.caret
        if one:
            staff, voice = one[0].staff, one[0].voice
        there = self.score.tuplet_at(staff, voice, t)
        if there:
            return self.do(lambda: edit.untuplet(self.score, there))
        den = {3: 2, 5: 4, 6: 4, 7: 4}[num]
        d = one[0].d if one and not self.pen else (WHOLE >> self.level) * (2 if self.level > 2 else 1)
        if d % num or d // num < Q // 24 or t + d > self.score.starts()[min(self.score.bar_at(t) + 1, self.score.bars)]:
            return self.say("Здесь не помещается: слишком коротко или мешает тактовая черта")

        def go():
            edit.grow(self.score, t + d)
            edit.tuplet(self.score, staff, voice, t, d, num, den)
        self.do(go)
        self.staff, self.voice, self.caret, self.pen = staff, voice, t, True
        size = d // den
        self.level = next((n for n in range(6) if WHOLE >> n == size), self.level)
        self.dots = 0
        self.picked = {}
        self.paint_state()

    # --- знаки -----------------------------------------------------------------------
    def toggle_signs(self):
        self.signs.setVisible(self.signs.isHidden())
        self.arrange()
        self.paint_state()

    def reach(self, whole=False):
        """Отрезок, к которому относится знак: выбранное или место ввода (whole — до конца такта)."""
        events = [self.by_id[i] for i in self.picked]
        starts = self.score.starts()
        if not events:
            t = min(self.caret, self.score.end - 1)
            return t, starts[self.score.bar_at(t) + 1]
        a, b = min(e.t for e in events), max(e.end for e in events)
        if whole and len(events) == 1:
            b = max(b, starts[self.score.bar_at(a) + 1])
        return a, min(b, self.score.end)

    def bars_now(self):
        a, b = self.reach()
        return self.score.bar_at(a), self.score.bar_at(max(a, b - 1)) if self.picked else self.score.bar_at(a)

    def on_sign(self, kind):
        score, ids = self.score, set(self.picked)
        a, b = self.reach()
        first, last = self.bars_now()
        name = kind.partition(":")[2]
        if kind.startswith("dyn:"):
            self.do(lambda: edit.mark(score, a, "dynam", name))
        elif kind in ("cresc", "dim"):
            a, b = self.reach(True)
            self.do(lambda: edit.span(score, a, b, kind))
        elif kind == "pedal":
            self.do(lambda: edit.span(score, a, b, "pedal", LEFT))
        elif kind in ("say:8va", "say:8vb"):
            self.do(lambda: edit.span(score, a, b, "up8" if kind.endswith("va") else "down8", self.staff))
        elif kind in ("gclef", "fclef", "cclef3", "cclef4"):
            shape = {"gclef": "G", "fclef": "F", "cclef3": "C3", "cclef4": "C4"}[kind]
            self.do(lambda: edit.set_clef(score, first, self.staff, shape))
        elif kind in ("repeat1", "repeat2"):
            self.do(lambda: edit.sign(score, first if kind == "repeat1" else last, "start" if kind == "repeat1" else "end"))
        elif kind == "bar2":
            self.do(lambda: edit.sign(score, last, "dbl"))
        elif kind == "say:ля-":
            at = next((t for t in edit.sung(score) if t >= a), None)
            if at is None:
                return self.say("Слова пишутся под нотами голоса или верхнего стана: сначала поставь ноты")
            self.write_mark("lyric", at, edit.sung_line(score, at))
        elif kind in ("volta1", "volta2"):
            self.do(lambda: edit.volta(score, first, last, int(kind[-1])))
        elif kind in ("line", "sheet"):
            if not first:
                return self.say("Первый такт и так начинает лист: выбери другой")
            self.do(lambda: edit.part_break(score, first, "line" if kind == "line" else "page"))
        elif kind in ("segno", "coda") or kind in ("say:D.S.", "say:D.C.", "say:Fine", "say:→"):
            fine = any(k == "fine" for _, k in score.repeats)
            tail = "coda" if any(k == "tocoda" for _, k in score.repeats) else "fine" if fine else ""
            jump = {"segno": "segno", "coda": "coda", "say:Fine": "fine", "say:→": "tocoda", "say:D.S.": "ds" + tail, "say:D.C.": "dc" + tail}[kind]
            self.do(lambda: edit.sign(score, first if kind in ("segno", "coda") else last, jump))
        elif kind == "in":
            self.do(lambda: edit.insert_bars(score, first))
        elif kind == "out":
            self.do(lambda: edit.delete_bars(score, first, last))
            self.picked = {}
            self.paint_state()
        elif kind == "say:rit.":
            self.do(lambda: edit.mark(score, a, "words", "rit."))
        elif kind == "say:a t.":
            self.do(lambda: edit.mark(score, a, "words", "a tempo"))
        elif kind in ("say:♩=", "say:Аа", "say:Cm7", "say:[A]"):
            self.write_mark({"say:♩=": "tempo", "say:Аа": "words", "say:Cm7": "chord", "say:[A]": "section"}[kind], a)
        elif kind == "say:авто":
            self.do(lambda: edit.fingers(score, ids or None))
        elif kind == "say:нет":
            picked = dict(self.picked) or {e.id: None for e in score.events}
            self.do(lambda: edit.finger(score, picked, 0))
        elif not ids:
            self.say("Сначала выбери ноты")
        elif kind.startswith("say:"):
            self.do(lambda: edit.finger(score, dict(self.picked), int(name)))
        elif kind == "grace":
            self.do(lambda: edit.grace(score, ids))
        else:
            self.do(lambda: edit.art(score, ids, kind))
        if self.entry.isHidden():
            self.setFocus()

    def edit_mark(self, name):
        _, kind, t, staff = name.split("-")
        if kind == "bpm":
            return self.write_mark("bpm", 0, str(self.score.bpm))
        old = next((m for m in self.score.marks if m.name == name), None)
        if old and kind != "dynam":
            self.write_mark(kind, old.t, edit.sung_line(self.score, old.t, old.staff if old.staff in self.score.staves else None) if kind == "lyric" else old.text, old.staff)

    def write_mark(self, kind, t, line="", staff=0):
        """Строка прямо над нужным местом листа."""
        placed, x = self.layout_.spot(t)
        k = self.sheet.k
        box = self.sheet.on_screen(placed.page, QRectF(x - 20, placed.y, 1, 1))
        at = self.sheet.mapTo(self, box.topLeft().toPoint())
        wide = {"tempo": 110, "bpm": 110, "chord": 140, "lyric": 460}.get(kind, 260)
        self.asking = (kind, t, staff)
        self.entry.setPlaceholderText({"tempo": "Темп", "bpm": "Темп", "chord": "Cm7", "section": "Припев", "lyric": "Спи, мо-я ра-дость, ус-ни"}.get(kind, "Текст"))
        self.show_entry(QRectF(max(16, min(self.width() - wide - 16, at.x())),
                               max(self.scroll.y() + 4, at.y() + ((placed.row.edges[-1][1] + 24) * k if kind == "lyric" and placed.row.edges
                                                                  else -8 * k)), wide, 42), line, 16)

    def mark_done(self, line):
        (kind, t, staff), self.asking = self.asking, None
        line = " ".join(line.split())
        if kind == "credit":
            def write():
                if t == "author":
                    self.score.author = line[:120]
                else:
                    self.score.credits = {k: v for k, v in {**self.score.credits, t: line[:120]}.items() if v}
            return self.do(write)
        if kind in ("tempo", "bpm"):
            if not line.isdigit() or not 20 <= int(line) <= 300:
                return self.say("Темп — число от 20 до 300") if line else None
            if kind == "bpm" or t == 0:
                return self.do(lambda: setattr(self.score, "bpm", int(line)))
        if kind == "chord" and line:
            from ..analysis.score import harmony
            if harmony.read(line) is None:
                return self.say("Не понял аккорд. Пиши как Cm7, F#, Bb/D")
            line = line[:1].upper() + line[1:]

        if kind == "lyric":
            left = []
            self.do(lambda: left.append(edit.sing(self.score, t, line, staff or None)))
            return self.say(f"Нот не хватило: слогов осталось {left[0]}") if left and left[0] else None

        def go():
            self.score.marks = [m for m in self.score.marks if (m.t, m.kind, m.staff) != (t, kind, staff)]
            if line:
                edit.mark(self.score, t, kind, line[:60], staff)
        self.do(go)

    def on_card(self, name):
        one = self.one()
        if not one:
            return
        event, pitch = one
        if name == "drop":
            self.drop()
        elif name in ("octave+", "octave-"):
            n = 12 if name.endswith("+") else -12
            self.do(lambda: self.each(lambda e, p: Pitch(p.midi + n, p.step, p.alter)))
        elif name == "respell":
            self.do(lambda: self.each(lambda e, p: edit.respell(p)))
        elif name == "hand":
            other = LEFT if event.staff == RIGHT else RIGHT
            if event.staff > 1:                            # струнная нота уходит соседу: сверху вниз и снова наверх
                other = 2 + (event.staff - 1) % len(self.score.parts)
                if other == event.staff:
                    return self.say("Другой струнной партии здесь нет")

            def go():
                new = edit.across(self.score, event, pitch.midi, other)
                self.picked = {new.id: {pitch.midi}}
                self.staff = other
            self.do(go)

    def place_card(self):
        one = self.one()
        if not one or self.pen or self.base or self.piano.on or not self.song.isHidden():
            return self.card.hide()
        event, pitch = one
        k = event.pitches.index(pitch)
        box = self.sheet.head_box(f"n{event.id}_0_{k}")
        if box is None:
            return self.card.hide()
        area = QRectF(self.scroll.geometry())
        spot = box.translated(self.sheet.mapTo(self, self.sheet.rect().topLeft()))
        if not area.contains(spot.center()):
            return self.card.hide()
        self.card.show_at(say(pitch), spot, area)

    # --- пьеса -----------------------------------------------------------------------
    def toggle_song(self):
        def place():
            self.song.show()
            self.show_song()
        self.flip_panel(self.song, place)
        self.place_card()

    def toggle_sounds(self):
        """Панель «Настройка звука» под своей кнопкой."""
        box = self.tone_btn.geometry()
        self.flip_panel(self.sounds, lambda: self.sounds.show_at(
            max(box.right(), self.sounds.WIDE + 14), box.bottom() + 10, self.piano.look, self.height()))

    @property
    def panels(self):
        return self.song, self.mixer, self.sounds, self.looks

    def flip_panel(self, one, place):
        """Открыть окошко или закрыть, если уже открыто. Остальные при этом уходят: на листе всегда одно."""
        if not one.isHidden():
            return drift.leave(one)
        others = [x for x in self.panels if x is not one and not x.isHidden()]
        for x in others:
            drift.leave(x, quick=True)
        place()
        one.raise_()
        drift.come(one, 70 if others else 0)

    def close_song(self):
        for one in self.panels:
            drift.leave(one)

    def show_song(self):
        if self.song.isHidden():
            return
        bar = self.score.bar_at(self.spot())
        values = {"key": key_name(*self.score.key(bar)), "meter": "%d/%d" % self.score.meter(bar),
                  "bpm": str(self.score.bpm), "bars": str(self.score.bars), "shift": "½ тона",
                  "band": self.band_name(),
                  "pickup": next((n for n, d in PICKUPS if d == self.score.setup.get("pickup", 0)), "Свой"),
                  "row": str(self.score.setup.get("row") or "Авто"), "size": f"{self.score.setup.get('size', 100)}%"}
        box = self.song_btn.geometry()
        self.song.show_values(values, max(box.right(), 320), box.bottom() + 10)

    def on_song(self, name):
        bar = self.score.bar_at(self.spot())
        # знак или размер ставится туда, где он сейчас действует: так меняется вся часть
        if name == "key":
            at = next(b for b, *_ in reversed(self.score.keys) if b <= bar)
            minor = self.score.key(bar)[1]
            drop_menu(self.song.pick["key"], [
                *self.key_entries(at, minor),
                ("Мажорные…" if minor else "Минорные…", lambda: self.other_keys(at, not minor), "dur" if minor else "moll")])
        elif name == "meter":
            at = next(b for b, *_ in reversed(self.score.meters) if b <= bar)
            drop_menu(self.song.pick["meter"], [(f"{n}/{d}", lambda n=n, d=d: self.do(
                lambda: edit.set_meter(self.score, at, n, d))) for n, d in METERS])
        elif name == "band":
            drop_menu(self.song.pick["band"], self.band_entries())
        elif name == "pickup":
            whole = self.score.full(0)
            drop_menu(self.song.pick["pickup"], [(title, lambda d=d: self.do(lambda: edit.set_pickup(self.score, d)))
                                                 for title, d in PICKUPS if d < whole])
        elif name == "row":
            drop_menu(self.song.pick["row"], [("Авто" if not n else str(n), lambda n=n: self.do(lambda: edit.set_setup(self.score, row=n)))
                                              for n in (0, 1, 2, 3, 4, 5, 6, 8)])
        elif name in ("size+", "size-"):
            to = max(60, min(130, self.score.setup.get("size", 100) + (5 if name[-1] == "+" else -5)))
            self.do(lambda: edit.set_setup(self.score, size=to if to != 100 else None))
        elif name in ("shift+", "shift-"):
            n = 1 if name[-1] == "+" else -1
            self.do(lambda: edit.transpose(self.score, set(self.picked), n))
        elif name in ("bpm+", "bpm-"):
            to = max(20, min(300, self.score.bpm + (1 if name[-1] == "+" else -1)))
            self.do(lambda: setattr(self.score, "bpm", to))
        elif name == "bars+":
            self.do(lambda: edit.insert_bars(self.score, self.score.bars))
        elif name == "bars-":
            last = self.score.bars - 1
            busy = any(e.end > self.score.starts()[last] for e in self.score.events)
            if last and not busy:
                self.do(lambda: edit.delete_bars(self.score, last, last))
            elif busy:
                self.say("В последнем такте есть ноты: сначала убери их")

    def band_name(self):
        names = [PARTS[k][1] for k, _ in self.score.parts] + (["Рояль"] if 0 in self.score.staves else [])
        if len(names) == 1:
            return names[0]
        ready = next((title for title, parts, setup in templates.READY if [k for k, _ in self.score.parts] == list(parts)
                      and bool(self.score.setup.get("solo")) == bool(setup.get("solo"))), "")
        return ready or f"Партий: {len(names)}"

    def band_entries(self):
        """Кто играет: отмеченные есть, щелчок добавляет или убирает."""
        here, tick = {k for k, _ in self.score.parts}, lambda on: tiny("check" if on else "blank")
        grand = 0 in self.score.staves
        out = [("Рояль", lambda: self.change_band(lambda: edit.set_piano(self.score, not grand)), bandsigns.row("piano", grand))]
        out += [(PARTS[key][1], lambda key=key: self.change_band(lambda: edit.toggle_part(self.score, key)), bandsigns.row(key, key in here)) for key in PARTS]
        if here & set(TUNING):
            tabs = bool(self.score.setup.get("tabs"))
            out.append(("Табы под гитарой", lambda: self.do(lambda: edit.set_setup(self.score, tabs=0 if tabs else 1)), tick(tabs)))
        return out

    def change_band(self, action):
        count = len(self.score.events)
        before = self.score.snapshot()
        self.do(action)
        if self.score.snapshot() == before:
            return self.say("Последний инструмент не убрать: добавь сначала другой")
        if len(self.score.events) < count:
            self.say("Партия с нотами убрана. Вернуть: Ctrl+Z")

    # --- партия одной кнопкой ------------------------------------------------------------
    def notes_of(self, staff):
        pair = (0, 1) if staff in (0, 1) else (staff,)
        return tuple(sorted((e.t, e.d, e.staff, tuple(p.midi for p in e.pitches)) for e in self.score.events if e.staff in pair))

    def lonely(self):
        """[(стан, свежая ли партия)] — где предложить «Сочинить» или «Другой вариант»."""
        out = []
        for staff in self.score.staves:
            if staff == 1:
                continue
            born = self.born.get(self.score.kind(staff))
            fresh = bool(born) and born[1] == self.notes_of(staff)
            if (fresh or compose.empty(self.score, staff)) and compose.ready(self.score, staff):
                out.append((staff, fresh))
        return out

    def place_invites(self):
        """Кнопка стоит на пустом стане в верхней строке, которая сейчас видна."""
        if not self.layout_ or not hasattr(self, "invites"):
            return
        busy = self.piano.on or self.taking is not None or self.desk is not None or not self.check.isHidden()
        want = {} if busy else dict(self.lonely())
        for staff in [s for s in self.invites if s not in want]:
            self.invites.pop(staff).leave()
        if not want:
            return
        top = self.scroll.verticalScrollBar().value()
        rows = [r for r in self.layout_.rows if self.sheet.on_screen(r.page, r.rect).top() >= top - 4] or self.layout_.rows[-1:]
        placed = rows[0]
        for staff, fresh in want.items():
            if staff not in placed.row.order:
                continue
            high, low = placed.row.edges[placed.row.order.index(staff)]
            box = self.sheet.on_screen(placed.page, QRectF(placed.x + placed.row.width, placed.y + high, 1, low - high))
            item = self.invites.get(staff)
            if item is None:
                item = self.invites[staff] = Invite(self.sheet, lambda staff=staff: self.compose(staff))
            item.put(box, fresh, PARTS[self.score.kind(staff)][1] if staff > 1 else "Рояль")

    def compose(self, staff):
        """Сочинить партию под то, что уже звучит. Ещё раз — другой вариант."""
        key = self.score.kind(staff)
        born = self.born.get(key)
        seed = born[0] + 1 if born and born[1] == self.notes_of(staff) else 1
        if self.do(lambda: compose.write(self.score, staff, seed)):
            self.born[key] = [seed, self.notes_of(staff)]
            stats.track("tool.notes.compose")
            self.place_invites()

    # --- микшер ----------------------------------------------------------------------
    def toggle_mixer(self):
        self.flip_panel(self.mixer, self.show_mixer)

    def show_mixer(self):
        setup = self.score.setup
        rows = [(key, PARTS[key][1]) for key, _ in self.score.parts] + ([("", "Рояль")] if 0 in self.score.staves else [])
        box = self.transport.geometry()
        self.mixer.show_rows([(key, name, float(setup.get("mix", {}).get(key, 1.0)), key in setup.get("mute", ()), key in setup.get("alone", ()))
                              for key, name in rows], box.right(), box.bottom() + 8)

    def flip(self, name, key):
        now = list(self.score.setup.get(name, ()))
        now.remove(key) if key in now else now.append(key)
        edit.set_setup(self.score, **{name: now})

    def mix(self, change):
        """Громкость меняется на ходу: игра продолжается с того же места."""
        t = self.clock.tick(self.second) if self.piano.on else None
        self.do(change)
        self.show_mixer()
        if t is not None:
            self.piano.stop()
            self.play_from(t)

    def set_band(self, key):
        """Состав струнных: появляются пустые станы, свои ноты остаются на месте."""
        from ..analysis.score import strings
        parts = [p for p in self.score.parts if p[0] not in STRINGS] + [(k, n) for k, n in strings.band_of(key).items() if n]
        lost = {k for k, _ in self.score.parts} - {k for k, _ in parts}
        gone = any(self.score.part(e.staff) and self.score.part(e.staff)[0] in lost for e in self.score.events)
        self.do(lambda: edit.set_parts(self.score, parts))
        if gone:
            self.say("Партии с нотами убраны. Вернуть: Ctrl+Z")

    def set_sound(self, look):
        """Звучание меняется на ходу: играющая пьеса не прерывается."""
        self.piano.set_look(look)
        self.look_kept = look
        if not hasattr(self, "look_saver"):                 # на диск, когда рука остановилась, а не на каждом шаге ползунка
            self.look_saver = QTimer(self)
            self.look_saver.setSingleShot(True)
            self.look_saver.setInterval(600)
            self.look_saver.timeout.connect(self.keep_look)
        self.look_saver.start()

    def keep_look(self):
        settings = store.load_settings()
        settings["notes_sound"] = self.look_kept
        settings.pop("notes_space", None)
        store.save_settings(settings)

    def try_sound(self):
        """Проба: если пьеса не играет, рояль сам берёт аккорд снизу вверх."""
        if not self.piano.on:
            self.piano.ping((40, 47, 52, 56, 59, 64, 68), .62)

    def other_keys(self, at, minor):
        QTimer.singleShot(0, lambda: drop_menu(self.song.pick["key"], self.key_entries(at, minor)))

    def key_entries(self, at, minor):
        return [(key_name(f, minor), lambda f=f: self.do(lambda: edit.set_key(self.score, at, f, minor)), latin(f, minor))
                for f in range(-6, 7)]

    def edit_field(self, name="title"):
        """Надпись на листе: название, композитор, обработка, слова…"""
        spot = QRectF(300, 130, 1500, 110) if name == "title" else FIELDS[name][0]
        box = self.sheet.on_screen(0, spot).translated(self.sheet.mapTo(self, self.sheet.rect().topLeft()))
        if name == "title":
            self.asking = None
            self.entry.setPlaceholderText("Название")
            return self.show_entry(box, self.score.title, max(16, int(box.height() * .5)))
        self.asking = ("credit", name, 0)
        self.entry.setPlaceholderText(CREDITS[name][0])
        wide, high = max(240.0, box.width()), max(38.0, box.height() * 1.3)
        x = box.right() - wide if FIELDS[name][4] == "end" else box.left() if FIELDS[name][4] == "start" else box.center().x() - wide / 2
        self.show_entry(QRectF(x, box.center().y() - high / 2, wide, high), said(self.score, name), 15)

    def show_entry(self, box, line, size):
        self.entry.setStyleSheet(f"QLineEdit {{ background: {T['card']}; color: {T['fg']}; border: 2px solid {T['ac']}; "
                                 f"border-radius: 14px; font-size: {size}px; font-weight: 700; padding: 0 10px; }}")
        self.entry.setGeometry(box.toRect())
        self.entry.setText(line)
        self.entry.show()
        self.entry.raise_()
        self.entry.setFocus()
        self.entry.selectAll()

    def title_done(self):
        if self.entry.isHidden():
            return
        line = self.entry.text().strip()
        self.entry.hide()
        if self.asking:
            self.mark_done(line)
        else:
            self.do(lambda: setattr(self.score, "title", line or "Без названия"))
        self.setFocus()

    # --- звук ------------------------------------------------------------------------
    def toggle_loop(self):
        self.looping = not self.looping
        self.paint_state()

    def toggle_click(self):
        self.clicking = not self.clicking
        self.again()

    def next_pace(self):
        self.pace = PACES[(PACES.index(self.pace) + 1) % len(PACES)]
        self.whole = Clock(self.score, self.pace).length
        self.again()

    def again(self):
        """Метроном или темп сменили на ходу: игра продолжается с того же места."""
        if self.piano.on:
            t = self.clock.tick(self.second)
            self.piano.stop()
            self.play_from(t)
        self.paint_state()

    def rewind(self):
        going = self.piano.on
        self.piano.stop()
        self.caret, self.picked, self.second = 0, {}, 0.0
        self.show_caret()
        if going:
            self.play_from(0)

    def clock_now(self):
        """(где сейчас, сколько всего) в секундах."""
        if self.piano.on or self.second:
            return min(self.second, self.whole), self.whole
        return (Clock(self.score, self.pace).second(min(self.caret, self.score.end - 1)) if self.caret else 0.0), self.whole

    def toggle(self):
        if self.piano.on:
            self.enough = True
            return self.piano.stop()
        self.play_from()

    def play_from(self, t=None):
        self.enough = False
        self.clock = Clock(self.score, self.pace)
        level = gain(self.score, "")
        line = notes(self.score, self.clock) if level else []
        band = [(self.score.part(s), rows, force) for s, rows in bowed(self.score, self.clock).items()
                if (force := gain(self.score, self.score.kind(s)))]
        every = [*line, *(n for _, rows, _ in band for n in rows)]
        if not every:
            return self.say("В микшере всё выключено" if self.score.events else "Пока нечего играть: поставь первую ноту")
        begin = self.clock.second(t) if t is not None else \
            self.clock.second(min(self.caret, self.score.end - 1)) if self.pen or self.picked or not self.second else self.second
        finish = max(n[0] + n[1] for n in every)
        self.ring = None
        if self.looping:                                   # по кругу: выбранное, а если выбрана нота или ничего — всё
            some = [self.by_id[i] for i in self.picked if i in self.by_id]
            a, b = (min(e.t for e in some), max(e.end for e in some)) if len(some) > 1 else (0, self.score.end)
            self.ring = a
            if len(some) > 1:
                begin, finish = self.clock.second(a), min(finish, self.clock.second(max(a, b - 1)) + .02)
                line = [n for n in line if n[0] < finish - .02]
                band = [(part, [n for n in rows if n[0] < finish - .02], force) for part, rows, force in band]
        if begin >= max(n[0] for n in every) + .01:
            begin = 0.0
        if self.piano.play(line, begin, finish, pedal_moves(self.score, self.clock), band,
                           self.clock.beats() if self.clicking else (), level):
            self.play_btn.set_icon("stop")
            self.line = sorted(self.score.events, key=lambda e: e.t)
            self.paint_state()

    def follow(self, second):
        t = self.clock.tick(second)
        self.second = second
        self.sheet.playing = max(0, min(t, self.score.end - 1))
        now = {e.id: None for e in self.line if e.t <= t < e.end}
        if now != getattr(self, "now", None):
            self.now = now
            self.sheet.sounding = self.names(now)
        box = self.sheet.row_box(int(self.sheet.playing))
        bar, high = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
        if box.top() < bar.value() or box.bottom() > bar.value() + high:
            if not self.scroll.mine_now():
                self.scroll.leap(max(0, int(box.top() - 40)))
        self.sheet.update()
        self.transport.update()

    def halted(self):
        if self.looping and not getattr(self, "enough", True) and getattr(self, "ring", None) is not None \
                and self.isVisible() and self.second >= self.piano.finish - .2:
            return QTimer.singleShot(0, self, lambda: None if self.piano.on else self.play_from(self.ring))
        self.play_btn.set_icon("play")
        self.sheet.playing, self.sheet.sounding, self.now = None, set(), None
        self.paint_state()

    # --- MIDI-клавиатура --------------------------------------------------------------
    def key_up(self, midi):
        self.held.discard(midi)
        if self.taking:
            self.taking[0].release(midi, self.take_time())

    def take_time(self):
        """Секунды от первой доли записи; во время счёта — отрицательные."""
        return time.monotonic() - self.taking[0].lead

    def toggle_rec(self):
        """Такт счёта, потом запись. Второе нажатие заканчивает: сыгранное ложится на лист."""
        if self.taking:
            return self.end_take()
        name = self.keys.open()
        if not name:
            return self.say("Подключи MIDI-клавиатуру и попробуй ещё раз")
        self.piano.stop()
        bar = self.score.bar_at(min(self.caret, self.score.end - 1))
        start = self.score.starts()[bar]
        rate = take.per_second(self.score, start)
        n, d = self.score.meter(bar)
        beat = 4 * Q / d * (3 if d == 8 and n % 3 == 0 and n > 3 else 1) / rate
        count = round(self.score.full(bar) / rate / beat)
        size = self.score.full(bar) / rate
        clicks = [(k * beat, k % count == 0) for k in range(count * 400)]
        if not self.piano.play([], 0.0, size * 400, (), (), clicks):
            return
        self.taking = (take.Take(time.monotonic() + .12 + size), start, self.staff, rate)
        self.transport.rec.set_on(True)
        self.say(f"{name}: такт счёта — и играй")

    def end_take(self):
        record, start, staff, rate = self.taking
        played = record.finish(self.take_time())
        self.taking = None
        self.transport.rec.set_on(False)
        self.enough = True
        self.piano.stop()
        if not played:
            return self.say("Ничего не сыграно")
        made = self.do(lambda: take.settle(self.score, start, staff, played, rate))
        self.pen, self.picked = False, {e.id: None for e in made if self.score.get(e.id)}
        self.show_caret()

    def key_down(self, midi, force):
        if not self.isVisible():
            return
        if self.taking:                                # пишем: ноты встанут на лист разом, когда доиграют
            self.piano.touch_key(midi, max(.2, force), self.score.part(self.staff))
            return self.taking[0].press(midi, force, self.take_time())
        if self.score.kind(self.staff) == "drums":
            from .voices import place_of
            self.piano.ping([place_of(midi)], max(.2, force), self.score.part(self.staff))
        else:
            self.piano.ping([midi], max(.2, force), self.score.part(self.staff) if self.pen else None)
        if not self.pen:
            return
        first = not self.held
        self.held.add(midi)
        pitch = at_place(place_of(midi), 0) if self.score.kind(self.staff) == "drums" else spell(midi, *self.score.key_at(min(self.caret, self.score.end - 1)))
        chord = self.score.get(self.chord) if self.chord and not first else None
        rest, self.rest = self.rest, False

        def go():
            if chord:                                  # клавиши, взятые вместе, — один аккорд
                out = edit.join(self.score, chord, pitch)
            else:
                out = self.place(self.staff, self.caret, pitch)
            self.chord, self.picked = out.id, {out.id: None}
        self.do(go)
        self.rest = rest
        self.show_caret()

    # --- клавиши ---------------------------------------------------------------------
    def keyPressEvent(self, event):
        key, mods = event.key(), event.modifiers()
        ctrl, shift, alt = (bool(mods & m) for m in (Qt.ControlModifier, Qt.ShiftModifier, Qt.AltModifier))
        # буквы узнаём по месту на клавиатуре: в русской раскладке они те же
        native = event.nativeVirtualKey()
        if 65 <= native <= 90:
            key = native
        if self.hotkey(key, ctrl, shift, alt):
            return event.accept()
        super().keyPressEvent(event)

    def hotkey(self, key, ctrl, shift, alt):
        if ctrl and alt and Qt.Key_1 <= key < Qt.Key_1 + VOICES:
            self.set_voice(key - Qt.Key_1)
        elif ctrl and key == Qt.Key_Z:
            self.redo() if shift else self.undo()
        elif ctrl and key == Qt.Key_Y:
            self.redo()
        elif ctrl and key == Qt.Key_S:
            self.save_as() if shift else self.save()
        elif ctrl and key == Qt.Key_P:
            self.print_out()
        elif ctrl and key == Qt.Key_O:
            self.browse()
        elif ctrl and key == Qt.Key_A:
            self.pen, self.picked = False, {e.id: None for e in self.score.events}
            self.paint_state()
        elif ctrl and key in (Qt.Key_C, Qt.Key_X):
            piece = edit.copy(self.score, set(self.picked))
            if piece:
                self.piece = piece
                if key == Qt.Key_X:
                    self.drop()
        elif ctrl and key == Qt.Key_V:
            self.paste()
        elif ctrl and key in (Qt.Key_3, Qt.Key_5, Qt.Key_6, Qt.Key_7):
            self.toggle_tuplet(key - Qt.Key_0)
        elif key in (Qt.Key_Up, Qt.Key_Down) and self.picked:
            way = 1 if key == Qt.Key_Up else -1
            if alt:
                self.do(lambda: self.each(lambda e, p: edit.stepped(self.score, e, p, way)))
            else:
                n = way * (12 if ctrl else 1)
                self.do(lambda: self.each(lambda e, p: edit.half(self.score, e, p, n)))
        elif key in (Qt.Key_Left, Qt.Key_Right):
            self.step(1 if key == Qt.Key_Right else -1, shift, ctrl)
        elif ctrl:
            return False
        elif key == Qt.Key_Space:
            self.toggle()
        elif alt and Qt.Key_0 <= key <= Qt.Key_5:
            self.on_sign("say:нет" if key == Qt.Key_0 else f"say:{key - Qt.Key_0}")
        elif shift and key in (Qt.Key_S, Qt.Key_N, Qt.Key_V, Qt.Key_O):
            self.on_sign({Qt.Key_S: "stacc", Qt.Key_N: "ten", Qt.Key_V: "acc", Qt.Key_O: "marc"}[key])
        elif key in (Qt.Key_Less, Qt.Key_Greater) or shift and key in (Qt.Key_Comma, Qt.Key_Period):
            self.on_sign("cresc" if key in (Qt.Key_Less, Qt.Key_Comma) else "dim")
        elif key == Qt.Key_P:
            self.on_sign("pedal")
        elif key == Qt.Key_L:
            self.toggle_loop()
        elif key == Qt.Key_M:
            self.toggle_click()
        elif key == Qt.Key_R:
            self.repeat_picked()
        elif key == Qt.Key_Z:
            self.toggle_signs()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            if self.pen and key == Qt.Key_Backspace and not self.picked:
                self.step(-1, False, False)
            self.drop()
        elif key == Qt.Key_N:
            self.toggle_pen()
        elif key == Qt.Key_T:
            self.do_tie()
        elif key == Qt.Key_S:
            self.do_slur()
        elif key == Qt.Key_H:
            self.on_card("hand")
        elif key in LETTERS:
            self.letter(LETTERS[key], shift)
        elif Qt.Key_2 <= key <= Qt.Key_7:
            self.set_level(Qt.Key_7 - key)
        elif key == Qt.Key_0:
            if self.pen:
                rest, self.rest = self.rest, True
                self.do(lambda: self.place(self.staff, self.caret, None))
                self.rest = rest
                self.picked = {}
                self.show_caret()
            else:
                self.toggle_rest()
        elif key in (Qt.Key_Period, Qt.Key_Comma):
            self.toggle_dot()
        elif key in (Qt.Key_Minus, Qt.Key_Equal, Qt.Key_Plus):
            self.set_sign({Qt.Key_Minus: -1, Qt.Key_Equal: 0, Qt.Key_Plus: 1}[key])
        elif key in (Qt.Key_Home, Qt.Key_End):
            self.caret, self.picked = (0 if key == Qt.Key_Home else self.score.end - 1), {}
            self.second = 0.0                     # играть отсюда: место помнит курсор
            self.show_caret()
        else:
            return False
        return True

    def letter(self, step, join):
        """Нота буквой: октава — ближайшая к прошлой; с Shift — в тот же аккорд."""
        if not self.pen:
            one = self.one()
            if one:
                self.caret, self.staff, self.voice = one[0].t, one[0].staff, one[0].voice
            self.pen = True
            self.keys.open()
        line = [e for e in self.score.line(*self.lane()) if e.t < self.caret or e.id in self.picked]
        near = line[-1].pitches[-1].place if line else self.score.base(self.staff, self.caret if self.caret < self.score.end else 0) + 5 if self.staff > 1 else 35 if self.staff == RIGHT else 21
        place = min((o * 7 + step for o in range(0, 10)), key=lambda x: (abs(x - near), -x))
        there = self.score.get(next(iter(self.picked))) if join and len(self.picked) == 1 else None
        if there:
            place = next(o * 7 + step for o in range(0, 11) if o * 7 + step > there.pitches[-1].place)
        t = there.t if there else self.caret
        pitch = self.pitch_at(self.staff, place, min(t, self.score.end - 1))
        rest, self.rest = self.rest, False
        self.do(lambda: self.place(self.staff, t, pitch, bool(there)))
        self.rest, self.alter = rest, None
        self.hear([pitch], self.staff)
        self.show_caret()

    def step(self, way, wide, bars):
        """Стрелки: по нотам; с Shift — тянуть выделение; с Ctrl — по тактам."""
        if bars:
            bar = self.score.bar_at(self.spot()) + way
            self.caret, self.picked = self.score.starts()[max(0, min(self.score.bars - 1, bar))], {}
        elif self.pen and not wide:
            line = self.score.line(*self.lane())
            marks = {e.t for e in line} | {e.end for e in line}
            size = WHOLE >> self.level
            free = self.caret + way * size
            near = [m for m in marks if (m - self.caret) * way > 0]
            goal = min([*near, free], key=lambda m: abs(m - self.caret))
            self.caret, self.picked = max(0, min(self.score.end, goal)), {}
        else:
            line = self.score.line(*self.lane())
            now = [n for n, e in enumerate(line) if e.id in self.picked]
            if not now:
                n = next((n for n, e in enumerate(line) if e.t >= self.caret), len(line) - 1)
            else:
                n = (max(now) if way > 0 else min(now)) + way
            if not 0 <= n < len(line):
                return
            if wide:
                self.picked[line[n].id] = None
            else:
                e = line[n]
                self.picked = {e.id: {e.pitches[-1].midi}}
                self.caret = e.t
                self.read_length(e)
                self.hear(e.pitches, e.staff)
        self.second = 0.0                     # играть отсюда: место помнит курсор
        self.show_caret()

    def show_caret(self):
        """Место ввода всегда на виду."""
        self.paint_state()
        box = self.sheet.row_box(min(self.caret, self.score.end - 1))
        bar, high = self.scroll.verticalScrollBar(), self.scroll.viewport().height()
        if box.top() < bar.value() or box.bottom() > bar.value() + high:
            self.scroll.leap(max(0, int(box.top() - 40)))

    def paste(self):
        if not self.piece:
            return
        t = self.caret if self.pen or not self.picked else min(self.by_id[i].t for i in self.picked)
        new = self.do(lambda: edit.paste(self.score, self.piece, min(t, self.score.end), self.staff))
        self.picked = {i: None for i in new}
        self.caret = t + self.piece["length"]
        self.show_caret()

    def repeat_picked(self):
        """Выбранное ещё раз сразу следом, а без выбора — весь текущий такт."""
        ids = set(self.picked)
        if not ids:
            starts, bar = self.score.starts(), self.score.bar_at(self.spot())
            ids = {e.id for e in self.score.events if starts[bar] <= e.t < starts[bar + 1]}
            goal = starts[bar + 1]
        else:
            goal = max(self.by_id[i].end for i in ids)
        piece = edit.copy(self.score, ids) if ids else None
        if not piece:
            return
        new = self.do(lambda: edit.paste(self.score, piece, goal))
        self.pen, self.picked = False, {i: None for i in new}
        self.caret = goal
        self.show_caret()

    def toggle_look(self):
        """Плашка «Тема»: лист и программа меняются в одном месте и друг другу не мешают."""
        at = self.look_btn.geometry()
        host = self.box.host
        right = min(self.width() - 16, max(self.looks.WIDE + 16, at.center().x() + self.looks.WIDE / 2))
        self.flip_panel(self.looks, lambda: self.looks.show_at(
            right, at.bottom() + 10, host.settings.get("notes_look", ""), host.settings.get("theme", "system")))

    def sheet_look(self, mode):
        host = self.box.host
        getattr(host, "set_option", host.settings.__setitem__)("notes_look", "" if mode == "same" else mode)
        self.dress_sheet()

    def dress_sheet(self):
        """Тема листа из настроек. Картинка листа зависит от цвета чернил, поэтому перерисуется сама."""
        dress(self.box.host.settings.get("notes_look", ""))
        self.sheet.update()

    def escape(self):
        if self.linking and self.entry.isHidden():
            if self.sheet.arc:
                self.sheet.arc = None
            else:
                self.linking = ""
        elif not self.entry.isHidden():
            self.asking = None
            self.entry.hide()
            self.setFocus()
        elif self.chosen:
            self.chosen = ""
        elif not self.check.isHidden():
            self.check.shut()
        elif self.taking:
            self.end_take()
        elif any(not one.isHidden() for one in self.panels):
            self.close_song()
        elif self.piano.on:
            self.piano.stop()
        elif self.pen and self.score.events:
            self.toggle_pen()
        elif self.picked:
            self.picked = {}
        elif not self.signs.isHidden():
            self.toggle_signs()
        else:
            return False
        self.paint_state()
        return True

    def wheelEvent(self, event):
        if event.modifiers() & Qt.ControlModifier:
            self.sheet.zoom = max(.6, min(2.4, self.sheet.zoom * (1.1 if event.angleDelta().y() > 0 else 1 / 1.1)))
            self.sheet.fit()
            self.place_card()
            return event.accept()
        super().wheelEvent(event)

    # --- экран -----------------------------------------------------------------------
    def heading_text(self):
        return self.score.title if self.score.events else self.title

    def status(self):
        bar = self.score.bar_at(self.spot())
        if self.busy:
            return f"Записываю звук · {self.done_part * 100:.0f}%"
        saved = "" if not self.path else " · " + os.path.basename(self.path) + (" · изменён" if self.dirty else "")
        return f"{key_name(*self.score.key(bar))} · {self.score.bpm}{saved}"

    def arrange(self):
        super().arrange()
        if not hasattr(self, "caps"):
            return
        for item in (self.back_btn,):
            item.setStyleSheet(f"QPushButton {{ background: {cool().name()}; border: none; border-radius: 22px; }}")
        self.caps = []
        x = self.width() - 22
        self.tone_btn.setText("Настроить звук" if self.width() > 1380 else "Звук" if self.width() > 1080 else "")
        head = [i for i in self.head if not i.isHidden()]
        wides = [i.sizeHint().width() + (2 if i.text() else -6) for i in head]
        x -= sum(wides) + 10 + 2 * (len(head) - 1)
        self.caps.append(QRectF(x, TOP + 4, sum(wides) + 10 + 2 * (len(head) - 1), 44))
        self.head_edge = x - 8
        # пульт посередине шапки; тесно — без времени и вплотную к кнопкам справа
        for wide in (True, False):
            size = self.transport.length(wide)
            place = min((self.width() - size) / 2, x - size - 12)
            if place > 250 or not wide:
                break
        self.transport.put(place, TOP, wide)
        self.head_edge = place - 12
        at = x + 4
        for item, wide in zip(head, wides):
            item.setGeometry(int(at), TOP + 8, wide, 36)
            at += wide + 2
        low = self.height() - 70
        count = sum(map(len, self.groups))
        room = self.width() - 44 - 10 * (len(self.groups) - 1) - 8 * len(self.groups)
        cell = max(30, min(44, room // count))
        total = count * cell + 8 * len(self.groups) + 10 * (len(self.groups) - 1)
        x = (self.width() - total) / 2
        for group in self.groups:
            self.caps.append(QRectF(x, low + 6, len(group) * cell + 8, 46))
            for n, item in enumerate(group):
                item.setGeometry(int(x + 4 + n * cell), low + 10, cell, 38)
            x += len(group) * cell + 18
        bottom = low
        if not self.signs.isHidden():
            bottom = low - 54
            wide = min(self.width() - 44, 5 * 84 + 16 * 48 + 24)
            self.signs.setGeometry(int((self.width() - wide) / 2), low - 50, wide, 46)
        self.scroll.setGeometry(14, TOP + 60, self.width() - 28, bottom - TOP - 66)
        if not self.check.isHidden():       # сверка занимает место внизу, а не лежит на нотах
            wide, high = self.check.width(), self.check.height()
            self.scroll.setGeometry(14, TOP + 60, self.width() - 28, bottom - TOP - 74 - high)
            self.check.move((self.width() - wide) // 2, bottom - high - 6)
            self.check.raise_()
        if self.desk is not None:
            self.desk.setGeometry(self.rect())
            self.desk.raise_()
        if not self.mixer.isHidden():
            self.show_mixer()
        self.place_card()
        self.place_invites()
        self.show_song()

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(cool())
        for box in self.caps:
            p.drawRoundedRect(box, EDGE, EDGE)

    def refresh(self):
        super().refresh()
        stats.track("tool.notes")
        self.retheme()
        threading.Thread(target=self.keys.open, daemon=True).start()     # драйвер клавиатуры отвечает не сразу
        self.setFocus()

    def retheme(self):
        super().retheme()
        self.scroll.setStyleSheet("QScrollArea > QWidget > QWidget { background: transparent; }"
                                  "QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }"
                                  f"QScrollBar::handle:vertical {{ background: {T['line']}; border-radius: 4px; min-height: 48px; }}"
                                  "QScrollBar::add-line, QScrollBar::sub-line { height: 0; }"
                                  "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }")
        self.dress_sheet()
        self.look_btn.set_icon("sun" if QColor(T["bg"]).lightness() < 128 else "moon")
        self.look_btn.setToolTip("Тема листа и программы")
        self.look_btn.setAccessibleName(self.look_btn.toolTip())
        self.arrange()

    def hideEvent(self, event):
        if not hasattr(self, "caps"):
            return super().hideEvent(event)
        if self.taking:
            self.end_take()
        self.piano.stop()
        self.piano.close()
        if self.keeper.isActive():
            self.keeper.stop()
            self.keep()
        super().hideEvent(event)

    def halt(self):
        self.piano.stop()

    def shutdown(self):
        if self.keeper.isActive():
            self.keeper.stop()
            self.keep()
        if self.busy:
            self.busy.set()
        if self.desk is not None:
            self.desk.shutdown()
        self.keys.close()
        self.piano.shutdown()
