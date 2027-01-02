"""Выбор трёх нижних кнопок: шторка над капсулой, а выбранное стекает в неё каплей."""
import math
import time

import sys
from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QAbstractButton, QWidget

from . import pace
from .island import mark
from .parts import font
from .toolparts import heading, painter
from .widgets import T, animate, thumb

GROUPS = (
    ("Главное", ("loader", "convert", "compress", "viewarchive", "viewtorrent", "qr", "touchpad")),
    ("Фото", ("viewphoto", "photo", "cutout", "upscale", "vector", "scanner")),
    ("Видео", ("editor", "video", "record", "webcam", "viewplayer", "visor")),
    ("Аудио", ("audio", "analysis", "voice", "metro", "tuner", "notes")),
    ("Документы", ("llm", "viewpdf", "viewcdr", "dictate", "qwerty", "locker")),
    ("Прочее", ("chat", "disk", "timer", "hotkey", "clicker", "widget", "dock")),
)
if sys.platform == "darwin":
    GROUPS = tuple((name, tuple(key for key in keys if key != "dock")) for name, keys in GROUPS)
WIDE = 660
HIGH = 136 + 64 * max((len(keys) + 1) // 2 for _, keys in GROUPS)     # по самой длинной вкладке
GAP = 88          # от низа окна: капсула и воздух над ней
FULL = "Все три места заняты: сначала убери одну"
HINT = "Нажми, чтобы поставить или убрать · кнопки внизу можно перетаскивать местами"


class Tab(QAbstractButton):
    def __init__(self, text, parent):
        super().__init__(parent)
        self.setText(text)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -3)
        if self.isChecked():
            thumb(p, box, 11)
        if self.hasFocus():
            p.setPen(QPen(QColor(T["ac"]), 1.5))
            p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(box, 11, 11)
        p.setPen(QColor(T["fg" if self.isChecked() else "mu"]))
        p.setFont(font(13))
        p.drawText(self.rect(), Qt.AlignCenter, self.text())


