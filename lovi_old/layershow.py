"""«Слои» для инструментов: пока идёт работа, картинка ложится на стёкла и расходится на то, из чего состоит.

Show накрывает место просмотра. start — картинка наклоняется со своего места, push — сколько сделано, finish — слои
сходятся обратно ровно туда, где лежит готовое. Считает и сохраняет сам инструмент, отсюда только картинка."""
import math
import threading
import time

from PySide6.QtCore import QPointF, QRectF, QSizeF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget

from . import pace
from .layers import Caption, Tilt, curtain, dark_theme, part, soft, spring, tinted, warmth
from .widgets import T, reduced_motion

DOWN, RISE, HOLD, BACK, SWAP = .85, .95, .75, .8, .5
ROWS = 7


def sketch(picture, colour=None):
    """Набросок: одни контуры картинки, краской темы. То, что нейросеть видит первым."""
    import numpy as np
    from scipy import ndimage
    small = picture.scaled(900, 900, Qt.KeepAspectRatio, Qt.SmoothTransformation).convertToFormat(QImage.Format_Grayscale8)
    w, h = small.width(), small.height()
    grey = np.frombuffer(small.constBits(), np.uint8).reshape(h, small.bytesPerLine())[:, :w].astype(np.float32)
    grey = ndimage.gaussian_filter(grey, 1.3)
    edge = np.hypot(ndimage.sobel(grey, 0), ndimage.sobel(grey, 1))
    top = max(float(np.percentile(edge, 98.5)), 30.0)
    alpha = (np.clip((edge / top - .10) * 1.25, 0, 1) ** .8 * 235).astype(np.uint32)
    ink = colour or ((246, 241, 234) if dark_theme() else (38, 33, 28))
    made = np.empty((h, w, 4), np.uint8)
    made[..., 3] = alpha
    for n, value in enumerate(reversed(ink)):
        made[..., n] = alpha * value // 255
    return QImage(made.tobytes(), w, h, w * 4, QImage.Format_ARGB32_Premultiplied).copy()


