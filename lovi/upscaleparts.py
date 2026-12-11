"""Детали экрана «Увеличить изображение» в стиле эталона."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFontMetricsF, QLinearGradient, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton

from . import cutoutparts, voiceparts
from .compare import CompareView
from .cutoutparts import Key, face
from .depth import IconButton
from .toolparts import painter
from .voiceparts import badge, capsule, fill
from .widgets import T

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
    """Шторка «было / станет»; пока идёт работа, по фото проходит свет."""
    sweep = None  # доля сделанного

    def set_sweep(self, share):
        self.sweep = share
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.sweep is None or self.before is None:
            return
        p = painter(self)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 21, 21)
        p.setClipPath(clip)
        edge = self.width() * self.sweep
        tone, clear = QColor(T["ac"]), QColor(T["ac"])
        tone.setAlphaF(.45)
        clear.setAlphaF(0)
        glow = QLinearGradient(edge - 140, 0, edge, 0)
        glow.setColorAt(0, clear)
        glow.setColorAt(1, tone)
        p.fillRect(QRectF(edge - 140, 0, 140, self.height()), glow)
        p.fillRect(QRectF(edge - 1, 0, 2, self.height()), QColor(T["ac"]))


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
        p.setPen(QPen(QColor(T["ac"]), 1.5) if on or self.hasFocus() else Qt.NoPen)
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
