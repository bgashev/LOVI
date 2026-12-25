"""Ход конвертации «Слоями»: файл ложится на стёкла, а сверху поднимается то, во что он превращается.

Итог, кнопки и счёт времени прежние, из sand.Stage; отсюда только картинка, пока идёт работа."""
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage

from . import layershow, sand
from .mosaic import MID, color, text
from .widgets import T

LONG = 2.8              # файл на сцене не меньше стольких секунд: пачку мелочи не мельтешим
SOUND = ("MP3", "WAV", "FLAC", "OGG", "M4A", "AAC", "OPUS")


class Stage(sand.Stage):
    def __init__(self, parent):
        self.show_, self.pictures, self.now = None, [], -1
        super().__init__(parent)
        self.show_ = layershow.Show(self)
        self.show_.loose = True
        self.show_.over.connect(self.next_one)

    def start(self, units, where, items=()):
        """items — файлы списка по порядку задач: из них берём картинку."""
        super().start(units, where)         # начинает с чистого листа, поэтому наше — после
        self.pictures, self.now, self.layers = list(items), -1, True

    def reset(self):
        super().reset()
        self.layers = False
        if self.show_:
            self.show_.drop()

    def next_one(self):
        self.now = -1
        if self.end is not None:
            self.end = self.clock           # итог выходит, когда слои сошлись
        self.follow()

    # --- ход -----------------------------------------------------------------------
    def advance(self, dt):
        super().advance(dt)
        if self.layers:
            self.follow()

    def since(self):
        return -9.0 if self.layers and self.show_ and self.show_.playing else super().since()

    def follow(self):
        show, count = self.show_, len(self.units)
        if not count or not self.layers:
            return
        over = self.end is not None
        at = min(self.index, count - 1)
        if self.now < 0:
            if over or self.units[at].state == "wait":
                return
            self.now = at
            self.layers = self.begin(at)
            return
        show.push(1.0 if at != self.now or over else self.cards[self.now]["ease"].show)
        if show.state == "run" and (over or at != self.now and show.t > LONG):
            show.finish()

    def begin(self, index):
        unit, item = self.units[index], self.pictures[index] if index < len(self.pictures) else None
        picture = next((p for p in (getattr(item, "sheet", None), getattr(item, "thumb", None)) if isinstance(p, QImage) and not p.isNull()), None)
        sound = unit.new.upper() in SOUND
        path, length = getattr(item, "path", ""), getattr(item, "duration", 0) or 1.0

        def heard(colour):
            from . import toolwork
            return layershow.wave(toolwork.waveform(path, length, 110), colour)
        middle, rows = None, "down"
        if unit.kind == "aud" or picture is None:
            picture = layershow.sign(unit.old, 1000, 560, T["card"])
        else:
            photo = picture
            middle = lambda: layershow.sketch(photo)
        if sound and path:
            top, rows = (lambda: heard(T["ac"])), "along"
        else:
            top = layershow.sign(unit.new, picture.width(), picture.height()) if picture.width() > 400 else \
                layershow.sign(unit.new, 1000, max(300, 1000 * picture.height() // max(1, picture.width())))
        box = self.spot(118, 160, 700, 376)
        self.show_.setGeometry(box)
        flat = QRectF(0, 0, 10, 10)
        k = min(box.width() * .62 / picture.width(), box.height() * .78 / picture.height())
        flat.setSize(picture.size().toSizeF() * k)
        flat.moveCenter(QRectF(0, 0, box.width(), box.height()).center())
        return self.show_.start(picture, flat, middle=middle, top=top, rows=rows)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.show_:
            self.show_.setGeometry(self.spot(118, 160, 700, 376))

    # --- рисунок ----------------------------------------------------------------------
    def deep(self, p, ratio):
        if not self.layers:
            super().deep(p, ratio)

    def effect(self, p, *rest):
        if not self.layers:
            super().effect(p, *rest)

    def head(self, p):
        super().head(p)
        if self.layers and self.end is None and self.units:
            unit = self.units[max(0, self.now)]
            text(p, f"{unit.name} → {unit.new}", MID, 548, 13, color("mu"), room=640)
