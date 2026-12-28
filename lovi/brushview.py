"""Холст кисти: результат на фоне, бледный «призрак» стёртого, зум колесом и кружок кисти."""
from .lazynp import np as numpy
from PIL import Image, ImageOps
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from . import brush, toolwork
from .toolparts import painter
from .widgets import T


class Canvas(QWidget):
    RADIUS = 18  # скругление окна с фото
    edited = Signal()
    clicked = Signal(float, float)  # ИИ-кисть: точка на картинке

    def __init__(self, parent):
        super().__init__(parent)
        self.edits = None
        self.mode, self.erase = "plain", True
        self.size_, self.soft, self.grip = 30, 3, 5
        self.zoom, self.center = 1.0, QPointF()
        self.stroke, self.pan, self.cursor_at, self.busy = None, None, None, False
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.CrossCursor)
        self.setAccessibleName("Холст кисти")

    # --- что на холсте ---
    def load(self, image, mask, edits, look):
        """image: RGBA размера правок; mask: сырая маска нейросети; look: настройки вида."""
        self.edits = edits
        alpha = toolwork.refine(mask, look["edge"], look["soft"]).resize(image.size, Image.LANCZOS)
        self.base = numpy.asarray(alpha).copy()
        self.own = numpy.asarray(image.getchannel("A")).copy()
        self.photo = numpy.asarray(image.convert("RGB")).copy()
        shown = image
        if look["clean"]:
            shown = toolwork.clean_edge(image, edits.apply(alpha))
        self.pixels = numpy.asarray(shown.convert("RGBA")).copy()
        height, width = self.base.shape
        self.picture = QImage(self.pixels.data, width, height, width * 4, QImage.Format_RGBA8888)
        self.ghost = QImage(self.photo.data, width, height, width * 3, QImage.Format_RGB888)
        back = look["back"]
        self.back_color, self.back_picture = None, None
        if back.startswith("image:"):
            scene, _ = toolwork.load_picture(back[6:], 2048)
            fitted = ImageOps.fit(scene, image.size, Image.LANCZOS).convert("RGBA")
            self.back_picture = QPixmap.fromImage(QImage(
                fitted.tobytes(), width, height, width * 4, QImage.Format_RGBA8888).copy())
        elif back != "clear":
            self.back_color = QColor(back)
        self.zoom, self.center = 1.0, QPointF(width / 2, height / 2)
        self.stroke = self.pan = None
        self.refresh((0, 0, width, height))

    def unload(self):
        self.finish()
        self.edits = None

    def refresh(self, box):
        """Пересчитывает прозрачность в прямоугольнике после правки."""
        x0, y0, x1, y1 = box
        part = numpy.s_[y0:y1, x0:x1]
        alpha = numpy.maximum(self.base[part], self.edits.add[part])
        alpha = numpy.minimum(alpha, 255 - self.edits.cut[part])
        self.pixels[y0:y1, x0:x1, 3] = numpy.minimum(alpha, self.own[part])
        if self.edits.add[part].any():  # возвращённое показываем своим цветом
            back = self.edits.add[part] > 0
            self.pixels[y0:y1, x0:x1, :3][back] = self.photo[part][back]
        self.update()

    def radius(self):
        """Радиус кисти в точках картинки: 1…100 → до восьмой части длинной стороны."""
        return max(max(self.base.shape) * (self.size_ / 100) ** 1.5 / 8, 2)

    # --- где что лежит ---
    def scale(self):
        height, width = self.base.shape
        return min(self.width() / width, self.height() / height) * self.zoom

    def place(self):
        height, width = self.base.shape
        k = self.scale()
        x = self.width() / 2 - self.center.x() * k
        y = self.height() / 2 - self.center.y() * k
        return QRectF(x, y, width * k, height * k)

    def to_image(self, point):
        area, k = self.place(), self.scale()
        return QPointF((point.x() - area.x()) / k, (point.y() - area.y()) / k)

    def keep_inside(self):
        height, width = self.base.shape
        k = self.scale()
        for axis, full, view in (("x", width, self.width()), ("y", height, self.height())):
            half = view / 2 / k
            value = getattr(self.center, axis)()
            value = full / 2 if full <= 2 * half else min(max(value, half), full - half)
            getattr(self.center, "set" + axis.upper())(value)

    def zoom_at(self, factor, point):
        before = self.to_image(point)
        self.zoom = min(max(self.zoom * factor, 1.0), 10.0)
        after = self.to_image(point)
        self.center += before - after
        self.keep_inside()
        self.update()

    # --- мышь и клавиши ---
    def mousePressEvent(self, event):
        if self.edits is None:
            return
        point = event.position()
        if event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.pan = point
            self.setCursor(Qt.ClosedHandCursor)
            return
        if event.button() != Qt.LeftButton or (self.busy and self.mode == "ai"):
            return
        spot = self.to_image(point)
        height, width = self.base.shape
        if self.mode == "ai":
            if 0 <= spot.x() < width and 0 <= spot.y() < height:
                self.clicked.emit(spot.x(), spot.y())
            return
        self.stroke = brush.Stroke(self.edits, self.photo, self.erase, self.radius(), self.soft,
                                   self.mode == "smart", self.grip)
        self.draw(spot)

    def draw(self, spot):
        box = self.stroke.to(spot.x(), spot.y())
        if box:
            self.refresh(box)

    def mouseMoveEvent(self, event):
        if self.edits is None:
            return
        point = event.position()
        self.cursor_at = point
        if self.pan is not None:
            self.center -= (point - self.pan) / self.scale()
            self.pan = point
            self.keep_inside()
        elif self.stroke:
            self.draw(self.to_image(point))
        self.update()

    def mouseReleaseEvent(self, event):
        if self.pan is not None and event.button() in (Qt.RightButton, Qt.MiddleButton):
            self.pan = None
            self.setCursor(Qt.CrossCursor)
        elif event.button() == Qt.LeftButton:
            self.finish()

    def finish(self):
        if self.stroke:
            self.stroke.finish()
            self.stroke = None
            self.edited.emit()

    def leaveEvent(self, _):
        self.cursor_at = None
        self.update()

    def wheelEvent(self, event):
        if self.edits is None or self.stroke:
            return
        delta = event.angleDelta().y() or event.pixelDelta().y()
        self.zoom_at(1.0015 ** delta, event.position())

    def undo(self):
        if self.edits is None or self.stroke:
            return
        box = self.edits.undo()
        if box:
            self.refresh(box)
            self.edited.emit()

    def clear(self):
        if self.edits is None or self.stroke or self.edits.empty():
            return
        self.edits.clear()
        height, width = self.base.shape
        self.refresh((0, 0, width, height))
        self.edited.emit()

    # --- рисунок ---
    def paintEvent(self, _):
        if self.edits is None:
            return
        p = painter(self)
        area = self.place()
        window = QPainterPath()
        window.addRoundedRect(area.intersected(QRectF(self.rect())), self.RADIUS, self.RADIUS)
        p.setClipPath(window)
        if self.back_picture is not None:
            p.drawPixmap(area, self.back_picture, QRectF(self.back_picture.rect()))
        elif self.back_color is not None:
            p.fillRect(area, self.back_color)
        else:
            seen = area.intersected(QRectF(self.rect()))
            p.fillRect(seen, QColor("#FFFFFF"))
            step = 12
            for row in range(int(seen.height() // step) + 1):
                for column in range(row % 2, int(seen.width() // step) + 1, 2):
                    p.fillRect(QRectF(seen.left() + column * step, seen.top() + row * step,
                                      step, step), QColor("#D9D6D2"))
        p.setOpacity(.22)  # призрак: видно, что можно вернуть
        p.drawImage(area, self.ghost)
        p.setOpacity(1)
        p.drawImage(area, self.picture)
        if self.cursor_at is not None and self.pan is None:
            size = 9 if self.mode == "ai" else self.radius() * self.scale()
            p.setBrush(Qt.NoBrush)
            for color, width in ((QColor(0, 0, 0, 150), 3.5),
                                 (QColor(T["ac"]) if self.erase else QColor("#34D399"), 1.8)):
                p.setPen(QPen(color, width))
                p.drawEllipse(self.cursor_at, size, size)
            p.setPen(QPen(QColor("#FFFFFF"), 1.6, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(self.cursor_at - QPointF(4, 0), self.cursor_at + QPointF(4, 0))
            if not self.erase:
                p.drawLine(self.cursor_at - QPointF(0, 4), self.cursor_at + QPointF(0, 4))
