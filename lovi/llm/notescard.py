"""Плашки нот и разбора в разговоре: шаги выбора и карточка с результатом.

Шаги — те же компактные плашки с бегунком, что и у загрузки с YouTube (ask.Card): выбрал —
плашка уходит, на её место встаёт следующая. Всё нужное лежит в made."""
import os
import threading

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..widgets import T
from . import lens, notesjob
from .ask import SHADOW, WIDE, Card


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
        return [[("piano", "Transkun · рояль"), ("fast", "Быстрая")]]
    return [[("full", "Подробно · все ноты"), ("simple", "Упрощённо · легче")]]


def question(made):
    """(вопрос, пояснение под ним)."""
    step, pick = made["step"], made["pick"]
    piano = pick.get("piano")
    if step == "task":
        return "Что сделать?", "Слушаю начало…" if piano is None else \
            "Похоже на соло рояля" if piano else "Тут не только рояль"
    if step == "level":
        return "Какие ноты?", "«По записи» повторяет звучание, остальные по аккордам"
    if step == "net":
        return "Чем слушать?", "Советую Transkun: тут один рояль" if piano else \
            "Transkun только для соло рояля, быстрая для любой музыки"
    return "Как записать?", "Все услышанные ноты или чтобы легче играть"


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
        super().__init__({"ask": "form", "args": {}, "form": {"title": "", "sub": "", "rows": []}})
        self.say()

    def resize_card(self):
        self.tall = 66 + 42 * len(self.lines) + 6
        self.setFixedSize(WIDE + SHADOW * 2, self.tall + SHADOW * 2)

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

    def groups(self):
        box, found = self.box(), {}
        for number, line in enumerate(self.lines):
            left, top = box.left() + 14, box.top() + 66 + 42 * number
            wide = (WIDE - 28 - 6) / len(line)
            found[f"row{number}"] = [QRectF(left + 3 + i * wide, top + 3, wide, 30)
                                     for i in range(len(line))]
        return found

    def under(self, point):
        for group, rects in self.groups().items():
            for i, rect in enumerate(rects):
                if rect.contains(point):
                    return (group, i)
        return None

    def pick(self, group, index):
        self.choose(self.lines[int(group[3:])][index][0])

    def choose(self, key):
        """Бегунок переезжает на выбранное, и плашка уходит."""
        if self.key or not self.isEnabled():
            return
        self.key = self.current = key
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

    def paint_form(self, p, box):
        x, y = box.left() + 16, box.top() + 14
        if self.row(p, 0):
            self.write(p, QRectF(x, y, WIDE - 32, 20), self.form["title"], 15, T["fg"])
            self.write(p, QRectF(x, y + 21, WIDE - 32, 18), self.form["sub"], 12, T["mu"], False)
        for number, (line, rects) in enumerate(zip(self.lines, self.groups().values())):
            if not self.row(p, 1 + number):
                continue
            area = QRectF(rects[0].left() - 3, rects[0].top() - 3,
                          rects[-1].right() - rects[0].left() + 6, 36)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(area, 14, 14)
            for (key, label), rect in zip(line, rects):
                if key == self.current:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(29, 27, 24, 22))
                    p.drawRoundedRect(rect.translated(0, 2), 11, 11)
                    p.setBrush(QColor(T["card"]))
                    p.drawRoundedRect(rect, 11, 11)
                lit = key == self.current or self.hover == (f"row{number}", line.index((key, label)))
                self.write(p, rect, label, 12, T["fg"] if lit else T["mu"], True, Qt.AlignHCenter)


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
        rect = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(rect, 22, 22)
        lens.matte(p, self.rect(), 22)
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
            self.play_btn = QPushButton("▶")
            self.play_btn.setCursor(Qt.PointingHandCursor)
            self.play_btn.setAccessibleName("Слушать")
            self.play_btn.setFixedSize(34, 34)
            self.play_btn.setStyleSheet(
                f"QPushButton {{ background: {T['fg']}; color: {T['bg']}; border: none;"
                " border-radius: 17px; font-size: 12px; padding: 0px; min-width: 34px;"
                " max-width: 34px; min-height: 34px; max-height: 34px; }"
                f"QPushButton:hover {{ background: {T['ac']}; }}")
            self.play_btn.clicked.connect(lambda *_: self.toggle())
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
        passport = QLabel(f"<b>{info['key']}</b> &nbsp;·&nbsp; ♩ <b>{info['bpm']}</b> &nbsp;·&nbsp; "
                          f"<b>{info['meter']}</b> &nbsp;·&nbsp; {info['length']}")
        passport.setStyleSheet(f"color: {T['fg']}; font-size: 13px;")
        panel.box.addWidget(passport)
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
        row.addWidget(pill("В «Анализ звука» ↗", lambda: self.opened.emit("analysis"), soft=True))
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
            self.play_btn.setText("❚❚" if playing and wav == self.made["out"].get("wav") else "▶")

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
                pass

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
        out = [("simpler", "Сделай проще")] if pick["level"] != 1 else []
        out += [("down", "Транспонируй на тон ниже"), ("chords", "Покажи только аккорды")]
        if pick["level"] == 4:
            out.append(("relisten", "Переслушай другой нейросетью"))
        return out
    return [("write", "Напиши по этому ноты"), ("down", "Транспонируй на тон ниже"),
            ("minus", "Сделай минус")]
