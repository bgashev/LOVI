"""Плашки нот и разбора в разговоре: шаги выбора и карточка с результатом.

Шаги — те же плашки с плитками, что и у загрузки с YouTube (ask.Card): выбрал —
плашка уходит, на её место встаёт следующая. Всё нужное лежит в made."""
import os
import threading

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from .. import store
from ..analysis import songnet
from ..widgets import T
from . import lens, notesjob, glasscard, trust
from .ask import SHADOW, WIDE, Card
from .. import journal


def rows(made):
    """[[(ключ, надпись)]] — ряды переключателя для этого шага."""
    step = made["step"]
    if step == "task":
        names = [("notes", "Ноты"), ("chords", "Аккорды"), ("info", "Разбор"),
                 ("midi", "MIDI"), ("minus", "Минус"), ("all", "Всё сразу")]
        return [names[:3], names[3:]]
    if step == "level":
        return [[(str(k), v) for k, v in notesjob.LEVELS]]
    if step == "net":
        return [[("song", "MuScriptor · песни"), ("piano", "Transkun · рояль"), ("fast", "Быстрая")]]
    return [[("full", "Все ноты"), ("simple", "Удобно играть")]]


def question(made):
    """(вопрос, пояснение под ним)."""
    step, pick = made["step"], made["pick"]
    piano = pick.get("piano")
    if step == "task":
        return "Что сделать?", "Слушаю начало…" if piano is None else \
            "Похоже на соло рояля" if piano else "Тут не только рояль"
    if step == "level":
        return "Какие ноты?", "«Аккорды»: только гармония. «Аккомпанемент»: с арпеджио и ритмом"
    if step == "net":
        return "Чем слушать?", "Советую Transkun: тут один рояль" if piano else \
            "MuScriptor: некоммерчески и только для музыки, на которую есть права"
    return "Как записать?", "Все услышанные ноты или чтобы легче играть"


NOTE = {"notes": "партитура PDF", "chords": "над текстом", "info": "тональность, темп",
        "midi": "в секвенсор", "minus": "без голоса", "all": "всё разом"}


class StepCard(Card):
    """Один вопрос. made: {"step": "task"|"level"|"net"|"full", "pick"}. chosen отдаёт {"key"}."""

    def __init__(self, made):
        self.made, self.lines = made, rows(made)
        self.key = ""
        pick = made["pick"]
        step = made["step"]
        now = pick["task"] if step == "task" else str(pick["level"]) if step == "level" else \
            pick["net"] if step == "net" else "full" if pick["full"] else "simple"
        self.current = made.get("chosen") or now  # что подсвечено: догадка по словам человека
        self.cursor_at = None
        super().__init__({"ask": "form", "args": {}, "tool": "piano_notes",
                          "form": {"title": "", "sub": "", "rows": []}})
        self.say()

    def say(self):
        """Заголовок меняется, когда начало записи прослушано."""
        title, under = question(self.made)
        self.form.update(title=title, sub=under)
        self.setAccessibleName(f"{title} {under}")
        if self.made["step"] == "net" and not self.key:
            self.current = self.made["pick"]["net"]
        self.update()

    def keys(self):
        return [key for line in self.lines for key, _ in line]

    def rows(self):
        """Ряды плиток без подписей: вопрос уже в шапке."""
        found = []
        for number, line in enumerate(self.lines):
            options = []
            for key, label in line:
                name, _, hint = label.partition(" · ")
                options.append((name, hint or NOTE.get(key, "")))
            found.append((f"row{number}", "", options, False, False))
        return found

    def is_on(self, group, index):
        return self.lines[int(group[3:])][index][0] == self.current

    def under(self, point):
        for group, rects in self.groups().items():
            for i, rect in enumerate(rects):
                if rect.contains(point):
                    return (group, i)
        return None

    def pick(self, group, index):
        self.choose(self.lines[int(group[3:])][index][0])

    def choose(self, key):
        """Выбранная плитка загорается, и плашка уходит."""
        if self.key or not self.isEnabled():
            return
        self.key = self.current = key
        if self.made["step"] == "net" and key == "song":   # условия написаны на самой плашке
            settings = store.load_settings()
            settings[songnet.AGREED] = True
            store.save_settings(settings)
        self.go()

    def ready(self):
        return bool(self.key)

    def result(self):
        return {"key": self.key}

    def unlock(self):
        self.key, self.left_at = "", None
        self.setEnabled(True)
        self.wake()

    def keyPressEvent(self, event):
        keys = self.keys()
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and not self.key:
            step = 1 if event.key() == Qt.Key_Right else -1
            self.current = keys[(keys.index(self.current) + step) % len(keys)
                                if self.current in keys else 0]
            self.update()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space) and self.current in keys:
            self.choose(self.current)
        else:
            event.ignore()


