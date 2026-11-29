"""Экран в обрезке видео: смотреть выбранный кусок прямо в программе."""
from PySide6.QtCore import QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QImage, QPainterPath
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoSink
from PySide6.QtWidgets import QWidget

from .parts import font
from .toolparts import painter
from .widgets import T


class Screen(QWidget):
    at = Signal(float)      # где сейчас играет, секунды
    state = Signal(bool)    # играет или стоит
    broken = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.image, self.span = QImage(), (0.0, 0.0)
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.sink = QVideoSink(self)
        self.player.setAudioOutput(self.audio)
        self.player.setVideoSink(self.sink)
        self.sink.videoFrameChanged.connect(self.frame)
        self.player.positionChanged.connect(self.moved)
        self.player.mediaStatusChanged.connect(self.status_changed)
        self.player.errorOccurred.connect(lambda *_: self.broken.emit())
        self.player.playbackStateChanged.connect(lambda _: (self.state.emit(self.playing()),
                                                            self.update()))
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Просмотр видео. Нажми: пауза или дальше")
        self.hide()

    def open(self, path, a, b):
        self.span = (a, b)
        url = QUrl.fromLocalFile(path)
        if self.player.source() != url:
            self.image = QImage()
            self.player.setSource(url)
        self.show()
        self.raise_()
        self.player.setPosition(int(a * 1000))
        self.player.play()

    def close_video(self):
        """Отпускаем файл: на Windows открытый ролик нельзя ни удалить, ни переименовать."""
        self.player.stop()
        self.player.setSource(QUrl())
        self.image = QImage()
        self.hide()

    def playing(self):
        return self.player.playbackState() == QMediaPlayer.PlayingState

    def toggle(self):
        if self.playing():
            self.player.pause()
            return
        a, b = self.span
        if not a <= self.player.position() / 1000 < b - .05:
            self.player.setPosition(int(a * 1000))
        self.player.play()

    def cue(self, a, b, second):
        """Двигают ручку: ставим паузу и показываем это место."""
        self.span = (a, b)
        self.player.pause()
        self.player.setPosition(int(second * 1000))

    def frame(self, frame):
        image = frame.toImage()
        if not image.isNull():
            self.image = image
            self.update()

    def moved(self, ms):
        second = ms / 1000
        if self.playing() and second >= self.span[1]:  # кусок кончился: по кругу
            self.player.setPosition(int(self.span[0] * 1000))
            return
        self.at.emit(second)

    def status_changed(self, status):
        if status == QMediaPlayer.EndOfMedia:
            self.player.setPosition(int(self.span[0] * 1000))
            self.player.play()

    def mousePressEvent(self, _):
        self.toggle()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect())
        shape = QPainterPath()
        shape.addRoundedRect(box, 18, 18)
        p.setClipPath(shape)
        p.fillRect(box, QColor("#000000"))
        if not self.image.isNull():
            size = self.image.size().scaled(self.size(), Qt.KeepAspectRatio)
            place = QRectF((self.width() - size.width()) / 2,
                           (self.height() - size.height()) / 2, size.width(), size.height())
            p.drawImage(place, self.image)
        else:
            p.setPen(QColor("#ffffff"))
            p.setFont(font(13, False))
            p.drawText(box, Qt.AlignCenter, "Открываю…")
        if not self.playing() and not self.image.isNull():
            middle = box.center()
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(middle, 30, 30)
            p.setBrush(QColor(T["on"]))
            p.drawPolygon([middle + QPointF(-8, -12), middle + QPointF(14, 0),
                           middle + QPointF(-8, 12)])
