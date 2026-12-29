"""Детали «TouchPad» в стиле эталона: значки, плашки-переключатели, подписи групп."""
from PySide6.QtCore import QEasingCurve, QRectF, QSize, Qt, QVariantAnimation
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import QAbstractButton, QWidget

from .. import cutoutparts, voiceparts
from ..cutoutparts import face
from ..toolparts import painter
from ..voiceparts import badge
from ..widgets import T

NEW = {
    "t_speed": '<path d="M4.5 17a8 8 0 1 1 15 0"/><path d="M12 13l3.5-4"/>',
    "t_scroll": '<rect x="7" y="3.5" width="10" height="17" rx="5"/><path d="M12 8v3"/>',
    "t_accel": '<path d="M13 3.5L6 13.5h5l-1 7 7-10h-5z"/>',
    "t_natural": '<path d="M8 5v14M5 8l3-3 3 3M16 19V5M13 16l3 3 3-3"/>',
    "t_pinch": '<path d="M5 5l5 5M5 9V5h4M19 19l-5-5M19 15v4h-4"/>',
    "t_three": '<path d="M7 7v8M12 5v10M17 7v8"/><path d="M5 15c0 4 3 5.5 7 5.5s7-1.5 7-5.5"/>',
    "t_haptic": '<rect x="8" y="4" width="8" height="16" rx="2.5"/><path d="M4.5 9v6M19.5 9v6"/>',
    "t_wifi": '<path d="M3.5 9.5a12 12 0 0 1 17 0M6.5 13a8 8 0 0 1 11 0M9.5 16.5a4 4 0 0 1 5 0"/><path d="M12 19.5h.01"/>',
    "t_lock": '<rect x="5" y="10.5" width="14" height="9.5" rx="3"/><path d="M8.5 10.5V8a3.5 3.5 0 0 1 7 0v2.5"/>',
    "t_power": '<path d="M12 4v8"/><path d="M7 7a7 7 0 1 0 10 0"/>',
    "t_phone": '<rect x="7" y="3.5" width="10" height="17" rx="2.5"/><path d="M11 17.5h2"/>',
    "t_kick": '<path d="M9 4v7M15 4v7M7 11h10v2a5 5 0 0 1-10 0z"/><path d="M12 18v2.5"/>',
    "t_yes": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "t_no": '<path d="M7 7l10 10M17 7L7 17"/>',
    "t_shield": '<path d="M12 3.5l7.5 2.8v5.4c0 4.4-3.2 7.6-7.5 8.8-4.3-1.2-7.5-4.4-7.5-8.8V6.3z"/><path d="M8.8 12l2.3 2.3 4.2-4.3"/>',
}
for _name, _path in NEW.items():
    cutoutparts.ICONS.setdefault(_name, _path)
    voiceparts.EXTRA.setdefault("cut:" + _name, cutoutparts._sign)

def dress(item, glyph, colour):
    """Значок на обычной кнопке: перед словом, цветом самого слова."""
    image = cutoutparts.icon_image(glyph, colour, 32, 2.0)
    item.setIcon(QIcon(QPixmap.fromImage(image)))
    item.setIconSize(QSize(16, 16))


SWITCH_TEXT = {
    "accel": ("t_accel", "Ускорение", "при резком движении"),
    "natural": ("t_natural", "Естественная прокрутка", "как на тачпаде Mac"),
    "pinch": ("t_pinch", "Масштаб щипком", "двумя пальцами"),
    "three": ("t_three", "Три и четыре пальца", "окна и рабочие столы"),
    "haptic": ("t_haptic", "Вибрация", "только Android"),
}


class Plate(QAbstractButton):
    """Строка-переключатель: стеклянный значок, название, пояснение, пилюля справа."""

    def __init__(self, glyph, title, note):
        super().__init__()
        self.glyph, self.title, self.note = glyph, title, note
        self.setCheckable(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(44)
        self.share = 0.0
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(220)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.step)
        self.toggled.connect(self.slide)

    def step(self, value):
        self.share = value
        self.update()

    def slide(self, on):
        self.move_to.stop()
        self.move_to.setStartValue(float(self.share))
        self.move_to.setEndValue(1.0 if on else 0.0)
        self.move_to.start()

    def sizeHint(self):
        return QSize(220, 44)

    def paintEvent(self, _):
        p = painter(self)
        share = self.share if self.move_to.state() == QVariantAnimation.Running else float(self.isChecked())
        self.share = share
        p.drawImage(QRectF(2, 2, 40, 40), badge(self.glyph if ":" in self.glyph else "cut:" + self.glyph))
        p.setFont(face(12, 600))
        p.setPen(QColor(T["fg"]))
        p.drawText(QRectF(52, 4, self.width() - 110, 20), Qt.AlignVCenter, self.title)
        p.setFont(face(10, 400))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(52, 24, self.width() - 110, 16), Qt.AlignVCenter, self.note)
        pill = QRectF(self.width() - 46, self.height() / 2 - 11, 40, 22)
        off, on = QColor(T["soft"]), QColor(T["ac"])
        mixed = QColor(*(round(a + (b - a) * share) for a, b in zip(off.getRgb()[:3], on.getRgb()[:3])))
        p.setPen(Qt.NoPen)
        p.setBrush(mixed)
        p.drawRoundedRect(pill, 11, 11)
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(pill.left() + 3 + 18 * share, pill.top() + 3, 16, 16))
        p.end()


class Caption(QWidget):
    """Маленькая подпись группы прописными."""

    def __init__(self, text):
        super().__init__()
        self.text = text
        self.setFixedHeight(18)

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(face(9, 700))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(4, 0, self.width(), 18), Qt.AlignVCenter, self.text)
        p.end()
