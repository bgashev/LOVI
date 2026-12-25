"""«Аудиоредактор»: экран. Правка — это state из model, полотно — Board, звук и файл собирает model.Mix."""
import copy
import os
import tempfile
import threading
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFontMetricsF
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QLineEdit

from .. import depth, pace, store, toolwork, voiceparts
from ..analysis.icons import IconButton
from ..analysis.scoreview import split_name
from ..analysis.stems import RATE, StemPlayer
from ..glide import Glide, plain
from ..hotkey import art
from ..hotkey.panel import Flat
from ..studio import face
from ..toolbox import TOP as HEAD
from ..toolbox import Page
from ..toolparts import field_rect, heading, painter, read_stamp, stamp
from ..trimparts import Chip, SaveButton, number
from ..voiceparts import Empty, Icons, Marked, Segments, capsule, flat, header
from ..widgets import T
from . import model
from .board import Board
from .rec import Recorder

SIDE, TOP = 22, HEAD + 8      # шапка вровень с «←»
WEEK = 7 * 24 * 3600
for _name in ("duck", "music", "mic"):
    voiceparts.EXTRA["sound:" + _name] = lambda p, name, rect, colour: art.sign(p, name.partition(":")[2], rect, colour)


class Tool(Flat):
    """Кнопка над лентой: значок и подпись, а когда тесно, один значок."""

    def __init__(self, words, icon, slot, tip=""):
        super().__init__(words, icon, False, slot, 40)
        self.words, self.tip, self.on = words, tip, False
        self.setToolTip(tip or words)

    def wide(self):
        return round(QFontMetricsF(face(13, 700)).horizontalAdvance(self.words) + 50)

    def dress(self, full):
        self.setText(self.words if full else "")
        self.setAccessibleName(self.words)
        self.setFixedWidth(self.wide() if full else 40)

    def call(self, words, icon=None):
        """Другая подпись; ширина подстроится при раскладке."""
        self.words, self.icon_name = words, icon or self.icon_name
        self.dress(bool(self.text()))

    def set_on(self, on):
        self.on = on
        self.setToolTip((self.tip or self.words) + (": включено" if on else ": выключено"))
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.on:                          # включённая: точка цветом программы, как лампочка
            p = painter(self)
            art.dot(p, self.width() - 9, 9, 4, T["ac"])


class Sign(Chip):
    """Значок в капсуле, нарисованный линиями HotKey."""

    def __init__(self, icon, tip, slot):
        super().__init__("", tip, slot)
        self.line = icon

    def paintEvent(self, event):
        super().paintEvent(event)
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        art.sign(p, self.line, QRectF(7, 7, 18, 18), T["fg" if self.on or self.underMouse() else "mu"])


