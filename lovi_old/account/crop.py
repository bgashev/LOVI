"""Кадрирование аватарки: тянуть мышью, колесо или «деления» — ближе, кнопка — поворот."""
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget

from ..editor.controls import Ticks
from ..widgets import T, label, window_shape
from . import face

OUT = 300    # сторона готовой аватарки
VIEW = 300   # сторона кадра на экране
ZOOM = 4.0
PIXELS = 40_000_000  # крупнее не открываем


def load(path) -> QImage:
    """Картинка с учётом поворота из камеры; пустая, если это не картинка или она огромная."""
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > PIXELS:
        return QImage()
    return reader.read()


class Frame(QWidget):
    zoomed = Signal(float)

    def __init__(self, image):
        super().__init__()
        self.image, self.zoom, self.shift, self.grab_at = image, 1.0, QPointF(), None
        self.setFixedSize(VIEW, VIEW)
        self.setCursor(Qt.OpenHandCursor)

    def scale(self):
        return VIEW / min(self.image.width(), self.image.height()) * self.zoom

    def target(self) -> QRectF:
        k = self.scale()
        w, h = self.image.width() * k, self.image.height() * k
        return QRectF((VIEW - w) / 2 + self.shift.x(), (VIEW - h) / 2 + self.shift.y(), w, h)

    def clamp(self):
        k = self.scale()
        mx = max(0.0, (self.image.width() * k - VIEW) / 2)
        my = max(0.0, (self.image.height() * k - VIEW) / 2)
        self.shift = QPointF(max(-mx, min(mx, self.shift.x())), max(-my, min(my, self.shift.y())))
        self.update()

    def set_zoom(self, value):
        value = max(1.0, min(ZOOM, value))
        self.shift *= value / self.zoom
        self.zoom = value
        self.clamp()

    def rotate(self):
        self.image = self.image.transformed(QTransform().rotate(90))
        self.shift = QPointF()
        self.clamp()

    def result(self) -> bytes:
        """JPEG 300×300 того, что в кадре."""
        out = QImage(OUT, OUT, QImage.Format_RGB32)
        out.fill(QColor("#FFFFFF"))
        p = QPainter(out)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.scale(OUT / VIEW, OUT / VIEW)
        p.drawImage(self.target(), self.image)
        p.end()
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        out.save(buffer, "JPEG", 90)
        return bytes(data)

    def mousePressEvent(self, event):
        self.grab_at = event.position() - self.shift
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.grab_at is not None:
            self.shift = event.position() - self.grab_at
            self.clamp()

    def mouseReleaseEvent(self, _):
        self.grab_at = None
        self.setCursor(Qt.OpenHandCursor)

    def wheelEvent(self, event):
        self.set_zoom(self.zoom * 1.0015 ** event.angleDelta().y())
        self.zoomed.emit(self.zoom)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        square = QPainterPath()
        square.addRoundedRect(QRectF(self.rect()), 22, 22)
        p.setClipPath(square)
        p.drawImage(self.target(), self.image)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        shade.addEllipse(QRectF(self.rect()).adjusted(4, 4, -4, -4))
        p.fillPath(shade, QColor(20, 16, 14, 140))
        p.setPen(QPen(QColor("#FFFFFF"), 1.5))
        p.drawEllipse(QRectF(self.rect()).adjusted(4, 4, -4, -4))


class CropVeil(QWidget):
    done = Signal(bytes)  # пусто — передумали

    def __init__(self, parent, image):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setStyleSheet(face.sheet())
        self.card = QWidget(self)
        self.card.setFixedSize(VIEW + 48, 478)
        box = QVBoxLayout(self.card)
        box.setContentsMargins(24, 18, 24, 18)
        box.setSpacing(10)
        box.addWidget(label("Кадрируй", "title"))
        self.frame = Frame(image)
        box.addWidget(self.frame)
        self.zoom = Ticks("Приблизить", 1.0, ZOOM, 1.0, 1.0, lambda v: f"{v:.1f}×")
        self.zoom.changed.connect(self.frame.set_zoom)
        self.frame.zoomed.connect(self.zoom.set)
        box.addWidget(self.zoom)
        row = QHBoxLayout()
        row.addWidget(face.link("Повернуть", self.frame.rotate))
        row.addStretch()
        row.addWidget(face.link("Отмена", lambda: self.finish(b"")))
        row.addWidget(face.ink("Готово", lambda: self.finish(self.frame.result())))
        box.addLayout(row)
        self.setGeometry(parent.rect())
        self.show()
        self.raise_()
        self.setFocus()

    def finish(self, data):
        self.hide()
        self.done.emit(data)
        self.deleteLater()

    def resizeEvent(self, _):
        self.card.move((self.width() - self.card.width()) // 2,
                       max(0, (self.height() - self.card.height()) // 2))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillPath(window_shape(self.rect()), QColor(20, 16, 14, 150))
        p.setPen(QPen(QColor(T["line"]), 1))
        p.setBrush(QColor(T["bg"]))
        p.drawRoundedRect(QRectF(self.card.geometry()), 26, 26)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.finish(b"")
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            self.finish(self.frame.result())

    def mousePressEvent(self, event):
        event.accept()
