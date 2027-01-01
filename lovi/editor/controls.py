"""Элементы «Стола монтажёра»: кнопки-значки и ползунок «деления»."""
from PySide6.QtCore import QByteArray, QEasingCurve, QRectF, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QFontMetrics
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton, QWidget

from ..parts import font
from ..toolparts import painter
from ..typeface import DISPLAY
from ..widgets import T
from .theme import radius, strict

ICONS = {
    "split": '<circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M8.5 8L20 19M8.5 16L20 5"/>',
    "delete": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "ripple": '<path d="M3 5v14M21 5v14M7 12h10M10 8.500L6.500 12l3.500 3.500M14 8.500l3.500 3.500-3.500 3.500"/>',
    "freeze": '<path d="M12 3v18M4.200 7.500l15.600 9M19.800 7.500l-15.600 9M9.500 4.500L12 7l2.500-2.500M9.500 19.500L12 17l2.500 2.500"/>',
    "marker": '<path d="M6 21V4h12l-3 4.500L18 13H6"/>',
    "magnet": '<path d="M5 4h4v8a3 3 0 0 0 6 0V4h4v8a7 7 0 0 1-14 0zM5 8h4M15 8h4"/>',
    "guides": '<rect x="6" y="3" width="12" height="18" rx="3"/><path d="M6 7h12M6 16h12M15 7v9"/>',
    "undo": '<path d="M4 5v5h5M5 10a8 8 0 1 1 0 6"/>',
    "redo": '<path d="M20 5v5h-5M19 10a8 8 0 1 0 0 6"/>',
    "text": '<path d="M5 7V5h14v2M12 5v14M9 19h6"/>',
    "copy": '<rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15H4V4h11v1"/>',
    "detach": '<path d="M9 17V6l10-2v10M9 17a3 2.500 0 1 1-3-2.500 3 2.500 0 0 1 3 2.500zM19 14a3 2.500 0 1 1-3-2.500 3 2.500 0 0 1 3 2.500z"/>',
    "add": '<path d="M12 5v14M5 12h14"/>',
    "play": '<path d="M8 5l11 7-11 7z" fill="COLOR"/>',
    "pause": '<path d="M8 5v14M16 5v14" stroke-width="3.500"/>',
    "open": '<path d="M3 7V5h6l2 2h10v12H3z"/>',
    "save": '<path d="M5 4h11l3 3v13H5zM8 4v5h7V4M8 20v-6h8v6"/>',
    "new": '<path d="M6 3h8l4 4v14H6zM14 3v4h4M12 11v6M9 14h6"/>',
}


def draw_icon(p, name, rect, colour):
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="COLOR" '
           'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
           f'{ICONS[name]}</svg>').replace("COLOR", QColor(colour).name())
    QSvgRenderer(QByteArray(svg.encode())).render(p, rect)


class IconButton(QAbstractButton):
    """Только значок. Под курсором кнопка раскрывается и показывает название."""
    H = 36

    def __init__(self, icon, title, keys="", slot=None, round_=False, still=False):
        super().__init__()
        self.icon_name, self.title, self.round, self.grow = icon, title, round_, 0.0
        self.still = still  # не раскрывается: соседи не дёргаются, название — в подсказке
        self.setToolTip(f"{title} · {keys}" if keys else title)
        self.setAccessibleName(title)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.NoFocus)  # иначе пробел «нажимает» кнопку вместо паузы
        self.setFixedSize(self.H, self.H)
        self.move_to = QVariantAnimation(self)
        self.move_to.setDuration(220)
        self.move_to.setEasingCurve(QEasingCurve.OutCubic)
        self.move_to.valueChanged.connect(self.step)
        if slot:
            self.clicked.connect(lambda _=False: slot())

    def step(self, value):
        self.grow = value
        if not (self.round or self.still):
            wide = QFontMetrics(font(12)).horizontalAdvance(self.title) + 10
            self.setFixedWidth(self.H + round(wide * value))
        self.update()

    def animate(self, to):
        self.move_to.stop()
        self.move_to.setStartValue(self.grow)
        self.move_to.setEndValue(to)
        self.move_to.start()

    def enterEvent(self, _):
        self.animate(1.0)

    def leaveEvent(self, _):
        self.animate(0.0)

    def paintEvent(self, _):
        p = painter(self)
        on = self.isCheckable() and self.isChecked()
        colour = T["on"] if on or self.round else self.property("ink") or T["fg"]
        p.setPen(Qt.NoPen)
        back = QColor(T["fg"] if self.round else T["ac"] if on else T["soft"])
        if self.property("ink") and not on:
            back = QColor(self.property("ink"))
            back.setAlphaF(.12 * self.grow)
        elif not (on or self.round):
            back.setAlphaF(self.grow)
        p.setBrush(back)
        p.drawRoundedRect(QRectF(self.rect()), radius(self.H / 2), radius(self.H / 2))
        if self.round:
            colour = T["bg"]
        if not self.isEnabled():
            colour = T["line"]
        draw_icon(p, self.icon_name, QRectF(9, 9, 18, 18), colour)
        if self.width() > self.H + 4:
            p.setClipRect(self.rect().adjusted(0, 0, -8, 0))
            p.setPen(QColor(colour))
            p.setFont(font(12))
            p.drawText(QRectF(32, 0, 300, self.H), Qt.AlignVCenter | Qt.AlignLeft, self.title)


