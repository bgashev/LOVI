"""Предпросмотр вместо голого имени файла: маленькое фото или кадр видео в разговоре.

Нажал — фото вырастает на всё окно (стрелками и колесом листаются соседние), видео открывается в Плеере."""
import os
import threading
from collections import OrderedDict

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetricsF, QImage, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget
from shiboken6 import isValid

from ..parts import font
from ..widgets import T, reduced_motion
from . import chips, lens

SMALL, KEEP = 640, 80           # сторона картинки для ленты и сколько их помнить


def shown(path):
    """"image" или "video", если у файла есть что показать; иначе ""."""
    icon = chips.kind_of(path)[0]
    return icon if icon in ("image", "video") else ""


def clock(seconds):
    seconds = round(seconds)
    hours, rest = divmod(seconds, 3600)
    return f"{hours}:{rest // 60:02d}:{rest % 60:02d}" if hours else f"{rest // 60}:{rest % 60:02d}"


def photo(path, side):
    """QImage не больше side, повёрнутая как снято; пустая — открыть не вышло.

    Читает Pillow: он знает HEIC и AVIF, а большой JPEG разбирает сразу уменьшенным."""
    if path.lower().endswith(".svg"):
        reader = QImageReader(path, b"svg")
        if reader.size().isValid():
            reader.setScaledSize(reader.size().scaled(side, side, Qt.KeepAspectRatio))
        return reader.read()
    try:
        from PIL import Image, ImageOps

        from .. import pdfmaker     # учит Pillow читать HEIC
        assert pdfmaker
        with Image.open(path) as found:
            found.draft("RGB", (side, side))        # большой JPEG сразу читается уменьшенным
            found = ImageOps.exif_transpose(found)
            found.thumbnail((side, side))
            found = found.convert("RGBA")
        return QImage(found.tobytes(), found.width, found.height, found.width * 4, QImage.Format_RGBA8888).copy()
    except Exception:
        return QImage()


def film(path):
    """(кадр, длительность). Самое начало часто чёрное, поэтому берём чуть дальше."""
    from .. import convert, toolwork
    try:
        long = float(convert.probe(path).get("duration") or 0)
    except Exception:
        long = 0.0
    for at in (min(3.0, long * .12), 0.0):
        image = QImage.fromData(toolwork.frame_at(path, at, SMALL))
        if not image.isNull():
            return image, long
    return QImage(), long


class Loader(QObject):
    """Картинки готовятся в стороне по одной: лента не ждёт ни диска, ни ffmpeg."""
    ready = Signal(object)

    def __init__(self):
        super().__init__()
        self.kept, self.queue, self.busy = OrderedDict(), [], False
        self.lock = threading.Lock()

    @staticmethod
    def key(path):
        try:
            return path, os.path.getmtime(path)
        except OSError:
            return path, 0

    def get(self, path):
        """(QImage, длительность) или None: тогда придёт сигнал ready."""
        key = self.key(path)
        if key in self.kept:
            self.kept.move_to_end(key)
            return self.kept[key]
        with self.lock:
            if key not in self.queue:
                self.queue.append(key)
            if not self.busy:
                self.busy = True
                threading.Thread(target=self.work, daemon=True).start()
        return None

    def work(self):
        while True:
            with self.lock:
                if not self.queue:
                    self.busy = False
                    return
                key = self.queue[0]
            try:
                found = film(key[0]) if shown(key[0]) == "video" else (photo(key[0], SMALL), 0.0)
            except Exception:
                found = QImage(), 0.0
            with self.lock:
                self.queue.pop(0)
                self.kept[key] = found
                while len(self.kept) > KEEP:
                    self.kept.popitem(last=False)
            try:
                self.ready.emit(key)
            except RuntimeError:        # программа закрывается
                return


_loader = None


def loader():
    global _loader
    if _loader is None:
        _loader = Loader()
    return _loader


def cover(p, box, image, radius, grow=1.0):
    """Картинка заполняет box целиком, лишнее срезается ровно по середине."""
    if image.isNull() or box.isEmpty():
        return
    scale = max(box.width() / image.width(), box.height() / image.height()) * grow
    wide, high = box.width() / scale, box.height() / scale
    path = QPainterPath()
    path.addRoundedRect(box, radius, radius)
    p.save()
    p.setClipPath(path)
    p.drawImage(box, image, QRectF((image.width() - wide) / 2, (image.height() - high) / 2, wide, high))
    p.restore()