class SoundLab(Page):
    key, title, empty = "audio", "Аудиоредактор", "Брось сюда песню, голос или запись"
    full = True
    want, least = (1100, 760), (900, 640)
    told = Signal(int, str, object, str, str)       # заход, файл, сведения, ошибка, куда
    based = Signal(int, object, object, str)        # заход, ключ, звук, ошибка
    on_air, recorder = False, None

    def __init__(self, box):
        super().__init__(box)
        self.path, self.info, self.visit = "", None, 0
        self.infos, self.bases, self.asked, self.temp = {}, {}, set(), None
        self.past, self.future, self.committed = [], [], None
        self.fit_music, self.replace = False, False
        self.go_btn.hide()
        self.go_btn.deleteLater()
        self.go_btn = SaveButton()
        self.go_btn.setParent(self)
        self.go_btn.clicked.connect(lambda _=False: self.press())
        self.zone.hide()
        self.zone = Empty(self.key, self.empty, self)
        self.zone.glyph = "scissors"
        self.zone.clicked.connect(lambda _=False: self.browse())
        self.another.hide()
        new = depth.IconButton("plus", "Новая правка", 32)
        new.clicked.connect(lambda _=False: self.clear())
        self.another = capsule(self, new)
        self.undo = Chip("undo", "Отменить (Ctrl+Z)", self.step_back)
        self.redo = Chip("redo", "Вернуть (Ctrl+Y)", self.step_forward)
        self.past_cap = capsule(self, self.undo, self.redo)
        self.tabs = Marked((("tape", "Лента", "scissors"), ("duo", "Голос и музыка", "mic")), "tape", 146, 40)
        self.tabs.setParent(self)
        self.tabs.changed.connect(self.switch)
        self.board = Board(self)
        self.board.base_of, self.board.name_of = self.base_of, self.name_of
        self.board.picked.connect(lambda _: self.sync())
        self.board.edited.connect(self.moving)
        self.board.settled.connect(self.commit)
        self.board.seeked.connect(self.on_seek)
        self.board.asked.connect(self.ask_lane)
        self.recorder = Recorder(self)
        self.recorder.done.connect(self.recorded)
        self.recorder.failed.connect(self.rec_failed)
        self.mic = Tool("Записать голос", "mic", self.record, "Записать голос с микрофона")
        self.tape_tools = [Tool("Разрезать", "scissors", self.split, "Разрезать здесь, где полоска (S)"),
                           Tool("Убрать", "bin", self.remove, "Убрать выделенное или выбранный кусок (Delete)"),
                           Tool("Оставить", "keepit", self.keep, "Оставить только выделенное"),
                           Tool("Повторить", "copy", self.double, "Ещё один такой же кусок (Ctrl+D)"),
                           Tool("Тишина", "hush", self.silence, "Вставить секунду тишины здесь, где полоска"),
                           self.mic,
                           Tool("Файл", "plus", self.browse, "Добавить файл в конец ленты")]
        self.ducker = Tool("Тише под голосом", "duck", self.toggle_duck, "Музыка тише под голосом")
        self.duo_tools = [self.ducker,
                          Tool("Закончить с голосом", "tail", self.end_with_voice, "Музыка плавно закончится вместе с голосом"),
                          Tool("Поменять местами", "swap", self.swap, "Голос и музыка меняются дорожками"),
                          Tool("Другая музыка", "music", self.other_music),
                          self.mic]
        for item in {*self.tape_tools, *self.duo_tools}:
            item.setParent(self)
        self.fields = {}
        for end, hint in (("a", "Начало"), ("b", "Конец")):
            field = QLineEdit()
            field.setAlignment(Qt.AlignCenter)
            field.setFixedSize(66, 32)
            field.setStyleSheet("QLineEdit { background: transparent; border: none; padding: 0; font-size: 13px; }")
            field.setAccessibleName(hint)
            field.setToolTip(hint)
            field.editingFinished.connect(lambda end=end: self.typed(end))
            self.fields[end] = field
        self.times = capsule(self, self.fields["a"], self.fields["b"])
        self.zoomer = capsule(self, Chip("zoomout", "Отдалить: колесо мыши", lambda: self.board.zoom(1 / 1.6)),
                              Chip("zoomin", "Приблизить: колесо мыши", lambda: self.board.zoom(1.6)),
                              Chip("fit", "Всё целиком: двойной щелчок по линейке", self.board.whole))
        self.even = Sign("even", "Ровная громкость: все куски одинаково громкие, как для соцсетей и радио", lambda: self.toggle("even"))
        self.noise = Sign("wavy", "Убрать шум из голоса", lambda: self.toggle("noise"))
        self.mono = Chip("mono", "Моно: сохранить в один канал", lambda: self.toggle("mono"))
        self.quiet = Chip("silence", "Убрать тишину по краям", self.trim_silence)
        self.toggles = capsule(self, self.even, self.noise, self.mono, self.quiet)
        percent, seconds = lambda v: f"{v:.0f}%", lambda v: number(v) + " с"
        self.sliders = {
            "g": Glide("volume", "Громкость", 0, 150, 100, 100, percent),
            "fi": Glide("fadein", "Плавный вход", 0, 10, 0, 0, seconds),
            "fo": Glide("fadeout", "Плавный выход", 0, 10, 0, 0, seconds),
            "voice": Glide("sound:mic", "Голос", 0, 150, 100, 100, percent),
            "level": Glide("sound:music", "Музыка", 0, 150, 100, 100, percent),
            "duck": Glide("sound:duck", "Под голосом", 0, 100, 75, 75, lambda v: "−" + percent(v) if v >= .5 else "0%"),
            "speed": Glide("speed", "Скорость", 50, 150, 100, 100, lambda v: "×" + number(v / 100, 2))}
        for name, slider in self.sliders.items():
            slider.setParent(self)
            slider.setToolTip("Двойной щелчок — как было")
            slider.changed.connect(lambda v, name=name: self.slid(name, v))
            slider.released.connect(self.commit)
        self.sliders["duck"].setToolTip("На сколько музыка тише, пока говорят")
        self.sliders["speed"].setToolTip("Высота голоса не меняется. Двойной щелчок — как было")
        self.listen = IconButton("play", "", self.toggle_play, "go", self)
        self.listen.setFixedSize(42, 42)
        self.listen.setAccessibleName("Прослушать")
        self.listen.setToolTip("Слушать с полоски (пробел)")
        self.looped = Chip("loop", "Повторять по кругу", lambda: self.looped.set_on(not self.looped.on))
        self.rides = capsule(self, Chip("prev", "Полоску в начало (Home)", self.to_start), self.looped)
        self.format = Segments((("mp3", "MP3"), ("wav", "WAV"), ("m4a", "M4A")), "mp3", 58, 40, True)
        self.format.setParent(self)
        self.format.changed.connect(lambda _: self.fresh())
        self.dest.hide()
        self.dest = Icons((("near", "beside", "Сохранить рядом с оригиналом"), ("lovi", "inbox", "Сохранить в папку LOVI"),
                           ("pick", "folder", "Выбрать папку")), box.host.settings.get("tool_dest", "near"))
        self.dest.setParent(self)
        self.dest_tip()
        self.dest.changed.connect(self.dest_changed)
        self.player = StemPlayer(self)
        self.player.mediaStatusChanged.connect(self.on_status)
        self.playing, self.begun, self.from_, self.until = None, 0.0, None, None
        self.ticker = QTimer(self)
        self.ticker.setTimerType(Qt.PreciseTimer)
        self.ticker.setInterval(16)
        pace.tune(self.ticker)
        self.ticker.timeout.connect(self.tick)
        self.again = QTimer(self)            # правка во время игры: подхватываем, когда рука чуть замерла
        self.again.setSingleShot(True)
        self.again.setInterval(60)
        self.again.timeout.connect(self.catch_up)
        self.settle = QTimer(self)
        self.settle.setSingleShot(True)
        self.settle.timeout.connect(self.commit)
        self.told.connect(self.on_info)
        self.based.connect(self.on_base)
        self.cards = []
        self.refresh()

    # --- удобные имена ---
    @property
    def state(self):
        return self.board.state

    @property
    def duo(self):
        return self.board.duo

    def base_of(self, src, noise=None):
        """Уровни звука: с шумоподавлением, если оно включено и уже готово, иначе обычные."""
        clean = self.state["noise"] if noise is None else noise
        return self.bases.get((src, clean, 1.0)) or self.bases.get((src, False, 1.0))

    def name_of(self, src):
        return "Запись голоса" if os.path.dirname(src) == self.takes(False) else split_name(src)[0]

    def length_of(self, src):
        base = self.bases.get((src, False, 1.0))
        return len(base.sound) / RATE if base else self.infos.get(src, {}).get("duration", 0.0)

    def chosen(self):
        n = self.board.sel
        return self.state["tape"][n] if 0 <= n < len(self.state["tape"]) else None

    def free(self):
        return self.loaded() and not self.work.running

    @staticmethod
    def takes(clean=True):
        """Записи с микрофона: живут неделю, как черновики."""
        folder = str(store.data_dir() / "voice-takes")
        if clean:
            os.makedirs(folder, exist_ok=True)
            for name in os.listdir(folder):
                path = os.path.join(folder, name)
                try:
                    if time.time() - os.path.getmtime(path) > WEEK:
                        os.remove(path)
                except OSError:
                    pass
        return folder

    # --- файлы ---
    def loaded(self):
        return self.info is not None

    def parts(self):
        return [self.board, self.tabs, self.times, self.zoomer, self.toggles, self.rides, self.listen, self.format, self.past_cap,
                *{*self.tape_tools, *self.duo_tools}, *self.sliders.values()]

    def add(self, paths):
        """Первый файл открывает правку, остальные встают на ленту; рядом с голосом файл становится музыкой."""
        paths = [p for p in paths if p]
        if not paths:
            return
        if not self.path:
            self.path = paths[0]
        visit = self.visit

        def load():
            for path in paths:
                try:
                    info = toolwork.media_info(path)
                    if not info["audio"]:
                        raise toolwork.Failed("в файле нет звука")
                    self.told.emit(visit, path, info, "", "")
                except Exception as problem:
                    self.told.emit(visit, path, None, str(problem), "")
        threading.Thread(target=load, daemon=True).start()

    def on_info(self, visit, path, info, error, _):
        if visit != self.visit:
            return
        if info is None:
            self.path = "" if self.info is None else self.path
            return self.box.say(error[:1].upper() + error[1:])
        self.infos[path] = info
        first, self.info = self.info is None, self.info or info
        if first:
            self.path = path
            self.board.state, self.board.sel, self.board.range, self.board.head = model.blank(), 0, None, 0.0
            self.board.duo = self.tabs.key() == "duo"
            self.past, self.future, self.committed = [], [], None
            ext = os.path.splitext(path)[1].lower().lstrip(".")
            self.format.select(ext if ext in toolwork.SOUND_OUT else "mp3")
        one = model.piece(path, 0.0, max(info["duration"], .2))
        if self.duo and self.state["tape"] and (self.replace or not self.state["music"]):
            self.state["music"], self.replace, self.fit_music = {**one, "at": 0.0}, False, True
        else:
            self.state["tape"].append(one)
            self.board.sel = len(self.state["tape"]) - 1
        self.shape()
        if first:
            self.board.whole()
            self.committed, self.past = self.snapshot(), []
            self.history()

    def nest(self):
        """Папка с распакованным звуком: одна на открытый экран."""
        if not self.temp:
            self.temp = tempfile.TemporaryDirectory(prefix="lovi-listen-", ignore_cleanup_errors=True)
        return self.temp.name

    def prepare(self):
        """Распаковать в фоне всё, чего не хватает для этой правки."""
        want = model.needs(self.state, True)
        want |= {(src, False, 1.0) for src, _, _ in want}
        for key in sorted(want - set(self.bases) - self.asked, key=lambda k: (k[2] != 1.0, k[1])):
            self.asked.add(key)
            visit, folder = self.visit, self.nest()

            def load(key=key):
                try:
                    made = model.decode(key[0], folder, key[1], key[2], lambda: visit != self.visit)
                    self.based.emit(visit, key, made, "")
                except toolwork.Cancelled:
                    pass
                except Exception as problem:
                    self.based.emit(visit, key, None, str(problem))
            threading.Thread(target=load, daemon=True).start()

    def on_base(self, visit, key, base, error):
        if visit != self.visit:
            return
        self.asked.discard(key)
        if base is None:
            self.hush()
            return self.box.say(error[:1].upper() + error[1:])
        self.bases[key] = base
        src, long = key[0], len(base.sound) / RATE
        if key[1:] == (False, 1.0):              # настоящая длина известна только после распаковки
            told = self.infos.get(src, {}).get("duration", long)
            for state in (self.state, self.committed, *self.past, *self.future):
                for p in (*state["tape"], *([state["music"]] if state["music"] else [])) if state else ():
                    if p["src"] == src and (p["b"] > long or abs(p["b"] - max(told, .2)) < .001):
                        p["b"] = max(long, p["a"] + .02)
        if len(self.bases) > 24:                 # старые скорости больше не нужны
            keep = model.needs(self.state, True)
            self.bases = {k: v for k, v in self.bases.items() if k in keep or k[1:] == (False, 1.0)}
        if self.fit_music and self.state["music"] and all(p["src"] == "" or self.base_of(p["src"]) for p in (*self.state["tape"], self.state["music"])):
            self.fit_music = False               # длинная песня под короткий голос: сразу кончается вместе с ним
            clean = self.committed == self.snapshot()
            if model.long(self.state["music"]) > model.last_word(self.state, self.base_of) + model.TAIL + 1:
                self.end_with_voice(False)
                if clean:
                    self.committed = self.snapshot()
        self.board.touch()
        self.fresh()
        self.sync()
        if self.on_air:
            self.catch_up()

    def forget(self):
        self.hush()
        self.recorder.stop(False)
        self.show_rec()
        self.visit += 1
        self.settle.stop()
        self.path, self.info, self.infos, self.bases, self.asked = "", None, {}, {}, set()
        self.replace = self.fit_music = False
        self.past, self.future, self.committed = [], [], None
        self.board.state, self.board.sel, self.board.range, self.board.head = model.blank(), -1, None, 0.0
        self.board.touch()

    def ask_lane(self, lane):
        if self.work.running:
            return
        self.browse()

    def other_music(self):
        if self.free():
            self.replace = True
            before = len(self.infos)
            self.browse()
            QTimer.singleShot(4000, self, lambda: setattr(self, "replace", self.replace and len(self.infos) != before))

    # --- правка ---
    def snapshot(self):
        return copy.deepcopy(self.state)

    def moving(self):
        """Правка идёт под рукой."""
        self.sync()
        self.fresh()
        if self.on_air:
            self.again.start()

    def shape(self):
        """Состав поменялся: всё на экране, запасы звука и отмена."""
        self.board.range = None
        self.board.sel = min(max(self.board.sel, 0), len(self.state["tape"]) - 1)
        self.board.touch()
        self.board.head = min(self.board.head, self.board.long)
        self.commit()
        self.sync()

    def commit(self):
        self.settle.stop()
        if not self.loaded():
            return
        now = self.snapshot()
        if self.committed is None:
            self.committed = now
        elif self.committed != now:
            self.past.append(self.committed)
            del self.past[:-200]
            self.future, self.committed = [], now
        self.prepare()
        self.history()
        self.fresh()
        if self.on_air:
            self.again.start()

    def history(self):
        self.undo.setEnabled(self.free() and bool(self.past))
        self.redo.setEnabled(self.free() and bool(self.future))

    def step_back(self):
        self.commit()
        if self.past and self.free():
            self.future.append(self.committed)
            self.restore(self.past.pop())

    def step_forward(self):
        if self.future and self.free():
            self.past.append(self.committed)
            self.restore(self.future.pop())

    def restore(self, state):
        self.committed = state
        self.board.state = copy.deepcopy(state)
        self.shape()

    def resume(self, saved, duo):
        """Черновик: вернуть правку вместе со всеми её файлами."""
        parts = [*saved["tape"], *([saved["music"]] if saved.get("music") else [])]
        lost = {p["src"] for p in parts if p["src"] and not os.path.exists(p["src"])}
        saved = {**model.blank(), **copy.deepcopy(saved)}
        saved["tape"] = [p for p in saved["tape"] if p["src"] not in lost]
        if saved["music"] and saved["music"]["src"] in lost:
            saved["music"] = None
        if lost:
            self.box.say("Часть файлов не нашлась, их куски убрал")
        self.tabs.select("duo" if duo else "tape")
        self.board.duo = duo
        self.past, self.future = [self.committed], []
        self.fit_music = False
        self.restore(saved)

    def split(self):
        if not self.free() or self.duo:
            return
        n = model.split(self.state["tape"], self.board.head)
        if n is None:
            return self.box.say("Поставь полоску внутрь куска")
        self.board.sel = n
        self.shape()

    def remove(self):
        if not self.free():
            return
        if self.duo:
            return
        span = self.board.range
        if span:
            left = model.cut_out(self.state["tape"], *span)
            if not left:
                return self.box.say("Так не останется ничего")
            self.state["tape"][:] = left
            self.board.head = span[0]
        elif len(self.state["tape"]) == 1:
            return self.box.say("Проведи по волне и выдели, что убрать")
        elif self.chosen():
            self.board.head = model.starts(self.state)[self.board.sel][0]
            del self.state["tape"][self.board.sel]
        self.shape()

    def keep(self):
        if self.free() and not self.duo and self.board.range:
            self.state["tape"][:] = model.cut_out(self.state["tape"], *self.board.range, keep=True)
            self.board.head, self.board.sel = 0.0, 0
            self.shape()
        elif self.free():
            self.box.say("Проведи по волне и выдели, что оставить")

    def double(self):
        one = self.chosen()
        if self.free() and not self.duo and one:
            self.state["tape"].insert(self.board.sel + 1, model.piece(**{k: v for k, v in one.items() if k in ("src", "a", "b", "g", "fi", "fo")}))
            self.board.sel += 1
            self.shape()

    def insert(self, one):
        """Поставить кусок туда, где полоска: внутри чужого куска тот раздвигается."""
        tape, head = self.state["tape"], self.board.head
        n = model.split(tape, head)
        if n is None:
            n = next((k for k, (at, p) in enumerate(model.starts(self.state)) if head < at + model.long(p) / 2), len(tape))
        tape.insert(n, one)
        self.board.sel = n
        self.shape()

    def silence(self):
        if self.free() and not self.duo:
            self.insert(model.piece("", 0.0, 1.0))

    def toggle(self, name):
        if self.free():
            self.state[name] = not self.state[name]
            self.board.touch()
            self.commit()
            self.sync()

    def toggle_duck(self):
        self.toggle("ducks")

    def slid(self, name, value):
        if not self.free():
            return
        step = .1 if name in ("fi", "fo") else 5
        value = round(round(value / step) * step, 2)
        if name in ("fi", "fo", "g"):
            one = self.chosen()
            if one is None:
                return
            one[name] = value / 100 if name == "g" else min(value, model.long(one) - one["fo" if name == "fi" else "fi"])
        else:
            self.state[name] = value / 100
        if name != "speed":
            self.board.touch()
        self.moving()

    def trim_silence(self):
        """Тишину по краям прочь: у ленты с первого и последнего куска, у голоса так же."""
        if not self.free() or not self.state["tape"]:
            return
        tape, moved = self.state["tape"], False
        for p, end in ((tape[0], "a"), (tape[-1], "b")):
            base = self.base_of(p["src"]) if p["src"] else None
            if base is None:
                continue
            count = min(max(int(model.long(p) * 40), 20), 40000)
            peaks = model.levels(base, p, count)
            a, b = toolwork.quiet_edges(peaks.tolist(), model.long(p), 0.0, model.long(p))
            if end == "a" and a > .05:
                p["a"], moved = p["a"] + a, True
            elif end == "b" and b < model.long(p) - .05:
                p["b"], moved = p["a"] + b, True
        if not moved:
            return self.box.say("Тишины по краям нет")
        self.shape()

    def end_with_voice(self, by_hand=True):
        music = self.state["music"]
        if not music or not self.state["tape"]:
            return by_hand and self.box.say("Нужны и голос, и музыка")
        end = model.last_word(self.state, self.base_of) + model.TAIL
        most = self.length_of(music["src"])
        music["b"] = min(most, music["a"] + max(end - music["at"], model.LEAST))
        music["fo"] = min(2.0, model.long(music))
        self.board.touch()
        if by_hand:
            self.shape()

    def swap(self):
        if not self.free():
            return
        tape, music = self.state["tape"], self.state["music"]
        if len(tape) > 1 or tape and not tape[0]["src"]:
            return self.box.say("Поменять можно, когда голос одним куском")
        plain_ = lambda p: model.piece(p["src"], p["a"], p["b"])
        self.state["tape"] = [plain_(music)] if music else []
        self.state["music"] = {**plain_(tape[0]), "at": 0.0} if tape else None
        self.state["lead"] = 0.0
        self.shape()

    def switch(self, key):
        self.board.duo = key == "duo"
        self.board.range = None
        self.board.touch()
        self.board.whole()
        self.board.head = min(self.board.head, self.board.long)
        self.hush()
        self.fresh()
        self.sync()

    def typed(self, end):
        value = read_stamp(self.fields[end].text())
        if self.free() and value is not None and abs(value - read_stamp(stamp(self.ends()[end == "b"]))) > .05:
            span, one = self.board.range, self.chosen()
            if span:
                a, b = (value, span[1]) if end == "a" else (span[0], value)
                self.board.range = (min(a, b), min(max(a, b), self.board.long))
                self.board.update()
            elif one:
                most = self.board.wide(one)
                one[end] = min(max(value, 0.0), one["b"] - model.LEAST) if end == "a" else max(min(value, most), one["a"] + model.LEAST)
                self.shape()
        self.sync()

    def ends(self):
        one = self.chosen()
        return self.board.range or ((one["a"], one["b"]) if one else (0.0, 0.0))

    def mark(self, end):
        """Край куска встаёт туда, где полоска: удобно ставить на слух."""
        one = self.chosen()
        if not self.free() or self.duo or not one:
            return
        at = one["a"] + self.board.head - model.starts(self.state)[self.board.sel][0]
        if one["a"] + model.LEAST <= at <= one["b"] - model.LEAST:
            one[end] = at
            if end == "a":
                self.board.head = model.starts(self.state)[self.board.sel][0]
            self.shape()

    def sync(self):
        """Кнопки, поля и ползунки — по текущей правке."""
        if not self.loaded():
            return
        state, one = self.state, self.chosen()
        values = {"voice": state["voice"] * 100, "level": state["level"] * 100, "duck": state["duck"] * 100, "speed": state["speed"] * 100}
        if one:
            values |= {"g": one["g"] * 100, "fi": one["fi"], "fo": one["fo"]}
            for name in ("fi", "fo"):
                self.sliders[name].high = max(.1, round(min(10.0, model.long(one)), 1))
        for name, value in values.items():
            self.sliders[name].value = min(value, self.sliders[name].high)
            self.sliders[name].update()
        for name, item in (("even", self.even), ("noise", self.noise), ("mono", self.mono), ("ducks", self.ducker)):
            item.set_on(state[name])
        for end, value in zip("ab", self.ends()):
            if not self.fields[end].hasFocus():
                self.fields[end].setText(stamp(value))
        for item, on in ((self.tape_tools[2], bool(self.board.range)), (self.duo_tools[1], bool(state["music"])), (self.duo_tools[3], bool(state["music"]))):
            item.setEnabled(on and not self.work.running)
        self.board.update()
        self.update()

    # --- запись голоса ---
    def record(self):
        if self.recorder.on:
            return self.recorder.stop()
        if self.free():
            self.hush()
            self.recorder.start(self.takes())
            QTimer.singleShot(0, self, self.show_rec)

    def show_rec(self):
        if self.recorder.on:
            self.ticker.start()
            seconds = int(self.recorder.seconds())
            words = f"Стоп {seconds // 60}:{seconds % 60:02d}"
        else:
            words = "Записать голос"
        if self.mic.words != words:
            self.mic.main = self.recorder.on
            self.mic.call(words, "stop" if self.recorder.on else "mic")
            self.arrange()

    def recorded(self, path):
        self.show_rec()
        try:
            self.infos[path] = toolwork.media_info(path)
        except Exception as problem:
            return self.box.say(str(problem))
        one = model.piece(path, 0.0, self.infos[path]["duration"])
        if self.duo:
            self.state["tape"].append(one)
            self.shape()
        else:
            self.insert(one)

    def rec_failed(self, why):
        self.show_rec()
        self.box.say(why)

    # --- сохранение ---
    def action(self):
        if not self.loaded():
            return "Сохранить", False
        if model.total(self.state, self.duo) < model.LEAST:
            return "Пусто", False
        if model.untouched(self.state, self.duo, self.length_of, lambda s: s, self.format.key()):
            return "Без изменений", False
        return "Сохранить", True

    def job(self):
        state, duo, bases, out, nest = self.snapshot(), self.duo, dict(self.bases), self.format.key(), self.nest()
        folder, first = self.folder(self.path), self.path

        def work(progress, cancelled):
            for key in model.needs(state, duo) | {(src, False, 1.0) for src, _, _ in model.needs(state, duo)}:
                if key not in bases:             # не успело распаковаться в фоне
                    progress(0.0, "Готовлю звук")
                    bases[key] = model.decode(*key[:1], nest, *key[1:], cancelled)
            return [model.export(state, bases, duo, lambda s: s, first, out, folder, lambda v: progress(v, "Сохраняю"), cancelled)]
        return work

    def lock(self, on):
        if on:
            self.hush()
            self.recorder.stop(False)
            self.show_rec()
        self.board.locked = on
        for item in self.parts():
            if item is not self.board:
                item.setEnabled(not on)
        self.history()
        if not on:
            self.sync()

    def clean(self):
        """Беречь нечего: правок не было."""
        return not self.past and not (self.state["music"] or len(self.state["tape"]) != 1)

    def refresh(self):
        super().refresh()
        if hasattr(self, "looped"):
            self.history()

    # --- прослушивание ---
    def mix(self):
        self.prepare()
        return model.mix(self.snapshot(), self.bases, self.duo)

    def toggle_play(self):
        if self.on_air:
            return self.hush()
        if not self.free() or self.recorder.on or self.board.long < .05:
            return
        span = self.board.range if not self.duo else None
        if span and not span[0] - .01 <= self.board.head < span[1] - .05:
            self.board.head = span[0]
        elif self.board.head >= self.board.long - .05:
            self.board.head = 0.0
        self.from_, self.on_air = self.board.head, True
        self.listen.set_icon("pause")
        self.start(self.board.head)

    def start(self, second):
        """Играть с этой секунды; звук ещё собирается — начнём, как только будет готов."""
        line = self.mix()
        self.playing = line
        if line is None:
            return
        self.player.setStems({"all": line}, {"all": 1.0}, os.path.join(self.nest(), "mix.wav"))
        self.player.setPosition(round(second / line.speed * 1000))
        self.player.play()
        self.ticker.start()

    def catch_up(self):
        """Правка поменялась на ходу: подменить звук под иголкой, не прерывая его."""
        if not self.on_air:
            return
        line = self.mix()
        if line is None:                         # новая скорость ещё считается, пока звучит прежняя
            return
        if self.board.head >= self.board.long - .01:
            return self.finish()
        feeder = getattr(self.player, "feeder", None)
        if self.playing and feeder and self.player.mode == "stems" and self.playing.speed == line.speed:
            with feeder.lock:
                feeder.stems, feeder.length = {"all": line}, len(line)
            self.playing = line
        else:
            self.start(self.board.head)

    def tick(self):
        if self.recorder.on:
            return self.show_rec()
        if not self.on_air or not self.playing:
            if not self.on_air:
                self.ticker.stop()
            return
        if self.board.held and self.board.held["k"] == "head":
            return
        head = min(self.player.position() / 1000 * self.playing.speed, self.board.long)
        span = self.board.range if not self.duo else None
        if span and self.board.head < span[1] <= head:
            return self.finish()
        self.board.head = head
        self.board.follow()
        self.board.update()
        self.update(self.clock_box())

    def on_seek(self, second, done):
        self.update(self.clock_box())
        if done:
            self.from_ = second
            if self.on_air:
                self.start(second)

    def on_status(self, status):
        if status == QMediaPlayer.EndOfMedia and self.on_air:
            self.finish()

    def finish(self):
        """Доиграли: по кругу или стоп, а полоска возвращается туда, откуда слушали."""
        if self.looped.on:
            self.board.head = self.board.range[0] if self.board.range and not self.duo else 0.0
            return QTimer.singleShot(0, self, lambda: self.on_air and self.start(self.board.head))
        self.hush()
        if self.from_ is not None:
            self.board.head = min(self.from_, self.board.long)
            self.board.update()
            self.update()

    def to_start(self):
        if self.loaded():
            self.board.put_head(self.board.range[0] if self.board.range else 0.0, True)
            self.board.follow()

    def hush(self):
        if self.on_air:
            self.on_air = False
            self.again.stop()
            self.ticker.stop()
            self.player.pause()
            self.listen.set_icon("play")
            self.board.update()

    def shutdown(self):
        self.hush()
        self.recorder.stop(False)
        self.visit += 1
        self.player.shutdown()
        self.bases = {}

    def hideEvent(self, event):
        self.hush()
        if self.recorder and self.recorder.on:                     # ушли с экрана: записанное не теряем
            self.recorder.stop()
        super().hideEvent(event)

    def keyPressEvent(self, event):
        if not self.loaded():
            return super().keyPressEvent(event)
        key, ctrl, letter = event.key(), event.modifiers() & Qt.ControlModifier, event.text().lower()
        if key == Qt.Key_Space:
            self.toggle_play()
        elif ctrl and (key == Qt.Key_Z or letter == "я"):
            self.step_forward() if event.modifiers() & Qt.ShiftModifier else self.step_back()
        elif ctrl and key == Qt.Key_Y:
            self.step_forward()
        elif ctrl and key == Qt.Key_D:
            self.double()
        elif key in (Qt.Key_Delete, Qt.Key_Backspace):
            self.remove()
        elif key == Qt.Key_Home:
            self.to_start()
        elif not ctrl and letter and letter in "sы":
            self.split()
        elif letter and letter in "[х]ъ":
            self.mark("a" if letter in "[х" else "b")
        elif key == Qt.Key_Escape and self.board.range:
            self.board.range = None
            self.sync()
        else:
            super().keyPressEvent(event)

    # --- вид ---
    def arrange(self):
        if not hasattr(self, "cards"):
            return
        w, h, on = self.width(), self.height(), self.loaded()
        self.back_btn.setGeometry(SIDE, TOP, 40, 40)
        self.back_btn.setStyleSheet(f"QPushButton {{ background: {T['card']}; border: none; border-radius: 20px; }}")
        self.zone.setGeometry(field_rect(w, h))
        right = w - SIDE + 8
        for item in (self.another, self.past_cap):
            right -= item.width()
            item.move(right, TOP + 20 - item.height() // 2)
            right += 4
        self.tabs.move((w - self.tabs.width()) // 2, TOP)
        left, wide = SIDE, w - 2 * SIDE
        foot = h - 20 - 48
        row_names = ("voice", "level", "duck", "speed") if self.duo else ("g", "fi", "fo", "speed")
        for name, slider in self.sliders.items():
            slider.setVisible(on and name in row_names)
        four = (wide - 36) // 4 >= 320
        grid = foot - 16 - (62 if four else 136)
        row = grid - 12 - 40
        card = QRectF(left, TOP + 50, wide, max(row - 12 - TOP - 50, 90))
        self.cards = [card]
        self.board.setGeometry(card.adjusted(8, 8, -8, -8).toRect())
        across = 4 if four else 2
        one = (wide - 12 * (across - 1)) // across
        for i, name in enumerate(row_names):
            self.sliders[name].setGeometry(left + (i % across) * (one + 12), grid + (i // across) * 74, one, 62)
        # справа в ряду: время, значки, приближение; остальное место кнопкам, подписи получает столько, сколько влезет
        tools = self.duo_tools if self.duo else self.tape_tools
        for item in {*self.tape_tools, *self.duo_tools}:
            item.setVisible(on and item in tools)
        self.times.setVisible(on and not self.duo)
        x = left + wide + 8
        for item in (self.zoomer, self.toggles, self.times):
            if item is self.times and self.duo:
                continue
            x -= item.width()
            item.move(x, row + 20 - item.height() // 2)
            x += 4
        room = x - 4 - left - 48 * len(tools)
        x = left
        for item in sorted(tools, key=lambda t: t is not self.mic or not self.recorder.on):    # «Стоп» с временем виден всегда
            more = item.wide() - 40
            item.dress(more <= room)
            room -= more if more <= room else 0
        for item in tools:
            item.move(x, row)
            x += item.width() + 8
        center = foot + 24
        self.listen.move(left, center - 21)
        self.rides.move(left + 44, center - self.rides.height() // 2)
        self.go_btn.setGeometry(left + wide - 174, foot, 174, 48)
        x = left + wide - 186
        for item in (self.dest, self.format):
            x -= item.width()
            item.move(x, center - item.height() // 2)
            x -= 12
        self.update()

    def show_share(self):
        super().show_share()
        if self.share.isVisible():
            self.share.move(self.past_cap.x() - self.share.width() - 4, TOP)

    def clock_box(self):
        x = self.rides.x() + self.rides.width() + 4
        return QRectF(x, self.listen.y(), max(0, self.format.x() - 8 - x), self.listen.height()).toRect()

    def paintEvent(self, _):
        p = painter(self)
        if not self.loaded():
            return header(p, self.title, "Склеить, подрезать, записать голос, подложить музыку", TOP, SIDE)
        files = {q["src"] for q in self.state["tape"] if q["src"]} | ({self.state["music"]["src"]} if self.state["music"] else set())
        words = self.name_of(self.path) + (f" и ещё {len(files) - 1}" if len(files) > 1 else "")
        header(p, self.title, words, TOP, SIDE, max(60, self.tabs.x() - 16 - SIDE - 52))
        for item in self.cards:
            flat(p, item, 24)
        box = self.clock_box()
        now, whole = stamp(self.board.head), "итог " + stamp(self.board.long / self.state["speed"])
        big, small = heading(24), plain(11)
        wide = QFontMetricsF(big).horizontalAdvance("".join("0" if c.isdigit() else c for c in now))
        if box.width() < wide:
            return
        base = box.y() + 30
        p.setFont(big)
        p.setPen(QColor(T["fg"]))
        p.drawText(QPointF(box.x(), base), now)
        if box.width() > wide + 14 + QFontMetricsF(small).horizontalAdvance(whole):
            p.setFont(small)
            p.setPen(QColor(T["mu"]))
            p.drawText(QPointF(box.x() + wide + 8, base), whole)
