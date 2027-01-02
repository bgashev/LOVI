"""Управление «Записью экрана» по эталону: переключатель «Стекло», значки на капсулах и выбор источника."""
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..parts import font
from ..showcase import glass_lens
from ..studio import text
from ..toolparts import painter
from ..widgets import T
from .tiles import icon


def ring(p, rect, radius):
    p.setPen(QPen(QColor(T["ac"]), 1.5))
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(rect.adjusted(1, 1, -1, -1), radius, radius)


class Key(QAbstractButton):
    """Значок на капсуле. toggle=True: включённый подсвечен коралловым, выключенный приглушён."""

    def __init__(self, mark, tip, slot, toggle=False, wide=44, tall=44):
        super().__init__()
        self.mark, self.toggle, self.on = mark, toggle, False
        self.soon = ""          # подпись под значком: «скоро» там, где это ещё в разработке
        self.setFixedSize(wide, tall)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.name(tip)
        self.clicked.connect(lambda _=False: slot())

    def name(self, tip):
        self.setToolTip(tip)
        self.setAccessibleName(tip)

    def set_on(self, on):
        self.on = bool(on)
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .4)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        radius = box.height() / 2
        p.setPen(Qt.NoPen)
        if self.on:
            tint = QColor(T["ac"])
            tint.setAlphaF(.22 if self.underMouse() else .15)
            p.setBrush(tint)
            p.drawRoundedRect(box, radius, radius)
        elif self.underMouse() and self.isEnabled():
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, radius, radius)
        ink = T["ac"] if self.on else T["mu"] if self.toggle else T["fg"]
        if self.soon:
            p.setOpacity(1.0)
            icon(p, self.mark, box.center() - QPointF(0, 7), T["mu"], 16)
            text(p, QRectF(box.left(), box.center().y() + 3, box.width(), 12), self.soon, 8.5, T["ac"], 800)
        else:
            icon(p, self.mark, box.center(), ink, 19 if box.width() > 30 else 16)
        if self.hasFocus():
            ring(p, box, radius)


class Chip(QAbstractButton):
    """Значок и короткое значение: отсчёт, кадры. Нажатие берёт следующее."""

    def __init__(self, mark, tip, slot):
        super().__init__()
        self.mark = mark
        self.setFixedSize(76, 44)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.clicked.connect(lambda _=False: slot())

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .4)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        if self.underMouse() and self.isEnabled():
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["soft"]))
            p.drawRoundedRect(box, 22, 22)
        icon(p, self.mark, QPointF(box.left() + 22, box.center().y()), T["fg"], 18)
        p.setPen(QColor(T["fg"]))
        p.setFont(font(11))
        p.drawText(box.adjusted(36, 0, -6, 0), Qt.AlignVCenter, self.text())
        if self.hasFocus():
            ring(p, box, 22)


class ModeSwitch(QWidget):
    """«Экран · Окно · Область»: ползунок «Стекло» со значками."""
    changed = Signal(str)

    def __init__(self, options, parent=None, marks=True, name="Что записывать"):
        super().__init__(parent)
        self.marks = marks
        self.keys = [k for k, _ in options]
        self.texts = [text for _, text in options]
        self.index, self.place, self.blocked = 0, 0.0, set()
        self.setFocusPolicy(Qt.TabFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setAccessibleName(name)
        self.slide = QVariantAnimation(self)
        self.slide.setDuration(260)
        self.slide.setEasingCurve(QEasingCurve.OutBack)
        self.slide.valueChanged.connect(self.step)

    def key(self):
        return self.keys[self.index]

    def fit(self, high=38, pad=None):
        """Ширина по самой длинной подписи: на всё окно переключатель не растягиваем."""
        from PySide6.QtGui import QFontMetrics
        words = QFontMetrics(font(11))
        cell = max(words.horizontalAdvance(t) for t in self.texts) + (pad or (60 if self.marks else 36))
        self.setFixedSize(cell * len(self.keys), high)
        return self

    def step(self, value):
        self.place = max(0.0, min(len(self.keys) - 1.0, value))      # перелёт на крайних словах выносил линзу за край, и её срезало
        self.update()

    def select(self, key):
        index = self.keys.index(key)
        if index == self.index:
            return
        self.index = index
        self.slide.stop()
        if not self.isVisible():
            return self.step(float(index))
        self.slide.setStartValue(float(self.place))
        self.slide.setEndValue(float(index))
        self.slide.start()

    def pick(self, index):
        if 0 <= index < len(self.keys) and self.keys[index] not in self.blocked:
            self.changed.emit(self.keys[index])

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.pick(int(event.position().x() * len(self.keys) / max(1, self.width())))

    def keyPressEvent(self, event):
        move = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if move is None:
            return super().keyPressEvent(event)
        self.pick(self.index + move)

    def paintEvent(self, _):
        p = painter(self)
        p.setOpacity(1.0 if self.isEnabled() else .45)
        box = QRectF(self.rect())
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        cell = box.width() / len(self.keys)
        lens = QRectF(self.place * cell + 3, 3, cell - 6, box.height() - 6)
        glass_lens(p, lens, lens.height() / 2)
        p.setFont(font(11))
        words = p.fontMetrics()
        for i, (key, name) in enumerate(zip(self.keys, self.texts)):
            ink = T["fg"] if i == self.index else T["mu"]
            p.setOpacity(.35 if key in self.blocked or not self.isEnabled() else 1.0)
            extra = 24 if self.marks else 0
            left = i * cell + (cell - words.horizontalAdvance(name) - extra) / 2
            if self.marks:
                icon(p, self.marks[key] if isinstance(self.marks, dict) else key, QPointF(left + 8, box.center().y()), ink, 16)
            p.setPen(QColor(ink))
            p.drawText(QRectF(left + extra, 0, cell, box.height()), Qt.AlignVCenter, name)
        if self.hasFocus():
            ring(p, box, box.height() / 2)


class SourceChip(QAbstractButton):
    """Коралловая метка на предпросмотре: что именно запишется. Нажатие меняет выбор."""

    def __init__(self, slot):
        super().__init__()
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)
        self.setToolTip("Выбрать, что записывать")
        self.clicked.connect(lambda _=False: slot())

    def width_for(self, limit):
        self.ensurePolished()
        from PySide6.QtGui import QFontMetrics
        return min(limit, QFontMetrics(font(11)).horizontalAdvance(self.text()) + 52)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["ac2"] if self.underMouse() else T["ac"]))
        p.drawRoundedRect(box, box.height() / 2, box.height() / 2)
        p.setPen(QColor("#FFFFFF"))
        p.setFont(font(11))
        room = int(box.width() - 46)
        p.drawText(QRectF(16, 0, room, box.height()), Qt.AlignVCenter,
                   p.fontMetrics().elidedText(self.text(), Qt.ElideRight, room))
        icon(p, "down", QPointF(box.right() - 18, box.center().y()), "#FFFFFF", 16)
        if self.hasFocus():
            p.setPen(QPen(QColor("#FFFFFF"), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box.adjusted(2, 2, -2, -2), box.height() / 2, box.height() / 2)