class Shot(QAbstractButton):
    """Одна картинка. size — готовая сторона квадрата; None — по пропорциям снимка."""

    def __init__(self, path, size=None, near=None, radius=16):
        super().__init__()
        self.path, self.side, self.radius = path, size, radius
        self.near = near or (lambda: [path])        # что листать стрелками рядом с этой
        self.kind = shown(path)
        self.image, self.long, self.hot, self.fresh = QImage(), 0.0, 0.0, 1.0
        self.asked = False
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        name = os.path.basename(path)
        self.setToolTip(name)
        self.setAccessibleName(("Открыть видео " if self.kind == "video" else "Открыть фото ") + name)
        self.setFixedSize(QSize(size, size) if size else QSize(236, 150))
        self.warm = QVariantAnimation(self)
        self.warm.setDuration(180)
        self.warm.valueChanged.connect(self.heat)
        self.show_up = QVariantAnimation(self)
        self.show_up.setDuration(260)
        self.show_up.setStartValue(0.0)
        self.show_up.setEndValue(1.0)
        self.show_up.valueChanged.connect(self.appear)
        self.clicked.connect(self.look)
        loader().ready.connect(self.came)
        self.pull()

    def pull(self):
        found = loader().get(self.path) if os.path.isfile(self.path) else (QImage(), 0.0)
        if found is None:
            self.asked = True
            return
        self.image, self.long = found
        if self.side is None and not self.image.isNull():
            size = QSize(self.image.size()).scaled(300, 230, Qt.KeepAspectRatio)
            self.setFixedSize(max(110, size.width()), max(84, size.height()))
        if self.asked and self.isVisible() and not reduced_motion():
            self.show_up.start()
        self.asked = False
        self.update()

    def came(self, key):
        if self.asked and key[0] == self.path:
            self.pull()

    def appear(self, value):
        self.fresh = float(value)
        self.update()

    def heat(self, value):
        self.hot = float(value)
        self.update()

    def enterEvent(self, _):
        self.turn(1.0)

    def leaveEvent(self, _):
        self.turn(0.0)

    def turn(self, goal):
        self.warm.stop()
        self.warm.setStartValue(self.hot)
        self.warm.setEndValue(goal)
        self.warm.start()

    def look(self):
        if not os.path.isfile(self.path):
            return
        if self.kind == "video":
            from .. import viewers
            return viewers.open_viewer(host_of(self), "player", self.path)
        row = [p for p in self.near() if shown(p) == "image" and os.path.isfile(p)]
        Look(self, row if self.path in row else [self.path])

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        tiny = box.height() < 70
        back = QColor(T["fg"])
        back.setAlphaF(.09)
        p.setPen(Qt.NoPen)
        p.setBrush(back)
        p.drawRoundedRect(box, self.radius, self.radius)
        if self.image.isNull() or self.fresh < 1:
            lens.draw(p, self.kind or "file", box.center(), min(26.0, box.height() * .5), T["mu"], 1.8)
        if not self.image.isNull():
            p.setOpacity(self.fresh)
            cover(p, box, self.image, self.radius, 1 + .05 * self.hot)
            p.setOpacity(1)
        there = not self.image.isNull()
        if self.kind == "video" and there:
            side = 11.0 if tiny else 21.0
            p.setBrush(QColor(0, 0, 0, round(140 + 60 * self.hot)))
            p.drawEllipse(box.center(), side, side)
            play, c, k = QPainterPath(), box.center(), side * .42
            play.moveTo(c.x() - k * .7, c.y() - k)
            play.lineTo(c.x() + k, c.y())
            play.lineTo(c.x() - k * .7, c.y() + k)
            play.closeSubpath()
            p.setBrush(QColor("#ffffff"))
            p.drawPath(play)
            if self.long and not tiny:
                text, face = clock(self.long), font(11)
                wide = QFontMetricsF(face).horizontalAdvance(text) + 16
                pill = QRectF(box.right() - wide - 8, box.bottom() - 28, wide, 20)
                p.setBrush(QColor(0, 0, 0, 150))
                p.drawRoundedRect(pill, 10, 10)
                p.setPen(QColor("#ffffff"))
                p.setFont(face)
                p.drawText(pill, Qt.AlignCenter, text)
        elif there and self.hot > .02 and not tiny:        # подсказка: можно открыть крупно
            p.setOpacity(self.hot)
            p.setBrush(QColor(0, 0, 0, 150))
            spot = QPointF(box.right() - 23, box.top() + 23)
            p.drawEllipse(spot, 15, 15)
            lens.draw(p, "fit" if "fit" in lens.ICONS else "open", spot, 17, "#ffffff", 2)
            p.setOpacity(1)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(T["ac"]), 2))
            p.drawRoundedRect(box.adjusted(1, 1, -1, -1), self.radius - 1, self.radius - 1)
        p.end()


