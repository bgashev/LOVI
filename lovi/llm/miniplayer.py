"""Плеер прямо в разговоре: видео и звук играют под плашкой, без отдельного окна."""
import os

from PySide6.QtCore import QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..showcase import glass_lens
from ..voiceparts import cool
from ..widgets import T

from . import lens
from .listen import clock

VIDEO = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".wmv", ".mpg", ".mpeg", ".flv", ".ts")
AUDIO = (".mp3", ".wav", ".flac", ".aac", ".m4a", ".ogg", ".opus", ".wma", ".aif", ".aiff")


def kind(path):
    ext = os.path.splitext(path)[1].lower()
    return "video" if ext in VIDEO else "audio" if ext in AUDIO else ""


def verb(path):
    return "Смотреть" if kind(path) == "video" else "Слушать"


class SeekBar(QWidget):
    """Дорожка перемотки «Стекло»: прохладная канавка, заливка цвета программы и матовая линза."""
    sliderMoved = Signal(int)

    def __init__(self):
        super().__init__()
        self.share, self.down = 0.0, False
        self.setFixedHeight(26)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Перемотка")

    def isSliderDown(self):
        return self.down

    def setValue(self, value):
        share = max(0.0, min(1.0, value / 1000))
        if abs(share - self.share) > .0005:
            self.share = share
            self.update()

    def value(self):
        return int(self.share * 1000)

    def knob(self):
        wide = 26
        return QRectF(2 + self.share * (self.width() - wide - 4), 3, wide, self.height() - 6)

    def pick(self, x):
        wide = 26
        self.share = max(0.0, min(1.0, (x - 2 - wide / 2) / max(1, self.width() - wide - 4)))
        self.update()
        self.sliderMoved.emit(self.value())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.down = True
            self.pick(event.position().x())

    def mouseMoveEvent(self, event):
        if self.down:
            self.pick(event.position().x())

    def mouseReleaseEvent(self, _):
        self.down = False

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        groove = QRectF(0, 0, self.width(), self.height())
        p.setBrush(cool())
        p.drawRoundedRect(groove, groove.height() / 2, groove.height() / 2)
        knob = self.knob()
        tone = QColor(T["ac"])
        tone.setAlpha(60)
        p.setBrush(tone)
        p.drawRoundedRect(QRectF(2, 2, knob.right() - 2, self.height() - 4), (self.height() - 4) / 2,
                          (self.height() - 4) / 2)
        glass_lens(p, knob, knob.height() / 2)


class MiniPlayer(QWidget):
    current = None   # играет не больше одного: новый ставит прежний на паузу

    def __init__(self, path, in_player=None, wide=420):
        super().__init__()
        self.path, self.in_player = path, in_player
        self.setFixedWidth(wide)
        from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 2, 0, 0)
        column.setSpacing(8)
        self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
        self.player.setAudioOutput(self.output)
        self.video = None
        if kind(path) == "video":
            from PySide6.QtMultimediaWidgets import QVideoWidget
            self.video = QVideoWidget()
            self.video.setFixedSize(wide, int(wide * 9 / 16))
            self.video.setStyleSheet("background: #000;")
            self.player.setVideoOutput(self.video)
            self.video.mousePressEvent = lambda _e: self.toggle()
            column.addWidget(self.video)
        self.player.setSource(QUrl.fromLocalFile(path))
        row = QHBoxLayout()
        row.setSpacing(10)
        self.play = lens.Round("play", verb(path), self.toggle, 36, "glass")
        row.addWidget(self.play)
        self.bar = SeekBar()
        self.bar.sliderMoved.connect(self.seek)
        row.addWidget(self.bar, 1)
        self.time = QLabel("0:00")
        self.time.setObjectName("muted")
        self.time.setMinimumWidth(78)
        self.time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.time)
        if in_player:
            row.addWidget(lens.Round("open", "Открыть в LOVI Плеер", self.hand_over, 30, "glass"))
        column.addLayout(row)
        self.player.positionChanged.connect(self.moved)
        self.player.durationChanged.connect(lambda _: self.moved(self.player.position()))
        self.player.playbackStateChanged.connect(self.shown)

    def toggle(self):
        if self.player.isPlaying():
            return self.player.pause()
        other = MiniPlayer.current
        if other is not None and other is not self:
            try:
                other.player.pause()
            except RuntimeError:   # тот плеер уже удалён вместе с сообщением
                pass
        MiniPlayer.current = self
        self.player.play()

    def hand_over(self):
        self.player.pause()
        self.in_player(self.path, self.player.position())

    def seek(self, value):
        if self.player.duration() > 0:
            self.player.setPosition(int(self.player.duration() * value / 1000))

    def moved(self, position):
        total = self.player.duration()
        if total > 0 and not self.bar.isSliderDown():
            self.bar.setValue(int(position * 1000 / total))
        self.time.setText(f"{clock(position)} / {clock(total)}")

    def shown(self, _):
        self.play.icon_name = "pause" if self.player.isPlaying() else "play"
        self.play.update()

    def hideEvent(self, event):
        if not event.spontaneous() and self.player.isPlaying():
            self.player.pause()
        super().hideEvent(event)