def blurred(picture, k=26):
    """Картинка без мелочей: то, что осталось под набросом."""
    tiny = picture.scaled(max(2, picture.width() // k), max(2, picture.height() // k), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return tiny.scaled(min(900, picture.width()), min(900, picture.width()) * picture.height() // max(1, picture.width()), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


class Show(QWidget):
    over = Signal()                     # слои сошлись, готовое на месте

    def __init__(self, parent, caption=False):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.caption = Caption() if caption else None
        self.words = ""
        self.clock = QTimer(self)
        self.clock.setTimerType(Qt.PreciseTimer)
        pace.tune(self.clock)
        self.clock.timeout.connect(self.beat)
        self.look, self.keep = [0.0, 0.0], {}
        self.loose = False              # картинки на странице не было: сцена сама появляется и сама тает
        self.ground = None              # чем закрыть страницу под сценой
        self.swap_, self.hold_ = SWAP, HOLD
        self.state = ""                 # "" — не играет, run — идёт работа, back — складывается
        self.hide()

    # --- управление --------------------------------------------------------------------
    @property
    def playing(self):
        return bool(self.state)

    def start(self, picture, flat, middle=None, top=None, rows="", base=None, words=""):
        """picture — картинка на экране сейчас (QImage), flat — где она лежит. middle и top — слои или функции, которые
        их нарисуют в своём потоке. rows — верхний слой проступает вместе с работой: "down" сверху вниз, "along" слева направо. base — чем картинка
        станет внизу, когда слои поднимутся (по умолчанию ею же)."""
        if picture is None or picture.isNull() or reduced_motion():
            return False
        self.flat, self.shape = QRectF(flat), picture.width() / max(1, picture.height())
        self.layers = {"photo": picture, "base": base, "middle": middle, "top": top}
        self.keep, self.rows, self.words = {}, rows, words
        self.share, self.goal, self.x, self.y = 0.0, 0.0, 0.5, 0.0
        self.t, self.ended, self.swap, self.fresh, self.fade = 0.0, None, None, None, False
        self.last, self.state, self.dt = time.monotonic(), "run", .016
        self.run_ = token = object()
        slow = {name: make for name, make in self.layers.items() if callable(make)}
        for name in slow:
            self.layers[name] = None

        def work():
            for name, make in slow.items():
                try:
                    made = make()
                except Exception:
                    made = None         # без слоя обойдёмся
                if self.run_ is token:
                    self.layers[name] = made
        if slow:
            threading.Thread(target=work, daemon=True).start()
        self.show()
        self.raise_()
        self.clock.start()
        return True

    def push(self, share, words=None):
        self.goal = max(0.0, min(1.0, share))
        if words is not None:
            self.words = words

    def finish(self, top=None, fade=False, flat=None, floor=None):
        """Готово. top — настоящий верхний слой, fade — низ при этом тает (фон убрали), flat — куда всё сложится,
        floor — что лежит там на самом деле: слои сходятся уже на это, и подмены не видно."""
        if self.state != "run":
            return False
        self.goal, self.fresh, self.fade = 1.0, top, fade
        self.layers["floor"] = floor
        if flat is not None:
            self.flat = QRectF(flat)
        self.swap_, self.hold_ = (SWAP, HOLD) if top is not None else (.2, .3)      # любоваться есть чем только на новом слое
        self.state, self.ended = "back", max(self.t, DOWN + RISE)       # слишком быстрая работа: сначала досмотрим подъём
        return True

    def stop(self):
        """Остановили или не вышло: просто сложиться."""
        if self.state == "run":
            self.swap_, self.hold_ = .01, 0.0
            self.state, self.ended = "back", self.t

    def drop(self):
        """Сразу убрать, без складывания."""
        self.clock.stop()
        self.state, self.run_ = "", None
        self.hide()

    def hideEvent(self, event):
        if self.state and not self.isVisibleTo(self.parentWidget()):
            self.drop()
        super().hideEvent(event)

    def beat(self):
        now = time.monotonic()
        dt = min(.05, now - self.last)
        self.last = now
        self.dt = dt
        self.t += dt
        ready = self.t > DOWN + RISE * .6
        self.share += ((self.goal if ready else 0.0) - self.share) * (1 - math.exp(-dt * 5))
        # строка — по работе, а вдоль строки свет ходит сам: и на долгом шаге видно, что программа жива
        if self.rows == "along":
            self.x, self.y = self.share, .5
            return self.go_on()
        self.x = .5 + .42 * math.sin(self.t * 1.7)
        row = min(ROWS - 1, int(self.share * ROWS)) if not self.rows else self.share * ROWS - .5
        self.y += ((max(0.0, row) + .5) / ROWS - self.y) * (1 - math.exp(-dt * 7))
        self.go_on()

    def go_on(self):
        if self.state == "back" and self.t > self.ended + self.swap_ + self.hold_ + BACK:
            self.drop()
            self.over.emit()
            return
        self.update()

    # --- рисунок ------------------------------------------------------------------------
    def picture(self, name, box):
        """Слой в экранном размере: крупную картинку каждый кадр не сжимаем."""
        image = self.fresh if name == "fresh" else self.layers.get(name)
        if image is None or image.isNull():
            return None
        ratio = self.devicePixelRatioF()
        key = (image.cacheKey(), round(box.height()), ratio)
        if self.keep.get(name, (None,))[0] != key:
            size = (box.size() * ratio).toSize()
            self.keep[name] = key, QPixmap.fromImage(image.scaled(max(2, size.width()), max(2, size.height()), Qt.IgnoreAspectRatio, Qt.SmoothTransformation))
        return self.keep[name][1]

    def paintEvent(self, _):
        if not self.state:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        seen = soft(self.t / .4) if self.loose or self.ground else 1.0
        if self.state == "back" and (self.loose or self.ground):
            seen *= 1 - soft(part(self.t - self.ended, self.swap_ + self.hold_ + BACK * .45, self.swap_ + self.hold_ + BACK))
        if self.ground:
            p.setPen(Qt.NoPen)
            p.setBrush(tinted(self.ground, seen))
            p.drawRoundedRect(QRectF(self.rect()), 20, 20)
        p.setOpacity(seen)
        self.paint(p)
        p.end()

    def paint(self, p):
        t, room = self.t, QRectF(self.rect()).adjusted(4, 4, -4, -64 if self.caption else -4)
        s = self.shape
        high = min(room.height() * .94 / ((s * .479 + .878) * .53 + .33), room.width() * .96 / ((s * .878 + .479) * .94))
        box = QRectF(-high * s / 2, -high / 2, high * s, high)
        lean, work, swap, back = soft(part(t, 0, DOWN)), spring(part(t, DOWN * .8, DOWN + RISE)), 0.0, 0.0
        lit = soft(part(t, DOWN + RISE * .6, DOWN + RISE * 1.3))
        if self.state == "back":
            since = t - self.ended
            back = soft(part(since, self.swap_ + self.hold_, self.swap_ + self.hold_ + BACK))
            swap = soft(part(since, 0, self.swap_))
            lean, work, lit = min(lean, 1 - back), min(work, 1.05) * (1 - back), lit * (1 - soft(part(since, 0, .35)))
        middle = room.center() + QPointF(0, high * .10)
        view = Tilt(middle, 1.0, self.look)
        gap, bob = high * .165 * work, 0 if self.state == "back" else high * .004 * lit
        lift = [gap * level + bob * math.sin(t * 1.1 + n * .9) for n, level in enumerate((-.35, .55, 1.55))]
        where = [self.pose(view.at(up), box, lean) for up in lift]
        photo = self.picture("photo", box)
        if photo is None:
            return
        glass = QColor("#282421") if dark_theme() else QColor("#FFFFFF")
        opened = max(0.0, min(1.0, work))
        # низ: сама картинка
        p.save()
        p.setTransform(where[0], True)
        gone = 1 - (swap if self.fade else 0.0)
        p.setPen(Qt.NoPen)
        for grow, alpha in ((22, 9), (13, 12), (6, 22)):
            p.setBrush(QColor(0, 0, 0, round(alpha * lean * max(gone, .25))))
            p.drawRoundedRect(box.adjusted(-grow, -grow + 12, grow, grow + 12), 8 + grow, 8 + grow)
        shape = QPainterPath()
        shape.addRoundedRect(box, 12, 12)
        p.setClipPath(shape, Qt.IntersectClip)
        if gone < 1:                    # на месте фона остаётся пустое стекло
            p.fillPath(shape, tinted(glass, .5 * lean))
        p.setOpacity(p.opacity() * gone)
        p.drawPixmap(box, photo, QRectF(photo.rect()))
        base = self.picture("base", box)
        if base is not None and opened > .01:
            p.setOpacity(p.opacity() * opened * (1 - (back if self.fresh is None else 0)))
            p.drawPixmap(box, base, QRectF(base.rect()))
        p.restore()
        floor = self.picture("floor", box) if back > 0 else None
        if floor is not None:
            self.content(p, where[0], box, floor, soft(part(back, .72, .98)), 1.0)
        top_edge = self.state == "back" and swap > 0
        for n, name in ((1, "middle"), (2, "top")):
            if opened < .01:
                continue
            own = self.picture(name, box)
            if n == 1 and own is None:
                continue
            self.sheet(p, where[n], box, tinted(glass, (.62 if n == 1 else .5) * opened * (1 - .6 * swap * (n == 2 and self.fade))),
                       tinted(T["ac"], (.45 if n == 1 else .85) * opened))
            if own is not None:
                seen = self.share if self.rows and not top_edge and (n == 2 or self.rows == "along") else 1.0
                self.content(p, where[n], box, own, min(1.0, opened * 1.2) * (1 - (swap if n == 2 and self.fresh is not None else back)), seen, self.rows == "along")
            if n == 2 and self.fresh is not None and swap > 0:
                fresh = self.picture("fresh", box)
                if fresh is not None:
                    self.content(p, where[n], box, fresh, swap, 1.0)
        if self.state == "back" and self.fresh is not None and opened < .01:
            fresh = self.picture("fresh", box)
            if fresh is not None:
                self.content(p, where[2], box, fresh, 1.0, 1.0)
        if lit > .01 and lean > .98:
            row = (self.y - .5 / ROWS, self.y + .5 / ROWS, .02, .98) if self.rows != "along" else (.3, .7, .02, .98)
            warmth(p, view.at(lift[2]), box, self.x, row, lit * .7)
            curtain(p, view.at(lift[2]), view.at(lift[2] + high * .135), box, self.x, self.y, lit)
        if self.caption:
            kind = "ok" if self.state == "back" else "read" if t > DOWN else "fly"
            self.caption.paint(p, QPointF(self.width() / 2, self.height() - 40), time.monotonic(), self.dt, "Готово" if kind == "ok" else self.words, kind,
                               self.share if kind == "read" and self.goal > 0 else None, 1.0 if kind == "ok" else self.share)

    def pose(self, tilted, box, lean):
        """От места на странице до наклона — одним движением, каждый угол своим путём."""
        if lean >= 1:
            return tilted
        corners = (box.topLeft(), box.topRight(), box.bottomRight(), box.bottomLeft())
        flat = (self.flat.topLeft(), self.flat.topRight(), self.flat.bottomRight(), self.flat.bottomLeft())
        bow = QPointF(0, -30 * math.sin(math.pi * lean))
        goal = QPolygonF([a + (tilted.map(c) - a) * lean + bow for a, c in zip(flat, corners)])
        made = QTransform()
        return made if QTransform.quadToQuad(QPolygonF(corners), goal, made) else tilted

    @staticmethod
    def sheet(p, where, box, fill, edge):
        p.save()
        p.setTransform(where, True)
        p.setPen(QPen(edge, 1.5))
        p.setBrush(fill)
        p.drawRoundedRect(box, 12, 12)
        p.restore()

    @staticmethod
    def content(p, where, box, pix, opacity, seen, along=False):
        if opacity < .005 or seen <= 0:
            return
        p.save()
        p.setTransform(where, True)
        p.setClipRect(QRectF(box.topLeft(), QSizeF(box.width() * (seen if along else 1), box.height() * (1 if along else seen))), Qt.IntersectClip)
        p.setOpacity(p.opacity() * min(1.0, opacity))
        p.drawPixmap(box, pix, QRectF(pix.rect()))
        p.restore()


# --- картинки для слоёв --------------------------------------------------------------------------
def canvas(wide, high, paint, ground=None):
    image = QImage(wide, high, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent if ground is None else QColor(ground))
    p = QPainter(image)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
    paint(p)
    p.end()
    return image


def wave(levels, colour, ground=None, wide=1000, high=560, room=.62):
    """Волна столбиками: levels — доли высоты слева направо."""
    count = min(110, max(8, len(levels)))

    def paint(p):
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(colour))
        step = wide * .9 / count
        for n in range(count):
            a = n * len(levels) // count
            level = max(levels[a:max((n + 1) * len(levels) // count, a + 1)])
            size = max(step * .7, level * high * room)
            p.drawRoundedRect(QRectF(wide * .05 + n * step, (high - size) / 2, step * .62, size), step * .31, step * .31)
    return canvas(wide, high, paint, ground)


def sign(words, wide=1000, high=700, ground=None):
    """Крупное слово на стекле: во что превращаем."""
    from .studio import face

    def paint(p):
        font = face(12, 800, True)
        font.setPixelSize(round(min(high * .34, wide * 1.35 / max(3, len(words)))))
        p.setFont(font)
        p.setPen(QColor(T["ac"]))
        p.drawText(QRectF(0, 0, wide, high), Qt.AlignCenter, words)
    return canvas(wide, high, paint, ground)


def ink(picture):
    """Одни чернила листа, без бумаги: буквы и картинки, краской темы."""
    from .layers import Split
    split = object.__new__(Split)
    split.cut(picture)
    return split.pale if dark_theme() else split.ink
