"""Детали экрана «Увеличить изображение» в стиле эталона."""
import math

from PySide6.QtCore import QPoint, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import (QColor, QFontMetricsF, QLinearGradient, QPainterPath, QPen, QPixmap,
                           QRegion)
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import cutoutparts, voiceparts
from .compare import CompareView
from .cutoutparts import Key, face
from .depth import IconButton
from .toolparts import painter
from .voiceparts import badge, capsule, fill, pick
from .widgets import T, reduced_motion

PANEL = 316
GLYPHS = {"photo": "photo", "fast": "spark", "art": "brush", "real": "image", "web": "layers",
          "natural": "person"}
cutoutparts.ICONS.setdefault("minus", '<path d="M5 12h14"/>')
cutoutparts.ICONS.setdefault("copy", '<rect x="9" y="9" width="11" height="11" rx="3"/><path d="M15 5H7a3 3 0 0 0-3 3v7"/>')
cutoutparts.ICONS.setdefault("fit", '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>')
for _name in (*GLYPHS.values(), "wand", "soft"):
    voiceparts.EXTRA.setdefault("cut:" + _name, cutoutparts._sign)


class Empty(voiceparts.Empty):
    glyph = "cut:wand"

    def __init__(self, title, parent):
        super().__init__("upscale", title, parent)


class Shutter(CompareView):
    """Шторка «было / станет»; пока идёт работа, по фото ходит сканер.

    Сканер чисто для красоты: идёт по своим часам, а не по ходу работы, и рисуется
    поверх снятой один раз картинки шторки, так что фото на каждом кадре заново
    не масштабируется. Ходит только по самой фотографии, туда и обратно."""
    sweep = None  # не None — работа идёт (сама доля сканер не двигает)
    LAP = 2200    # мс на проход в одну сторону
    TAIL = 140    # длина шлейфа

    def __init__(self, parent=None, labels=("ДО", "ПОСЛЕ")):
        super().__init__(parent, labels)
        self.phase, self.heading, self.band = 0.0, 1, QRectF()
        self.base = self.base_key = None
        self.baking = False
        self.clock = QVariantAnimation(self)
        self.clock.setStartValue(0.0)
        self.clock.setEndValue(2.0)
        self.clock.setDuration(self.LAP * 2)
        self.clock.setLoopCount(-1)
        self.clock.valueChanged.connect(self.tick)

    def set_sweep(self, share):
        was = self.sweep is not None
        self.sweep = share
        if (share is not None) == was:
            return
        if share is None:
            self.clock.stop()
            self.base = self.base_key = None
        elif not reduced_motion():
            self.phase, self.heading = 0.0, 1
            self.clock.start()
        self.update()

    def frame(self):
        """Где на шторке сама фотография."""
        if self.before is None:
            return QRectF()
        return self.target().intersected(QRectF(self.rect()).adjusted(1, 1, -1, -1))

    def band_rect(self):
        box = self.frame()
        if box.isEmpty():
            return QRectF()
        edge = box.left() + box.width() * self.phase
        tail = min(self.TAIL, box.width() * .4)
        left = edge - tail if self.heading > 0 else edge
        return QRectF(left - 2, box.top(), tail + 4, box.height()).intersected(box)

    def tick(self, value):
        forward = value < 1
        share = value if forward else 2 - value
        self.phase = (1 - math.cos(math.pi * share)) / 2   # плавно тормозит у краёв
        self.heading = 1 if forward else -1
        old, self.band = self.band, self.band_rect()
        self.snapshot(bake=True)
        self.update(old.united(self.band).toAlignedRect().adjusted(-3, -1, 3, 1))

    def snapshot(self, bake=False):
        """Шторка без сканера, снятая в картинку; переснимается между кадрами (не во время
        рисования), только когда что-то поменялось. Пока не переснята — None."""
        ratio = self.devicePixelRatioF()
        key = (self.width(), self.height(), ratio, self.zoom_now(), self.center.x(),
               self.center.y(), id(self.before), id(self.after), id(self.svg), self.hold,
               self.split, self.message, tuple(T.values()))
        if key != self.base_key:
            if not bake:
                return None
            shot = QPixmap(QSize(round(self.width() * ratio), round(self.height() * ratio)))
            shot.setDevicePixelRatio(ratio)
            shot.fill(Qt.transparent)
            self.baking = True
            try:
                self.render(shot, QPoint(), QRegion(), QWidget.RenderFlag(0))
            finally:
                self.baking = False
            self.base, self.base_key = shot, key
        return self.base

    def paintEvent(self, event):
        if self.baking or self.sweep is None or self.before is None:
            super().paintEvent(event)
            return
        shot = self.snapshot()
        if shot is None:                           # что-то сдвинули: этот кадр рисуем целиком
            super().paintEvent(event)
            p = painter(self)
        else:
            p = painter(self)
            p.drawPixmap(0, 0, shot)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 21, 21)
        p.setClipPath(clip)
        box = self.frame()
        if box.isEmpty():
            return
        p.setClipRect(box, Qt.IntersectClip)
        self.paint_scanner(p, box)

    def paint_scanner(self, p, box):
        tone, clear = QColor(T["ac"]), QColor(T["ac"])
        clear.setAlphaF(0)
        if reduced_motion():                       # без движения: ровная подсветка
            tone.setAlphaF(.12)
            p.fillRect(box, tone)
            tone.setAlphaF(.9)
            p.setPen(QPen(tone, 2))
            p.drawRect(box.adjusted(1, 1, -1, -1))
            return
        edge = box.left() + box.width() * self.phase
        tail = min(self.TAIL, box.width() * .4)
        tone.setAlphaF(.45)
        start = edge - tail * self.heading
        glow = QLinearGradient(start, 0, edge, 0)  # шлейф всегда позади полосы
        glow.setColorAt(0, clear)
        glow.setColorAt(1, tone)
        p.fillRect(QRectF(min(start, edge), box.top(), tail, box.height()), glow)
        p.fillRect(QRectF(edge - 1, box.top(), 2, box.height()), QColor(T["ac"]))


