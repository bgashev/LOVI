"""LOVI Photo: листать папку, приближать, крутить, и сразу отдать снимок инструментам LOVI."""
import math
import os
import threading
import time

from PySide6.QtCore import QFile, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QKeySequence, QMovie, QPainter, QShortcut
from PySide6.QtWidgets import QApplication, QWidget

from ..parts import font
from ..widgets import T
from .base import ViewerWindow
from . import sheet

SOFT_LIMIT = 8192  # длиннее этой стороны на экране не нужно: бережём память


def read(path):
    """Картинка с диска с учётом поворота из камеры. (QImage, (ширина, высота) оригинала)."""
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    reader.setAllocationLimit(1024)
    image = reader.read()
    if not image.isNull():
        return image, (image.width(), image.height())
    from PIL import Image, ImageOps  # HEIC, AVIF и всё, чего не умеет Qt
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except ImportError:
        pass
    with Image.open(path) as picture:
        picture = ImageOps.exif_transpose(picture)
        size = picture.size
        picture.thumbnail((SOFT_LIMIT, SOFT_LIMIT))
        picture = picture.convert("RGBA")
        data = picture.tobytes()
    return QImage(data, picture.width, picture.height, picture.width * 4,
                  QImage.Format_RGBA8888).copy(), size


class Canvas(QWidget):
    changed = Signal()
    double = Signal()
    swipe = Signal(int)

    def __init__(self):
        super().__init__()
        self.image, self.turns = QImage(), 0
        self.zoom, self.center = None, QPointF()  # zoom None: вписать в окно
        self.grab, self.note = None, ""
        self.move_ = None        # идущая плавная смена масштаба
        self.clock = QTimer(self)
        self.clock.setInterval(8)   # 120 кадров в секунду: на 60 Гц просто не пропускаем ни одного
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.glide)
        self.setMouseTracking(True)

    def set(self, image, keep=False):
        self.stop_glide()
        self.image = image
        if not keep:
            self.turns, self.zoom, self.center = 0, None, QPointF()
        self.update()
        self.changed.emit()

    def shown_size(self):
        w, h = self.image.width(), self.image.height()
        return (h, w) if self.turns % 2 else (w, h)

    def fit_zoom(self):
        w, h = self.shown_size()
        if not w or not h:
            return 1.0
        # маленькие картинки не раздуваем: по умолчанию не больше их размера
        return min(1.0, (self.width() - 16) / w, (self.height() - 16) / h)

    def scale(self):
        return self.zoom or self.fit_zoom()

    def goal(self):
        """Масштаб, к которому идёт сейчас (или текущий, если стоим): колесо складывается."""
        return self.move_["to"] if self.move_ else self.scale()

    def zoom_by(self, factor, at=None):
        self.set_zoom(self.goal() * factor, at)

    def set_zoom(self, value, at=None, animate=True):
        if self.image.isNull():
            return
        start = self.scale()
        end = max(min(self.fit_zoom(), .05), min(32.0, value))
        at = at if at is not None else QPointF(self.width() / 2, self.height() / 2)
        if not animate or abs(math.log(end / start)) < 1e-4:
            self.stop_glide()
            self.apply(start, end, at, self.center, 1.0)
            return
        self.begin(start, end, at, self.center)

    def apply(self, start, end, at, center, share):
        """Кадр: масштаб растёт по степени, а точка под курсором стоит на месте."""
        now = start * (end / start) ** share
        half = QPointF(self.width() / 2, self.height() / 2)
        middle = half + center
        self.center = at - (at - middle) * (now / start) - half
        self.zoom = now
        self.clamp()
        self.update()
        self.changed.emit()

    def begin(self, start, end, at, center, fit=False):
        self.move_ = {"from": start, "to": end, "at": at, "center": QPointF(center), "fit": fit,
                      "t0": time.monotonic(), "span": .2}
        self.zoom = start
        self.clock.start()

    def glide(self):
        m = self.move_
        if not m:
            return self.clock.stop()
        share = min(1.0, (time.monotonic() - m["t0"]) / m["span"])
        eased = 1 - (1 - share) ** 3   # быстро стартует и мягко садится
        if m["fit"]:   # возврат «вписать»: центр уезжает в ноль вместе с масштабом
            self.zoom = m["from"] * (m["to"] / m["from"]) ** eased
            self.center = m["center"] * (1 - eased)
            self.clamp()
            self.update()
            self.changed.emit()
        else:
            self.apply(m["from"], m["to"], m["at"], m["center"], eased)
        if share >= 1.0:
            self.stop_glide()
            if m["fit"]:
                self.zoom, self.center = None, QPointF()
                self.update()
                self.changed.emit()

    def stop_glide(self):
        self.move_ = None
        self.clock.stop()

    def fit(self, animate=True):
        start, end = self.scale(), self.fit_zoom()
        if animate and not self.image.isNull() and abs(math.log(end / start)) > 1e-3 \
                or (animate and self.center.manhattanLength() > 1):
            return self.begin(start, end, QPointF(), self.center, fit=True)
        self.stop_glide()
        self.zoom, self.center = None, QPointF()
        self.update()
        self.changed.emit()

    def clamp(self):
        w, h = self.shown_size()
        limit_x = max(0.0, (w * self.scale() - self.width()) / 2)
        limit_y = max(0.0, (h * self.scale() - self.height()) / 2)
        self.center = QPointF(max(-limit_x, min(limit_x, self.center.x())),
                              max(-limit_y, min(limit_y, self.center.y())))

    def turn(self, by):
        self.turns = (self.turns + by) % 4
        self.fit(animate=False)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.zoom_by(1.0016 ** delta, event.position())

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.stop_glide()   # схватили картинку: масштаб замирает там, где он сейчас
            self.grab = (event.position(), QPointF(self.center))
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.grab:
            self.center = self.grab[1] + event.position() - self.grab[0]
            self.clamp()
            self.update()

    def mouseReleaseEvent(self, event):
        if self.grab and self.zoom is None:  # вписанную картинку «смахивают» к соседней
            moved = event.position().x() - self.grab[0].x()
            if abs(moved) > 90:
                self.swipe.emit(-1 if moved > 0 else 1)
        self.grab = None
        self.unsetCursor()

    def mouseDoubleClickEvent(self, event):
        if self.zoom is None:
            self.set_zoom(max(1.0, self.fit_zoom() * 2.5), event.position())
        else:
            self.fit()

    def resizeEvent(self, _):
        self.clamp()
        self.changed.emit()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        if self.image.isNull():
            if self.note.startswith("Брось сюда"):
                from ..toolparts import paint_field
                title, _, line = self.note.partition(" или ")
                paint_field(p, self, "cut:image", title, "или " + line)
                return
            p.setPen(QColor(T["mu"]))
            p.setFont(font(14, False))
            p.drawText(self.rect(), Qt.AlignCenter, self.note)
            return
        scale = self.scale()
        p.setRenderHint(QPainter.SmoothPixmapTransform, scale < 4)
        p.translate(QPointF(self.width() / 2, self.height() / 2) + self.center)
        p.rotate(self.turns * 90)
        p.scale(scale, scale)
        area = QRectF(-self.image.width() / 2, -self.image.height() / 2,
                      self.image.width(), self.image.height())
        if self.image.hasAlphaChannel():  # шахматка под прозрачным
            cell = 12 / scale
            p.save()
            p.setClipRect(area)
            p.fillRect(area, QColor("#FFFFFF"))
            y, row = area.top(), 0
            while y < area.bottom() and cell * 400 > area.height():
                x = area.left() + (row % 2) * cell
                while x < area.right():
                    p.fillRect(QRectF(x, y, cell, cell), QColor("#E4E0DA"))
                    x += cell * 2
                y, row = y + cell, row + 1
            p.restore()
        p.drawImage(area, self.image)


