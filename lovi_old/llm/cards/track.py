"""Паспорт трека: темп, тональность, разделы и аккорды от «Анализа звука», с прослушиванием
и щелчком метронома по долям."""
import math
import os
import struct
import wave
from bisect import bisect_right

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QSoundEffect
from PySide6.QtWidgets import QAbstractButton, QHBoxLayout, QWidget

from ... import store, toolwork
from ...analysis import harmony
from ...widgets import T
from .. import lens
from . import kit


def analyse(path, cancelled):
    """Тот же разбор, что в «Анализе звука»; в плашку берём только нужное."""
    from ... import voice
    from ...analysis import beatnet, chordnet, dsp, engine
    audio = voice.read_audio(path)[:, :engine.LONGEST * dsp.RATE]
    quiet = lambda *_: None
    try:
        data = engine.analyze(audio, quiet, cancelled, None, grid=beatnet.maker(quiet, cancelled),
                              chords=chordnet.maker(quiet, cancelled))
    except engine.Cancelled:
        raise toolwork.Cancelled()
    except engine.TooShort as problem:
        raise toolwork.Failed(str(problem))
    return compact(data)


def compact(data):
    return {"duration": data["duration"], "bpm": data["bpm"]["val"], "bpm_st": data["bpm"]["st"],
            "size": data["size"], "beats": data["beats"], "bars": data["bars"],
            "parts": [[m["start"], m["end"], m["val"], m["st"]] for m in data["parts"]],
            "chords": [[m["start"], m["end"], m["val"]] for m in data["chords"]],
            "sections": [[s[0], s[1], s[2]] for s in data["sections"]]}


def moved(name, steps):
    """«Am» или «C/E» на steps полутонов."""
    def one(word):
        for i in sorted(range(12), key=lambda i: -len(harmony.NAMES[i])):
            if word.startswith(harmony.NAMES[i]):
                return harmony.NAMES[(i + steps) % 12] + word[len(harmony.NAMES[i]):]
        return word
    return "/".join(one(w) for w in name.split("/")) if steps else name


def camelot(key):
    """«Am» → 8A, «C» → 8B."""
    minor = key.endswith("m")
    root = key[:-1] if minor else key
    if root not in harmony.NAMES:
        return ""
    pitch = (harmony.NAMES.index(root) + (3 if minor else 0)) % 12
    return f"{(pitch * 7 + 7) % 12 + 1}{'A' if minor else 'B'}"


def main_key(parts):
    total = {}
    for start, end, name, _ in parts:
        if name != "?":
            total[name] = total.get(name, 0) + end - start
    return max(total, key=total.get) if total else "?"