class ModelRow(QAbstractButton):
    """Нейросеть: стеклянный значок, название, пояснение и вес или «готова»."""

    def __init__(self, key, title, note, parent):
        super().__init__(parent)
        self.key, self.title, self.note, self.mark = key, title, note, ""
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(f"{title}. {note}")
        self.setToolTip(note)

    def nextCheckState(self):
        pass  # отметку ставит экран

    def paintEvent(self, _):
        p = painter(self)
        if not self.isEnabled():
            p.setOpacity(.42)
        on = self.isChecked()
        p.setPen(pick() if on or self.hasFocus() else Qt.NoPen)
        p.setBrush(fill() if on or self.underMouse() else Qt.NoBrush)
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 18, 18)
        p.drawImage(QRectF(6, 3.5, 43, 43), badge("cut:" + GLYPHS.get(self.key, "image")))
        room = self.width() - 58 - 10
        p.setFont(face(13, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(56, 7, room, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.title, Qt.ElideRight, room))
        p.setFont(face(10, 400))
        p.setPen(QColor(T["mu"]))
        mark = "готова" if "✓" in self.mark else self.mark
        side = QFontMetricsF(p.font()).horizontalAdvance(mark)
        p.drawText(QRectF(56, 26, room, 16), Qt.AlignRight | Qt.AlignVCenter, mark)
        p.drawText(QRectF(56, 26, room, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   QFontMetricsF(p.font()).elidedText(self.note, Qt.ElideRight, room - side - 8))


def clear_capsule(parent, add, clear):
    """В шапке: добавить картинки и убрать все — на одной подложке."""
    plus, trash = IconButton("plus", "Добавить картинки", 32), IconButton("trash", "Очистить", 32)
    plus.clicked.connect(lambda _=False: add())
    trash.clicked.connect(lambda _=False: clear())
    return capsule(parent, plus, trash)


def zoom_capsule(parent, view):
    """Отдалить, приблизить, вся картинка."""
    keys = []
    for glyph, tip, slot in (("minus", "Отдалить", lambda: view.zoom(1 / 1.5)),
                             ("plus", "Приблизить", lambda: view.zoom(1.5)),
                             ("fit", "Вся картинка", lambda: view.fit())):
        key = Key(glyph, tip, parent)
        key.clicked.connect(lambda _=False, slot=slot: slot())
        keys.append(key)
    return capsule(parent, *keys)