class Viewer(ViewerWindow):
    kind = "photo"
    ready = Signal(str, object, object, str)

    def __init__(self, host=None):
        super().__init__(host)
        self.canvas = Canvas()
        self.canvas.note = "Брось сюда фото или нажми «Открыть»"
        self.root.addWidget(self.canvas, 1)
        self.bar_info = ""
        self.size_real, self.movie = (0, 0), None
        self.action("prev", "Предыдущее", "←", lambda: self.step(-1))
        self.action("next", "Следующее", "→", lambda: self.step(1))
        self.action("zoom_out", "Дальше", "−", lambda: self.canvas.zoom_by(1 / 1.25))
        self.action("zoom_in", "Ближе", "+", lambda: self.canvas.zoom_by(1.25))
        self.action("fit", "Вписать", "0", self.canvas.fit)
        self.action("turn", "Повернуть", "R", lambda: self.canvas.turn(1))
        self.action("play", "Слайд-шоу", "S", self.slideshow)
        self.action("delete", "В корзину", "Del", self.trash)
        self.canvas.swipe.connect(self.step)
        self.canvas.changed.connect(self.update_info)
        self.ready.connect(self.show_picture)
        self.slides = QTimer(self)
        self.slides.setInterval(3500)
        self.slides.timeout.connect(lambda: self.step(1))
        from ..widgets import label
        self.info = label("", "muted")
        self.info.setAlignment(Qt.AlignCenter)
        self.info.setFixedHeight(26)
        self.root.addWidget(self.info)
        for keys, slot in (("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1)),
                           ("Space", lambda: self.step(1)), ("+", lambda: self.canvas.zoom_by(1.25)),
                           ("=", lambda: self.canvas.zoom_by(1.25)),
                           ("-", lambda: self.canvas.zoom_by(1 / 1.25)),
                           ("0", self.canvas.fit), ("1", lambda: self.canvas.set_zoom(1.0)),
                           ("R", lambda: self.canvas.turn(1)), ("Shift+R", lambda: self.canvas.turn(-1)),
                           ("F", self.toggle_full), ("S", self.slideshow), ("Delete", self.trash),
                           (QKeySequence.Copy, self.copy)):
            QShortcut(QKeySequence(keys), self, activated=slot)

    def load(self, path):
        self.opened(path)
        self.stop_movie()
        self.canvas.note = "Открываю…"
        if os.path.splitext(path)[1].lower() in (".gif", ".webp"):
            movie = QMovie(path)
            if movie.isValid() and movie.frameCount() != 1:
                self.movie = movie
                movie.frameChanged.connect(
                    lambda _: self.canvas.set(movie.currentImage(), keep=True))
                self.canvas.set(QImage())
                movie.start()
                first = movie.currentImage()
                self.size_real = (first.width(), first.height())
                self.update_info()
                return

        def work():
            try:
                image, size = read(path)
                error = "" if not image.isNull() else "не открывается"
            except Exception:
                image, size, error = QImage(), (0, 0), "не открывается"
            try:
                self.ready.emit(path, image, size, error)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def show_picture(self, path, image, size, error):
        if path != self.path:
            return  # уже листнули дальше
        self.canvas.note = "Этот файл не открывается" if error else ""
        self.size_real = size
        self.canvas.set(image)

    def stop_movie(self):
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def update_info(self):
        if not self.path or self.canvas.image.isNull():
            return self.info.setText("")
        files = self.siblings()
        try:
            weight = os.path.getsize(self.path)
        except OSError:
            weight = 0
        heavy = f"{weight / 1048576:.1f} МБ" if weight >= 1048576 else f"{weight // 1024} КБ"
        where = f"{files.index(self.path) + 1} из {len(files)} · " if self.path in files else ""
        self.info.setText(f"{where}{self.size_real[0]} × {self.size_real[1]} · {heavy} · "
                          f"{round(self.canvas.scale() * 100)}%")

    def slideshow(self):
        if self.slides.isActive():
            self.slides.stop()
            self.say("Слайд-шоу остановлено")
        else:
            self.slides.start()
            self.say("Слайд-шоу · S — стоп")

    def copy(self):
        if not self.canvas.image.isNull():
            QApplication.clipboard().setImage(self.canvas.image)
            self.say("Картинка в буфере обмена")

    def trash(self):
        if not self.path:
            return
        if not sheet.confirm(self, "В корзину", f"Убрать «{os.path.basename(self.path)}» "
                             "в корзину?", "В корзину"):
            return
        files, gone = self.siblings(), self.path
        self.stop_movie()
        if not QFile.moveToTrash(gone):
            return self.say("Не получилось убрать в корзину")
        rest = [f for f in files if f != gone]
        if rest:
            self.load(rest[min(files.index(gone), len(rest) - 1)])
        else:
            self.path = None
            self.canvas.note = "В этой папке фото больше нет"
            self.canvas.set(QImage())

    def full_changed(self, full):
        super().full_changed(full)
        self.info.setVisible(not full)

    def lovi_entries(self):
        return [self.tool_entry("Править в LOVI Photo", "photo"), self.tool_entry("Удалить фон", "cutout"),
                self.tool_entry("Увеличить изображение", "upscale"),
                self.tool_entry("Растр в вектор", "vector"), None,
                ("Скопировать картинку", self.copy), self.tool_entry("Конвертировать", "convert"),
                self.tool_entry("Сжать", "compress")]

    def shutdown(self):
        self.slides.stop()
        self.stop_movie()