def click_file(high):
    path = os.path.join(str(store.data_dir()), "click-high.wav" if high else "click-low.wav")
    if not os.path.isfile(path):
        rate, tone = 22050, 1500 if high else 1000
        data = b"".join(struct.pack("<h", int(12000 * math.sin(6.2832 * tone * i / rate) *
                                              math.exp(-i / (rate * .012)))) for i in range(rate // 20))
        with wave.open(path, "wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(data)
    return path


class Facts(QWidget):
    """Три плитки: темп, тональность, размер."""

    def __init__(self):
        super().__init__()
        self.cells = [("metro", "Темп", "…", ""), ("music", "Тональность", "…", ""), ("clock", "Размер", "…", "")]
        self.kick = False
        self.setFixedHeight(76)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide = (self.width() - 16) / 3
        for i, (icon, name, value, note) in enumerate(self.cells):
            box = QRectF(i * (wide + 8), 0, wide, self.height()).adjusted(.5, .5, -.5, -.5)
            p.setPen(QPen(QColor(255, 255, 255, 30 if kit.dark() else 220), 1))
            p.setBrush(kit.inner())
            p.drawRoundedRect(box, 18, 18)
            lens.draw(p, icon, box.topLeft() + type(box.topLeft())(18, 17), 13, T["mu"], 2)
            p.setPen(QColor(T["mu"]))
            p.setFont(lens.font(11, False))
            p.drawText(QRectF(box.left() + 30, 9, wide - 34, 16), Qt.AlignVCenter, name)
            p.setPen(QColor(T["ac"] if i == 0 and self.kick else T["fg"]))
            p.setFont(lens.font(25, True))
            p.drawText(QRectF(box.left() + 12, 27, wide - 16, 30), Qt.AlignVCenter, value)
            p.setPen(QColor(T["mu"]))
            p.setFont(lens.font(10, False))
            p.drawText(QRectF(box.left() + 12, 56, wide - 16, 16), Qt.AlignVCenter,
                       p.fontMetrics().elidedText(note, Qt.ElideRight, int(wide) - 18))


class Parts(QWidget):
    """Разделы трека полосой по длительности; щелчок — перейти."""

    seek = Signal(float)

    def __init__(self):
        super().__init__()
        self.sections, self.duration, self.at = [], 1.0, 0.0
        self.setFixedHeight(32)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        at = event.position().x() / max(1, self.width()) * self.duration
        for start, end, _ in self.sections:
            if start <= at < end:
                return self.seek.emit(float(start))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setFont(lens.font(10, True))
        for start, end, name in self.sections:
            box = QRectF(start / self.duration * self.width(), 0,
                         max(3.0, (end - start) / self.duration * self.width() - 3), 32)
            live = start <= self.at < end
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["fg"]) if live else kit.cool())
            p.drawRoundedRect(box, 9, 9)
            p.setPen(QColor(T["bg" if live else "fg"]))
            text = p.fontMetrics().elidedText(name, Qt.ElideRight, int(box.width()) - 8)
            if len(text) > 2:
                p.drawText(box, Qt.AlignCenter, text)


class Chords(QWidget):
    """Четыре такта вокруг того места, что играет."""

    def __init__(self):
        super().__init__()
        self.names, self.live = ["", "", "", ""], -1
        self.setFixedHeight(42)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        wide = (self.width() - 18) / 4
        p.setFont(lens.font(15, True))
        for i, name in enumerate(self.names):
            box = QRectF(i * (wide + 6), 0, wide, 40).adjusted(.5, .5, -.5, -.5)
            edge = QColor(255, 255, 255, 30 if kit.dark() else 220)
            if i == self.live:
                edge = QColor(T["ac"])
                edge.setAlphaF(.65)
            p.setPen(QPen(edge, 1.3 if i == self.live else 1))
            p.setBrush(kit.inner())
            p.drawRoundedRect(box, 13, 13)
            p.setPen(QColor(T["ac" if i == self.live else "fg"]))
            p.drawText(box, Qt.AlignCenter, name)


class TrackCard(kit.Card):
    def __init__(self, made, page, fresh):
        super().__init__("music", "Паспорт трека")
        self.made, self.page = made, page
        files = [f for f in made.get("files", []) if os.path.isfile(f)]
        self.path = files[0] if files else ""
        self.data = made.get("data")
        self.shift, self.mult, self.beat, self.clicks = 0, 1.0, -1, False
        self.player = self.output = self.sounds = None
        self.copy_key = kit.Glyph("copy", "Скопировать паспорт", self.copy)
        self.actions(self.copy_key, kit.Glyph("open", "Открыть в «Анализе звука»", self.open_))
        self.facts, self.parts, self.chords = Facts(), Parts(), Chords()
        self.body.addWidget(self.facts)
        self.body.addWidget(self.parts)
        self.body.addWidget(self.chords)
        self.parts.seek.connect(self.jump)
        self.play_key = kit.Glyph("play", "Играть", self.play, 30, main=True)
        self.click_key = lens.Capsule("Под метроном", self.metronome, "bare", "metro")
        self.click_key.setCheckable(True)
        self.row(kit.Group(self.play_key, self.click_key), None,
                 kit.Group(kit.Glyph("minus", "Темп вдвое медленнее", lambda: self.tempo(.5)),
                           kit.Glyph("plus", "Темп вдвое быстрее", lambda: self.tempo(2.0)),
                           lens.Capsule("−1 тон", lambda: self.move(-1), "bare"),
                           lens.Capsule("+1 тон", lambda: self.move(1), "bare")))
        self.timer = kit.every(self, 15, self.follow)
        self.timer.stop()
        if not self.path:
            self.title.put("Трека больше нет")
            self.sub.put("файл переместили или удалили")
            return self.enable(False)
        self.title.put(os.path.basename(self.path))
        if self.data:
            return self.show_data()
        self.enable(False)
        self.sub.put("Слушаю трек: это может занять минуту…")
        path = self.path
        kit.background(self, lambda cancelled: analyse(path, cancelled), self.ready)

    def enable(self, on):
        for key in (self.play_key, self.click_key, self.copy_key):
            key.setEnabled(on)

    def ready(self, data, error):
        if not data:
            self.sub.put(error or "Не вышло разобрать трек")
            return
        self.data = self.made["data"] = data
        self.show_data()
        if self.page:
            self.page.save_chats()

    def key_now(self):
        key = main_key(self.data["parts"])
        return moved(key, self.shift) if key != "?" else "?"

    def tempo_now(self):
        return int(round(float(self.data["bpm"]) * self.mult)) if self.data["bpm_st"] != "none" else 0

    def show_data(self):
        data = self.data
        self.enable(True)
        key = self.key_now()
        sure = {"sure": "уверенно", "doubt": "есть сомнения", "ok": "задано", "none": "ровного пульса нет"}
        names = {name for *_, name, _ in data["parts"] if name != "?"}
        self.facts.cells = [
            ("metro", "Темп", str(self.tempo_now() or "—"), "BPM · " + sure.get(data["bpm_st"], "")),
            ("music", "Тональность", key, " · ".join(x for x in (
                "Camelot " + camelot(key) if camelot(key) else "",
                f"{self.shift:+d}" if self.shift else "",
                "меняется по ходу" if len(names) > 1 else "") if x)),
            ("clock", "Размер", f"{data['size']}/4", "такт —")]
        self.parts.sections, self.parts.duration = data["sections"], max(1.0, data["duration"])
        self.sub.put(f"{kit.mmss(data['duration'])} · разделы и аккорды найдены на слух")
        self.bar_at(self.player.position() / 1000 if self.player else 0.0)
        self.facts.update()
        self.parts.update()

    def chord_at(self, seconds):
        for start, end, name in self.data["chords"]:
            if start <= seconds < end:
                return "—" if name == "?" else moved(name, self.shift)
        return "—"

    def bar_at(self, seconds):
        bars = self.data["bars"]
        if not bars:
            return
        bar = max(0, bisect_right(bars, seconds) - 1)
        first = bar - bar % 4
        names = []
        for i in range(first, first + 4):
            if i >= len(bars):
                names.append("")
                continue
            end = bars[i + 1] if i + 1 < len(bars) else self.data["duration"]
            names.append(self.chord_at(bars[i] + (end - bars[i]) * .3))
        self.chords.names = names
        self.chords.live = bar - first if self.player and self.playing() else -1
        note = f"такт {bar + 1}"
        self.facts.cells[2] = (*self.facts.cells[2][:3], note)
        self.chords.update()

    def playing(self):
        return self.player is not None and self.player.playbackState() == QMediaPlayer.PlayingState

    def prepare(self):
        if self.player is None:
            self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
            self.player.setAudioOutput(self.output)
            self.player.setSource(QUrl.fromLocalFile(self.path))
            self.player.playbackStateChanged.connect(self.state_changed)

    def play(self):
        self.prepare()
        self.player.pause() if self.playing() else self.player.play()

    def state_changed(self, state):
        on = state == QMediaPlayer.PlayingState
        self.play_key.set("pause" if on else "play")
        self.beat = -1
        self.timer.start() if on else self.timer.stop()
        if not on:
            self.chords.live, self.facts.kick = -1, False
            self.chords.update()
            self.facts.update()

    def jump(self, seconds):
        if not self.data:
            return
        self.prepare()
        self.player.setPosition(int(seconds * 1000))
        self.parts.at, self.beat = seconds, -1
        self.bar_at(seconds)
        self.parts.update()

    def grid(self):
        """Доли с учётом «вдвое быстрее / медленнее»."""
        beats = self.data["beats"]
        if self.mult == 2:
            return sorted(beats + [(a + b) / 2 for a, b in zip(beats, beats[1:])])
        return beats[::2] if self.mult == .5 else beats

    def follow(self):
        if not self.playing():
            return
        at = self.player.position() / 1000
        beats = self.grid()
        beat = bisect_right(beats, at + .02) - 1
        if beat == self.beat:
            if self.facts.kick and beat >= 0 and at - beats[beat] > .1:
                self.facts.kick = False
                self.facts.update()
            return
        self.beat = beat
        if beat < 0:
            return
        strong = any(abs(b - beats[beat]) < .05 for b in self.data["bars"])
        if self.clicks and self.sounds:
            self.sounds[0 if strong else 1].play()
        self.facts.kick = True
        self.parts.at = at
        self.bar_at(at)
        self.parts.update()
        self.facts.update()

    def metronome(self):
        self.clicks = not self.clicks
        self.click_key.setChecked(self.clicks)
        if self.clicks and self.sounds is None:
            self.sounds = []
            for high in (True, False):
                sound = QSoundEffect(self)
                sound.setSource(QUrl.fromLocalFile(click_file(high)))
                sound.setVolume(.7)
                self.sounds.append(sound)
        if self.clicks and not self.playing():
            self.play()

    def tempo(self, factor):
        if not self.data:
            return
        self.mult = 1.0 if self.mult == factor else factor
        self.beat = -1
        self.show_data()

    def move(self, step):
        if not self.data:
            return
        self.shift = max(-11, min(11, self.shift + step))
        self.show_data()

    def copy(self):
        if self.data:
            QGuiApplication.clipboard().setText(
                f"{os.path.basename(self.path)}: {self.tempo_now() or '—'} BPM, {self.key_now()}, "
                f"{self.data['size']}/4")
            self.sub.put("Паспорт скопирован")

    def open_(self):
        if self.path:
            self.page.open_place({"tool": "analysis"}, [self.path])