class Ticks(QWidget):
    """Ползунок «деления»: риски возле значения поднимаются волной.

    Двойной щелчок возвращает исходное значение, с Shift ход в десять раз мельче."""
    changed = Signal(float)
    released = Signal()
    BARS = 34

    def __init__(self, name, low, high, value, default, show):
        super().__init__()
        self.name, self.low, self.high, self.default, self.show_value = name, low, high, default, show
        self.value = min(max(value, low), high)
        self.grab = None
        self.setFixedHeight(48)
        self.setCursor(Qt.SizeHorCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAccessibleName(name)

    def set(self, value):
        value = min(max(value, self.low), self.high)
        if value != self.value:
            self.value = value
            self.changed.emit(value)
            self.update()

    def share(self, x):
        return min(max(x / max(self.width(), 1), 0.0), 1.0)

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        x = event.position().x()
        if not event.modifiers() & Qt.ShiftModifier:
            self.set(self.low + self.share(x) * (self.high - self.low))
        self.grab = (x, self.value)

    def mouseMoveEvent(self, event):
        if self.grab is None:
            return
        x = event.position().x()
        fine = .1 if event.modifiers() & Qt.ShiftModifier else 1.0
        last, value = self.grab
        value = min(max(value + (x - last) / max(self.width(), 1) * (self.high - self.low) * fine,
                        self.low), self.high)
        self.grab = (x, value)
        self.set(value)

    def mouseReleaseEvent(self, _):
        if self.grab is not None:
            self.grab = None
            self.released.emit()

    def mouseDoubleClickEvent(self, _):
        self.grab = None
        self.set(self.default)
        self.released.emit()

    def keyPressEvent(self, event):
        step = {Qt.Key_Left: -1, Qt.Key_Right: 1}.get(event.key())
        if not step:
            return super().keyPressEvent(event)
        fine = .002 if event.modifiers() & Qt.ShiftModifier else .02
        self.set(self.value + step * (self.high - self.low) * fine)
        self.released.emit()

    def paintEvent(self, _):
        p = painter(self)
        p.setFont(font(12, False))
        p.setPen(QColor(T["mu"]))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        number = font(12)
        number.setFamilies([DISPLAY])
        p.setFont(number)
        p.setPen(QColor(T["ac"] if self.hasFocus() else T["fg"]))
        p.drawText(QRectF(0, 0, self.width(), 18), Qt.AlignRight | Qt.AlignVCenter,
                   self.show_value(self.value))
        at = round((self.value - self.low) / (self.high - self.low) * (self.BARS - 1))
        step = (self.width() - 3) / (self.BARS - 1)
        p.setPen(Qt.NoPen)
        for i in range(self.BARS):
            gap = abs(i - at)
            high = {0: 22, 1: 13, 2: 10}.get(gap, 7)
            wide = 3 if not gap else 2
            p.setBrush(QColor(T["fg"] if not gap else T["ac"] if i < at else T["line"]))
            p.drawRoundedRect(QRectF(i * step + (3 - wide) / 2, 44 - high, wide, high), radius(1), radius(1))


strict(IconButton, Ticks)
