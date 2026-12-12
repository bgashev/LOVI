"""Плеер в разговоре: пластинка, волна с перемоткой, очередь. Играет без отдельного окна."""
import math
import os
import random
import subprocess
import weakref

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QConicalGradient, QPainter, QPen
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
from PySide6.QtWidgets import QAbstractButton, QVBoxLayout, QWidget

from ... import convert
from ...widgets import T
from .. import lens
from . import kit

BARS = 100
_sounding = []      # кто играет сейчас: в разговоре звучит только один


def peaks(path, cancelled):
    """Огибающая для волны: 100 столбиков 0..1 (пусто, если прочитать не вышло)."""
    import numpy as np
    run = subprocess.run([convert.tool(), "-v", "error", "-nostdin", "-i", path, "-vn", "-ac", "1",
                          "-ar", "2000", "-f", "s16le", "-"], capture_output=True, timeout=120,
                         creationflags=convert.NO_WINDOW)
    data = np.abs(np.frombuffer(run.stdout[:len(run.stdout) // 2 * 2], np.int16).astype(np.float32))
    if len(data) < BARS:
        return []
    cut = data[:len(data) // BARS * BARS].reshape(BARS, -1)
    level = np.sqrt((cut ** 2).mean(axis=1))
    return [round(float(v), 3) for v in level / max(1.0, level.max())]


class Disc(QWidget):
    def __init__(self):
        super().__init__()
        self.turn = 0.0
        self.setFixedSize(84, 84)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(42, 42)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(0, 0, 0, 30))
        p.drawEllipse(QPointF(42, 44), 40, 40)
        p.setBrush(QColor("#1b1a19"))
        p.drawEllipse(c, 40, 40)
        p.setBrush(Qt.NoBrush)
        for r in range(20, 40, 4):
            p.setPen(QPen(QColor(255, 255, 255, 18), 1))
            p.drawEllipse(c, r, r)
        label = QConicalGradient(c, -self.turn)
        for at, colour in ((0, "#FF8A5C"), (.33, "#B45CFF"), (.66, "#3AA0FF"), (1, "#FF8A5C")):
            label.setColorAt(at, QColor(colour))
        p.setPen(Qt.NoPen)
        p.setBrush(label)
        p.drawEllipse(c, 17, 17)
        p.setBrush(QColor(T["card"]))
        p.drawEllipse(c, 4, 4)


class Wave(QWidget):
    seek = Signal(float)

    def __init__(self):
        super().__init__()
        self.levels, self.share = [], 0.0
        self.setFixedHeight(46)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, event):
        self.seek.emit(max(0.0, min(1.0, event.position().x() / max(1, self.width()))))

    mouseMoveEvent = mousePressEvent

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        levels = self.levels or [.18] * BARS
        step = self.width() / len(levels)
        rest = QColor(T["mu"])
        rest.setAlphaF(.38)          # несыгранное видно и на светлой, и на тёмной
        for i, value in enumerate(levels):
            high = max(3.0, value * self.height())
            p.setBrush(QColor(T["fg"]) if (i + .5) / len(levels) <= self.share else rest)
            p.drawRoundedRect(QRectF(i * step, (self.height() - high) / 2, max(1.5, step * .62), high), 2, 2)


class Song(QAbstractButton):
    """Строка очереди; играющая — в тонком контуре."""

    def __init__(self, text, slot):
        super().__init__()
        self.setText(text)
        self.current = False
        self.setFixedHeight(32)
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.current:
            edge = QColor(T["ac"])
            edge.setAlphaF(.5)
            p.setPen(QPen(edge, 1))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 13, 13)
        elif self.underMouse():
            p.setPen(Qt.NoPen)
            p.setBrush(kit.inner())
            p.drawRoundedRect(box, 13, 13)
        lens.draw(p, "voice" if self.current else "music", QPointF(18, 16), 14, T["fg" if self.current else "mu"])
        p.setPen(QColor(T["fg"]))
        p.setFont(lens.font(12, False))
        p.drawText(box.adjusted(32, 0, -10, 0), Qt.AlignVCenter | Qt.AlignLeft,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, int(box.width()) - 42))


