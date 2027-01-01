"""Фото: почти пустое окно. Снимок едет за рукой и летит по инерции, соседние уже загружены,
управление — одна всплывающая капсула с лентой миниатюр."""
import math
import os
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QFile, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QKeySequence, QMovie, QPainter, QPainterPath, QShortcut
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from .. import pace
from .. import wallpaper
from ..menusigns import dress
from ..parts import font
from ..toolparts import painter
from ..widgets import T, reduced_motion, round_menu
from . import sheet
from .base import TOP, ViewerWindow
from .capsule import Capsule, Dot, Gap, Quiet, Word
from .. import journal

SOFT_LIMIT = 8192  # длиннее этой стороны на экране не нужно: бережём память
KEEP = 5           # столько снимков держим готовыми
BIG = 48_000_000   # соседей крупнее этого заранее не грузим
ROOM = 700_000_000 # столько памяти можно занять готовыми снимками
GAP = 44           # просвет между соседними снимками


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


def halves(image):
    """Уменьшенные вдвое, вчетверо… копии: мелкий вид резче, а кадр рисуется быстрее."""
    if image.isNull():
        return []
    image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied if image.hasAlphaChannel()
                                  else QImage.Format_RGB32)
    out = [image]
    while max(out[-1].width(), out[-1].height()) > 900 and min(out[-1].width(), out[-1].height()) > 2:
        last = out[-1]
        out.append(last.scaled(max(1, last.width() // 2), max(1, last.height() // 2),
                               Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
    return out


class Shot:
    """Готовый к показу снимок."""

    def __init__(self, image, size):
        self.levels, self.size = halves(image), size
        self.image = self.levels[0] if self.levels else image
        self.weight = sum(level.sizeInBytes() for level in self.levels)

    def level(self, scale):
        best = self.image
        for one in self.levels[1:]:
            if one.width() < self.image.width() * scale:
                break
            best = one
        return best


class Canvas(QWidget):
    changed = Signal()
    swipe = Signal(int)
    zoomed = Signal()
    asked = Signal()        # правая кнопка: меню
    opened = Signal()       # щелчок по пустому полю

    def __init__(self):
        super().__init__()
        self.image, self.turns = QImage(), 0
        self.shot, self.near = None, {}          # near: {-1: Shot, 1: Shot} — соседи
        self.zoom, self.center = None, QPointF()  # zoom None: вписать в окно
        self.grab, self.note = None, ""
        self.move_ = None        # идущая плавная смена масштаба
        self.slide, self.pace, self.goal_ = 0.0, 0.0, None   # лента: сдвиг, скорость, куда едет
        self.fly = QPointF()     # инерция приближённого снимка, точек в секунду
        self.birth = 0.0         # когда появился снимок: первые мгновения он проступает
        self.stamp = 0.0
        self.clock = QTimer(self)
        self.clock.setInterval(8)   # 120 кадров в секунду: на 60 Гц просто не пропускаем ни одного
        self.clock.setTimerType(Qt.PreciseTimer)
        self.clock.timeout.connect(self.glide)
        self.setMouseTracking(True)
        self.setAccessibleName("Снимок")

    def set(self, image, keep=False, shot=None, bloom=False):
        self.stop_glide()
        self.image, self.shot = image, shot
        if not keep:
            self.turns, self.zoom, self.center = 0, None, QPointF()
            self.slide, self.pace, self.goal_ = 0.0, 0.0, None
            if bloom and not reduced_motion():
                self.birth = time.monotonic()
                self.run()
        self.update()
        self.changed.emit()

    def run(self):
        if not self.clock.isActive():
            self.stamp = time.monotonic()
            self.clock.start()

    # --- размеры ---------------------------------------------------------------------
    def shown_size(self):
        w, h = self.image.width(), self.image.height()
        return (h, w) if self.turns % 2 else (w, h)

    def fit_of(self, w, h):
        if not w or not h:
            return 1.0
        # маленькие картинки не раздуваем: по умолчанию не больше их размера
        return min(1.0, self.width() / w, self.height() / h)

    def fit_zoom(self):
        return self.fit_of(*self.shown_size())

    def scale(self):
        return self.zoom or self.fit_zoom()

    def goal(self):
        """Масштаб, к которому идёт сейчас (или текущий, если стоим): колесо складывается."""
        return self.move_["to"] if self.move_ else self.scale()

    def zoom_by(self, factor, at=None):
        self.set_zoom(self.goal() * factor, at)

    def set_zoom(self, value, at=None, animate=True):
        if self.image.isNull() or self.slide:
            return
        start, fit = self.scale(), self.fit_zoom()
        if value <= fit * 1.02 and self.image.width() * fit > 60:     # отдалили до упора — снова вписан
            self.fit()
            return self.zoomed.emit()
        end = max(min(fit, .05), min(32.0, value))
        at = at if at is not None else QPointF(self.width() / 2, self.height() / 2)
        self.fly = QPointF()
        if not animate or abs(math.log(end / start)) < 1e-4:
            self.stop_glide()
            self.apply(start, end, at, self.center, 1.0)
        else:
            self.begin(start, end, at, self.center)
        self.zoomed.emit()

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
        self.run()

    # --- движение ----------------------------------------------------------------------
    def glide(self):
        now = time.monotonic()
        passed, self.stamp = min(.034, now - self.stamp), now
        busy = self.glide_zoom(now)
        busy = self.glide_strip(passed) or busy
        busy = self.glide_fly(passed) or busy
        if self.birth:
            busy = True
            if now - self.birth > .22:
                self.birth = 0.0
            self.update()
        if not busy:
            self.clock.stop()

    def glide_zoom(self, now):
        m = self.move_
        if not m:
            return False
        share = min(1.0, (now - m["t0"]) / m["span"])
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
            self.move_ = None
            if m["fit"]:
                self.zoom, self.center = None, QPointF()
                self.update()
                self.changed.emit()
        return self.move_ is not None

    def glide_strip(self, passed):
        """Пружина ленты: доезжает до соседа или мягко возвращается."""
        if self.grab or (self.goal_ is None and not self.slide):
            return False
        to = self.goal_ or 0.0
        self.pace += ((to - self.slide) * 185 - self.pace * 25.5) * passed
        self.slide += self.pace * passed
        if self.goal_ is not None and (abs(to - self.slide) < 1.5 or (self.slide - to) * to > 0):
            self.land()
            return False
        if self.goal_ is None and abs(self.slide) < .4 and abs(self.pace) < 10:
            self.slide = self.pace = 0.0
        self.update()
        return bool(self.slide)

    def glide_fly(self, passed):
        if self.grab or self.move_ or self.zoom is None:
            return False
        limit_x, limit_y = self.limits()
        inside = QPointF(max(-limit_x, min(limit_x, self.center.x())), max(-limit_y, min(limit_y, self.center.y())))
        out = inside - self.center
        if self.fly.manhattanLength() < 12 and out.manhattanLength() < .5:
            return False
        self.center += self.fly * passed + out * (1 - math.exp(-14 * passed))   # за краем тянет назад
        self.fly *= math.exp((-22 if out.manhattanLength() > .5 else -4.4) * passed)
        self.update()
        return True

    def push(self, direction):
        """Листнуть плавно; второй раз подряд — сразу дальше, без ожидания."""
        if self.goal_ is not None:
            self.land()
        if reduced_motion() or self.image.isNull():
            return self.swipe.emit(direction)
        self.stop_glide()
        self.zoom, self.center, self.fly = None, QPointF(), QPointF()
        self.goal_ = -direction * float(self.width() + GAP)
        self.run()

    def land(self):
        direction = 1 if (self.goal_ or 0) < 0 else -1
        self.slide, self.pace, self.goal_ = 0.0, 0.0, None
        self.swipe.emit(direction)

    def stop_glide(self):
        self.move_, self.fly, self.birth = None, QPointF(), 0.0
        if self.goal_ is None and not self.slide:
            self.clock.stop()

    def fit(self, animate=True):
        start, end = self.scale(), self.fit_zoom()
        self.fly = QPointF()
        if animate and not self.image.isNull() and (abs(math.log(end / start)) > 1e-3
                                                    or self.center.manhattanLength() > 1):
            return self.begin(start, end, QPointF(), self.center, fit=True)
        self.stop_glide()
        self.zoom, self.center = None, QPointF()
        self.update()
        self.changed.emit()

    def limits(self):
        w, h = self.shown_size()
        return (max(0.0, (w * self.scale() - self.width()) / 2),
                max(0.0, (h * self.scale() - self.height()) / 2))

    def clamp(self):
        limit_x, limit_y = self.limits()
        self.center = QPointF(max(-limit_x, min(limit_x, self.center.x())),
                              max(-limit_y, min(limit_y, self.center.y())))

    def turn(self, by):
        self.turns = (self.turns + by) % 4
        self.fit(animate=False)

    # --- мышь ----------------------------------------------------------------------------
    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta:
            self.zoom_by(1.0016 ** delta, event.position())

    def mousePressEvent(self, event):
        if event.button() == Qt.RightButton:
            return self.asked.emit()
        if event.button() != Qt.LeftButton or event.position().y() < TOP:
            return event.ignore()       # верхняя полоса двигает окно
        if self.image.isNull():
            return self.opened.emit()
        if self.goal_ is not None:      # поймали на лету: снимок уже сменился
            self.land()
        self.stop_glide()   # схватили картинку: масштаб замирает там, где он сейчас
        self.grab = {"at": event.position(), "center": QPointF(self.center), "slide": self.slide,
                     "last": event.position(), "t": time.monotonic(), "v": QPointF()}
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        g = self.grab
        if not g:
            return event.ignore()
        now, point = time.monotonic(), event.position()
        passed = max(.001, now - g["t"])
        g["v"] = g["v"] * .6 + (point - g["last"]) / passed * .4
        g["last"], g["t"] = point, now
        moved = point - g["at"]
        if self.zoom is None:           # вписанный снимок едет вместе с рукой, рядом виден сосед
            self.slide = g["slide"] + moved.x()
            if not self.near.get(-1 if self.slide > 0 else 1):
                self.slide *= .35       # дальше никого нет: тянется туго
        else:
            limit_x, limit_y = self.limits()
            soft = lambda v, top: math.copysign(top + (abs(v) - top) * .35, v) if abs(v) > top else v
            to = g["center"] + moved
            self.center = QPointF(soft(to.x(), limit_x), soft(to.y(), limit_y))
        self.update()

    def mouseReleaseEvent(self, event):
        g, self.grab = self.grab, None
        self.unsetCursor()
        if not g:
            return event.ignore()
        speed = g["v"] if time.monotonic() - g["t"] < .09 else QPointF()
        if self.zoom is None:
            self.pace = speed.x()
            far = self.slide + speed.x() * .18
            side = -1 if far > 0 else 1
            if abs(far) > self.width() * .25 and self.near.get(side):
                self.goal_ = -side * float(self.width() + GAP)
        else:
            self.fly = speed
        self.run()

    def mouseDoubleClickEvent(self, event):
        if event.position().y() < TOP:
            return event.ignore()
        if self.image.isNull():
            return
        if self.zoom is None:
            self.set_zoom(max(1.0, self.fit_zoom() * 2.5), event.position())
        else:
            self.fit()

    def resizeEvent(self, _):
        self.clamp()
        self.changed.emit()

    # --- кадр ----------------------------------------------------------------------------
    def paintEvent(self, _):
        p = painter(self)
        p.fillRect(self.rect(), QColor(T["bg"]))
        if self.image.isNull():
            if self.note.startswith("Брось сюда"):
                from ..toolparts import paint_field
                return paint_field(p, self, "cut:image", self.note,
                                   area=self.rect().adjusted(14, 52, -14, -14))    # ниже кнопок окна
            p.setPen(QColor(T["mu"]))
            p.setFont(font(14, False))
            p.drawText(self.rect(), Qt.AlignCenter, self.note)
            return
        if self.birth:
            p.setOpacity(min(1.0, .15 + (time.monotonic() - self.birth) / .2))
        self.draw(p, self.image, self.shot, self.scale(), self.center + QPointF(self.slide, 0), self.turns)
        if self.slide:
            side = -1 if self.slide > 0 else 1
            other = self.near.get(side)
            if other:
                shift = self.slide + side * (self.width() + GAP)
                self.draw(p, other.image, other, self.fit_of(other.image.width(), other.image.height()),
                          QPointF(shift, 0), 0)

    def draw(self, p, image, shot, scale, center, turns):
        p.save()
        ratio = self.devicePixelRatioF()
        p.setRenderHint(QPainter.SmoothPixmapTransform, scale < 4)
        p.translate(QPointF(self.width() / 2, self.height() / 2) + center)
        p.rotate(turns * 90)
        p.scale(scale, scale)
        area = QRectF(-image.width() / 2, -image.height() / 2, image.width(), image.height())
        if image.hasAlphaChannel():  # шахматка под прозрачным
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
        best = shot.level(scale * ratio) if shot else image
        p.drawImage(area, best, QRectF(best.rect()))
        p.restore()


class Strip(QWidget):
    """Лента миниатюр: нынешний снимок в середине и крупнее, лента едет к нему сама."""
    chosen = Signal(str)
    made = Signal(str, object)
    wide = False
    SIDE, STEP = 40, 46

    def __init__(self):
        super().__init__()
        self.files, self.at, self.pos = [], 0, 0.0
        self.pictures, self.asked = OrderedDict(), set()
        self.pool = ThreadPoolExecutor(1, thread_name_prefix="lovi-thumbs")
        self.setFixedSize(5 * self.STEP + 14, 48)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName("Снимки из этой папки")
        self.made.connect(self.keep)
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.step)

    def show_files(self, files, path):
        fresh = files is not self.files
        self.files, self.at = files, files.index(path) if path in files else 0
        if fresh or abs(self.pos - self.at) > 6 or reduced_motion():
            self.pos = float(self.at)
        else:
            self.clock.start()
        self.load()
        self.update()

    def step(self):
        self.pos += (self.at - self.pos) * .16
        if abs(self.at - self.pos) < .004:
            self.pos = float(self.at)
            self.clock.stop()
        self.update()

    def load(self):
        for i in sorted(range(max(0, self.at - 4), min(len(self.files), self.at + 5)),
                        key=lambda i: abs(i - self.at)):
            path = self.files[i]
            if path not in self.pictures and path not in self.asked:
                self.asked.add(path)
                self.pool.submit(self.make, path)

    def make(self, path):
        try:
            reader = QImageReader(path)
            reader.setAutoTransform(True)
            size = reader.size()
            if size.isValid() and min(size.width(), size.height()) > 160:
                reader.setScaledSize(size.scaled(QSize(120, 120), Qt.KeepAspectRatioByExpanding))
            image = reader.read()
            if image.isNull():
                image = read(path)[0]
            image = image.scaled(QSize(96, 96), Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
            self.made.emit(path, image.copy((image.width() - 96) // 2, (image.height() - 96) // 2, 96, 96))
        except Exception:       # не открылась миниатюра — останется пустая плитка
            journal.note()

    def keep(self, path, image):
        self.asked.discard(path)
        self.pictures[path] = image
        while len(self.pictures) > 240:
            self.pictures.popitem(last=False)
        self.update()

    def spot(self, i):
        """Место миниатюры: средняя шире и сдвигает соседей."""
        far = i - self.pos
        near = max(0.0, 1 - abs(far))
        wide = self.SIDE + 14 * near
        push = max(-1.0, min(1.0, far)) * 7
        return QRectF(self.width() / 2 + far * self.STEP + push - wide / 2, (self.height() - self.SIDE) / 2,
                      wide, self.SIDE), near

    def mousePressEvent(self, event):
        for i, path in enumerate(self.files):
            if abs(i - self.pos) < 4 and self.spot(i)[0].contains(event.position()):
                return self.chosen.emit(path)

    def paintEvent(self, _):
        p = painter(self)
        alpha = getattr(self.parentWidget(), "alpha", 1.0)
        for i in range(max(0, int(self.pos) - 3), min(len(self.files), int(self.pos) + 5)):
            box, near = self.spot(i)
            edge = max(0.0, min(1.0, 2.9 - abs(i - self.pos)))
            p.setOpacity(alpha * edge * (.5 + .5 * near))
            shape = QPainterPath()
            shape.addRoundedRect(box, 11, 11)
            image = self.pictures.get(self.files[i])
            if image is None:
                p.fillPath(shape, QColor(T["soft"]))
                continue
            p.save()
            p.setClipPath(shape)
            side = max(box.width(), box.height())
            p.drawImage(QRectF(box.center().x() - side / 2, box.center().y() - side / 2, side, side), image)
            p.restore()


class Viewer(ViewerWindow):
    kind = "photo"
    floating = True
    ready = Signal(str, object, str)
    told = Signal(str)                 # чем кончилась работа в фоне

    def __init__(self, host=None, home=None):
        super().__init__(host, home)
        self.told.connect(self.say)
        self.canvas = Canvas()
        self.canvas.note = "Брось сюда фото"
        self.root.addWidget(self.canvas, 1)
        self.size_real, self.movie = (0, 0), None
        self.shots, self.loading = OrderedDict(), set()
        self.strip = Strip()
        self.strip.chosen.connect(self.pick)
        self.back_btn = Dot("prev", "Предыдущее", "←", lambda: self.step(-1), wide=True)
        self.next_btn = Dot("next", "Следующее", "→", lambda: self.step(1), wide=True)
        self.lovi = Word("Дальше" if home else "В LOVI", "Отдать снимок другому инструменту", self.lovi_menu)
        self.more_btn = Dot("more", "Ещё", "", self.more_menu)
        self.cap = Capsule(self)
        self.cap.add(self.back_btn, self.strip, self.next_btn, Gap(),
                     Dot("turn", "Повернуть", "R", lambda: self.canvas.turn(1)),
                     Dot("full", "Во весь экран", "F", self.toggle_full, wide=True), self.lovi, self.more_btn)
        self.quiet = Quiet(self, self.cap.holds, lambda: not self.path)
        self.quiet.faded.connect(self.fade)
        self.canvas.swipe.connect(self.land)
        self.canvas.changed.connect(self.show_controls)
        self.canvas.zoomed.connect(lambda: self.say(f"{round(self.canvas.goal() * 100)}%"))
        self.canvas.asked.connect(self.more_menu)
        self.canvas.opened.connect(self.browse)
        self.ready.connect(self.show_picture)
        self.slides = QTimer(self)
        self.slides.setInterval(3500)
        self.slides.timeout.connect(lambda: self.step(1))
        for keys, slot in (("Left", lambda: self.step(-1)), ("Right", lambda: self.step(1)),
                           ("Space", lambda: self.step(1)), ("+", lambda: self.canvas.zoom_by(1.25)),
                           ("=", lambda: self.canvas.zoom_by(1.25)),
                           ("-", lambda: self.canvas.zoom_by(1 / 1.25)),
                           ("0", self.canvas.fit), ("1", lambda: self.canvas.set_zoom(1.0)),
                           ("R", lambda: self.canvas.turn(1)), ("Shift+R", lambda: self.canvas.turn(-1)),
                           ("F", self.toggle_full), ("S", self.slideshow), ("Delete", self.trash),
                           (QKeySequence.Copy, self.copy)):
            QShortcut(QKeySequence(keys), self, activated=slot)
        self.show_controls()

    # --- капсула ----------------------------------------------------------------------
    def fade(self, alpha):
        self.cap.fade(alpha)
        self.title.alpha = self.drops.alpha = alpha
        self.title.update()
        self.drops.update()
        for item in self.drops.items:
            item.update()
        if alpha < .02 and self.canvas.grab is None:
            self.canvas.setCursor(Qt.BlankCursor)
        elif self.canvas.cursor().shape() == Qt.BlankCursor:
            self.canvas.unsetCursor()

    def show_controls(self):
        self.cap.want(bool(self.path) and not self.canvas.image.isNull())
        self.cap.place(self.rect())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.cap is not None:
            self.cap.place(self.rect())
            self.cap.raise_()

    # --- снимки -----------------------------------------------------------------------
    def load(self, path):
        self.opened(path)
        self.stop_movie()
        self.canvas.note = "Открываю…"
        files = self.siblings()
        many = len(files) > 1
        for item in (self.back_btn, self.strip, self.next_btn):
            item.wide = item is not self.strip if many else True
        self.strip.setFixedWidth(5 * Strip.STEP + 14 if many else 0)
        self.strip.show_files(files, path)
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
                self.elide()
                return self.prepare()
        if path in self.shots:
            return self.show_picture(path, self.shots[path], "")
        self.fetch(path)

    def fetch(self, path):
        if path in self.loading:
            return
        self.loading.add(path)

        def work():
            shot, error = None, ""
            try:
                image, size = read(path)
                shot = Shot(image, size)
                error = "" if shot.levels else "не открывается"
            except Exception:
                error = "не открывается"
            try:
                self.ready.emit(path, shot, error)
            except RuntimeError:
                pass

        threading.Thread(target=work, daemon=True).start()

    def show_picture(self, path, shot, error):
        self.loading.discard(path)
        if not error:
            self.shots[path] = shot
            self.shots.move_to_end(path)
            while len(self.shots) > KEEP or (len(self.shots) > 1 and
                                             sum(s.weight for s in self.shots.values()) > ROOM):
                self.shots.popitem(last=False)
        if path != self.path or self.movie:
            return self.link()  # это сосед (или уже листнули дальше)
        self.canvas.note = "Этот файл не открывается" if error else ""
        self.size_real = shot.size if not error else (0, 0)
        if error:
            self.canvas.set(QImage())
        elif self.canvas.shot is not shot:
            self.canvas.set(shot.image, shot=shot, bloom=self.canvas.shot is None or not self.landing)
        self.landing = False
        self.elide()
        self.prepare()

    landing = False

    def around(self):
        files = self.siblings()
        if len(files) < 2 or self.path not in files:
            return {}
        at = files.index(self.path)
        return {side: files[(at + side) % len(files)] for side in (-1, 1)}

    def prepare(self):
        """Соседей держим наготове: листание без ожидания."""
        for path in self.around().values():
            if path not in self.shots:
                size = QImageReader(path).size()
                if not size.isValid() or size.width() * size.height() <= BIG:
                    self.fetch(path)
        self.link()

    def link(self):
        self.canvas.near = {side: self.shots.get(path) for side, path in self.around().items()}

    def step(self, direction):
        if len(self.siblings()) < 2:
            return
        if self.canvas.near.get(direction) and not self.canvas.image.isNull():
            return self.canvas.push(direction)
        self.land(direction)

    def land(self, direction):
        """Лента доехала: соседний снимок становится нынешним."""
        path = self.around().get(direction)
        if path:
            self.landing = True
            self.load(path)

    def pick(self, path):
        """Щёлкнули по миниатюре: сосед приезжает, дальний проступает на месте."""
        side = next((s for s, p in self.around().items() if p == path), None)
        if side:
            self.step(side)
        elif path != self.path:
            self.load(path)

    def stop_movie(self):
        if self.movie:
            self.movie.stop()
            self.movie.deleteLater()
            self.movie = None

    def about(self):
        if not self.path or not self.size_real[0]:
            return ""
        files = self.siblings()
        where = f"{files.index(self.path) + 1} из {len(files)} · " if len(files) > 1 and self.path in files else ""
        return f"{where}{self.size_real[0]} × {self.size_real[1]}"

    # --- действия ---------------------------------------------------------------------
    def more_menu(self):
        menu = round_menu(QMenu(self))
        entries = [("Открыть…", self.browse)]
        if self.path:
            entries += [("Вписать в окно", self.canvas.fit), ("Один к одному", lambda: self.canvas.set_zoom(1.0)),
                        ("Остановить слайд-шоу" if self.slides.isActive() else "Слайд-шоу", self.slideshow), None,
                        ("Скопировать картинку", self.copy), *self.set_as(), ("Показать в папке", self.reveal),
                        ("В корзину", self.trash)]
        actions = self.fill_menu(menu, entries)
        dress(menu)
        chosen = menu.exec(self.menu_spot(menu, self.more_btn) if self.cap.isVisible() and
                           self.cap.holds(self.cursor().pos()) else self.cursor().pos())
        if chosen:
            actions[chosen]()

    def set_as(self):
        """Строка «Установить как» с вложенными местами."""
        places = wallpaper.places()
        return [("Установить как", [(title, lambda key=key, title=title: self.wear(key, title)) for key, title in places])] \
            if places and not self.canvas.image.isNull() else []

    def wear(self, key, title):
        image = self.canvas.image.copy()

        def work():
            try:
                wallpaper.put(image, key)
                line = "Готово: " + title.lower()
            except Exception as problem:
                line = "Не получилось: " + (str(problem) or "система не ответила")
            self.told.emit(line)
        self.say("Ставлю…")
        threading.Thread(target=work, daemon=True).start()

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
        self.shots.pop(gone, None)
        self.seen = (None, [])
        rest = [f for f in files if f != gone]
        if rest:
            self.load(rest[min(files.index(gone), len(rest) - 1)])
        else:
            self.path = None
            self.canvas.note = "Брось сюда фото"
            self.canvas.set(QImage())
            self.elide()

    def lovi_entries(self):
        return [self.tool_entry("Править в Photo", "photo"), self.tool_entry("Удалить фон", "cutout"),
                self.tool_entry("Увеличить изображение", "upscale"),
                self.tool_entry("Растр в вектор", "vector"), None,
                self.tool_entry("Конвертировать", "convert"), self.tool_entry("Сжать", "compress")]

    def shutdown(self):
        self.slides.stop()
        self.stop_movie()
        self.shots.clear()
        self.canvas.near = {}
