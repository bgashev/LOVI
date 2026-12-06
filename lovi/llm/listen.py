"""Окно «Послушать»: дорожки после разделения песни, по одной играет, остальные ждут."""
import os

from PySide6.QtCore import QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget

from ..widgets import T
from . import lens

NAMES = (("минус", "Минус · музыка без голоса"), ("вокал", "Голос · без музыки"),
         ("голос", "Голос · без музыки"),
         ("voice", "Голос · без музыки"), ("vocal", "Голос · без музыки"))


def caption(path):
    name = os.path.basename(path).lower()
    return next((text for key, text in NAMES if key in name), os.path.basename(path))


def clock(ms):
    seconds = max(0, int(ms / 1000))
    return f"{seconds // 60}:{seconds % 60:02d}"


class Track(QWidget):
    """Одна дорожка: кнопка, название, ползунок, время."""

    def __init__(self, path, owner):
        super().__init__()
        self.path, self.owner = path, owner
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(12)
        self.play = lens.Round("play", "Играть", self.toggle, 40, "glass")
        row.addWidget(self.play)
        column = QVBoxLayout()
        column.setSpacing(4)
        self.name = QLabel(caption(path))
        self.name.setStyleSheet("font-weight: 700;")
        self.bar = QSlider(Qt.Horizontal)
        self.bar.setRange(0, 1000)
        self.bar.sliderMoved.connect(self.seek)
        column.addWidget(self.name)
        column.addWidget(self.bar)
        row.addLayout(column, 1)
        self.time = QLabel("0:00")
        self.time.setObjectName("muted")
        self.time.setFixedWidth(84)
        self.time.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        row.addWidget(self.time)
        self.player = self.output = None

    def ensure(self):
        if self.player is None:
            from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
            self.player, self.output = QMediaPlayer(self), QAudioOutput(self)
            self.player.setAudioOutput(self.output)
            self.player.setSource(QUrl.fromLocalFile(self.path))
            self.player.positionChanged.connect(self.moved)
            self.player.playbackStateChanged.connect(self.shown)
        return self.player

    def toggle(self):
        player = self.ensure()
        if player.playbackState() == player.PlayingState:
            return player.pause()
        self.owner.only(self)
        player.play()

    def stop(self):
        if self.player is not None and self.player.playbackState() == self.player.PlayingState:
            self.player.pause()

    def seek(self, value):
        player = self.ensure()
        if player.duration() > 0:
            player.setPosition(int(player.duration() * value / 1000))

    def moved(self, position):
        total = self.player.duration()
        if total > 0 and not self.bar.isSliderDown():
            self.bar.setValue(int(position * 1000 / total))
        self.time.setText(f"{clock(position)} / {clock(total)}")

    def shown(self, _):
        playing = self.player.playbackState() == self.player.PlayingState
        self.play.icon_name = "pause" if playing else "play"
        self.play.update()


class Listen(QDialog):
    def __init__(self, paths, parent=None):
        super().__init__(parent)
        self.paths = [p for p in paths if os.path.exists(p)]
        self.setWindowTitle("Послушать")
        self.setModal(False)
        self.resize(QSize(560, 100 + 78 * max(1, len(self.paths))))
        self.setStyleSheet(f"QDialog {{ background: {T['bg']}; }} QLabel {{ color: {T['fg']}; }}")
        column = QVBoxLayout(self)
        column.setContentsMargins(24, 20, 24, 18)
        column.setSpacing(16)
        title = QLabel("Разделено: послушай дорожки")
        title.setStyleSheet("font-size: 15px; font-weight: 800;")
        column.addWidget(title)
        self.tracks = [Track(p, self) for p in self.paths]
        for track in self.tracks:
            column.addWidget(track)
        column.addStretch()
        foot = QHBoxLayout()
        foot.addStretch()
        foot.addWidget(lens.Round("folder", "Показать в папке", self.folder, 34, "glass"))
        foot.addWidget(lens.Capsule("Закрыть", self.close, ""))
        column.addLayout(foot)

    def only(self, current):
        for track in self.tracks:
            if track is not current:
                track.stop()

    def folder(self):
        if self.paths:
            QDesktopServices.openUrl(QUrl.fromLocalFile(os.path.dirname(self.paths[0])))

    def closeEvent(self, event):
        for track in self.tracks:
            track.stop()
        super().closeEvent(event)