class PlayerCard(kit.Card):
    SHOWN = 7     # строк очереди на виду

    def __init__(self, made, page, fresh):
        super().__init__("music", "Плеер")
        self.made, self.page = made, page
        self.files = [f for f in made.get("files", []) if os.path.isfile(f)]
        self.at = min(made.get("at", 0), max(0, len(self.files) - 1))
        self.mix = self.loop = self.listed = False
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.output.setVolume(.7)
        self.list_key = kit.Glyph("list", "Очередь", self.toggle_list)
        self.actions(self.list_key, kit.Glyph("open", "Открыть в LOVI Плеер", self.hand_over))

        self.disc, self.wave = Disc(), Wave()
        self.now, self.long = kit.Elide("0:00", 11, muted=True), kit.Elide("", 11, muted=True)
        self.now.setFixedWidth(60)
        right = QVBoxLayout()
        right.setSpacing(2)
        right.addWidget(self.wave)
        times = QWidget()
        from PySide6.QtWidgets import QHBoxLayout
        line = QHBoxLayout(times)
        line.setContentsMargins(0, 0, 0, 0)
        line.addWidget(self.now)
        line.addStretch()
        line.addWidget(self.long)
        self.long.setFixedWidth(40)
        right.addWidget(times)
        middle = QHBoxLayout()
        middle.setSpacing(14)
        middle.addWidget(self.disc)
        middle.addLayout(right, 1)
        self.body.addLayout(middle)

        self.play_key = kit.Glyph("play", "Играть", self.toggle, 36, main=True)
        self.mix_key = kit.Glyph("shuffle", "Вперемешку", self.flip_mix)
        self.loop_key = kit.Glyph("repeat", "Повторять этот трек", self.flip_loop)
        self.mute_key = kit.Glyph("speaker", "Без звука", self.mute)
        self.volume = kit.Slide(0, 100, 70, "Громкость", 90)
        self.volume.moved.connect(lambda v: self.output.setVolume(v / 100))
        self.row(kit.Group(self.mix_key, kit.Glyph("prev", "Предыдущий", lambda: self.step(-1)), self.play_key,
                           kit.Glyph("next", "Следующий", lambda: self.step(1)), self.loop_key), None,
                 kit.Group(self.mute_key, self.volume))

        self.queue = QWidget()
        from PySide6.QtWidgets import QScrollArea
        box = QVBoxLayout(self.queue)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(1)
        self.songs = []
        for number, path in enumerate(self.files):
            song = Song(os.path.splitext(os.path.basename(path))[0], lambda n=number: self.go(n, True))
            box.addWidget(song)
            self.songs.append(song)
        self.area = QScrollArea()
        self.area.setWidgetResizable(True)
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setStyleSheet("background: transparent;")
        self.queue.setStyleSheet("background: transparent;")
        self.area.setWidget(self.queue)
        self.area.setFixedHeight(33 * min(self.SHOWN, max(1, len(self.files))))
        self.area.hide()
        self.body.addWidget(self.area)

        self.wave.seek.connect(self.seek)
        self.player.positionChanged.connect(self.moved)
        self.player.durationChanged.connect(lambda ms: self.long.put(kit.mmss(ms / 1000)))
        self.player.playbackStateChanged.connect(self.state_changed)
        self.player.mediaStatusChanged.connect(self.status_changed)
        self.player.errorOccurred.connect(lambda *_: self.sub.put("Этот файл не играется"))
        self.spin = kit.every(self, 40, self.turn)
        self.spin.stop()
        if not self.files:
            self.title.put("Музыки здесь больше нет")
            self.sub.put("файлы переместили или удалили")
            self.play_key.setEnabled(False)
        else:
            self.load(self.at)
            if fresh:
                self.toggle()

    def load(self, number):
        self.at = number % len(self.files)
        self.made["at"] = self.at
        path = self.files[self.at]
        self.player.setSource(QUrl.fromLocalFile(path))
        self.title.put(os.path.splitext(os.path.basename(path))[0])
        self.sub.put(f"{os.path.basename(os.path.dirname(path))} · {self.at + 1} из {len(self.files)}")
        for i, song in enumerate(self.songs):
            song.current = i == self.at
            song.update()
        self.wave.levels, self.wave.share = [], 0.0
        self.wave.update()
        kit.background(self, lambda cancelled: (path, peaks(path, cancelled)), self.drawn)

    def drawn(self, result, error):
        if result and result[0] == self.files[self.at]:
            self.wave.levels = result[1]
            self.wave.update()

    def go(self, number, play):
        self.load(number)
        if play:
            self.toggle(True)

    def step(self, way):
        if self.files:
            playing = self.player.playbackState() == QMediaPlayer.PlayingState
            if self.mix and way > 0 and len(self.files) > 1:
                way = random.randrange(1, len(self.files))
            self.go(self.at + way, playing)

    def toggle(self, force=False):
        if not self.files:
            return
        if not force and self.player.playbackState() == QMediaPlayer.PlayingState:
            return self.player.pause()
        for other in _sounding:
            card = other()
            if card is not None and card is not self:
                card.hush()
        _sounding[:] = [weakref.ref(self)]
        self.player.play()

    def hush(self):
        try:
            self.player.pause()
        except RuntimeError:
            pass

    def state_changed(self, state):
        playing = state == QMediaPlayer.PlayingState
        self.play_key.set("pause" if playing else "play")
        self.spin.start() if playing else self.spin.stop()

    def status_changed(self, status):
        if status != QMediaPlayer.EndOfMedia:
            return
        if self.loop:
            self.player.setPosition(0)
            return self.player.play()
        if self.at + 1 < len(self.files) or self.mix:
            way = random.randrange(1, len(self.files)) if self.mix and len(self.files) > 1 else 1
            self.go(self.at + way, True)

    def turn(self):
        self.disc.turn = (self.disc.turn + 4) % 360
        self.disc.update()

    def moved(self, ms):
        self.wave.share = ms / max(1, self.player.duration())
        self.wave.update()
        self.now.put(kit.mmss(ms / 1000))

    def seek(self, share):
        self.player.setPosition(int(share * self.player.duration()))

    def flip_mix(self):
        self.mix = not self.mix
        self.mix_key.set(on=self.mix)

    def flip_loop(self):
        self.loop = not self.loop
        self.loop_key.set(on=self.loop)

    def mute(self):
        muted = not self.output.isMuted()
        self.output.setMuted(muted)
        self.mute_key.set(on=muted)

    def toggle_list(self):
        self.listed = not self.listed
        self.list_key.set(on=self.listed)
        self.area.setVisible(self.listed)
        if self.listed and self.songs:
            self.area.ensureWidgetVisible(self.songs[self.at])
        self.updateGeometry()

    def hand_over(self):
        if self.files and self.page:
            position = self.player.position()
            self.player.pause()
            self.page.open_in_player(self.files[self.at], position)
