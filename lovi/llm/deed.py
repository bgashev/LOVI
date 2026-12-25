"""Работа видна на самом файле: шум сметается с волны, картинка ужимается, резкость догоняет линзу.

Рисуется только то, что правда известно: картинка — настоящая, ход — настоящий. Звук нарисован
условной волной. Для остальных действий остаётся обычная полоса."""
import math
import os
import time

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath
from PySide6.QtWidgets import QWidget

from ..showcase import glass_lens
from ..widgets import T, reduced_motion
from .cards import kit

SOUND = ("clean_voice", "sound", "voice_style")
PICTURE = ("compress", "upscale", "remove_background", "erase_object", "vectorize")
HIGH, LEAST = 118, .02


def _hash(i, k):
    value = math.sin(i * 12.9898 + k * 78.233) * 43758.5453
    return value - math.floor(value)


def picture(path):
    """Уменьшенная картинка для карточки или None."""
    if not path or not os.path.isfile(path):
        return None
    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() < 8 or size.height() < 8:
        return None
    reader.setScaledSize(size.scaled(QSize(860, HIGH * 2), Qt.KeepAspectRatio))
    image = reader.read()
    return None if image.isNull() else image


class Deed(QWidget):
    def __init__(self):
        super().__init__()
        self.kind, self.image, self.rough = "", None, None
        self.value = self.shown = 0.0
        self.born = time.monotonic()
        self.setFixedHeight(HIGH)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.clock = QTimer(self)
        self.clock.setInterval(16)
        self.clock.timeout.connect(self.tick)
        self.hide()

    def begin(self, key, path):
        """Есть что показать для этого действия?"""
        self.kind = ""
        if reduced_motion():
            return False
        if key in SOUND:
            self.kind = "sound"
        elif key in PICTURE:
            self.image = picture(path)
            if self.image is None:
                return False
            self.kind = {"compress": "squeeze", "upscale": "sharp"}.get(key, "scan")
            small = self.image.scaled(max(6, self.image.width() // 11), max(6, self.image.height() // 11),
                                      Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
            self.rough = small.scaled(self.image.size(), Qt.IgnoreAspectRatio, Qt.FastTransformation)
        return bool(self.kind)

    def set(self, share):
        self.value = max(0.0, min(1.0, share))

    def tick(self):
        self.shown += (self.value - self.shown) * .0705
        self.update()

    def showEvent(self, event):
        self.clock.start()
        super().showEvent(event)

    def hideEvent(self, event):
        self.clock.stop()
        super().hideEvent(event)

    def head(self):
        """Где линза, 0…1. Процента ещё нет — она тихо ходит туда-сюда."""
        if self.shown > LEAST:
            return self.shown
        return .5 - .5 * math.cos((time.monotonic() - self.born) * 1.1)

    def paintEvent(self, _):
        if not self.kind:
            return
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        getattr(self, "paint_" + self.kind)(p)
        p.end()

    def bar(self, p, x, box):
        glass_lens(p, QRectF(x - 5, box.top() + 4, 10, box.height() - 8), 5)

    def place(self):
        size = self.image.size().scaled(QSize(self.width() - 8, HIGH - 8), Qt.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (HIGH - size.height()) / 2, size.width(), size.height())

    # --- звук: за линзой волна чистая, перед ней — с шумом ---
    def paint_sound(self, p):
        box, t = QRectF(0, 0, self.width(), HIGH), time.monotonic() - self.born
        p.setPen(Qt.NoPen)
        p.setBrush(kit.inner())
        p.drawRoundedRect(box, 16, 16)
        known = self.shown > LEAST
        at, middle = box.left() + 14 + (box.width() - 28) * self.head(), box.center().y()
        accent, grey = QColor(T["ac"]), QColor(T["mu"])
        count = int((box.width() - 28) // 7)
        for i in range(count):
            x, u = 14 + i * 7, i / count
            voice = max(0.0, math.sin(u * PI5)) * abs(math.sin(i * .9)) * (.6 + .4 * math.sin(u * 9))
            high, past = voice * 40 + 1.5, at - x
            done = max(0.0, min(1.0, past / 24)) if known else 0.0
            noise = (1 - done) * (5 + 9 * abs(math.sin(i * 3.7 + t * 6)))
            if noise > .3:
                grey.setAlphaF(.42 * (1 - done))
                p.setBrush(grey)
                p.drawRoundedRect(QRectF(x, middle - high - noise, 3.4, 2 * (high + noise)), 1.7, 1.7)
            accent.setAlphaF(1.0 if done > 0 else .5)
            p.setBrush(accent)
            p.drawRoundedRect(QRectF(x, middle - high, 3.4, 2 * high), 1.7, 1.7)
            if known and 0 < past < 80 and self.value < 1:      # пылинки разлетаются за линзой
                q = past / 80
                for k in (0, 1):
                    grey.setAlphaF(.6 * (1 - q))
                    p.setBrush(grey)
                    p.drawEllipse(QPointF(x - q * 16 * _hash(i, k + 3),
                                          middle + (1 if k else -1) * (high + 5 + q * 26 * _hash(i, k + 5))), 1.3, 1.3)
        self.bar(p, at, box)

    # --- сжатие: лишние слои складываются под картинку ---
    def paint_squeeze(self, p):
        box, t = self.place().adjusted(16, 14, -16, 0), time.monotonic() - self.born
        k = self.shown * self.shown * (3 - 2 * self.shown)
        accent = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        for i in range(5, 0, -1):
            gap = (1 - k) * 3.4 * i * (1 + .05 * math.sin(t * 3 + i))
            accent.setAlphaF(max(0.0, (1 - k) * .5 * (1 - i / 7)))
            p.setBrush(accent)
            p.drawRoundedRect(box.adjusted(gap, -gap, -gap, -gap), 12, 12)
        self.clipped(p, box, self.image)

    # --- увеличение: за линзой уже резко ---
    def paint_sharp(self, p):
        box = self.place()
        self.clipped(p, box, self.rough)
        x = box.left() + box.width() * self.head()
        if self.shown > LEAST:
            p.save()
            p.setClipRect(QRectF(box.left(), box.top(), x - box.left(), box.height()))
            self.clipped(p, box, self.image, keep=True)
            p.restore()
        self.bar(p, x, box)

    # --- поиск предмета: линза ведёт за собой свет ---
    def paint_scan(self, p):
        box = self.place()
        self.clipped(p, box, self.image)
        x = box.left() + box.width() * self.head()
        glow = QColor(T["ac"])
        p.setPen(Qt.NoPen)
        for i in range(12):
            glow.setAlphaF(.22 * (1 - i / 12))
            p.setBrush(glow)
            left = max(box.left(), x - (i + 1) * 5)
            p.drawRect(QRectF(left, box.top(), max(0.0, min(5.0, x - i * 5 - left)), box.height()))
        self.bar(p, x, box)

    def clipped(self, p, box, image: QImage, keep=False):
        path = QPainterPath()
        path.addRoundedRect(box, 12, 12)
        p.save()
        p.setClipPath(path, Qt.IntersectClip if keep else Qt.ReplaceClip)
        p.drawImage(box, image)
        p.restore()


PI5 = math.pi * 5