class Album(QWidget):
    """Вложения одной реплики: одно фото крупно, несколько — ровными квадратами по три в ряд."""
    SIDE, GAP, ACROSS, MOST = 118, 6, 3, 9

    def __init__(self, paths):
        super().__init__()
        self.paths = list(paths)
        self.shots = []
        for path in self.paths[:self.MOST]:
            shot = Shot(path, None if len(self.paths) == 1 else self.SIDE, lambda: self.paths)
            shot.setParent(self)
            shot.installEventFilter(self)
            self.shots.append(shot)
        self.more = len(self.paths) - self.MOST
        self.across = 2 if len(self.paths) in (2, 4) else self.ACROSS       # четыре ровнее стоят два на два
        self.lay()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Resize and len(self.paths) == 1:
            self.lay()                      # снимок загрузился и занял свои пропорции
        return False

    def lay(self):
        if len(self.shots) == 1:
            self.shots[0].move(0, 0)
            return self.setFixedSize(self.shots[0].size())
        step = self.SIDE + self.GAP
        for n, shot in enumerate(self.shots):
            shot.move(n % self.across * step, n // self.across * step)
        rows = -(-len(self.shots) // self.across)
        self.setFixedSize(min(len(self.shots), self.across) * step - self.GAP, rows * step - self.GAP + (24 if self.more > 0 else 0))

    def paintEvent(self, _):
        if self.more > 0:
            p = QPainter(self)
            p.setPen(QColor(T["mu"]))
            p.setFont(font(12, False))
            p.drawText(QRectF(0, self.height() - 20, self.width(), 20), Qt.AlignLeft | Qt.AlignVCenter, f"и ещё {self.more}")


def host_of(widget):
    """Главное окно программы: у него общие окна Photo и Плеера."""
    return widget.window()


class Look(QWidget):
    """Фото крупно поверх окна. Вырастает из своей маленькой картинки и туда же возвращается."""

    def __init__(self, shot, paths):
        host = shot.window()
        super().__init__(host)
        self.shot, self.paths, self.at = shot, paths, paths.index(shot.path)
        self.start = QRectF(QRect(shot.mapTo(host, shot.rect().topLeft()), shot.size()))
        self.setAccessibleName("Фото крупно")
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.image, self.t, self.closing = shot.image, 0.0, False
        self.setGeometry(host.rect())
        host.installEventFilter(self)
        self.keys = [lens.Round("left", "Назад (←)", lambda: self.turn(-1), 44, "glass"), lens.Round("right", "Дальше (→)", lambda: self.turn(1), 44, "glass"),
                     lens.Round("open", "Открыть в Photo", self.edit, 44, "glass"), lens.Round("close", "Закрыть (Esc)", self.shut, 44, "glass")]
        for one in self.keys:
            one.setParent(self)
            one.setFocusPolicy(Qt.NoFocus)
        self.move_ = QVariantAnimation(self)
        self.move_.setDuration(1 if reduced_motion() else 300)
        self.move_.setEasingCurve(QEasingCurve.OutCubic)
        self.move_.valueChanged.connect(self.step)
        self.move_.finished.connect(self.rest)
        self.fetch()
        self.place()
        self.show()
        self.raise_()
        self.setFocus()
        self.run(1.0)

    def fetch(self):
        """Резкую картинку читаем в стороне, а пока показываем ту, что уже есть."""
        path, box = self.paths[self.at], []

        class Mail(QObject):
            done = Signal(object, object)
        mail = self.mail = Mail(self)
        mail.done.connect(self.sharp)
        side = round(max(self.width(), self.height()) * self.devicePixelRatioF())

        def job():
            image = photo(path, max(side, SMALL))
            try:
                mail.done.emit(path, image)
            except RuntimeError:        # уже закрыли
                box.clear()
        threading.Thread(target=job, daemon=True).start()

    def sharp(self, path, image):
        if path == self.paths[self.at] and not image.isNull():
            self.image = image
            self.update()

    def goal(self):
        room = QRectF(self.rect()).adjusted(84, 64, -84, -48)
        size = self.image.size() if not self.image.isNull() else QSize(4, 3)
        fit = QSize(size).scaled(room.size().toSize(), Qt.KeepAspectRatio)
        return QRectF(room.center().x() - fit.width() / 2, room.center().y() - fit.height() / 2, fit.width(), fit.height())

    def place(self):
        middle = self.height() // 2 - 22
        self.keys[0].move(22, middle)
        self.keys[1].move(self.width() - 66, middle)
        self.keys[2].move(self.width() - 118, 14)
        self.keys[3].move(self.width() - 66, 14)
        for n, one in enumerate(self.keys):
            one.setVisible(self.t > .6 and not self.closing and (n > 1 or len(self.paths) > 1))

    def run(self, end):
        self.move_.stop()
        self.move_.setStartValue(self.t)
        self.move_.setEndValue(end)
        self.move_.start()

    def step(self, value):
        self.t = float(value)
        self.place()
        self.update()

    def rest(self):
        if self.closing:
            self.parent().removeEventFilter(self)
            self.hide()
            self.deleteLater()

    def turn(self, by):
        if len(self.paths) < 2 or self.closing:
            return
        self.at = (self.at + by) % len(self.paths)
        ready = loader().get(self.paths[self.at])
        if ready and not ready[0].isNull():
            self.image = ready[0]
        self.start = QRectF(self.goal().center(), QSize(1, 1)).adjusted(-60, -45, 60, 45)    # чужая картинка: домой ей не лететь
        self.fetch()
        self.update()

    def edit(self):
        from .. import viewers
        viewers.open_viewer(self.window(), "photo", self.paths[self.at])
        self.shut()

    def shut(self):
        if self.closing:
            return
        self.closing = True
        if self.paths[self.at] == self.shot_path():
            self.start = QRectF(QRect(self.shot.mapTo(self.parent(), self.shot.rect().topLeft()), self.shot.size()))
        self.run(0.0)

    def shot_path(self):
        return self.shot.path if isValid(self.shot) and self.shot.isVisible() else ""

    def eventFilter(self, watched, event):
        if watched is self.parent() and event.type() == QEvent.Resize:
            self.setGeometry(watched.rect())
            self.place()
        return False

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Escape, Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            return self.shut()
        if event.key() in (Qt.Key_Left, Qt.Key_Right):
            return self.turn(-1 if event.key() == Qt.Key_Left else 1)
        event.accept()

    def wheelEvent(self, event):
        if abs(event.angleDelta().y()) >= 60:
            self.turn(-1 if event.angleDelta().y() > 0 else 1)
        event.accept()

    def mousePressEvent(self, event):
        event.accept()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.shut()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        t = self.t
        p.fillRect(self.rect(), QColor(12, 11, 10, round(215 * t)))
        a, b = self.start, self.goal()
        box = QRectF(a.x() + (b.x() - a.x()) * t, a.y() + (b.y() - a.y()) * t, a.width() + (b.width() - a.width()) * t, a.height() + (b.height() - a.height()) * t)
        if self.shot_path() != self.paths[self.at]:
            p.setOpacity(t)
        cover(p, box, self.image, 16)
        p.setOpacity(t)
        name = os.path.basename(self.paths[self.at]) + (f"   {self.at + 1} из {len(self.paths)}" if len(self.paths) > 1 else "")
        p.setPen(QColor("#F4F0E9"))
        p.setFont(font(13))
        p.drawText(QRectF(140, self.height() - 40, self.width() - 280, 24), Qt.AlignCenter,
                   p.fontMetrics().elidedText(name, Qt.ElideMiddle, self.width() - 300))
        p.end()
