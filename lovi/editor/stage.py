"""Экран предпросмотра: кадр нужного формата, наложение и безопасные зоны."""
from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import QWidget

from ..parts import font
from ..toolparts import painter
from ..widgets import T
from . import anim
from .model import place

# Доли кадра, которые приложения закрывают своими кнопками и подписями (приблизительно)
SAFE = {"top": .14, "bottom": .20, "left": .06, "right": .15}


class Stage(QWidget):
    clicked = Signal()
    moved = Signal()      # наложение тащат по кадру
    placed = Signal()     # отпустили

    def __init__(self, project, engine):
        super().__init__()
        self.project, self.engine = project, engine
        self.guides, self.selected, self.grab = False, None, None
        self.setMinimumSize(240, 200)
        self.setAccessibleName("Просмотр. Щелчок: играть или пауза")

    def canvas(self):
        wide, high = self.project.size
        k = min((self.width() - 4) / wide, (self.height() - 4) / high)
        return QRectF((self.width() - wide * k) / 2, (self.height() - high * k) / 2,
                      wide * k, high * k), k

    def box(self, clip):
        canvas, k = self.canvas()
        w, h, left, top = place(clip, *self.project.size)
        return QRectF(canvas.x() + left * k, canvas.y() + top * k, w * k, h * k)

    def paintEvent(self, _):
        p = painter(self)
        canvas, _k = self.canvas()
        shape = QPainterPath()
        shape.addRoundedRect(canvas, 14, 14)
        p.setClipPath(shape)
        p.fillRect(canvas, QColor("#000000"))
        t = self.engine.t
        total = self.project.duration()
        if total and t >= total - 1e-6:
            t = total - 1 / 60
        for track in ("main", "over", "text"):
            clip = self.project.at(track, t)
            if not clip:
                continue
            image = self.engine.picture(clip)
            if not image.isNull():
                if clip.rotate:
                    image = image.transformed(QTransform().rotate(clip.rotate))
                if clip.mirror:
                    image = image.mirrored(True, False)
                came, stays = anim.progress(clip, t)
                anim.draw(p, canvas, self.box(clip), image, clip.anim_in, came,
                          clip.anim_out, stays)
            if track != "main" and clip.id == self.selected and not self.engine.playing:
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor(T["ac"]), 2, Qt.DashLine))
                p.drawRect(self.box(clip))
        if not self.project.clips:
            p.setPen(QColor("#9B9388"))
            p.setFont(font(13, False))
            p.drawText(canvas, Qt.AlignCenter, "Здесь будет\nтвой ролик")
        if self.guides:
            self.paint_guides(p, canvas)

    def paint_guides(self, p, c):
        w, h = c.width(), c.height()
        if self.project.fmt != "9:16":  # у остальных форматов: обычное поле 5 % по краям
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(255, 255, 255, 190), 1, Qt.DashLine))
            p.drawRect(c.adjusted(w * .05, h * .05, -w * .05, -h * .05))
            return
        top, bottom = h * SAFE["top"], h * SAFE["bottom"]
        left, right = w * SAFE["left"], w * SAFE["right"]
        shade = QColor(255, 92, 57, 66)
        for rect in (QRectF(c.x(), c.y(), w, top), QRectF(c.x(), c.bottom() - bottom, w, bottom),
                     QRectF(c.x(), c.y() + top, left, h - top - bottom),
                     QRectF(c.right() - right, c.y() + top, right, h - top - bottom)):
            p.fillRect(rect, shade)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 200), 1, Qt.DashLine))
        p.drawRect(c.adjusted(left, top, -right, -bottom))
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(10))
        p.drawText(QRectF(c.x(), c.bottom() - bottom, w, bottom), Qt.AlignCenter, "здесь подпись и кнопки")

    def mousePressEvent(self, event):
        clip = self.project.get(self.selected)
        if clip and clip.track in ("over", "text") and clip.covers(self.engine.t) \
                and self.box(clip).contains(event.position()):
            self.engine.pause()
            self.grab = (event.position(), clip.x, clip.y, False)
        else:
            self.clicked.emit()

    def mouseMoveEvent(self, event):
        clip = self.project.get(self.selected)
        if not self.grab or not clip:
            return
        start, x, y, _ = self.grab
        canvas, _k = self.canvas()
        delta = event.position() - start
        nx = x + delta.x() / canvas.width()
        ny = y + delta.y() / canvas.height()
        clip.x = 0.0 if abs(nx) < .015 else max(-1.0, min(1.0, nx))  # прилипает к середине
        clip.y = 0.0 if abs(ny) < .015 else max(-1.0, min(1.0, ny))
        self.grab = (start, x, y, True)
        self.moved.emit()
        self.update()

    def mouseReleaseEvent(self, _):
        if self.grab and self.grab[3]:
            self.placed.emit()
        self.grab = None