# --- результат ----------------------------------------------------------------------------
def pill(text, slot, soft=False):
    """Маленькая тихая кнопка: пилюля с тонким краем или просто слово."""
    item = QPushButton(text)
    item.setCursor(Qt.PointingHandCursor)
    look = "border: none; padding: 3px 5px;" if soft else \
        f"border: 1px solid {T['line']}; border-radius: 12px; padding: 3px 10px;"
    item.setStyleSheet(
        f"QPushButton {{ background: transparent; color: {T['mu'] if soft else T['fg']}; {look}"
        " font-size: 12px; font-weight: 600; min-width: 0px; min-height: 16px; }"
        f"QPushButton:hover, QPushButton:focus {{ color: {T['ac']}; border-color: {T['ac']}; }}")
    item.clicked.connect(lambda *_: slot())
    return item


class Panel(QFrame):
    """Матовая карточка той же ширины, что и плашки выбора."""

    def __init__(self):
        super().__init__()
        self.setFixedWidth(WIDE)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(16, 13, 16, 12)
        self.box.setSpacing(8)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        glasscard.frame(p, QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 24)
        p.end()


class Sheet(QWidget):
    """Полоска первого листа: первая строка нот на белой бумаге."""

    def __init__(self, path):
        super().__init__()
        self.picture = QPixmap(path)
        self.setFixedSize(WIDE - 32, 104)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 12, 12)
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor("white"))
        if not self.picture.isNull():
            wide = self.picture.width()
            part = wide * self.height() / self.width()
            top = min(wide * .17, max(0, self.picture.height() - part))  # без крупного названия
            p.drawPixmap(QRectF(self.rect()), self.picture, QRectF(0, top, wide, part))
        p.end()


