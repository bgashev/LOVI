"""Свой вывод видео: настройка картинки, поворот и субтитры из файла.

Пока ничего из этого не нужно, видео идёт обычным (быстрым) путём через QVideoWidget."""
import numpy as np
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainterPath, QPen, QTransform
from PySide6.QtMultimedia import QVideoSink
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..toolparts import painter

NEUTRAL = {"light": 100, "contrast": 100, "color": 100, "turn": 0, "fill": False}
WIDEST = 1280  # шире этого при настройке картинки не считаем: не успеть за кадрами


def adjust(pixels, light, contrast, color):
    """pixels: (h, w, 4) BGRA uint8, правится на месте. Значения в процентах, 100 — как есть."""
    table = np.arange(256, dtype=np.float32) * (light / 100)
    table = np.clip((np.clip(table, 0, 255) - 128) * (contrast / 100) + 128, 0, 255)
    rgb = table.astype(np.uint8)[pixels[..., :3]]
    if color != 100:
        wide = rgb.astype(np.int32)
        grey = (wide[..., 0] * 19 + wide[..., 1] * 183 + wide[..., 2] * 54) >> 8
        wide = grey[..., None] + (((wide - grey[..., None]) * round(color * 2.56)) >> 8)
        rgb = np.clip(wide, 0, 255).astype(np.uint8)
    pixels[..., :3] = rgb


class Canvas(QWidget):
    clicked = Signal()
    double = Signal()
    wheeled = Signal(int)
    asked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.arrived)
        self.look = dict(NEUTRAL)
        self.words, self.size_px = "", 22  # субтитры из файла
        self.image = None
        self.lift = 0.0             # управление на экране: субтитры приподнимаются над ним

    def arrived(self, _):
        self.image = None
        self.update()

    def say(self, words):
        if words != self.words:
            self.words = words
            self.update()

    def change(self, look):
        self.look, self.image = dict(look), None
        self.update()

    def picture(self):
        frame = self.sink.videoFrame()
        image = frame.toImage() if frame.isValid() else QImage()
        if image.isNull():
            return image
        look = self.look
        if look["turn"]:
            image = image.transformed(QTransform().rotate(look["turn"]))
        if (look["light"], look["contrast"], look["color"]) != (100, 100, 100):
            limit = min(WIDEST, max(320, round(self.width() * self.devicePixelRatioF())))
            if image.width() > limit:
                image = image.scaledToWidth(limit, Qt.SmoothTransformation)
            image = image.convertToFormat(QImage.Format_RGB32)
            pixels = np.frombuffer(image.bits(), np.uint8).reshape(
                image.height(), image.bytesPerLine() // 4, 4)
            adjust(pixels, look["light"], look["contrast"], look["color"])
        return image

    def place(self, wide, high):
        """Куда рисовать кадр: целиком внутри окна или с обрезкой во всё окно."""
        fit = max if self.look["fill"] else min
        k = fit(self.width() / wide, self.height() / high)
        return QRectF((self.width() - wide * k) / 2, (self.height() - high * k) / 2,
                      wide * k, high * k)

    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor("#000000"))
        if self.image is None:
            self.image = self.picture()
        if not self.image.isNull():
            p.drawImage(self.place(self.image.width(), self.image.height()), self.image)
        words = self.words or self.sink.subtitleText()
        if words:
            self.write(p, words)

    def write(self, p, words):
        size = max(11, round(self.size_px * max(.5, min(2.4, self.height() / 480))))
        face = font(size)
        face.setPixelSize(size)
        p.setFont(face)
        metrics, lines = p.fontMetrics(), []
        for part in words.split("\n"):
            line = ""
            for word in part.split():
                trial = f"{line} {word}".strip()
                if line and metrics.horizontalAdvance(trial) > self.width() * .86:
                    lines.append(line)
                    trial = word
                line = trial
            lines.append(line)
        y = self.height() - max(18, self.height() * .08, self.lift) - metrics.lineSpacing() * (len(lines) - 1)
        path = QPainterPath()
        for line in lines:
            path.addText((self.width() - metrics.horizontalAdvance(line)) / 2, y, face, line)
            y += metrics.lineSpacing()
        p.setPen(QPen(QColor(0, 0, 0, 200), max(2.5, size / 6), Qt.SolidLine, Qt.RoundCap,
                      Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#FFFFFF"))
        p.drawPath(path)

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