class Row(QAbstractButton):
    def __init__(self, key, name, parent):
        super().__init__(parent)
        self.key, self.name, self.place = key, name, None  # None — не выбран, 0..2 — место
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.TabFocus)
        self.setAttribute(Qt.WA_Hover)

    def set_place(self, place):
        self.place = place
        self.setAccessibleName(self.name + ("" if place is None else f", место {place + 1}"))
        self.update()

    def paintEvent(self, _):
        p = painter(self)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.underMouse():
            box.translate(0, -1)
        from .voiceparts import pick
        picked = self.place is not None
        p.setPen(pick() if picked or self.hasFocus() else Qt.NoPen)
        p.setBrush(QColor(T["soft" if self.underMouse() else "bg"]))
        p.drawRoundedRect(box, 18, 18)
        mark(p, self.key, QPointF(box.left() + 28, box.center().y()), 22, QColor(T["ac"]))
        p.setPen(QColor(T["fg"]))
        p.setFont(font(14))
        p.drawText(box.adjusted(52, 0, -46, 0), Qt.AlignLeft | Qt.AlignVCenter, self.name)
        spot = QRectF(box.right() - 36, box.center().y() - 11, 22, 22)
        if picked:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(T["ac"]))
            p.drawEllipse(spot)
            p.setPen(QColor(T["on"]))
            p.setFont(heading(11))
            p.drawText(spot, Qt.AlignCenter, str(self.place + 1))
        else:
            p.setPen(QPen(QColor(T["mu"]), 1.3, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(spot)


class PinSheet(QWidget):
    def __init__(self, parent, names, pick):
        """names: ключ → название; pick(ключ, строка) — на инструмент нажали."""
        super().__init__(parent)
        self.names, self.pick = names, pick
        self.group, self.hint, self.pins = 0, "", []
        self.tabs = []
        for number, (title, _) in enumerate(GROUPS):
            tab = Tab(title, self)
            tab.clicked.connect(lambda _=False, n=number: self.show_group(n))
            self.tabs.append(tab)
        self.rows = {}
        for _, keys in GROUPS:
            for key in keys:
                row = Row(key, names.get(key, key), self)
                row.clicked.connect(lambda _=False, row=row: self.pick(row.key, row))
                self.rows[key] = row
        self.show_group(0)
        self.hide()

    def show_group(self, number):
        self.group = number
        self.tabs[number].setChecked(True)
        shown = GROUPS[number][1]
        for key, row in self.rows.items():
            row.setVisible(key in shown)
        self.arrange()

    def set_state(self, pins, hint):
        self.pins, self.hint = list(pins), hint
        for key, row in self.rows.items():
            row.set_place(self.pins.index(key) if key in self.pins else None)
        self.update()

    def open(self, area):
        wide, high = min(WIDE, area.width() - 24), HIGH
        x, y = (area.width() - wide) // 2, max(60, area.height() - GAP - high)
        self.setGeometry(x, y, wide, high)
        if not self.isVisible():
            self.show()
            animate(self, 60.0, 0.0, 480, lambda v: self.move(x, int(y + v)), QEasingCurve.OutBack)
        self.arrange()

    def arrange(self):
        inner = self.width() - 36
        step = (inner - 8) / len(self.tabs)
        for i, tab in enumerate(self.tabs):
            tab.setGeometry(int(22 + i * step), 76, int(step), 34)
        half = (inner - 8) // 2
        for i, key in enumerate(GROUPS[self.group][1]):
            self.rows[key].setGeometry(18 + (i % 2) * (half + 8), 126 + (i // 2) * 64, half, 56)

    def resizeEvent(self, _):
        self.arrange()

    def paintEvent(self, _):
        p = painter(self)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["card"]))
        p.drawRoundedRect(QRectF(self.rect()), 32, 32)
        p.setPen(QColor(T["fg"]))
        p.setFont(heading(21))
        p.drawText(QRectF(24, 18, self.width() - 48, 28), Qt.AlignLeft | Qt.AlignVCenter,
                   "Нижние кнопки")
        p.setFont(font(12, False))
        p.setPen(QColor(T["ac" if self.hint == FULL else "mu"]))
        p.drawText(QRectF(24, 47, self.width() - 48, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   self.hint)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(T["soft"]))
        p.drawRoundedRect(QRectF(18, 72, self.width() - 36, 42), 21, 21)


def clamp(value):
    return max(0.0, min(1.0, value))


def ease(t):
    return 4 * t * t * t if t < .5 else 1 - (-2 * t + 2) ** 3 / 2


def back(t):
    return 1 + 2.7 * (t - 1) ** 3 + 1.7 * (t - 1) ** 2


def lerp(a, b, t):
    return a + (b - a) * t


POOL, FALL, LAND = .30, .76, .43  # с: стечь в каплю, упасть, растечься по месту


class Drop(QWidget):
    """Капля поверх окна: от строки списка до места в капсуле."""

    def __init__(self, host, key, start, goal, done):
        super().__init__(host)
        self.key, self.start_box, self.goal, self.done = key, QRectF(start), QRectF(goal), done
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setGeometry(host.rect())
        self.born = time.monotonic()
        self.clock = QTimer(self)
        self.clock.timeout.connect(self.step)
        pace.tune(self.clock).start()
        self.show()
        self.raise_()

    def step(self):
        if time.monotonic() - self.born >= POOL + FALL + LAND:
            return self.finish()
        self.update()

    def finish(self):
        if not self.clock.isActive():
            return
        self.clock.stop()
        self.hide()
        self.deleteLater()
        self.done()

    def shape(self, age):
        """(фигура капли, где значок, прозрачность)."""
        a, b = self.start_box.center(), self.goal.center()
        side = 1 if b.x() < a.x() else -1
        path = QPainterPath()
        path.setFillRule(Qt.WindingFill)
        if age < POOL:
            t = ease(age / POOL)
            wide, high = lerp(self.start_box.width(), 62, t), lerp(self.start_box.height(), 62, t)
            radius = lerp(18, 31, t)
            path.addRoundedRect(QRectF(a.x() - wide / 2, a.y() - high / 2, wide, high),
                                radius, radius)
            return path, a, 1.0
        if age < POOL + FALL:
            p = (age - POOL) / FALL
            dots = []
            for i in range(9):
                t = clamp(p * 1.32 - i * .04) ** 1.9
                sag = QPointF(math.sin(t * 3.14159) * 36 * side * .4, 0)
                at = QPointF(lerp(a.x(), b.x(), ease(t)), lerp(a.y(), b.y(), t)) + sag
                dots.append((at, 33.0 if not i else max(6.0, 30 - i * 2.6)))
            for at, radius in dots:
                path.addEllipse(at, radius, radius)
            for (one, r1), (two, r2) in zip(dots, dots[1:]):  # перемычки: капля тянется
                line = two - one
                length = (line.x() ** 2 + line.y() ** 2) ** .5
                if length < 1:
                    continue
                across = QPointF(-line.y() / length, line.x() / length)
                bridge = QPainterPath(one + across * r1 * .82)
                for point in (two + across * r2 * .82, two - across * r2 * .82,
                              one - across * r1 * .82):
                    bridge.lineTo(point)
                bridge.closeSubpath()
                path = path.united(bridge)
            return path, dots[0][0], 1.0
        p = clamp((age - POOL - FALL) / LAND)
        t = back(clamp(p * 1.2))
        wide, high = lerp(60, self.goal.width(), t), lerp(60, self.goal.height(), t)
        path.addRoundedRect(QRectF(b.x() - wide / 2, b.y() - high / 2, wide, high),
                            high / 2, high / 2)
        for i in range(1, 7):  # брызги в стороны
            way = 1 if i % 2 else -1
            radius = (1 - p) * 9
            spot = QPointF(b.x() + way * (1 - (1 - p) ** 3) * (wide / 2 + i * 6),
                           b.y() - math.sin(p * 3.14159) * (8 + i * 4))
            path.addEllipse(spot, radius, radius)
        return path, b, 1.0 if p < .65 else 1 - (p - .65) / .35

    def paintEvent(self, _):
        p = painter(self)
        p.setRenderHint(QPainter.Antialiasing)
        age = time.monotonic() - self.born
        path, at, alpha = self.shape(age)
        p.setOpacity(clamp(alpha))
        p.fillPath(path, QColor(T["ac"]))
        if age < POOL + FALL:
            mark(p, self.key, at, 22, QColor(T["on"]))