class ResultCard(QWidget):
    """made: {"pick", "src", "info", "out": {"pdf","midi","wav","png","txt"}}."""
    followed = Signal(str)    # плашка «что дальше»
    opened = Signal(str)      # "analysis" или путь файла
    heard = Signal(object)    # (аккорд, wav)

    def __init__(self, made, folder):
        super().__init__()
        self.made, self.folder = made, folder
        pick, info, out = made["pick"], made["info"], made["out"]
        self.player = self.output = self.play_btn = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(SHADOW, 2, SHADOW, 4)
        layout.setSpacing(7)
        panel = Panel()
        layout.addWidget(panel)
        head = QHBoxLayout()
        head.setSpacing(10)
        if os.path.isfile(out.get("wav", "")):
            self.play_btn = lens.Round("play", "Слушать", self.toggle, 34, "go")
            head.addWidget(self.play_btn)
        words = QVBoxLayout()
        words.setSpacing(1)
        name = os.path.splitext(os.path.basename(made["src"]))[0]
        name = name if len(name) <= 38 else name[:36] + "…"
        title = QLabel(name)
        title.setTextFormat(Qt.PlainText)
        title.setStyleSheet(f"color: {T['fg']}; font-size: 15px; font-weight: 700;")
        about = QLabel(notesjob.title(pick) + (f" · {shifted(pick['shift'])}" if pick["shift"]
                                               else ""))
        about.setStyleSheet(f"color: {T['mu']}; font-size: 12px;")
        words.addWidget(title)
        words.addWidget(about)
        head.addLayout(words, 1)
        panel.box.addLayout(head)
        passport = QLabel(f"<b>{info['key']}</b> &nbsp;·&nbsp; темп <b>{info['bpm']}</b> &nbsp;·&nbsp; "
                          f"<b>{info['meter']}</b> &nbsp;·&nbsp; {info['length']}")
        passport.setStyleSheet(f"color: {T['fg']}; font-size: 13px;")
        panel.box.addWidget(passport)
        panel.box.addWidget(trust.Badge(*trust.WHY["analyze_audio" if pick["task"] in ("chords", "info")
                                                  else "piano_notes"]))
        png = out.get("png", "")
        if os.path.isfile(png):
            panel.box.addWidget(Sheet(png))
        elif pick["task"] in ("chords", "info"):
            self.chords(panel, info)
        row = QHBoxLayout()
        row.setSpacing(4)
        for key, label in (("pdf", "PDF"), ("midi", "MIDI"),
                           ("txt", "Аккорды TXT" if pick["task"] == "chords" else "Разбор TXT")):
            path = out.get(key, "")
            if os.path.isfile(path):
                link = pill(label, lambda path=path: self.opened.emit(path), soft=True)
                link.setToolTip(f"Лежит в папке «LOVI AI»: {os.path.basename(path)}")
                row.addWidget(link)
        row.addStretch()
        if os.path.isfile(out.get("notes", "")):
            edit = pill("Править", lambda: self.opened.emit("editor"))
            edit.setToolTip("Открыть эти ноты в «Нотном редакторе»")
            row.addWidget(edit)
        row.addWidget(pill("В «Анализ звука»", lambda: self.opened.emit("analysis"), soft=True))
        panel.box.addLayout(row)
        offers = follow_ups(pick)
        for at in range(0, len(offers), 3):
            line = QHBoxLayout()
            line.setSpacing(5)
            for key, label in offers[at:at + 3]:
                line.addWidget(pill(label, lambda key=key: self.followed.emit(key)))
            line.addStretch()
            layout.addLayout(line)
        self.heard.connect(self.play_chord)

    def chords(self, panel, info):
        for name, names in info["sections"][:4]:
            row = QHBoxLayout()
            row.setSpacing(3)
            title = QLabel(name)
            title.setFixedWidth(72)
            title.setStyleSheet(f"color: {T['mu']}; font-size: 11px;")
            row.addWidget(title)
            for chord in names[:7]:
                chip = pill(chord, lambda chord=chord: self.ask_chord(chord))
                chip.setToolTip("Услышать")
                row.addWidget(chip)
            row.addStretch()
            panel.box.addLayout(row)

    # --- звук ---------------------------------------------------------------------------
    def sounding(self):
        if self.player is None:
            self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
            self.player.setAudioOutput(self.output)
            self.player.playbackStateChanged.connect(self.sync)
        return self.player

    def sync(self, *_):
        if self.play_btn is not None:
            playing = self.player.playbackState() == QMediaPlayer.PlayingState
            wav = self.player.source().toLocalFile()
            self.play_btn.set("pause" if playing and wav == self.made["out"].get("wav") else "play")

    def toggle(self):
        player = self.sounding()
        wav = self.made["out"]["wav"]
        if player.source().toLocalFile() != wav:
            player.setSource(QUrl.fromLocalFile(wav))
        elif player.playbackState() == QMediaPlayer.PlayingState:
            return player.pause()
        player.play()

    def ask_chord(self, chord):
        folder = self.folder

        def make():
            try:
                self.heard.emit((chord, notesjob.chord_wave(chord, folder)))
            except Exception:
                journal.note()

        threading.Thread(target=make, daemon=True).start()

    def play_chord(self, found):
        path = found[1]
        if path:
            player = self.sounding()
            player.stop()
            player.setSource(QUrl.fromLocalFile(path))
            player.play()

    def hideEvent(self, event):
        if self.player is not None:
            self.player.pause()
        super().hideEvent(event)


def shifted(steps):
    """-2 → «на тон ниже»."""
    tones = abs(steps) // 2
    way = "ниже" if steps < 0 else "выше"
    if tones == 1:
        return f"на тон {way}"
    return f"на {tones} {'тона' if tones < 5 else 'тонов'} {way}"


def follow_ups(pick):
    """[(ключ, надпись)] — что предложить после результата."""
    if pick["task"] in ("notes", "all"):
        level = notesjob.arrange.level_of(pick["level"])
        out = [("quartet", "Добавь струнный квартет")] if not any((pick.get("band") or {}).values()) else \
            [("nostrings", "Убери струнные")]
        out.append(("jazz", "Сделай в джазе") if pick.get("style", "pop") == "pop" else ("pop", "Верни обычный стиль"))
        out += [("simpler", "Сделай проще")] if level == 6 else []
        out += [("down", "Транспонируй на тон ниже"), ("chords", "Покажи только аккорды")]
        if pick["level"] == 4:
            out.append(("relisten", "Переслушай другой нейросетью"))
        return out
    return [("write", "Напиши по этому ноты"), ("down", "Транспонируй на тон ниже"),
            ("minus", "Сделай минус")]
